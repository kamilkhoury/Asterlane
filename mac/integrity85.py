"""Content receipts for completed downloads. The trust anchor is kept separately."""

import os
import sys
import json
import hashlib
import stat
import time
import re
from pathlib import Path


def index(root):
    out = {}

    def visit(p):
        st = p.lstat()
        if not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)):
            raise ValueError("Link or special file encountered")
        if p.name.lower().endswith((".part", ".crdownload", ".download", ".incomplete")):
            raise ValueError("Partial download encountered")
        out[str(p.relative_to(root))] = (
            st.st_dev,
            st.st_ino,
            st.st_size,
            st.st_mtime_ns,
            st.st_ctime_ns,
            st.st_mode,
        )
        if stat.S_ISDIR(st.st_mode):
            for f in p.iterdir():
                visit(f)

    visit(root)
    return out


def scan(root):
    before = index(root)
    items = {}
    for name, meta in sorted(before.items()):
        if stat.S_ISDIR(meta[-1]):
            items[name] = "dir"
            continue
        h = hashlib.sha256()
        with open(
            root / name, "rb", opener=lambda p, f: os.open(p, f | os.O_NOFOLLOW | os.O_NONBLOCK)
        ) as src:
            st = os.fstat(src.fileno())
            if not stat.S_ISREG(st.st_mode) or (st.st_dev, st.st_ino) != meta[:2]:
                raise ValueError("Changed while opening")
            for block in iter(lambda: src.read(2**20), b""):
                h.update(block)
                time.sleep(0.002)
        items[name] = [meta[2], h.hexdigest()]
    if index(root) != before:
        raise ValueError("Contents changed during scan")
    return items


def check(root, store, pin=""):
    if store.resolve().is_relative_to(root.resolve()):
        raise ValueError("Select a narrower folder outside the receipt store")
    if pin:
        if not re.fullmatch("[a-f0-9]{64}", pin):
            raise ValueError("Invalid receipt ID")
        raw = (store / (pin + ".json")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != pin:
            raise ValueError("Receipt altered. Comparison refused.")
        prior = json.loads(raw)["items"]
    items = scan(root)
    count = sum(x != "dir" for x in items.values())
    if pin:
        changes = [
            ("Added" if k not in prior else "Missing" if k not in items else "Changed", k)
            for k in sorted(items.keys() | prior.keys())
            if items.get(k) != prior.get(k)
        ]
        if not changes:
            return f"MATCH · {count} files checked against the supplied ID."
        return f"DIFFERENT · {len(changes)} entries. First 8 shown.\n" + "\n".join(
            f"{a}  {json.dumps(b)[:130]}" for a, b in changes[:8]
        )
    if not count:
        raise ValueError("No completed files to record")
    raw = json.dumps(
        dict(version=1, created=time.time_ns(), algorithm="SHA-256", items=items), sort_keys=True
    ).encode()
    pin = hashlib.sha256(raw).hexdigest()
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (store / (pin + ".json")).open("xb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    return (
        f"RECORDED · {count} files. Save the ID separately and back up the JSON receipt. This records current bytes only.\n"
        + pin
    )


if __name__ == "__main__":
    os.umask(0o077)
    try:
        print(
            check(
                Path(sys.argv[1]),
                Path.home() / "Library/Application Support/Asterlane/Receipts",
                sys.stdin.readline().strip(),
            )
        )
    except Exception as e:
        print("INCOMPLETE · " + str(e)[:400])
        sys.exit(1)
