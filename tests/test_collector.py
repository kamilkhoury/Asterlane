"""Counter semantics, isolation and privacy boundaries."""

import json
import unittest
from collections import namedtuple
from types import SimpleNamespace
from unittest.mock import Mock, patch

from asterlane import collector

Ticks = namedtuple("Ticks", "user system idle iowait guest")


def process(pid, started, seconds):
    return SimpleNamespace(
        info={
            "pid": pid,
            "name": "service\n\u202e",
            "create_time": started,
            "cpu_times": SimpleNamespace(user=seconds, system=0),
            "memory_info": SimpleNamespace(rss=32),
        }
    )


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.wall = 100
        self.clock = 10
        self.system = Mock()
        self.system.cpu_times.return_value = [Ticks(4, 2, 4, 1, 1)]
        self.system.virtual_memory.return_value = SimpleNamespace(total=40, available=10)
        self.system.swap_memory.return_value = SimpleNamespace(used=0)
        self.system.disk_usage.return_value = SimpleNamespace(total=80, free=20)
        self.system.sensors_battery.return_value = SimpleNamespace(percent=0, power_plugged=False)
        self.system.disk_io_counters.return_value = {
            "disk": SimpleNamespace(read_bytes=0, write_bytes=2)
        }
        self.system.net_io_counters.return_value = {
            "net": SimpleNamespace(bytes_recv=8, bytes_sent=4)
        }
        self.system.process_iter.return_value = [process(1, 1, 10)]
        clock = SimpleNamespace(time=lambda: self.wall, monotonic=lambda: self.clock)
        mocked = patch.multiple(collector, psutil=self.system, time=clock)
        mocked.start()
        self.addCleanup(mocked.stop)
        self.sampler = collector.Collector()

    def sample(self):
        self.wall += 2
        self.clock += 2
        data = self.sampler.sample()
        json.dumps(data, allow_nan=False)
        return data

    def test_initial_and_valid_pair(self):
        first = self.sample()
        for key in ("cpu", "rx", "tx", "read", "write"):
            self.assertIsNone(first[key])
        self.assertIs(first["plugged"], False)
        self.assertEqual(first["battery"], 0)
        self.assertEqual(first["swap"], 0)
        self.assertEqual(first["cores"], [None])
        self.system.cpu_times.return_value = [Ticks(6, 3, 6, 2, 2)]
        self.system.net_io_counters.return_value = {
            "net": SimpleNamespace(bytes_recv=18, bytes_sent=4)
        }
        self.system.disk_io_counters.return_value = {
            "disk": SimpleNamespace(read_bytes=100, write_bytes=42)
        }
        second = self.sample()
        self.assertEqual(second["cpu"], 50)
        self.assertEqual(second["cores"], [50])
        self.assertEqual((second["rx"], second["tx"]), (5, 0))
        self.assertEqual((second["read"], second["write"]), (50, 20))
        self.system.net_io_counters.assert_called_with(pernic=True, nowrap=False)
        self.system.disk_io_counters.assert_called_with(perdisk=True, nowrap=False)

    def test_disk_detail(self):
        self.sampler = collector.Collector(disk_devices=True)
        self.assertIsNone(self.sample()["disks"][0]["read"])
        self.system.disk_io_counters.return_value = {
            "disk": SimpleNamespace(read_bytes=22, write_bytes=0)
        }
        self.assertEqual(self.sample()["disks"], [{"name": "disk", "read": 11, "write": None}])

    def test_default_privacy(self):
        data = self.sample()
        self.assertFalse(data["processes"])
        self.assertEqual(data["jobs"], [])
        self.system.process_iter.assert_not_called()
        self.system.net_connections.assert_not_called()
        self.system.net_if_addrs.assert_not_called()
        self.system.disk_partitions.assert_not_called()
        self.assertFalse(collector.Collector(processes="False").processes)

    def test_resets_churn_and_sleep(self):
        self.sample()
        self.system.net_io_counters.return_value = {
            "net": SimpleNamespace(bytes_recv=0, bytes_sent=4)
        }
        reset = self.sample()
        self.assertIsNone(reset["rx"])
        self.assertEqual(reset["tx"], 0)
        self.system.net_io_counters.return_value = {
            "other": SimpleNamespace(bytes_recv=10000, bytes_sent=4000)
        }
        self.assertIsNone(self.sample()["rx"])
        self.assertEqual(self.sample()["rx"], 0)
        self.wall += 100
        self.assertIsNone(self.sample()["read"])
        self.assertEqual(self.sample()["read"], 0)
        self.clock -= 3
        self.assertIsNone(self.sample()["read"])

    def test_denied_and_recovered(self):
        self.sample()
        self.system.net_io_counters.side_effect = PermissionError("sensitive details")
        self.system.sensors_battery.return_value = None
        data = self.sample()
        self.assertEqual(data["errors"], ["network"])
        self.assertNotIn("sensitive", json.dumps(data))
        self.assertIsNone(data["rx"])
        self.assertIsNone(data["battery"])
        self.assertIsNone(data["plugged"])
        self.assertEqual(data["read"], 0)
        self.system.net_io_counters.side_effect = None
        self.assertIsNone(self.sample()["rx"])
        self.assertEqual(self.sample()["rx"], 0)

    def test_invalid_readings(self):
        self.system.sensors_battery.return_value = SimpleNamespace(
            percent=float("nan"), power_plugged=1
        )
        self.system.virtual_memory.return_value = SimpleNamespace(total=30, available=40)
        self.system.disk_usage.return_value = SimpleNamespace(total=0, free=0)
        self.system.swap_memory.return_value = SimpleNamespace(used=-1)
        for key in ("battery", "plugged", "ram", "available", "free", "total", "swap"):
            self.assertIsNone(self.sample()[key])

    def test_fractional_idle_is_not_unavailable(self):
        for index in range(8):
            self.system.cpu_times.return_value = [Ticks(492.2, 12.5, 830 + index * 0.3, 0, 0)]
            data = self.sample()
            if index:
                self.assertEqual(data["cpu"], 0)
                self.assertEqual(data["cores"], [0])

    def test_changed_cpu_count_and_partial_coverage(self):
        self.sample()
        self.system.cpu_times.return_value = [Ticks(5, 2, 4, 1, 1), Ticks(1, 1, 1, 1, 0)]
        self.assertEqual(self.sample()["cores"], [None, None])
        self.system.cpu_times.return_value = [Ticks(6, 2, 4, 1, 1), Ticks(1, 1, 1, 1, 0)]
        data = self.sample()
        self.assertEqual(data["cores"], [100, None])
        self.assertIsNone(data["cpu"])

    def test_process_identity_and_limits(self):
        self.sampler = collector.Collector(processes=True)
        self.assertIsNone(self.sample()["jobs"][0]["cpu"])
        self.system.process_iter.return_value = [process(1, 1, 13)]
        row = self.sample()["jobs"][0]
        self.assertEqual(row, {"name": "service", "pid": 1, "rss": 32, "cpu": 150})
        self.system.process_iter.return_value = [process(1, 2, 40)]
        self.assertIsNone(self.sample()["jobs"][0]["cpu"])
        self.system.process_iter.return_value = [process(i, 3, 10) for i in range(100)]
        self.assertEqual(len(self.sample()["jobs"]), collector.MAX_JOBS)
        self.system.process_iter.assert_called_with(
            ["pid", "create_time", "name", "cpu_times", "memory_info"]
        )

    def test_windows_path_validation(self):
        with patch.object(
            collector, "os", SimpleNamespace(name="nt", environ={"SystemDrive": "D:"})
        ):
            self.assertEqual(collector._system_root(), "D:\\")
            collector.os.environ["SystemDrive"] = "//remote/path"
            data = self.sample()
            self.assertIsNone(data["total"])
            self.system.disk_usage.assert_not_called()


class VolumeTests(unittest.TestCase):
    def test_labels(self):
        root = collector._system_root()
        self.assertEqual(collector.volume_paths(["Backup=" + root]), {"Backup": root})
        for entries in [
            ["Local=relative"],
            ["System=" + root],
            ["A=" + root, "B=" + root],
            ["=" + root],
        ]:
            with self.assertRaises(ValueError):
                collector.volume_paths(entries)

    def test_volume_identity(self):
        path = collector._system_root()
        mount = SimpleNamespace(mountpoint=path, fstype="test", device="private")
        with (
            patch.object(collector.psutil, "disk_partitions") as parts,
            patch.object(collector.psutil, "disk_usage") as usage,
        ):
            usage.return_value = SimpleNamespace(total=200, free=0)
            parts.return_value = [mount]
            sample = collector.volume_capacity(path)
            self.assertEqual(sample["free"], 0)
            self.assertNotIn("private", json.dumps(sample))
            parts.side_effect = [[mount], []]
            with self.assertRaises(ValueError):
                collector.volume_capacity(path)
            parts.side_effect = [[]]
            with self.assertRaises(ValueError):
                collector.volume_capacity(path)
            self.assertEqual(usage.call_count, 2)
