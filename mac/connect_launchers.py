"""Explicit, reversible registration of supported bash entry points."""

import os
import sys
import subprocess
import shlex
import tempfile
import hashlib
import shutil
from pathlib import Path

targets = {
    "vt.sh": "tests",
    "tmp/lane-run.sh": "tests",
    "tmp/tsc-run.sh": "types",
    "tmp/tsc-run-portl5.sh": "types",
    "tmp/tsc-run-u27p0.sh": "types",
}


def connect(root, resources, backup, undo=False):
    py = resources / "python/bin/python3.12"
    gate = resources / "coordinated.py"
    if not undo and (not gate.is_file() or not os.access(py, os.X_OK)):
        raise ValueError("Install Asterlane first")
    changes = []
    for rel, kind in targets.items():
        p = root / rel
        if not p.is_file():
            continue
        if (
            p.is_symlink()
            or p.stat().st_uid != os.getuid()
            or not p.resolve().is_relative_to(root.resolve())
        ):
            raise ValueError(rel)
        old = p.read_bytes()
        b = backup / rel
        prefix = (
            shlex.join([str(py), "-IB", str(gate), "shell", kind])
            + ' "$0" "$@" || exit $? # Asterlane admission\n'
        ).encode()
        if undo:
            if not b.is_file():
                continue
            new = b.read_bytes()
            if old.replace(prefix, b"", 1) != new:
                raise ValueError("Edited since installation: " + rel)
        else:
            if prefix in old:
                continue
            if (
                b"Asterlane admission" in old
                or (b"vitest" if kind == "tests" else b"tsc --noEmit") not in old
            ):
                raise ValueError("Unrecognized launcher: " + rel)
            if b.exists() and b.read_bytes() != old:
                raise ValueError("Backup differs: " + rel)
            offset = old.index(b"\n") + 1 if old.startswith(b"#!") else 0
            new = old[:offset] + prefix + old[offset:]
        subprocess.run(["/bin/bash", "-n"], input=new, check=True)
        changes.append((p, b, old, new))
    for p, b, old, new in changes:
        if not undo:
            b.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not b.exists():
                b.write_bytes(old)
        with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as f:
            f.write(new)
            f.flush()
            os.fsync(f.fileno())
        shutil.copystat(p, f.name)
        if p.read_bytes() != old:
            raise RuntimeError("Concurrent change")
        os.replace(f.name, p)
        if p.read_bytes() != new:
            raise RuntimeError("Readback failed")
        print("Restored" if undo else "Registered", p.name)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 3 or sys.argv[1] not in ("install", "undo"):
        sys.exit("Use install or undo followed by project launcher directory")
    root = Path(sys.argv[2]).resolve()
    import pwd

    base = (
        Path(pwd.getpwuid(os.getuid()).pw_dir)
        / "Library/Application Support/Asterlane/launcher-backups"
    )
    connect(
        root,
        Path(__file__).resolve().parent,
        base / hashlib.sha256(os.fsencode(root)).hexdigest(),
        sys.argv[1] == "undo",
    )
