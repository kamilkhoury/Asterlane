import json
import unittest

from asterlane.monitor import WINDOW, Monitor


class Source:
    def __init__(self):
        self.time = 100
        self.data = {
            "cpu": 95,
            "ram": 100,
            "available": 5,
            "total": 200,
            "free": 10,
            "battery": 0,
            "plugged": False,
        }

    def sample(self):
        return dict(self.data, ts=self.time)


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.source = Source()
        self.monitor = Monitor(self.source, lambda: self.source.time)

    def tick(self, seconds=2):
        self.source.time += seconds
        self.monitor.sample()
        return json.loads(self.monitor.snapshot())

    def test_graphics_warning_and_expiry(self):
        class Graphics:
            name = "graphics"

            def __init__(self):
                self.data = {"devices": [{"load": 12}, {"load": 96}, {"load": None}]}

            def current(self):
                return self.data

        gpu = Graphics()
        self.monitor.providers.append(gpu)
        for _ in range(15):
            frame = self.tick()
            self.assertNotIn("gpu", [a["metric"] for a in frame["alerts"]])
        frame = self.tick()
        self.assertEqual(frame["history"][-1]["gpu"], 96)
        self.assertIn("gpu", [a["metric"] for a in frame["alerts"]])
        gpu.data = None
        frame = self.tick()
        self.assertIsNone(frame["history"][-1]["gpu"])
        self.assertIn(
            "unknown", [e["state"] for e in frame["host"]["events"] if e["metric"] == "gpu"]
        )

    def test_threshold_duration_and_recovery(self):
        self.assertIsNone(self.monitor.snapshot())
        first = self.tick()
        self.assertEqual(first["baseline"], {})
        self.assertEqual([x["metric"] for x in first["alerts"]], ["battery"])
        self.source.data["plugged"] = True
        for _ in range(14):
            self.assertNotIn("cpu", {x["metric"] for x in self.tick()["alerts"]})
        full = self.tick()
        self.assertEqual({x["metric"] for x in full["alerts"]}, {"cpu", "memory", "storage"})
        self.source.data.update(cpu=0, ram=None, total=None)
        clear = self.tick()
        self.assertEqual(clear["alerts"], [])
        self.assertEqual(clear["baseline"]["cpu"]["median"], 95)
        self.assertEqual(clear["history"][-1]["cpu"], 0)
        self.assertIsNone(clear["history"][-1]["memory"])

    def test_gap_and_clock_reset(self):
        self.tick()
        self.source.time += 9
        self.assertEqual(json.loads(self.monitor.snapshot())["age"], 9)
        resumed = self.tick()
        self.assertIsNone(resumed["history"][-2]["cpu"])
        self.assertEqual(len(self.tick(-5)["history"]), 1)
        self.assertEqual(len(self.tick(1900)["history"]), 1)

    def test_sleep_without_monotonic_progress(self):
        self.monitor.wall = lambda: self.source.time + self.offset
        self.offset = 0
        self.tick()
        self.offset = 60
        self.assertEqual(json.loads(self.monitor.snapshot())["age"], 60)
        self.tick()
        self.assertEqual(json.loads(self.monitor.snapshot())["age"], 0)

    def test_failed_frame_and_history_privacy(self):
        self.source.data["jobs"] = [{"name": "private"}]
        saved = self.tick()
        self.assertNotIn("private", json.dumps(saved["history"]))
        self.source.data["cpu"] = float("nan")
        with self.assertRaises(ValueError):
            self.tick()
        self.assertEqual(json.loads(self.monitor.snapshot())["sequence"], 1)
        self.source.data["cpu"] = 0
        self.assertEqual(self.tick()["baseline"]["cpu"]["count"], 1)

    def test_window_bounded(self):
        for _ in range(WINDOW + 5):
            self.source.time += 2
            self.monitor.sample()
        self.assertEqual(len(self.monitor.history), WINDOW)
