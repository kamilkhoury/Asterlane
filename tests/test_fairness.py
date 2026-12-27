import os
import tempfile
import unittest
from pathlib import Path

from asterlane.operations import Transfers


@unittest.skipUnless(hasattr(os, "O_NOFOLLOW"), "Safe descriptors required")
class FairnessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.watch = Transfers(self.folder)
        self.small = self.folder / "b-small"
        self.small.write_bytes(b"a")

    def poll(self):
        return {r["name"]: r for r in self.watch.sample()["rows"]}

    def test_hardlink_does_not_hide_healthy_file(self):
        first = self.folder / "first"
        first.write_bytes(b"sample")
        second = self.folder / "second"
        os.link(first, second)
        self.poll()
        for _ in range(3):
            rows = self.poll()
            self.assertEqual(rows["first"]["state"], "Verification unavailable")
            self.assertEqual(rows["b-small"]["state"], "Baseline matches")
        second.unlink()
        self.poll()
        self.assertEqual(self.poll()["first"]["state"], "Baseline matches")

    def test_interleaved_hashes_and_change(self):
        big = self.folder / "a-big"
        with big.open("wb") as stream:
            stream.truncate(40 * 1024**2)
        for _ in range(3):
            rows = self.poll()
        self.assertEqual(rows["a-big"]["checked"], 4194304)
        self.assertEqual(rows["b-small"]["state"], "Baseline matches")
        self.small.write_bytes(b"b")
        self.poll()
        rows = self.poll()
        self.assertEqual(rows["b-small"]["state"], "Digest mismatch")
        self.assertLess(rows["a-big"]["checked"], rows["a-big"]["size"])
        big.write_bytes(b"replacement")
        self.assertIsNone(self.poll()["a-big"]["checked"])
        self.assertEqual(self.poll()["a-big"]["state"], "Baseline matches")
