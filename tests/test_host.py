import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from asterlane import collector
from asterlane.host import Host


class HostTests(unittest.TestCase):
    def setUp(self):
        self.host = Host()

    def report(self, ts, cpu, alert=False):
        data = {"cores": [cpu], "jobs": [{"name": "private"}]}
        signal = [{"metric": "cpu", "message": "Over threshold"}] if alert else []
        return self.host.observe(data, {"ts": ts, "cpu": cpu}, signal, ts)

    def test_transition_and_redaction(self):
        first = self.report(100, 96, True)
        second = self.report(102, 97, True)
        self.assertEqual(first["events"], second["events"])
        self.assertEqual(second["cores"][0]["mean"], 96.5)
        latest = self.report(104, None)
        self.assertEqual(latest["events"][0]["state"], "unknown")
        self.assertEqual(first["events"][0]["state"], "active")
        self.assertNotIn("private", json.dumps(latest))
        self.report(106, 98, True)
        self.assertEqual(self.report(108, 0)["events"][0]["state"], "cleared")

    def test_gap_and_bounds(self):
        self.report(100, 96, True)
        gap = self.report(110, 0)
        self.assertEqual(gap["events"][0]["state"], "gap")
        self.assertEqual(gap["cores"][0], {"index": 0, "mean": 0, "peak": 0, "samples": 1})
        for n in range(202):
            result = self.report(111 + n, 95 if n % 2 == 0 else 0, n % 2 == 0)
        self.assertEqual(len(result["events"]), 100)
        self.assertEqual(result["cores"][0]["samples"], 30)
        self.assertEqual(result["cores"][0]["mean"], 47.5)

    def test_process_parent_evidence(self):
        def task(pid, born, parent, alive):
            return SimpleNamespace(
                info={
                    "pid": pid,
                    "create_time": born,
                    "name": "worker",
                    "cpu_times": None,
                    "memory_info": None,
                },
                as_dict=lambda attrs: {"nice": 0, "ppid": parent, "status": "running"},
                is_running=lambda: alive,
            )

        rows = [
            task(1, 100, 0, True),
            task(2, 150, 1, True),
            task(3, 80, 1, True),
            task(4, 120, 1, False),
        ]
        with patch.object(collector.psutil, "process_iter", return_value=rows):
            _, _, workloads, observed = collector._jobs({}, 2)
        self.assertEqual(observed, 4)
        self.assertEqual([row["pid"] for row in workloads], [1, 2, 3])
        self.assertEqual([row["parent"] for row in workloads], [None, 1, None])
        self.assertEqual(workloads[0]["priority"], 0)
