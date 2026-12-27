import plistlib
import unittest

from asterlane.hardware import MAX_BYTES, parse_graphics


class GraphicsTests(unittest.TestCase):
    def test_projection(self):
        rows = [
            {
                "gpu-core-count": 2,
                "serial": "omit",
                "PerformanceStatistics": {"Device Utilization %": v},
            }
            for v in [0, 100, -1, True]
        ]
        devices = parse_graphics(plistlib.dumps(rows))
        self.assertEqual([r["load"] for r in devices], [0, 100, None, None])
        self.assertNotIn("omit", str(devices))
        self.assertIsNone(devices[0]["tiler"])

    def test_bounds(self):
        self.assertEqual(parse_graphics(plistlib.dumps([])), [])
        with self.assertRaises(ValueError):
            parse_graphics(bytes(MAX_BYTES + 1))
