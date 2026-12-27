import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from asterlane.operations import Transfers, instruments, read_report


@unittest.skipUnless(hasattr(os, "O_NOFOLLOW"), "Requires safe file descriptors")
class OperationsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "measurement"

    def test_file_changes_and_history(self):
        self.path.write_bytes(b"old")
        transfers = Transfers(self.root)
        transfers.sample()
        transfers.sample()
        self.assertEqual(transfers.sample()["rows"][0]["state"], "Baseline matches")
        self.path.write_bytes(b"new")
        transfers.sample()
        transfers.sample()
        self.assertEqual(transfers.sample()["rows"][0]["state"], "Digest mismatch")
        self.path.unlink()
        self.assertEqual(transfers.sample()["missing"], ["measurement"])

    def test_report_freshness_and_scope(self):
        self.path.write_text(
            json.dumps({"ts": time.time(), "sensors": [{"value": 0, "secret": "ignore"}]})
        )
        data = instruments(self.path)
        self.assertEqual(data["sensors"][0]["value"], 0)
        self.assertNotIn("secret", str(data))
        self.path.write_text('{"ts":1}')
        with self.assertRaises(ValueError):
            read_report(self.path)

    def test_special_file_refusal(self):
        alias = self.root / "link"
        alias.symlink_to(self.path)
        os.mkfifo(self.path)
        for path in [alias, self.path]:
            with self.assertRaises((OSError, ValueError)):
                read_report(path)
