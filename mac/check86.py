"""Offline witness verification. No private key, writes or network access required."""

import json
import sys
import tempfile
from pathlib import Path
from sentinel86 import Book, require, sha


def verify(journal, public, checkpoint, keypin, seal):
    raw = checkpoint.read_bytes()
    require(sha(raw) == seal and sha(public.read_bytes()) == keypin, "Trusted fingerprint mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "public.pem").write_bytes(public.read_bytes())
        b = Book.open_witness(folder, journal, keypin)
        old = json.loads(raw)
        require(b.history.get(old[0]["seq"]) == old, "Checkpoint absent or history rolled back")
        return old[0]["seq"], b.seq


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(
            "Usage: check86.py JOURNAL PUBLIC_PEM CHECKPOINT_JSON TRUSTED_KEY_SHA256 TRUSTED_CHECKPOINT_SHA256"
        )
    pinned, total = verify(*map(Path, sys.argv[1:4]), *sys.argv[4:])
    print(
        "Authenticated checkpoint",
        pinned,
        "· signed commits",
        total,
        "· later commits are not independently pinned",
    )
