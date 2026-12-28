import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest

from asterlane_core import destinations
from asterlane_core.download_history import Directory
from asterlane_core.transfer_ledger import Ledger, identity


class History(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.directory = Directory(self.root)
        self.directory.catalog = self.root / "private.json"
        self.now = int(time.time())
        self.job = dict(kind="Verified copy", id="id", since=self.now - 1, end=self.now,
                        size=6, total=6, state="Done")
        self.uid = identity("File queue", ("id", self.job["since"]))
        self.frame = dict(ts=self.now)
        self.frame["ledger14"] = Ledger(self.root).snapshot(
            dict(ts=self.now, queue=[self.job]), self.frame, None, None)

    def inspect(self):
        self.directory.refresh(self.now)
        return self.directory.enrich(self.frame, self.now)["ledger14"]

    def consent(self):
        marker = self.root / destinations.MARKER
        marker.write_text("on\n")
        marker.chmod(0o600)
        return marker

    def test_location_privacy(self):
        marker = self.consent()
        file = self.root / "personal"
        file.write_text("secret")
        destinations.record(self.root, self.uid, file, self.now)
        report = self.inspect()
        self.assertTrue(report["remember136"])
        self.assertTrue(report["history"][0]["location136"])
        self.assertNotIn("personal", json.dumps(report))
        self.assertNotIn("location136", json.dumps(self.frame))
        self.assertIs(self.directory.enrich(self.frame, self.now + 31), self.frame)
        marker.unlink()
        self.assertNotIn("location136", self.inspect()["history"][0])

    def test_event_not_download(self):
        self.consent()
        path = self.root / "item"
        path.touch()
        st = path.stat()
        destinations.observed(self.root, [("a" * 32, path, self.now,
                               (st.st_dev, st.st_ino, 0, st.st_mtime_ns))])
        rows = [r for r in self.inspect()["history"] if r["source"] == "File observation"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["state"], "Observed")
        self.assertIsNone(rows[0]["total"])

    def test_unavailable(self):
        self.directory.catalog.write_text("{")
        self.assertFalse(self.inspect()["remember136"])
        self.assertNotIn("location136", self.inspect()["history"][0])

    def test_limit(self):
        self.frame["ledger14"]["history"] = [dict(id=str(i), ts=self.now-i) for i in range(257)]
        report = self.inspect()
        self.assertEqual(256, len(report["history"]))
        self.assertEqual(1, report["truncated"])

    def test_verified_batch_is_not_counted_twice(self):
        uid = identity("Model worker", ("mirror", ["a", "b"]))
        raw = dict(id=uid, ts=self.now, bytes=7, state="Verified")
        self.frame["ledger14"]["history"] = [raw]
        self.frame["mirror"] = dict(complete=True, repos=[dict(revision="a", total=3),
                                                        dict(revision="b", total=4)])
        models = {pair: (dict(drive136="Drive 2", modelKey136=pair[0]), self.now)
                  for pair in [("a", 3), ("b", 4)]}
        self.directory.snapshot = self.now, False, {}, models
        rows = self.inspect()["history"]
        self.assertEqual(2, len(rows))
        self.assertEqual(sum(r["bytes"] for r in rows), 7)
        self.assertEqual(self.frame["ledger14"]["history"], [raw])
        del models["a", 3]
        self.assertIn(raw, self.inspect()["history"])
