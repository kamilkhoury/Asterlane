"""Opt-in local project checkpoints. Only copies selected, saved files. No shell hooks."""

import argparse
import os
import json
import time
import hashlib
import sqlite3
from pathlib import Path
import recovery
from continuity import write_json

M = 2**20


def sha(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(M), b""):
            h.update(block)
    return h.hexdigest()


def finish(it):
    for _ in it:
        pass


def save(src, vault, reserve=5 * 10**9):
    src = Path(src).resolve(strict=True)
    vault = Path(vault).resolve()
    if not src.is_dir() or src == vault or src in vault.parents or vault in src.parents:
        raise ValueError("Select separate, non-nested folders")
    recovery.mounted(vault)
    vault.mkdir(mode=0o700, exist_ok=True)
    objects = vault / "objects"
    objects.mkdir(mode=0o700, exist_ok=True)
    if objects.is_symlink():
        raise ValueError("Unexpected link")
    entries = []
    skipped = 0
    device = src.stat().st_dev

    def fail(e):
        raise e

    for root, dirs, files in os.walk(src, onerror=fail):
        root = Path(root)
        before = len(dirs)
        dirs[:] = [
            n for n in dirs if not (root / n).is_symlink() and (root / n).stat().st_dev == device
        ]
        skipped += before - len(dirs)
        for name in files:
            f = root / name
            if f.is_symlink() or not f.is_file() or f.stat().st_dev != device:
                skipped += 1
                continue
            if name.endswith(("-shm", "-wal", "-journal")):
                base = root / name.rsplit("-", 1)[0]
                if base.is_file() and not base.is_symlink():
                    with base.open("rb") as h:
                        if h.read(16) == b"SQLite format 3\x00":
                            skipped += 1
                            continue
            check = recovery.fingerprint(f)
            with f.open("rb") as fd:
                db = fd.read(16) == b"SQLite format 3\x00"
            if db:
                q = recovery.job("SQLite backup", f, objects)
                finish(recovery.copy(q, reserve))
                key = q["digest"]
                temp = Path(q["dest"])
                target = objects / key
                if not target.exists():
                    recovery.publish(temp, target)
                elif not target.is_symlink() and sha(target) == key:
                    temp.unlink()
            else:
                key = sha(f)
                target = objects / key
                if not target.exists():
                    q = (
                        recovery.job("Verified copy", f, objects)
                        if not (objects / name).exists()
                        else recovery.job("Snapshot", f, objects)
                    )
                    q.update(dest=str(target), identity=check)
                    finish(recovery.copy(q, reserve))
                if check != recovery.fingerprint(f):
                    raise ValueError("Source changed during snapshot")
            if target.is_symlink() or sha(target) != key:
                raise ValueError("Object integrity failed")
            entries.append([str(f.relative_to(src)), key])
    entries.sort()
    prev = sorted(vault.glob("snapshot-*.json"))
    if (
        prev
        and json.loads(prev[-1].read_text()).get("files") == entries
        and json.loads(prev[-1].read_text()).get("skipped") == skipped
    ):
        return prev[-1]
    manifest = vault / ("snapshot-" + str(time.time_ns()) + ".json")
    write_json(manifest, dict(version=1, stamp=int(time.time()), skipped=skipped, files=entries))
    return manifest


def recover(manifest, dest=None, reserve=5 * 10**9):
    m = Path(manifest).resolve(strict=True)
    data = json.loads(m.read_text())
    objs = m.parent / "objects"
    if data["version"] != 1 or objs.is_symlink():
        raise ValueError("Invalid manifest")
    items = []
    for name, digest in data["files"]:
        path = Path(name)
        blob = objs / digest
        if (
            path.is_absolute()
            or path.drive
            or ".." in path.parts
            or len(digest) != 64
            or any(c not in "0123456789abcdef" for c in digest)
        ):
            raise ValueError("Invalid record")
        if blob.is_symlink() or sha(blob) != digest:
            raise ValueError("Invalid object")
        items.append((blob, path, digest))
    if dest:
        out = Path(dest)
        recovery.mounted(out)
        out.mkdir(mode=0o700, parents=True, exist_ok=False)
        for blob, rel, digest in items:
            dst = out / rel
            dst.parent.mkdir(exist_ok=True, parents=True)
            q = recovery.job("Snapshot", blob, dst.parent)
            q.update(dest=str(dst))
            finish(recovery.copy(q, reserve))
            if q["digest"] != digest:
                raise ValueError("Restore integrity error")
    return len(items), data["skipped"]


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["save", "watch", "verify", "restore"])
    parser.add_argument("source")
    parser.add_argument("destination", nargs="?")
    parser.add_argument("--interval", type=int, default=900)
    x = parser.parse_args()
    if x.mode != "verify" and not x.destination:
        parser.error("Destination required")
    if x.mode in ("save", "watch"):
        while True:
            try:
                if x.mode == "watch":
                    state = Path.home() / "Library/Application Support/Asterlane/admission.json"
                    if state.exists():
                        s = json.loads(state.read_text())
                        if time.time() - s["ts"] > 20 or s["block"]:
                            raise RuntimeError("Continuity hold or stale state")
                result = save(x.source, x.destination)
                print(result, flush=True)
            except (OSError, RuntimeError, ValueError, sqlite3.Error) as err:
                if x.mode != "watch":
                    raise
                print("Checkpoint deferred", type(err).__name__, flush=True)
            if x.mode == "save":
                break
            time.sleep(max(60, x.interval))
    else:
        print(
            "Verified files and skipped entries",
            recover(x.source, x.destination if x.mode == "restore" else None),
        )
