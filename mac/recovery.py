"""Read-only sources. Explicit destinations. Never overwrite an existing deliverable."""

import os
import sys
import stat
import time
import hashlib
import json
import sqlite3
import shutil
import ctypes
import errno
import uuid
import collections
from pathlib import Path
from continuity import write_json

M = 2**20
terminal = {"Done", "Canceled", "Error"}


def fingerprint(p):
    a = p.lstat()
    if not stat.S_ISREG(a.st_mode):
        raise ValueError("Regular files only")
    return [a.st_size, a.st_mtime_ns]


def mounted(p):
    p = Path(p)
    if len(p.parts) >= 3 and p.parts[1] == "Volumes" and not os.path.ismount(Path(*p.parts[:3])):
        raise OSError("Volume offline")


def publish(tmp, dest):
    if sys.platform == "darwin":
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.renamex_np(os.fsencode(tmp), os.fsencode(dest), 4) != 0:
            n = ctypes.get_errno()
            raise OSError(n, os.strerror(n))
    elif os.name == "nt":
        os.rename(tmp, dest)
    else:
        os.link(tmp, dest)
        tmp.unlink()


def job(kind, src, target=None):
    p = Path(src)
    if not p.is_absolute() or p.is_symlink():
        raise ValueError("Invalid selection")
    j = dict(
        kind=kind,
        path=str(p),
        id=uuid.uuid4().hex[:16],
        name=p.name,
        state="Queued",
        since=time.time(),
        size=0,
        skip=0,
        count=0,
        total=None,
        pin=0,
        attempt=0,
    )
    if kind in ("Inventory", "Duplicates"):
        if not p.is_dir():
            raise ValueError("Choose a directory")
    else:
        j["identity"] = fingerprint(p)
        j["total"] = j["identity"][0]
    if target:
        d = Path(target)
        if not d.is_absolute() or not d.is_dir():
            raise ValueError("Choose an existing folder")
        mounted(d)
        name = (
            p.name
            if kind == "Verified copy"
            else p.stem + "-" + time.strftime("%Y%m%d-%H%M%S") + "-" + j["id"][:6] + p.suffix
        )
        if os.path.lexists(d / name):
            raise FileExistsError("Destination already exists")
        j.update(dest=str(d / name), output=name)
    return j


def ledger(d, jobs):
    keep = [q for q in jobs if q["state"] not in terminal] + [
        q for q in jobs if q["state"] in terminal
    ][-25:]
    write_json(d / "work.json", {"version": 1, "jobs": keep, "saved": int(time.time())})


def restore(d):
    if not (d / "work.json").exists():
        return []
    data = json.loads((d / "work.json").read_bytes())
    if data["version"] != 1:
        raise ValueError("Unexpected queue format")
    for j in data["jobs"]:
        j.pop("worker", None)
        if j["state"] not in terminal:
            if j["state"] != "Paused":
                j["state"] = "Queued"
            j.update(size=0, count=0, skip=0, recovered=True, phase="Rechecking source")
    return data["jobs"]


def check_space(d, need, reserve):
    if shutil.disk_usage(d).free - need < reserve:
        raise OSError(errno.ENOSPC, "Reserve would be crossed")


def stream_hash(path, j=None):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while buf := f.read(M):
            h.update(buf)
            if j is not None:
                j["checked"] = j.get("checked", 0) + len(buf)
            yield
    return h.hexdigest()


import bandwidth107

copy107 = bandwidth107.Client("copy")


def copy(j, reserve, expected=None):
    network = any(str(j[k]).startswith(("/Volumes/", "/mnt/", "//")) for k in ("path", "dest"))
    if not network:
        yield from _copy107(j, reserve, expected, None)
        return
    yield from _copy107(j, reserve, expected, copy107)


