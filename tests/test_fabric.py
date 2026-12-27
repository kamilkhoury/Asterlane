import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from asterlane.fabric import Fabric
from asterlane.network import Network


class EvidenceTests(unittest.TestCase):
    def test_zero_reset_repeat_and_ambiguity(self):
        fabric = Fabric()
        row = {
            "source": "storage",
            "device": "box",
            "volume": "main",
            "disk": "A",
            "epoch": "start",
            "ts": 5,
            "total": 100,
            "free": 0,
            "read": 1000,
            "written": 5,
        }

        def sample(**updates):
            row.update(updates)
            return fabric.collect({"volumes": [row]}, 30)["volumes"][0]

        self.assertIsNone(sample().get("rx"))
        self.assertEqual(sample(ts=10, read=1010)["rx"], 2)
        self.assertEqual(sample()["tx"], 0)
        self.assertIsNone(sample(ts=20, read=1).get("rx"))
        self.assertIsNone(sample(ts=25, epoch="other").get("rx"))
        self.assertFalse(fabric.collect({"volumes": [row, row]}, 30)["volumes"])

    def test_freshness_history_and_redaction(self):
        row = {
            "source": "export",
            "ts": 20,
            "station": "desk",
            "receiver": "site",
            "band": "5 GHz",
            "signal": -45,
            "secret": "omit",
        }
        data = {"radio": [row, None, dict(row, signal=float("nan"))]}
        fabric = Fabric(True)
        self.assertNotIn("history", Fabric().collect(data, 20))
        self.assertNotIn("omit", str(fabric.collect(data, 20)))
        self.assertEqual(len(fabric.collect(data, 20)["history"]), 1)
        self.assertEqual(fabric.collect(data, 111)["rejected"], 3)
        self.assertFalse(fabric.collect(data, 19)["radio"])
        for n in range(150):
            row["ts"] = 150 + n
            result = fabric.collect(data, row["ts"])
        self.assertEqual(len(result["history"]), 128)
        with self.assertRaises(ValueError):
            fabric.collect({"radio": [row] * 129}, 300)

    @unittest.skipUnless(os.name == "posix", "Private reports require POSIX")
    def test_report_isolation(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "inventory"
            now = time.time()
            data = {
                "source": "gateway",
                "ts": now,
                "device": "desk",
                "switch": "edge",
                "port": "1",
                "medium": "Ethernet",
            }
            path.write_text(json.dumps({"ts": now, "bands": [], "fabric": {"links": [data]}}))
            path.chmod(0o600)
            reader = Network(path)
            self.assertEqual(reader.sample()["fabric"]["links"], [data])
            path.chmod(0o644)
            frame = reader.sample()
            self.assertNotIn("fabric", frame)
            self.assertEqual(frame["routerAt"], now)
