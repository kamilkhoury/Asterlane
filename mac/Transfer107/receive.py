"""One-shot receiver sent on SSH stdin. No service, admin rights or shell expansion."""

import os, sys, stat, json, hashlib, zipfile, tempfile, time, base64, unicodedata, re, fcntl
from pathlib import Path


def require(cond, why):
    if not cond:
        raise ValueError(why)


def hashfile(p):
    h = hashlib.sha256()
    with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
        for buf in iter(lambda: f.read(2097152), b""):
            h.update(buf)
    return h.hexdigest()


def parts(s):
    require(
        isinstance(s, str) and s and not any(ch in s for ch in ("\0", "\\", ":", "\r", "\n")),
        "Invalid path",
    )
    names = s.split("/")
    require(all(x and x not in (".", "..") for x in names), "Unsafe archive entry")
    return names


def install(root, name, entry, data, digest, ns, verify):
    names = parts(name)
    if not name.isascii() or any(n.endswith((" ", ".")) for n in names):
        return "special"
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.dup(root)
    try:
        for n in names[:-1]:
            try:
                nxt = os.open(n, flags, dir_fd=fd)
            except FileNotFoundError:
                if verify:
                    return "missing"
                try:
                    os.mkdir(n, 0o750, dir_fd=fd)
                except FileExistsError:
                    pass
                nxt = os.open(n, flags, dir_fd=fd)
            os.close(fd)
            fd = nxt
        leaf = names[-1]
        status = "existing"
        try:
            st = os.stat(leaf, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            if verify:
                return "missing"
            tmp = ".ow-batch-" + os.urandom(16).hex()
            out = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd)
            try:
                with os.fdopen(out, "wb") as w:
                    w.write(data)
                    w.flush()
                    os.fchmod(w.fileno(), (entry.external_attr >> 16) & 0o750 | 0o600)
                    os.utime(w.fileno(), ns=(ns, ns))
                try:
                    os.link(tmp, leaf, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
                    status = "created"
                except FileExistsError:
                    pass
            finally:
                os.unlink(tmp, dir_fd=fd)
            st = os.stat(leaf, dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(st.st_mode) or st.st_size != len(data):
            return "conflict"
        with os.fdopen(
            os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), "rb"
        ) as f:
            if (
                os.fstat(f.fileno()).st_ino != st.st_ino
                or hashlib.sha256(f.read(len(data) + 1)).hexdigest() != digest
            ):
                return "conflict"
        now = os.stat(leaf, dir_fd=fd, follow_symlinks=False)
        if now.st_ino != st.st_ino or abs(now.st_mtime_ns - ns) >= 1000000000:
            return "metadata"
        return status
    finally:
        os.close(fd)


def run(req):
    os.umask(0o077)
    dest, box = Path(req["dest"]), Path(req["box"])
    for p in (dest, box):
        require(p.is_absolute() and p.resolve() == p and p.is_dir(), "Invalid destination")
    proof = box / req["marker"]
    require(
        proof.resolve() == proof and proof.parent == box and proof.read_text() == req["proof"],
        "SMB identity mismatch",
    )
    require(box != dest and (box.parent == dest or box.parent == dest.parent), "Unexpected stage")
    if req.get("migration"):
        markers = list(dest.glob(".*-migration-id"))
        require(
            len(markers) == 1
            and not markers[0].is_symlink()
            and markers[0].is_file()
            and markers[0].stat().st_size <= 4096
            and markers[0].read_text() == req["migration"],
            "Migration mismatch",
        )
    if not req["archives"]:
        print(json.dumps({"ready": True}), flush=True)
        return
    fd = os.open(dest, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        with os.fdopen(
            os.open(box / "receiver.lock", os.O_RDWR | os.O_NOFOLLOW | os.O_CREAT, 0o600), "w"
        ) as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            for key in req["archives"]:
                require(re.fullmatch("[0-9a-f]{64}", key), "Invalid digest")
                path = box / (key + ".zip")
                require(
                    path.resolve() == path and hashfile(path) == key, "Archive integrity failure"
                )
                start = time.monotonic()
                counts = {}
                excluded = []
                with zipfile.ZipFile(path) as z:
                    entries = z.infolist()
                    require(
                        len(entries) <= 24000
                        and len({i.filename for i in entries}) == len(entries),
                        "Archive inventory",
                    )
                    for entry in entries:
                        parts(entry.filename)
                        require(
                            entry.filename.split("/")[0] != box.name
                            and not entry.filename.split("/")[0]
                            .casefold()
                            .endswith("-migration-id"),
                            "Reserved destination",
                        )
                        require(
                            entry.file_size < 8000000
                            and stat.S_ISREG(entry.external_attr >> 16)
                            and entry.compress_type == 0,
                            "Unexpected member",
                        )
                    for i, entry in enumerate(entries):
                        if i % 128 == 0:
                            require(
                                not (box / "PAUSE").exists() and proof.read_text() == req["proof"],
                                "Paused or marker changed",
                            )
                        ns, h = json.loads(entry.comment)
                        data = z.read(entry)
                        require(hashlib.sha256(data).hexdigest() == h, "Entry integrity failure")
                        try:
                            status = install(
                                fd, entry.filename, entry, data, h, ns, req.get("verify", False)
                            )
                        except OSError as e:
                            if e.errno not in (1, 2, 13, 17, 20, 36, 40, 95):
                                raise
                            status = "review"
                        counts[status] = counts.get(status, 0) + 1
                        if status not in ("created", "existing"):
                            excluded.append(i)
                report = dict(
                    archive=key,
                    counts=counts,
                    exceptions=excluded,
                    seconds=round(time.monotonic() - start, 3),
                )
                print(json.dumps(report), flush=True)
    finally:
        os.close(fd)


if __name__ == "__main__":
    run(json.loads(base64.b64decode(sys.argv[1])))
