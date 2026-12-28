"""Diagnostic output cannot change scheduling or create a forecast from missing data."""
from copy import deepcopy
import unittest

from asterlane_core.sampling_cost import SamplingCost
from asterlane_core.scheduling import preview
from continuity import forecast


class DispatchTest(unittest.TestCase):
    def test_snapshot(self):
        jobs = [dict(id=i, state="Queued", kind="SHA-256", path="same", since=i, pin=0)
                for i in (1, 2)]
        before = deepcopy(jobs)
        result = preview(jobs, {}, True, "Balanced", 3)
        self.assertEqual(result["order"], [1, 2])
        self.assertEqual(result["duplicates"], 1)
        held = preview(jobs, {"admission": False}, False, "Balanced", 999)
        self.assertEqual((held["waiting"], held["order"]), (2, []))
        self.assertTrue(preview(jobs*65, {}, False, "Balanced", 3)["limited"])
        self.assertEqual(jobs, before)

    def test_budget(self):
        cost = SamplingCost()
        self.assertIsNone(cost.snapshot({}, 2)["last"])
        for i in range(62):
            cost.finish(2, 0, .5, .75, 3 if i in (0, 60) else 2, 40)
        row = cost.snapshot({"cpu": .003}, 5)
        self.assertEqual(row["stages"]["cpu"], 3)
        self.assertEqual(row["last"]["frames"], 60)
        self.assertEqual(row["last"]["p95Ms"], 2000)
        self.assertEqual(row["last"]["missed"], 1)
        self.assertEqual(row["last"]["cadence"], 2)

    def test_forecast(self):
        points = [(x, x*2) for x in range(0,151,3)]
        self.assertEqual(forecast(points, 400, 1)["bounds"], [50, 50])
        self.assertIsNone(forecast(points[:3], 400, 1))
        self.assertIsNone(forecast(points[:15]+points[25:], 400, 1)["bounds"])
