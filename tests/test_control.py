"""Control only sleep workers owned by the test process."""

import os
import shutil
import subprocess
import sys
import unittest
from dataclasses import replace
from unittest.mock import patch

import psutil

from asterlane.control import Target, _stopped, _wait, request


@unittest.skipUnless(
    os.name == "posix" and os.getuid() and shutil.which("sleep"),
    "Unprivileged POSIX sleep required",
)
class IndependentTests(unittest.TestCase):
    def setUp(self):
        self.worker = subprocess.Popen([shutil.which("sleep"), "20"], start_new_session=True)
        self.addCleanup(self.cleanup)
        self.target = Target.read(self.worker.pid)

    def cleanup(self):
        if self.worker.poll() is None:
            self.worker.kill()
            self.worker.wait(timeout=2)

    def act(self, action, answer=None):
        with (
            patch.object(sys.stdin, "isatty", return_value=True),
            patch.object(sys.stdout, "isatty", return_value=True),
            patch(
                "builtins.input",
                return_value=answer if answer is not None else f"{action} {self.worker.pid}",
            ),
        ):
            return request(self.target, action, seconds=1)

    def test_denied_ancestry(self):
        for pid in (0, 1, os.getpid(), os.getppid()):
            with self.assertRaises(ValueError):
                Target.read(pid)

    def test_unrelated_owner(self):
        with (
            patch.object(psutil.Process, "uids", return_value=(0, 0, 0)),
            self.assertRaises(ValueError),
        ):
            self.target.current()

    def test_recheck(self):
        for changed in (
            replace(self.target, born=1),
            replace(self.target, parent=1),
            replace(self.target, stamp=()),
        ):
            with self.assertRaises(ValueError):
                request(changed, "stop")
        self.assertIsNone(self.worker.poll())

    def test_terminal_and_confirmation(self):
        with patch.object(sys.stdin, "isatty", return_value=False), self.assertRaises(ValueError):
            request(self.target, "stop")
        self.assertEqual(self.act("force", "yes"), "Cancelled.")
        with self.assertRaises(ValueError):
            self.act("restart")
        with (
            patch("asterlane.control.time.monotonic", side_effect=[0, 13]),
            self.assertRaisesRegex(ValueError, "expired"),
        ):
            self.act("stop")
        self.assertIsNone(self.worker.poll())

    def test_pause_and_restore(self):
        self.assertIn("Resume verified", self.act("pause"))
        self.assertFalse(_stopped(self.target))

    def test_resume_only_if_stopped(self):
        with self.assertRaises(ValueError):
            self.act("resume")
        self.target.current().suspend()
        _wait(lambda: _stopped(self.target), 2)
        self.assertIn("verified", self.act("resume"))
        self.assertFalse(_stopped(self.target))

    def test_stop(self):
        self.assertIn("exited", self.act("stop"))
        # An exited child can retain a PID until its parent reaps it.
        self.worker.wait(timeout=2)
        self.assertFalse(psutil.pid_exists(self.target.pid))

    def test_force(self):
        self.assertIn("exited", self.act("force"))
        # An exited child can retain a PID until its parent reaps it.
        self.worker.wait(timeout=2)
        self.assertFalse(psutil.pid_exists(self.target.pid))

    def test_exit_timeout_never_escalates(self):
        with (
            patch.object(psutil.Process, "wait", side_effect=psutil.TimeoutExpired(1)),
            patch("asterlane.control.time.monotonic", side_effect=[0, 0, 0, 16]),
            patch.object(psutil.Process, "terminate"),
            patch.object(psutil.Process, "kill") as kill,
        ):
            with self.assertRaisesRegex(ValueError, "No escalation"):
                self.act("stop")
            kill.assert_not_called()
        self.assertIsNone(self.worker.poll())
