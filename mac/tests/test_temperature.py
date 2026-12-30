"""Fixed inputs exercise clock boundaries and existing history compatibility."""
from collections import deque
import json
import sqlite3
import unittest
from unittest.mock import patch

from asterlane_core.history import History, _point, archive88
import sensors81


def reader():
    # Avoid starting the remote hardware scanner in an isolated test.
    obj = sensors81.Reader.__new__(sensors81.Reader)
    obj.history = deque(maxlen=60)
    obj.rows, obj.state = [], ""
    return obj


class TemperatureTests(unittest.TestCase):
    def test_zero_missing_and_unordered_limits(self):
        values = dict(F0Ac=0.0, F0Mn=1400.1, F0Mx=5100.3, F1Ac=float("nan"),
                      F2Ac=2700.8, F2Mn=5000, F2Mx=4000, F3Ac=True)
        fans = list(sensors81._tachometers(values.get))
        self.assertEqual(fans, [
            dict(id="F0Ac", rpm=0, min=1400, max=5100),
            dict(id="F2Ac", rpm=2701, min=None, max=None),
        ])
        obj = reader()
        obj.history.append((123, {}, fans))
        self.assertEqual(obj.overview(dict(ts=123))["fans"], [0, None, 2701])
        self.assertEqual(obj.view(dict(ts=123), [])["rows"], [])

    def test_peaks_exclude_other_probes_and_future_readings(self):
        obj = reader()
        obj.history.append((1000, {"CPU · A": 60, "CPU · B": 71.1, "GPU · X": 64,
                                   "Auxiliary · W": 83, "Auxiliary · Y": None}, []))
        obj.history.append((1021, {"Board · B": 45}, []))
        frame = dict(ts=1020, power=dict(stamp=920, temp=32))
        self.assertEqual(obj.overview(frame), dict(ts=1000, cpu=71.1, gpu=64, other=83,
                                                   battery=32, batteryTs=920))
        self.assertEqual(obj.overview(dict(frame, ts=1021)), dict(ts=1021, board=45))
        self.assertEqual(obj.overview(dict(frame, ts=1042)), {})
        self.assertEqual(obj.view(dict(frame, ts=1042), [])["fans"], [])

    def test_unconfirmed_tb_group_is_not_a_battery_or_board_reading(self):
        obj = reader()
        obj.history.append((300, {"SMC TB · TB1T": 33.4, "SMC TB · TB2T": 32.2}, []))
        point = obj.overview(dict(ts=301, power=dict(stamp=301)))
        self.assertEqual(point, dict(ts=300, thermistor=33.4))
        self.assertEqual(_point(json.dumps(dict(thermal142=point)))["thermal142"], point)

    def test_no_reuse_after_read_failure(self):
        obj = reader()
        obj.history.append((300, {"CPU · A": 80}, [dict(id="F0Ac", rpm=2000)]))
        with patch.object(sensors81.time, "time", return_value=306), patch.object(
                sensors81, "local", side_effect=OSError):
            obj.tick()
        self.assertEqual(obj.overview(dict(ts=306)), dict(ts=306))
        self.assertEqual(obj.view(dict(ts=306), [])["rows"], [])

    def test_malformed_archive_row_is_not_a_sensor(self):
        value = dict(ts=1234, cpu=float("nan"), gpu=True, other=-31, board=136,
                     fans=[0, 1010, True, 30001], battery=None, batteryTs=1234, name="private")
        obj = _point(json.dumps(dict(cpu=20, thermal142=value)))
        self.assertEqual(obj["cpu"], 20)
        self.assertEqual(obj["thermal142"], dict(ts=1234, fans=[0, 1010, None, None]))
        self.assertNotIn("thermal142", _point('{"thermal142": ["invalid"]}'))

    def test_history_restore_preserves_independent_acquisition_times(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE sample(t INTEGER PRIMARY KEY,v TEXT)")
        db.execute("INSERT INTO sample VALUES(9900, ?)", ('{"cpu": 22}',))
        point = dict(ts=9998, cpu=42, fans=[0, 1300], battery=32, batteryTs=9990)
        frame = dict(ts=10000, power={}, held=False, thermal142=point)
        History(db).record(frame, "1h")
        restored = dict(ts=10010)
        with patch("asterlane_core.history.recovered88", return_value=[]):
            archive88(db, restored, True)
        rows = dict(restored["recent116"])
        self.assertNotIn("thermal142", rows[9900])
        self.assertEqual(rows[10000]["thermal142"], point)
        self.assertEqual(len(restored["archive88"][0]), len(restored["archive88"][1]))
