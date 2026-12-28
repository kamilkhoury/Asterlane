"""Advisory operation receipts must not change the work or its verification state."""

from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from asterlane_core import operations as ops
from asterlane_core.transfer_ledger import Ledger


class Receipts(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.marker = self.root / "record-connections"
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)
        self.path = self.root / ops.FILENAME
        self.now = time.time_ns() // 1000000
        self.log = ops.OperationLog(self.root)

    def sample(self, n, tool="git", verb="clone", code=0):
        return [f"{n:032x}", self.now, self.now, tool, verb, code]

    def ledger(self, rows):
        return Ledger(self.root).snapshot({"ts": self.now / 1000 + 1}, {
            "operationStatus": "Observing", "operationReceipts": rows
        }, None, None)["history"]

    def test_subsecond_replay_and_native_outcomes(self):
        self.assertTrue(ops.save(self.root, [self.sample(1), self.sample(2, code=128)]))
        old = self.root / "transfer-history14.json"
        old.write_text("[]")
        old.chmod(0o600)
        raw = {"endedOperations": [
            self.sample(i, "File publisher", "progress", code)
            for i, code in enumerate(("Published", "Canceled", "Publisher ended"), 3)
        ]}
        rows, state = self.log.scan(raw, time.time())
        self.assertEqual(state, "Observing")
        self.assertEqual(len(rows), 5)
        self.assertEqual(self.log.scan(raw, time.time())[0], rows)
        self.assertEqual(ops.OperationLog(self.root).scan(raw, time.time())[0], rows)
        results = self.ledger(rows)
        self.assertEqual({r["state"] for r in results},
                         {"Exit 0", "Failed", "Published", "Canceled", "Publisher ended"})
        self.assertEqual(len({r["id"] for r in results}), 5)
        self.assertTrue(all(not r["moving"] and r["bytes"] is None for r in results))
        self.assertEqual(ops.labels(results[0]), ("git", "clone"))
        self.assertEqual(ops.labels(dict(results[0], verb="private")), (None, None))
        self.assertEqual(old.read_text(), "[]")

    def test_publisher_before_consent_is_excluded(self):
        native = self.sample(1, "File publisher", "progress", "Published")
        native[1] -= 10000
        self.assertEqual(self.log.scan({"endedOperations": [native]}, time.time())[0], [])

    def test_validation_and_permissions(self):
        self.assertFalse(ops.save(self.root, [self.sample(1, "curl", "private")]))
        self.assertFalse(ops.save(self.root, [self.sample(1, code=True)]))
        self.assertFalse(self.path.exists())
        self.path.symlink_to(self.marker)
        self.assertEqual(self.log.scan({}, time.time())[1], "Unavailable")
        self.path.unlink()
        self.path.write_text("corrupt")
        self.path.chmod(0o600)
        self.assertEqual(self.log.scan({}, time.time())[1], "Unavailable")
        self.assertEqual(self.path.read_text(), "corrupt")
        self.marker.unlink()
        self.assertEqual(self.log.scan({}, time.time()), ([], "Disabled"))

    def test_bound_and_stale(self):
        all_rows = [self.sample(i) for i in range(300)]
        self.assertTrue(ops.save(self.root, all_rows))
        self.assertEqual(len(ops.load(self.path)), ops.LIMIT)
        self.assertEqual(self.log.scan({}, time.time() + ops.LIFETIME + 1)[0], [])

    def test_guard_never_runs_unrequested_or_denied(self):
        args = ["git", "clone", "private-token"]
        with patch.object(ops, "admission", return_value="Held") as check, \
                patch("subprocess.Popen") as process:
            process.return_value.wait.return_value = 17
            self.assertEqual(ops.run(self.root, args), 17)
            check.assert_not_called()
            self.assertEqual(ops.run(self.root, args, True), 75)
            check.assert_called_once()
            process.assert_called_once_with(args)
        self.assertNotIn("private-token", self.path.read_text())
        self.assertEqual({r[5] for r in ops.load(self.path)}, {17, "Held"})

    def test_wait_requires_unchanged_foreground(self):
        with patch("asterlane_core.behavior.advice", side_effect=[("Deferred", "ticket"), (None, None)]), \
                patch.object(ops, "_foreground", side_effect=["first", "second"]), \
                patch("time.time", side_effect=[100, 108]), patch("time.monotonic", side_effect=[20, 28]), \
                patch("time.sleep") as delay:
            self.assertIsNotNone(ops.admission(self.root, "git", "git", True))
            delay.assert_called_once_with(8)
