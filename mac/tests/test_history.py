"""Coverage, archive continuity and history-only transport regression tests."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from asterlane_core.history import HistoryReader, Window, _compact
from asterlane_core.publication import Publisher


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE sample(t INTEGER PRIMARY KEY,v TEXT)")
        _compact(self.db, 10000)
        self.db.commit()

    def add(self, t, **record):
        self.db.execute("INSERT INTO sample VALUES (?,?)", (t, json.dumps(record)))

    def test_mark_extremes_breaks_and_original_grades(self):
        band = [1, "3" + "0" * 13, [72, 95] + [None] * 10]
        self.add(9900, cpu=0, read=100)
        self.add(9902, cpu=100, read=200, band=band)
        self.add(9904, cpu=100, read=None)
        self.add(9906, cpu=None, read=25)
        self.add(9908, cpu=51, read=50)
        rows, meta = Window().read(self.db, "1h", 10000)
        self.assertEqual(len(rows), 1)
        cpu = meta["metrics"]["cpu"]
        self.assertEqual([cpu[k] for k in ("min", "max", "maxAt", "count")], [0, 100, 9902, 4])
        self.assertEqual((cpu["mean"], cpu["seconds"], cpu["gaps"]), (62.75, 4, 1))
        points = dict(meta["points"][9908])
        self.assertEqual(points[9902]["band"], band)
        self.assertIn("read", points[9906]["cuts"])
        self.assertIn("cpu", points[9908]["cuts"])
        self.assertNotIn("gpu", meta["metrics"])

    def test_cold_storage_and_missing_buckets(self):
        self.add(9900, cpu=12, read=30)
        self.add(9903, cpu=32, read=400)
        self.add(9906, cpu=21, read=20)
        self.db.execute("INSERT INTO sample VALUES (9910,'bad data')")
        self.add(10411, cpu=19)
        _compact(self.db, 16000)
        self.assertGreater(self.db.execute("SELECT COUNT(*) FROM sample_cold116").fetchone()[0], 0)
        before = self.db.total_changes
        for window in ("24h", "7d"):
            _, meta = Window().read(self.db, window, 16000)
            self.assertEqual(meta["metrics"]["read"]["maxAt"], 9903)
            self.assertEqual(meta["metrics"]["cpu"]["gaps"], 1)
            self.assertEqual(meta["metrics"]["cpu"]["seconds"], 6)
        self.assertEqual(before, self.db.total_changes)

    def test_boundary_expiration_and_missing_metric(self):
        window = Window()
        self.add(6400, gpu=100, read=100)
        self.add(6402, gpu=99, read=False)
        self.add(6406, gpu=101, read=-2)
        self.add(6460, gpu=85, read=0)
        _, before = window.read(self.db, "1h", 10000)
        _, after = window.read(self.db, "1h", 10001)
        self.assertEqual(before["metrics"]["gpu"]["maxAt"], 6400)
        self.assertEqual(after["metrics"]["gpu"]["maxAt"], 6402)
        self.assertEqual(after["metrics"]["read"]["count"], 1)
        self.assertEqual(after["metrics"]["gpu"]["gaps"], 1)
        self.assertEqual(window.read(self.db, "1h", 6399)[0], [])

    def test_background_read_on_separate_connection(self):
        self.add(9900, read=42)
        self.db.commit()
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "history.sqlite"
            with closing(sqlite3.connect(path)) as other:
                self.db.backup(other)
            reader = HistoryReader(path, threading.Event())
            reader.request("24h", 10000)
            for _ in range(200):
                if not reader.pending:
                    break
                time.sleep(.01)
            self.assertFalse(reader.pending)
            self.assertEqual(reader.completed[-1]["metrics"]["read"]["max"], 42)

    def test_only_history_is_compressed_and_full_fallback_is_available(self):
        self.add(9900, cpu=100)
        rows, meta = Window().read(self.db, "1h", 10000)
        snapshot = dict(ts=10000, history=rows, history130=meta, range="1h", incidents=["test"])
        with patch.dict("os.environ", ASTERLANE_HISTORY_WIRE="1"):
            publisher = Publisher(None)
        def frame():
            return json.loads(publisher.frame(snapshot, None, time.monotonic()))
        self.assertTrue(frame()["historyWire"]["full"])
        steady = frame()
        self.assertNotIn("rows", steady["historyWire"])
        self.assertEqual(steady["incidents"], ["test"])
        self.assertIn("points", meta)
        publisher.reset_history()
        self.assertTrue(frame()["historyWire"]["full"])
        with patch.dict("os.environ", ASTERLANE_HISTORY_WIRE="0"):
            publisher = Publisher(None)
        self.assertIn("history", frame())
        self.assertNotIn("historyWire", frame())
