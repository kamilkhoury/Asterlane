"""Check queue controls and passive observation using only disposable children."""

import os
import shutil
import subprocess
import unittest
from types import SimpleNamespace

from asterlane.control import Target, request
from asterlane.supervise import Supervisor, _ChargeReserve


class ChargeTests(unittest.TestCase):
    def test_charge_boundaries(self):
        for invalid in ((10, 90), (50, 50), (20, 101)):
            with self.assertRaises(ValueError):
                _ChargeReserve(*invalid)
        policy = _ChargeReserve(20, 90)
        power = SimpleNamespace(percent=20, power_plugged=True)
        self.assertFalse(policy.update(power))
        power.power_plugged = False
        self.assertTrue(policy.update(power))
        power.power_plugged = True
        power.percent = 89.9
        self.assertTrue(policy.update(power))
        with self.assertRaises(ValueError):
            policy.update(None)
        self.assertTrue(policy.hold)
        power.percent = 90
        self.assertFalse(policy.update(power))


@unittest.skipUnless(
    os.name == "posix" and os.getuid() and shutil.which("sleep"), "Requires POSIX sleep"
)
class OperatorTests(unittest.TestCase):
    def test_exit_and_reused_pid(self):
        with subprocess.Popen([shutil.which("sleep"), "1"]) as child:
            target = Target.read(child.pid)
            with self.assertRaisesRegex(ValueError, "start time"):
                request(target, "watch", born=target.born + 1)
            self.assertIn("exited", request(target, "watch", 4, born=target.born))
            self.assertEqual(child.wait(timeout=1), 0)

    def test_concurrency(self):
        sleep = shutil.which("sleep")
        worker = Supervisor([sleep, "2", ":::", sleep, "1"], limit=2)
        first, second = worker.jobs
        try:
            for invalid in ("limit 0", "limit 3", "limit -1"):
                with self.assertRaises(ValueError):
                    worker.control(invalid)
            worker.control("limit 1")
            worker.step()
            self.assertIsNone(second.child)
            worker.control("limit 2")
            worker.step()
            worker.control("limit 1")
            worker.step()
            self.assertIsNone(second.child.poll())
            self.assertIsNone(first.child.poll())
            with self.assertRaisesRegex(ValueError, "unconfirmed"):
                request(Target.read(first.child.pid), "watch", 1)
        finally:
            worker.release()
            for job in worker.jobs:
                if job.child:
                    job.child.wait(timeout=4)
