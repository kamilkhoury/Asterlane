"""Exercise only direct children created by these tests."""

import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import psutil

from asterlane.supervise import Supervisor, _commands, checkpoint


class CommandTests(unittest.TestCase):
    def test_invalid_inherited_channel(self):
        with tempfile.TemporaryFile() as stream:
            fd = stream.fileno()
            os.set_inheritable(fd, True)
            for invalid in ("abc", "1:2:3", "1" * 100, "2", "9999999999", str(fd)):
                with patch.dict(os.environ, {"_ASTERLANE_CHECKPOINT": f"{os.getppid()}:{invalid}"}):
                    checkpoint()
                    self.assertNotIn("_ASTERLANE_CHECKPOINT", os.environ)
                self.assertTrue(os.get_inheritable(fd))

    def test_duplicates_and_boundaries(self):
        self.assertEqual(_commands(["--", "a", "a b", ":::", "a", "a b"]), [("a", "a b")])
        for args in ([], [":::"], ["a", ":::"]):
            with self.assertRaises(ValueError):
                _commands(args)


@unittest.skipUnless(os.name == "posix" and os.geteuid() != 0, "Unprivileged POSIX required")
class ChildTests(unittest.TestCase):
    def setUp(self):
        cmd = [sys.executable, "-I", "-B", "-c", "import time;time.sleep(15)"]
        self.worker = Supervisor(cmd + [":::"] + cmd + [":::"] + cmd + ["next"], limit=1)
        self.addCleanup(self.cleanup)
        self.assertTrue(self.worker.step())
        self.first, self.next = self.worker.jobs

    def cleanup(self):
        self.worker.release()
        for job in self.worker.jobs:
            if job.child and job.child.poll() is None:
                job.child.kill()
                job.child.wait(timeout=3)

    def stopped(self, expected):
        for _ in range(50):
            if (self.first.owned().status() == psutil.STATUS_STOPPED) == expected:
                return
            time.sleep(0.01)
        self.fail("Unexpected child state")

    def test_pause_resume_and_release(self):
        self.assertIsNone(self.next.child)
        self.worker.control("pause 1")
        self.stopped(True)
        self.worker.step()
        self.assertIsNone(self.next.child)
        self.worker.control("resume 1")
        self.stopped(False)
        self.worker.control("pause 1")
        self.stopped(True)
        self.worker.release()
        self.stopped(False)

    def test_priority_and_admission(self):
        self.worker.control("lower 1")
        self.assertGreaterEqual(self.first.owned().nice(), 10)
        self.worker.control("hold")
        self.worker.control("stop 1")
        self.first.child.wait(timeout=3)
        self.assertTrue(self.worker.step())
        self.assertIsNone(self.next.child)
        with self.assertRaises(ValueError):
            self.worker.control("stop 1")
        self.worker.control("admit")
        self.worker.step()
        self.assertIsNotNone(self.next.child)

    def test_control_boundaries(self):
        with (
            patch.object(self.first.process, "ppid", return_value=-1),
            self.assertRaises(ValueError),
        ):
            self.worker.control("lower 1")
        for command in ("force 1", "force 1 yes", "stop 0", "stop 10000", "resume 1", "cancel 1"):
            with self.assertRaises(ValueError):
                self.worker.control(command)
        self.assertIsNone(self.first.child.poll())
        self.worker.control("cancel 2")
        self.worker.control("force 1 confirm")
        self.assertLess(self.first.child.wait(timeout=3), 0)
        self.assertFalse(self.worker.step())
        self.assertIsNone(self.next.child)


class PolicyTests(unittest.TestCase):
    def test_reserves_and_expiry(self):
        from types import SimpleNamespace as Reading

        from asterlane.supervise import _sample

        battery = Reading(percent=7, power_plugged=True)
        with (
            patch("psutil.virtual_memory", return_value=Reading(total=100, available=36)),
            patch("psutil.disk_usage", return_value=Reading(total=100, free=36)),
            patch("psutil.sensors_battery", create=True, return_value=battery),
            patch("psutil.cpu_percent", return_value=50),
        ):
            self.assertEqual(_sample(), ([], 50))
            battery.power_plugged = False
            self.assertEqual(_sample(), (["battery"], 50))

    def test_cpu_only_limits_admission_and_requires_continuous_recovery(self):
        from asterlane.supervise import _Policy

        policy = _Policy()
        with (
            patch("asterlane.supervise.time.monotonic") as clock,
            patch("asterlane.supervise._sample", return_value=([], 99)) as sample,
        ):
            for now in range(0, 12, 2):
                clock.return_value = now
                self.assertEqual(policy.update(), now < 10)
            self.assertFalse(policy.wait)
            sample.return_value = ([], 15)
            for now in (12, 14, 16, 76):
                clock.return_value = now
                self.assertFalse(policy.update())
            for now in range(78, 138, 2):
                clock.return_value = now
                self.assertEqual(policy.update(), now == 136)
            sample.side_effect = OSError()
            clock.return_value = 138
            self.assertFalse(policy.update())
            self.assertEqual(policy.state, "unavailable")
            self.assertFalse(policy.wait)


@unittest.skipUnless(os.name == "posix" and os.geteuid() != 0, "Unprivileged POSIX required")
class CooperativeTests(unittest.TestCase):
    def test_eof_keeps_automatic_hold(self):
        worker = Supervisor([sys.executable, "-B", "-c", "pass"], cooperative=True)
        with patch("asterlane.supervise._sample", return_value=(["disk"], 15)):
            worker.control("drain")
            worker.control("hold")
            worker.step()
            worker.release(closing=False)
            self.assertTrue(worker.step())
            self.assertTrue(worker.policy.wait)
            self.assertIsNone(worker.jobs[0].child)
            worker.control("cancel 1")

    def test_automatic_gate_wait_verify_release(self):
        worker = Supervisor(
            [
                sys.executable,
                "-B",
                "-c",
                "from asterlane.supervise import checkpoint;checkpoint();checkpoint()",
                ":::",
                sys.executable,
                "-B",
                "-c",
                "pass",
            ],
            limit=2,
            cooperative=True,
        )
        first, second = worker.jobs
        try:
            with (
                patch("asterlane.supervise.time.monotonic") as clock,
                patch("asterlane.supervise._sample", return_value=([], 20)) as sample,
            ):
                clock.return_value = 0
                worker.step()
                self.assertIsNotNone(first.child)
                self.assertIsNone(second.child)
                sample.return_value = (["RAM"], 20)
                clock.return_value = 2
                for _ in range(200):
                    worker.step()
                    if first.receipt == "waiting":
                        break
                    time.sleep(0.01)
                self.assertEqual(first.receipt, "waiting")
                self.assertIsNone(second.child)
                sample.return_value = ([], 20)
                for now in range(4, 64, 2):
                    clock.return_value = now
                    worker.step()
                    self.assertIsNone(second.child)
                clock.return_value = 64
                for _ in range(300):
                    worker.step()
                    if first.receipt == "released":
                        break
                    time.sleep(0.01)
                self.assertEqual(first.receipt, "released")
                self.assertIsNotNone(second.child)
            self.assertEqual(first.child.wait(timeout=3), 0)
            self.assertEqual(second.child.wait(timeout=3), 0)
        finally:
            worker.release()
            for job in worker.jobs:
                if job.child and job.child.poll() is None:
                    job.child.wait(timeout=6)
