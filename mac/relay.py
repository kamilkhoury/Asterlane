"""Cooperative, file-specific shared verification. Each peer supplies its input path explicitly."""

import hashlib
import json
import time
import uuid
import os
import argparse
import math
from pathlib import Path
from recovery import fingerprint, mounted
from continuity import write_json

M = 2**20


def setup(src, root, block=64 * M):
    src = Path(src).resolve(strict=True)
    root = Path(root)
    mounted(root)
    n, stamp = fingerprint(src)
    if not n or block < M or block > 1024 * M:
        raise ValueError()
    root.mkdir(mode=0o700, exist_ok=False)
    write_json(root / "task.json", dict(version=1, size=n, stamp=stamp, block=block))


def work(src, root, quota=None, timeout=120):
    src = Path(src).resolve(strict=True)
    root = Path(root)
    spec = json.loads((root / "task.json").read_text())
    n, stamp, block = (spec[k] for k in ("size", "stamp", "block"))
    if type(block) != int or not M <= block <= 1024 * M or fingerprint(src) != [n, stamp] or not n:
        raise ValueError("Input changed or incompatible")
    size = math.ceil(n / block)
    owner = uuid.uuid4().hex
    done = 0
    with src.open("rb") as f:
        for idx in range(size):
            result = root / f"{idx}.json"
            lock = root / f"{idx}.lock"
            if result.exists():
                continue
            try:
                lock.mkdir()
            except FileExistsError:
                if lock.is_symlink() or time.time() - lock.stat().st_mtime < timeout:
                    continue
                try:
                    lock.rename(root / ("expired-" + uuid.uuid4().hex))
                    lock.mkdir()
                except OSError:
                    continue
            marker = lock / owner
            try:
                marker.touch(exist_ok=False)
                h = hashlib.sha256()
                f.seek(idx * block)
                remaining = min(block, n - idx * block)
                tick = time.monotonic()
                while remaining:
                    data = f.read(min(remaining, M))
                    if not data:
                        raise ValueError("Short read")
                    remaining -= len(data)
                    h.update(data)
                    if time.monotonic() - tick > 10:
                        if not marker.exists():
                            raise ValueError("Lease lost")
                        os.utime(lock, None)
                        tick = time.monotonic()
                if fingerprint(src) != [n, stamp] or not marker.exists():
                    raise ValueError("Input or lease changed")
                write_json(result, dict(index=idx, sha256=h.hexdigest(), peer=owner))
                done += 1
            finally:
                if marker.exists():
                    marker.unlink()
                    lock.rmdir()
            if quota and done >= quota:
                break
    if fingerprint(src) != [n, stamp]:
        raise ValueError("Source changed")
    aggregate = hashlib.sha256()
    agents = set()
    for idx in range(size):
        path = root / f"{idx}.json"
        if not path.exists():
            return {"completedHere": done, "complete": False}
        record = json.loads(path.read_text())
        if record["index"] != idx or len(record["sha256"]) != 64:
            raise ValueError("Invalid peer result")
        aggregate.update(bytes.fromhex(record["sha256"]))
        agents.add(record["peer"])
    return dict(
        completedHere=done,
        complete=True,
        workers=len(agents),
        blockListSHA256=aggregate.hexdigest(),
        size=n,
        block=block,
    )


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["init", "work", "follow"])
    p.add_argument("file")
    p.add_argument("directory")
    a = p.parse_args()
    if a.mode == "init":
        setup(a.file, a.directory)
    else:
        while True:
            try:
                state = Path.home() / "Library/Application Support/Asterlane/admission.json"
                if state.exists():
                    s = json.loads(state.read_text())
                    if time.time() - s["ts"] > 20 or s["block"]:
                        raise RuntimeError("Work deferred")
                r = work(a.file, a.directory, quota=8 if a.mode == "follow" else None)
                print(json.dumps(r), flush=True)
                if a.mode == "work" or r["complete"]:
                    break
            except (RuntimeError, OSError):
                if a.mode != "follow":
                    raise
            time.sleep(3)
