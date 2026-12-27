"""Run file operations only inside disposable private directories."""

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from asterlane import copy_queue as queue


@unittest.skipUnless(os.name == "posix", "POSIX descriptor and publication guarantees")
class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.output = self.root / "out"
        self.output.mkdir()
        self.source = self.root / "input"
        self.source.write_bytes(b"q" * (queue.CHUNK + 721))
        self.target = self.output / self.source.name
        self.state = self.root / "progress"

    def copy(self):
        return queue.run([self.source], self.output, self.state)

    def interrupt(self):
        progress = queue._Progress.report

        def stop(obj, phase, done, digest=None):
            progress(obj, phase, done, digest)
            if phase == "copying" and done == queue.CHUNK:
                raise KeyboardInterrupt

        with patch.object(queue._Progress, "report", stop), self.assertRaises(KeyboardInterrupt):
            self.copy()
        self.assertFalse(self.target.exists())
        self.assertEqual(queue.status(self.state)["phase"], "paused")
        self.assertEqual(queue.status(self.state)["done"], queue.CHUNK)
        return next((self.output / queue.STAGING).iterdir())

    def test_resume_and_repeat(self):
        part = self.interrupt()
        self.assertEqual(part.stat().st_size, queue.CHUNK)
        retained = part.stat().st_ino
        digest = hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.assertEqual(self.copy(), [digest])
        self.assertEqual(self.target.stat().st_ino, retained)
        self.assertEqual(queue.status(self.state)["sha256"], digest)
        self.assertFalse(part.exists())
        self.assertEqual(self.copy(), [digest])
        self.assertEqual(self.target.stat().st_ino, retained)

    def test_prefix_mismatch(self):
        part = self.interrupt()
        part.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            self.copy()
        self.assertEqual(part.read_bytes(), b"bad")
        self.assertEqual(queue.status(self.state)["phase"], "failed")
        self.assertFalse(self.target.exists())

    def test_collision_and_link(self):
        self.target.write_bytes(b"x")
        with self.assertRaises(FileExistsError):
            self.copy()
        self.assertEqual(self.target.read_bytes(), b"x")
        self.target.unlink()
        self.target.symlink_to(self.source)
        with self.assertRaises(ValueError):
            self.copy()
        self.assertTrue(self.target.is_symlink())

    def test_source_change(self):
        digest = queue._digest

        def change(*args):
            self.source.write_bytes(b"new")
            return digest(*args)

        with patch.object(queue, "_digest", change), self.assertRaises(ValueError):
            self.copy()
        self.assertFalse(self.target.exists())
        self.assertEqual(self.source.read_bytes(), b"new")

    def test_state_collision(self):
        self.state.mkdir(mode=0o700)
        record = self.state / queue.REPORT
        record.write_text("preserve")
        with self.assertRaises(ValueError):
            self.copy()
        self.assertEqual(record.read_text(), "preserve")
        self.assertIsNone(queue.status(self.state))

    def test_zero_and_batch(self):
        empty = self.root / "empty"
        empty.touch()
        results = queue.run([self.source, empty], self.output, self.state)
        self.assertEqual(results[1], hashlib.sha256(b"").hexdigest())
        row = queue.status(self.state)
        self.assertEqual(
            (row["phase"], row["index"], row["count"], row["total"]), ("verified", 2, 2, 0)
        )

    def test_transient_recovery(self):
        original = queue._copy

        def retry(*args):
            if retry.fail:
                retry.fail = False
                raise TimeoutError(queue.errno.ETIMEDOUT, "timeout")
            return original(*args)

        retry.fail = True
        with patch.object(queue, "_copy", retry), patch.object(queue.time, "sleep") as wait:
            self.copy()
        wait.assert_called_once_with(1)
        self.assertEqual(self.target.read_bytes(), self.source.read_bytes())
        row = queue.status(self.state)
        self.assertEqual(row["retries"], 1)
        self.assertEqual(row["transitions"][0]["phase"], "retrying")

    def test_permanent_error_and_retry_limit(self):
        for code, attempts in ((queue.errno.ENOSPC, 1), (queue.errno.ESTALE, 7)):
            with (
                patch.object(queue, "_copy", side_effect=OSError(code, "error")) as worker,
                patch.object(queue.time, "sleep"),
                self.assertRaises(OSError),
            ):
                self.copy()
            self.assertEqual(worker.call_count, attempts)
            self.assertFalse(self.target.exists())
