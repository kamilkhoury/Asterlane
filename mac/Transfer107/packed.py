"""Bounded ZIP batches. The NAS only accepts ordinary files and never replaces an existing path."""

import hashlib, json, os, stat, time, zipfile, uuid, shutil, subprocess, shlex, sys, base64, re, tempfile, unicodedata
from pathlib import Path

LIMIT = 512 * 1024**2
COUNT = 24000


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    h = hashlib.sha256()
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
        for buf in iter(lambda: f.read(2097152), b""):
            h.update(buf)
    return h.hexdigest()


def valid(name):
    return (
        bool(name)
        and not any(x in ("", ".", "..") for x in name.split("/"))
        and not any(x in name for x in ("\0", "\\", ":", "\r", "\n"))
        and not any(
            x.rstrip(". ").split(".")[0].lower() in ("aux", "nul", "prn", "con")
            for x in name.split("/")
        )
    )


def fp(p):
    t = p.lstat()
    return [t.st_mode, t.st_size, t.st_mtime_ns, t.st_ino]


def batches(root, rows, home, attrs, guard):
    home.mkdir(exist_ok=True, parents=True)
    batch = []
    size = 0

    def emit():
        guard()
        need(shutil.disk_usage(home).free > size + 256 * 1024**2, "Local staging space is low")
        tmp = home / (uuid.uuid4().hex + ".building")
        done = []
        with zipfile.ZipFile(tmp, "x", zipfile.ZIP_STORED, allowZip64=True) as z:
            for name, s in batch:
                p = root / name
                if fp(p) != s or p.resolve() != p:
                    continue
                with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
                    data = f.read(s[1] + 1)
                if len(data) != s[1] or fp(p) != s:
                    continue
                h = hashlib.sha256(data).hexdigest()
                entry = zipfile.ZipInfo(name)
                entry.external_attr = (stat.S_IFREG | (s[0] & 0o777)) << 16
                entry.comment = json.dumps([s[2], h]).encode()
                z.writestr(entry, data)
                done.append((name, s, h))
        digest = sha(tmp)
        out = home / (digest + ".zip")
        os.replace(tmp, out)
        return out, done

    for name, record in rows:
        s = list(record)
        if (
            not stat.S_ISREG(s[0])
            or s[1] >= 8000000
            or not valid(name)
            or name.endswith(
                (".db", ".sqlite", ".sqlite3", "-wal", "-shm", "-journal", ".DS_Store")
            )
        ):
            continue
        if attrs(root / name):
            continue
        if batch and (size + s[1] > LIMIT or len(batch) >= COUNT):
            yield emit()
            batch = []
            size = 0
        batch.append((name, s))
        size += s[1]
    if batch:
        yield emit()


import bandwidth107

packed107 = bandwidth107.Client("migration")


def upload(src, box, guard):
    with packed107.slot(1):
        return upload107(src, box, guard)


def upload107(src, box, guard):
    guard()
    dst = box / src.name
    if os.path.lexists(dst):
        need(
            not dst.is_symlink()
            and dst.is_file()
            and dst.stat().st_size == src.stat().st_size
            and sha(dst) == src.stem,
            "Existing archive differs",
        )
        return dst
    part = box / (src.name + ".part")
    with src.open("rb") as a:
        if os.path.lexists(part):
            need(
                part.is_file() and not part.is_symlink() and part.stat().st_nlink == 1,
                "Unsafe partial",
            )
            with part.open("rb") as f:
                for buf in iter(lambda: f.read(2097152), b""):
                    need(a.read(len(buf)) == buf, "Archive prefix differs")
        with os.fdopen(
            os.open(part, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600), "ab"
        ) as b:
            need(b.tell() == a.tell(), "Archive changed")
            for buf in iter(lambda: a.read(2097152), b""):
                at = time.monotonic()
                b.write(buf)
                packed107.account(len(buf), time.monotonic() - at)
            b.flush()
            os.fsync(b.fileno())
    guard()
    need(part.stat().st_size == src.stat().st_size and not os.path.lexists(dst), "Staging conflict")
    part.rename(dst)
    return dst
