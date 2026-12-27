import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from asterlane import copy_queue as queue
from asterlane.integrity import decide, ledger
from asterlane.operations import Transfers, read_report


@unittest.skipUnless(os.name == "posix", "Requires POSIX")
class TransferPolicyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.state = root / "state"
        self.folder = root / "files"
        self.folder.mkdir()
        self.input = self.folder / "file"
        self.input.write_bytes(b"before")
        self.out = root / "out"
        self.out.mkdir()

    def test_private_report(self):
        self.input.write_text(json.dumps({"ts": time.time()}))
        self.input.chmod(0o640)
        with self.assertRaises(ValueError):
            read_report(self.input, private=True)
        self.input.chmod(0o600)
        self.assertIn("ts", read_report(self.input, private=True))

    def test_restart_and_operator_decisions(self):
        def sample():
            watch = Transfers(self.folder, ledger_path=self.state)
            for _ in range(3):
                row = watch.sample()["rows"][0]
            return row

        with self.assertRaises(ValueError):
            Transfers(self.folder, ledger_path=self.folder / "records")
        self.assertEqual(sample()["decision"], "baseline")
        self.input.write_bytes(b"after")
        row = sample()
        self.assertEqual(row["state"], "Digest mismatch")
        self.assertEqual(row["event"], sample()["event"])
        with ledger(self.state) as db:
            events = decide(db, [row["event"]])
        self.assertEqual(sample()["decision"], "accepted")
        with ledger(self.state) as db:
            decide(db, events, reopen=True)
        self.assertEqual(sample()["decision"], "review")

    def interrupt(self):
        second = self.folder / "second"
        second.write_bytes(b"more")
        original = queue._copy

        def copy(source, *args):
            if source == second:
                raise KeyboardInterrupt
            return original(source, *args)

        with patch.object(queue, "_copy", copy), self.assertRaises(KeyboardInterrupt):
            queue.batch(self.state, [self.input, second], self.out, limit=1)
        return second

    def test_batch_restart(self):
        second = self.interrupt()
        first = self.out / self.input.name
        inode = first.stat().st_ino
        self.assertEqual(len(queue.batch(self.state, recover=True)), 2)
        self.assertEqual(first.stat().st_ino, inode)
        self.assertEqual((self.out / second.name).read_bytes(), second.read_bytes())
        self.assertFalse((self.state / "batch.json").exists())

    def test_revision_refusal(self):
        second = self.interrupt()
        second.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            queue.batch(self.state, recover=True)
        self.assertTrue((self.state / "batch.json").exists())
        self.assertFalse((self.out / second.name).exists())

    def test_pacing(self):
        with self.assertRaises(ValueError):
            queue._Pacer(0)
        p = queue._Pacer(8)
        p.retry()
        self.assertEqual(p.rate, 4 * queue.CHUNK)
        p.clean -= 11
        p.pace(1)
        self.assertEqual(p.rate, 5 * queue.CHUNK)
        self.input.write_bytes(bytes(queue.CHUNK))
        start = time.monotonic()
        queue.run([self.input], self.out, limit=4)
        self.assertGreaterEqual(time.monotonic() - start, 0.24)
