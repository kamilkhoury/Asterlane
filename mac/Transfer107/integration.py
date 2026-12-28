"""Exercise real packing and receiver, substituting a local subprocess for the SSH connection."""

import sys, os, tempfile, base64, subprocess, json
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import transfer as t, batchclient as bc


def local(cfg, req, probe=False):
    raw = base64.b64encode(json.dumps(req).encode()).decode()
    r = subprocess.run(
        [sys.executable, "-IB", "-", raw],
        input=Path(__file__).with_name("receive.py").read_bytes(),
        capture_output=True,
        check=True,
    )
    return [json.loads(l) for l in r.stdout.splitlines()]


def check():
    with tempfile.TemporaryDirectory() as tmp, patch.object(bc, "call", local):
        root = Path(tmp).resolve()
        src = root / "source"
        src.mkdir()
        dest = root / "dest"
        dest.mkdir()
        for i in range(180):
            (src / str(i)).write_text(str(i))
        (src / "one").symlink_to("1")
        (src / "folder").mkdir()
        (src / "folder" / "special.db").write_bytes(b"untouched")
        with (
            patch.object(t, "STATE", root / "state"),
            patch.object(t, "mount", lambda path: "smb://test/share"),
        ):
            job = t.create(src, dest)
            j = t.Job(job)
            t.store(bc.cfgfile(t.STATE, j.smb), {"smb": j.smb, "remote": str(j.vol)})
            t.run(job, False)
            assert len((job.parent / "manifest.jsonl").read_text().splitlines()) == 183
            assert (
                json.loads((job.parent / "verified-batches.jsonl").read_text())["counts"][
                    "existing"
                ]
                == 180
            )
            assert (j.dest / "one").is_symlink() and (
                j.dest / "folder" / "special.db"
            ).read_bytes() == b"untouched"
            print(
                "PASS integrated automatic batch routing and readback, direct exceptions and symlink"
            )


if __name__ == "__main__":
    check()
