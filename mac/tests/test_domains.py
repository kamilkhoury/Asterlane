"""Energy conversions, isolation boundaries and static Apple diagnostic fixtures."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch

from asterlane_core import domains as d


def xml(processor, **extra):
    return plistlib.dumps({"elapsed_ns": 2_000_000_000, "processor": processor, **extra})


def window(old, new, elapsed=4):
    return d._window((30, 10, {"gpu": old}), (30 + elapsed, 10 + elapsed, {"gpu": new}))


class CounterTests(unittest.TestCase):
    def test_conversion(self):
        for unit, energy in (("J", 2), ("mJ", 2000), ("uJ", 2_000_000),
                             ("µJ", 2_000_000), ("nJ", 2_000_000_000)):
            with self.subTest(unit=unit):
                row = window([1, unit], [1 + energy, unit])
                self.assertEqual((row["state"], row["gpu"], row["seconds"]), ("live", .5, 4))
                self.assertEqual(row["reason"]["cpu"], "missing")
                self.assertIsNone(row["cpu"])

    def test_stationary_mixed_and_unknown(self):
        samples = [
            (100, 10, {"cpu": [100, "mJ"], "gpu": [9, "J"]}),
            (104, 14, {"cpu": [100, "mJ"], "gpu": [129, "J"], "unrelated": "private"}),
        ]
        row = d._window(*samples)
        self.assertEqual((row["cpu"], row["reason"]["cpu"]), (None, "stationary"))
        self.assertEqual(row["gpu"], 30)
        self.assertNotIn("private", json.dumps(row))
        self.assertEqual(window([0, "J"], [0, "J"])["state"], "unavailable")

    def test_resets_duplicates_and_units(self):
        for after in (None, [], [True, "mJ"], [2, "J"], [2, "nJ"], [0, "mJ"],
                      [2_000_002, "mJ"], [-1, "mJ"], [1.2, "mJ"], [2, []]):
            with self.subTest(after=after):
                row = window([1, "mJ"], after)
                self.assertIsNone(row["gpu"])
                self.assertEqual(row["reason"]["gpu"], "invalid")
        self.assertIsNone(window([1, "W"], [8, "W"])["gpu"])

    def test_bad_or_unequal_clocks(self):
        for delta in (0, -1, .1, 9):
            self.assertEqual(window([1, "J"], [2, "J"], delta)["state"], "stale")
        self.assertEqual(d._window((1, 1, {}), (20, 6, {}))["state"], "stale")


class DiagnosticTests(unittest.TestCase):
    def test_apple_units_and_redaction(self):
        raw = xml(dict(cpu_power=1820.3, cpu_energy=3640, gpu_power=3520, ane_power=0,
                       combined_power=5340.3), machine="private", tasks=["private"])
        out = d.parse_powermetrics(raw + b"\0\n")
        self.assertEqual((out["source"], out["state"]), ("powermetrics", "live"))
        self.assertEqual((out["cpu"], out["gpu"], out["ane"]), (1.8203, 3.52, 0))
        self.assertNotIn("private", json.dumps(out))
        self.assertNotIn("combined_power", out)

    def test_partial(self):
        out = d.parse_powermetrics(xml({"ane_power": 22.2}))
        self.assertEqual(out["ane"], .0222)
        self.assertIsNone(out["cpu"])
        self.assertIsNone(out["gpu"])

    def test_invalid_or_conflicting(self):
        valid = xml({"cpu_power": 50})
        duplicate = valid.replace(b"<key>cpu_power</key>",
                                  b"<key>cpu_power</key><real>10</real><key>cpu_power</key>")
        for payload in (None, b"", b"not XML", b"<plist>", valid * 2, valid + b"\0" + valid,
                        valid + b" " * d._MAX_BYTES, duplicate, xml([], invalid=True),
                        xml({"gpu_power": 5}, elapsed_ns=0), xml({"cpu_power": 1}, invalid=True),
                        xml({"cpu_power": 2000, "cpu_energy": 500}),
                        xml({"cpu_power": 20, "gpu_power": 5, "ane_power": 1, "combined_power": 0}),
                        xml({"gpu_power": True}), xml({"cpu_power": float("nan")}),
                        xml({"ane_power": -1}), xml({"cpu_power": 555_555})):
            out = d.parse_powermetrics(payload)
            self.assertEqual(out["state"], "unavailable")
            self.assertIsNone(out["cpu"])

    def test_pipe(self):
        raw = xml({"gpu_power": 8020, "cpu_power": 34, "ane_power": 0})
        call = subprocess.run([sys.executable, "-IBS", str(Path(d.__file__)), "--parse"],
                              input=raw, capture_output=True, check=True, timeout=5)
        self.assertEqual(json.loads(call.stdout)["gpu"], 8.02)
        self.assertFalse(call.stderr)


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.reader = d._Reader()
        for obj, attr, value in [
            (sys, "platform", "darwin"), (os, "geteuid", lambda: 501),
            (os, "uname", lambda: type("Model", (), {"machine": "arm64"})),
            (d.time, "time", lambda: 110), (d.time, "monotonic", lambda: 10),
        ]:
            swap = patch.object(obj, attr, value, create=True)
            swap.start()
            self.addCleanup(swap.stop)

    def child(self):
        self.reader.child = MagicMock()
        self.reader.child.poll.return_value = None
        self.reader.last = 6

    @patch.object(os, "read")
    @patch.object(os, "write")
    def test_partial_source_change_and_disable(self, write, read):
        self.child()
        data = b'[104,4,{"gpu":[6,"J"]}]\n[108,8,{"gpu":[10,"J"]}]\n'
        read.side_effect = [data[:-5], data[-5:], BlockingIOError()]
        self.assertEqual(self.reader.read(True, None)["state"], "warming")
        self.assertEqual(self.reader.read(True, 106)["state"], "warming")
        self.assertEqual(self.reader.read(True, 103)["gpu"], 1)
        self.assertEqual(self.reader.read(False, None)["state"], "disabled")
        self.assertIsNone(self.reader.child)
        self.assertIsNone(self.reader.latest)

    @patch.object(os, "read", return_value=b"garbage\n")
    @patch.object(os, "write")
    def test_failure_backoff_and_disabled_reset(self, write, read):
        self.child()
        self.assertEqual(self.reader.read(True, None)["state"], "unavailable")
        self.assertEqual(self.reader.failures, 1)
        self.assertEqual(self.reader.read(True, None)["state"], "unavailable")
        self.assertIsNone(self.reader.child)
        self.reader.read(False, None)
        self.assertEqual(self.reader.failures, 0)

    @patch.object(os, "read", side_effect=BlockingIOError())
    @patch.object(os, "write")
    def test_cached_value_expires(self, write, read):
        self.child()
        self.reader.latest = {"at": 99, "seconds": 4, "gpu": 60}
        self.assertIsNone(self.reader.read(True, None)["gpu"])

    def test_no_privilege_use(self):
        with patch.object(os, "geteuid", return_value=0):
            self.assertEqual(self.reader.read(True, None)["state"], "unsupported")
        self.assertIsNone(self.reader.child)