def _copy107(j, reserve, expected, client):
    src = Path(j["path"])
    dest = Path(j["dest"])
    mounted(src)
    mounted(dest)
    part = dest.parent / (".asterlane-" + j["id"] + ".part")
    if os.path.lexists(dest):
        raise FileExistsError("Destination exists")
    if fingerprint(src) != j["identity"]:
        raise ValueError("Source changed")
    j.update(checked=0, size=0, phase="Opening destination")
    if j["kind"] == "SQLite backup":
        check_space(dest.parent, j["total"], reserve)
        if os.path.lexists(part):
            raise ValueError("Interrupted database snapshot retained. Start a new backup.")
        with part.open("xb"):
            pass
        a = sqlite3.connect(src.as_uri() + "?mode=ro", uri=True, timeout=3)
        b = sqlite3.connect(part)
        try:
            page = a.execute("pragma page_size").fetchone()[0]
            check_space(dest.parent, a.execute("pragma page_count").fetchone()[0] * page, reserve)
            lastCheck = -1

            def progress(status, left, total):
                nonlocal lastCheck
                if lastCheck < 0 or (total - left) * page - lastCheck >= 64 * M:
                    check_space(dest.parent, left * page, reserve)
                    lastCheck = (total - left) * page
                if j["state"] in ("Canceled", "Paused") or j.get("_blocked"):
                    raise ValueError("Snapshot interrupted. Start a new snapshot.")
                if client:
                    client.account(max(0, (total - left) * page - j["size"]))
                j["size"] = (total - left) * page

            a.backup(b, pages=128, progress=progress, sleep=0.15)
            if b.execute("pragma integrity_check").fetchone() != ("ok",):
                raise ValueError("Database verification failed")
        finally:
            b.close()
            a.close()
        j.update(size=part.stat().st_size, total=part.stat().st_size, phase="Verifying snapshot")
        yield
        j["digest"] = yield from stream_hash(part, j)
    else:
        h = hashlib.sha256()
        existing = os.path.lexists(part)
        if existing:
            n = fingerprint(part)[0]
            if n > j["total"] or part.stat().st_nlink != 1:
                raise ValueError("Unexpected partial file")
        else:
            n = 0
        check_space(dest.parent, j["total"] - n, reserve)
        with (
            src.open("rb", buffering=0) as f,
            part.open("r+b" if existing else "xb", buffering=0) as g,
        ):
            j["phase"] = "Rechecking partial"
            while j["size"] < n:
                buf = f.read(min(M, n - j["size"]))
                if not buf or buf != g.read(len(buf)):
                    raise ValueError("Partial mismatch. File preserved.")
                j["size"] += len(buf)
                h.update(buf)
                yield
            j["phase"] = "Copying"
            last = n
            while buf := f.read(M):
                if j["size"] + len(buf) > j["total"]:
                    raise ValueError("Source grew")
                at = time.monotonic()
                if g.write(buf) != len(buf):
                    raise OSError("Short write")
                latency = time.monotonic() - at
                j["latency112"] = 0.8 * j.get("latency112", latency) + 0.2 * latency
                if client:
                    client.account(len(buf), latency)
                h.update(buf)
                j["size"] += len(buf)
                if j["size"] - last >= 64 * M:
                    os.fsync(g.fileno())
                    last = j["size"]
                    j["checkpoint"] = last
                    check_space(dest.parent, j["total"] - last, reserve)
                yield
            os.fsync(g.fileno())
        if j["size"] != j["total"] or fingerprint(src) != j["identity"]:
            raise ValueError("Source changed")
        j.update(phase="Reading back", checkpoint=j["size"])
        digest = yield from stream_hash(part, j)
        if digest != h.hexdigest() or fingerprint(src) != j["identity"]:
            raise ValueError("File verification failed")
        if expected and digest != expected:
            raise ValueError("Integrity hold · source differs from recorded hash")
        j["digest"] = digest
    if j["state"] == "Canceled":
        return
    try:
        publish(part, dest)
    except OSError as e:
        if e.errno not in (errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS):
            raise
        # SMB may lack atomic no-replace rename. Never use a racy exists/rename pair.
        check_space(dest.parent, part.stat().st_size, reserve)
        j.update(phase="Publishing · unverified until complete", exclusiveCopy=True)
        with part.open("rb") as f, dest.open("xb") as g:
            identity = os.fstat(g.fileno())
            while block := f.read(M):
                if client:
                    client.account(len(block))
                if g.write(block) != len(block):
                    raise OSError("Short publish write")
                yield
            g.flush()
            os.fsync(g.fileno())
        j.update(phase="Verifying final file")
        final = yield from stream_hash(dest)
        if not os.path.samestat(identity, dest.lstat()) or final != j["digest"]:
            raise ValueError("Final verification failed. Staging copy retained.")
        if j.get("state") == "Canceled":
            return
        part.unlink()
    j.update(phase="Verified", count=1)


def duplicates(j):
    p = Path(j["path"])
    dev = p.stat().st_dev
    groups = collections.defaultdict(list)
    seen = set()
    j.update(phase="Grouping by size", matches=[], potential=0)

    def skip(e):
        j["skip"] += 1

    for root, dirs, files in os.walk(p, onerror=skip):
        keep = []
        for n in dirs:
            d = Path(root) / n
            try:
                if not d.is_symlink() and d.stat().st_dev == dev:
                    keep.append(n)
            except OSError:
                skip(None)
        dirs[:] = keep
        for n in files:
            f = Path(root) / n
            try:
                a = f.lstat()
                if (
                    not stat.S_ISREG(a.st_mode)
                    or not a.st_size
                    or a.st_dev != dev
                    or a.st_ino in seen
                ):
                    continue
                if len(seen) >= 100000:
                    raise ValueError("More than 100,000 files. Select a smaller folder.")
                seen.add(a.st_ino)
                groups[a.st_size].append(f)
                j["count"] += 1
                if j["count"] % 100 == 0:
                    yield
            except OSError:
                skip(None)
        yield
    j["phase"] = "Matching SHA-256"
    j["checked"] = 0
    for size, items in sorted(groups.items(), reverse=True):
        if len(items) < 2:
            continue
        found = collections.defaultdict(list)
        for f in items:
            try:
                ref = fingerprint(f)
                digest = yield from stream_hash(f, j)
                if ref == fingerprint(f) and ref[0] == size:
                    found[digest].append(str(f.relative_to(p)))
            except (OSError, ValueError):
                skip(None)
        for matches in found.values():
            if len(matches) > 1:
                j["potential"] += (len(matches) - 1) * size
                if len(j["matches"]) < 25:
                    j["matches"].append([size, matches[:8]])
    j["phase"] = "Review only"
