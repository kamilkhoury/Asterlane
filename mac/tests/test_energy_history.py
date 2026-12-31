"""Controller history must count elapsed intervals, not UI refreshes."""

import json
import sqlite3
import unittest

from asterlane_core import energy_history
from asterlane_core.history import History, Window, _compact
from asterlane_core.publication import HistoryTransport


def sample(t, at, duration, source=60, load=72, mixed=False):
    mean = dict(at=at, seconds=duration, count=duration, input=source, load=load, mixed=mixed)
    return dict(ts=t, power=dict(stamp=at, intelligence=dict(state="fresh", average=mean)),
                jobs=[["unrelated process", 123]], held=False)


class EnergyHistoryTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE sample(t INTEGER PRIMARY KEY, v TEXT)")
        self.writer = History(self.db)

    def add(self, *args, **kwargs):
        self.writer.record(sample(*args, **kwargs), "1h")

    def read(self, end=10000, span="1h"):
        return Window().read(self.db, span, end)[1]["energy"]

    def test_weighting_and_missing_span(self):
        self.add(9800, 9800, 60)
        self.add(9800, 9800, 60)
        self.add(9802, 9800, 60)
        self.add(9804, 9800, 60)
        self.add(9900, 9900, 30, 90, 48, mixed=True)
        rows = [json.loads(v) for v, in self.db.execute("SELECT v FROM sample")]
        self.assertEqual(sum("energy148" in v for v in rows), 2)
        self.assertNotIn("unrelated process", json.dumps(rows))
        e = self.read()
        self.assertEqual((e["covered"], e["missing"], e["mixed"]), (90, 3510, 1))
        self.assertEqual(e["intervals"], 2)
        self.assertEqual(e["meanW"], 64)
        self.assertAlmostEqual(e["demandWh"], 1.6)
        self.assertAlmostEqual(e["inputWh"], 1.75)
        self.assertAlmostEqual(e["drawWh"], .2)
        self.assertAlmostEqual(e["chargeWh"], .35)

    def test_repeated_after_restart_and_overlapping(self):
        self.add(9790, 9790, 50)
        self.writer = History(self.db)
        self.add(9820, 9790, 50)
        self.add(9830, 9830, 60)
        self.add(9860, 9860, 30)
        self.assertEqual(self.read()["covered"], 80)

    def test_window_edge_and_archive(self):
        self.add(6440, 6440, 60)
        self.add(6460, 6460, 20)
        self.assertEqual(self.read()["covered"], 20)
        with self.db:
            _compact(self.db, 20000)
        self.assertEqual(self.read(20000, "24h")["covered"], 80)
        self.assertEqual(self.read(20000, "7d")["covered"], 80)

    def test_zero_watts_and_legacy_absence(self):
        _compact(self.db, 10000)
        self.db.execute("INSERT INTO sample VALUES(9800, ?)", (json.dumps({"load": 44}),))
        self.assertIsNone(self.read()["demandWh"])
        self.add(9900, 9900, 10, 0, 0)
        self.assertEqual(self.read()["meanW"], 0)

    def test_input_and_disk_validation(self):
        for row in (None, 4, {}, [1, 2], [9900, 0, 1, 2, False], [9900, 91, 1, 2, False],
                    [9900, True, 1, 2, False], [9900, 30, -1, 2, False],
                    [9900, 30, 1, float("nan"), False], [9900, 30, 1, 2, 1]):
            self.assertFalse(energy_history.valid(row, 9900))
        p = sample(9900, 9900, 30)["power"]
        self.assertIsNone(energy_history.reading(p, 9899))
        self.assertIsNone(energy_history.reading(p, 9991))
        p["intelligence"]["state"] = "stale"
        self.assertIsNone(energy_history.reading(p, 9900))
        self.add(9950, 9950, 10)
        self.db.execute("INSERT INTO sample VALUES (9960, ?)", ('{"energy148":[1,2,3]}',))
        self.assertEqual(self.read()["covered"], 10)

    def test_cached_history_and_wire(self):
        self.add(9880, 9880, 30)
        self.add(9940, 9940, 60)
        window = Window()
        wire = HistoryTransport()
        for end in (10000, 10010):
            rows, meta = window.read(self.db, "1h", end)
            frame = dict(ts=end, history=rows, history130=meta, range="1h")
            wire.encode(frame)
            self.assertEqual(frame["history130"]["energy"]["covered"], 90)
