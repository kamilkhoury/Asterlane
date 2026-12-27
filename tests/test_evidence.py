import os
import tempfile
import unittest
from pathlib import Path

from asterlane.archive import Archive
from asterlane.monitor import Monitor
from asterlane.operations import InferenceMetrics, authorization


class EvidenceTests(unittest.TestCase):
    def test_limits(self):
        monitor = Monitor(None)
        point = dict.fromkeys(("cpu", "memory", "storage", "battery"))
        point["read"] = 950
        self.assertFalse(monitor._alerts(point, None, 0))
        monitor.capacity = {"read": 1000}
        self.assertFalse(monitor._alerts(point, None, 10))
        self.assertFalse(monitor._alerts(point, None, 39))
        self.assertEqual(monitor._alerts(point, None, 40)[0]["metric"], "read")
        point["read"] = None
        self.assertFalse(monitor._alerts(point, None, 41))
        point["read"] = 949
        self.assertFalse(monitor._alerts(point, None, 90))

    @unittest.skipUnless(os.name == "posix", "Private files")
    def test_restart(self):
        with tempfile.TemporaryDirectory() as root:
            archive = Archive(Path(root))
            event = {"id": 1, "metric": "cpu", "start": 3600, "state": "active"}
            archive.update({"ts": 3600, "gpu": 0}, [event])
            second = Archive(Path(root))
            self.assertEqual(second.update({"ts": 3660, "gpu": 40})[0]["gpu"], 20)
            self.assertEqual(second.incidents[0]["state"], "unconfirmed")
            archive.update({"ts": 3610, "gpu": 90}, [dict(event, state="cleared", end=3610)])
            self.assertEqual(archive.incidents[0]["end"], 3610)
            self.assertEqual(archive.rows[0]["gpu"], 0)
            archive.update({"ts": 800000})
            self.assertEqual(archive.incidents, [])

    @unittest.skipUnless(os.name == "posix", "Private files")
    def test_private_key(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "key"
            path.write_bytes(b"fixture")
            path.chmod(0o600)
            self.assertEqual(authorization(path)["Authorization"], "Bearer fixture")
            path.write_bytes(b"a\r\nb")
            with self.assertRaises(ValueError):
                authorization(path)
            path.write_bytes(b"fixture")
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                authorization(path)

    def test_metrics(self):
        metrics = InferenceMetrics(1)
        count = "llamacpp:tokens_predicted_total "
        self.assertIsNone(metrics.observe(count + "0", 0)["rate"])
        sample = metrics.observe(count + "30\nllamacpp:tokens_predicted_seconds_total 3", 10)
        self.assertEqual((sample["average"], sample["peak"]), (10, 3))
        self.assertIsNone(metrics.observe(count + "2", 15)["peak"])
        self.assertIsNone(metrics.observe(count + "200", 45)["rate"])
        metrics.observe(count + "210\nllamacpp:prompt_tokens_total 120", 50)
        reset = metrics.observe(count + "220\nllamacpp:prompt_tokens_total 10", 55)
        self.assertIsNone(reset["rate"])
        self.assertIsNone(reset["peak"])
        for value in ("nan", "-2", "1.5", "inf", "1\n" + count + "2"):
            with self.assertRaises(ValueError):
                metrics.observe(count + value, 50)

    @unittest.skipUnless(os.name == "posix", "Private feeds")
    def test_transfer_reports(self):
        import json
        import time

        from asterlane.operations import model_reports

        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            row = {
                "title": "Worker",
                "app": "Mirror",
                "destination": "Storage",
                "revision": "a" * 40,
                "ts": int(time.time()),
                "phase": "receiving",
                "received": 1,
                "total": 10,
                "verified": 0,
                "checked": 0,
                "files": 1,
                "complete": False,
            }
            p = folder / "current.json"
            p.write_text(json.dumps(row))
            p.chmod(0o600)
            (folder / "alias.json").symlink_to(p)
            other = folder / "second.json"
            for invalid in [
                {"verified": 2},
                {"received": True},
                {"checked": 3},
                {"complete": True},
                {"phase": "complete", "complete": True},
                {"ts": row["ts"] + 60},
            ]:
                other.write_text(json.dumps(row | invalid))
                other.chmod(0o600)
                self.assertEqual(model_reports(folder), {"rows": [row], "errors": 2})
