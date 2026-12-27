import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from asterlane.response import Admission, Publisher
from asterlane.supervise import Supervisor


@unittest.skipUnless(os.name == "posix", "POSIX privacy")
class ResponseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.publisher = Publisher(self.root, None)
        self.addCleanup(self.publisher.close)
        self.guard = Admission(self.root)

    def frame(self, state="active", age=0):
        return {
            "ts": time.time() - age,
            "age": age,
            "host": {"events": [{"id": 1, "metric": "memory", "state": state}]},
        }

    def test_single_writer_and_privacy(self):
        with self.assertRaises(OSError):
            Publisher(self.root, None)
        self.root.chmod(0o755)
        with self.assertRaises(ValueError):
            Admission(self.root)

    def test_verification_and_expiry(self):
        with patch("asterlane.response.time.monotonic", return_value=1):
            self.publisher.publish(self.frame())
            with patch("asterlane.response.confirmed", return_value=False):
                self.assertFalse(self.guard.blocked())
        for now in [61, 65, 81]:
            with patch("asterlane.response.time.monotonic", return_value=now):
                self.publisher.publish(self.frame())
                self.assertFalse(self.publisher.current()["holds"])
        self.assertEqual(
            self.publisher.current()["history"][0]["outcome"], "expired under pressure"
        )

    def test_stale_data_is_not_recovery(self):
        self.publisher.publish(self.frame())
        self.publisher.publish(self.frame(age=10))
        view = self.publisher.current()
        self.assertFalse(view["holds"])
        self.assertEqual(view["history"][0]["outcome"], "evidence lost")
        self.assertNotIn("pid", json.dumps(view))

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "Unprivileged jobs only")
    def test_independent_admission_and_release(self):
        worker = Supervisor([sys.executable, "-IB", "-c", "pass"])
        worker.guard = self.guard
        self.publisher.publish(self.frame())
        with patch("asterlane.response.confirmed", return_value=True):
            self.assertTrue(worker.step())
            self.assertIsNone(worker.jobs[0].child)
        self.publisher.publish(self.frame())
        self.assertTrue(self.publisher.current()["holds"][0]["received"])
        self.publisher.publish(self.frame("cleared"))
        self.guard.until = 0
        worker.step()
        self.assertEqual(worker.jobs[0].child.wait(timeout=5), 0)
        self.assertFalse(worker.step())
        self.assertEqual(self.publisher.current()["history"][0]["outcome"], "cleared")

    def test_advice_rechecks_end_of_episode(self):
        from asterlane.advice import advise_event
        from asterlane.response import events

        self.publisher.publish(self.frame())
        event = events(self.root)[-1]

        def expire(port, category):
            self.publisher.publish(self.frame("cleared"))
            return "should not be shown"

        with patch("asterlane.advice.request", side_effect=expire) as ask:
            self.assertIsNone(advise_event(1, self.root, event))
            self.assertIsNone(advise_event(1, self.root, event))
            ask.assert_called_once_with(1, "memory")

    def test_stale_frame_cannot_extend_an_episode(self):
        self.publisher.publish(self.frame())
        self.publisher.publish(None)
        self.publisher.publish(self.frame())
        self.assertFalse(self.publisher.current()["holds"])
