"""Commit boundaries, queue overload and replay in an isolated private directory."""

from contextlib import closing
from pathlib import Path
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from asterlane_core import connection_history as history
from asterlane_core import receipt_delivery as delivery
from asterlane_core.transfer_ledger import Ledger


class ReceiptDeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.marker = self.root / "record-connections"
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)
        self.path = self.root / "pending-receipts.json"
        self.now = int(time.time()) - 2

    def worker(self):
        worker = history.ConnectionHistory(self.root, threading.Event())
        self.addCleanup(worker.close)
        return worker

    def row(self, n):
        return dict(id=f"{n:032x}", source="Git", tool="git", verb="clone", state="Exit 0",
                    ts=self.now, name="SECRET", url="https://SECRET", start=self.now - 5)

    def count(self):
        with closing(history._open(self.root)) as db:
            self.assertEqual(db.execute("PRAGMA quick_check").fetchone()[0], "ok")
            return db.execute("SELECT count(*) FROM events WHERE kind='receipt'").fetchone()[0]

    def wait_for(self, worker, **counts):
        until = time.monotonic() + 4
        while time.monotonic() < until:
            state = worker.view(self.now)["receiptDelivery"]
            if counts.items() <= state.items():
                return
            time.sleep(.01)
        self.fail(f"{counts} not seen, got {state}")

    def test_full_queue_needs_no_second_feed(self):
        with patch.object(threading.Thread, "start", lambda _: None):
            w = self.worker()
            for _ in range(16):
                w._put(("labels", []))
            w.receipts({"history": [self.row(1)]}, self.now)
            self.assertEqual(w.delivery.view()["pending"], 1)
        w.worker.start()
        self.assertTrue(w.close())
        self.assertEqual(self.count(), 1)
        self.assertEqual(w.delivery.view(), dict(pending=0, recovered=1, errors=0, overflows=0))
        self.assertEqual(w.dropped, 0)

    def test_writer_lock_recovers_automatically_while_busy(self):
        with closing(history._open(self.root)) as db:
            db.execute("BEGIN IMMEDIATE")
            w = self.worker()
            w.receipts([self.row(1)], self.now)
            self.wait_for(w, errors=1, pending=1)
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn("SECRET", self.path.read_text())
            db.rollback()
        w.receipts([self.row(1), self.row(2)], self.now)
        for _ in range(12):
            w._put(("labels", []))
        self.wait_for(w, recovered=1, pending=0)
        self.assertTrue(w.close())
        self.assertFalse(self.path.exists())
        self.assertEqual(self.count(), 2)

    def test_arrival_during_backoff_survives_shutdown(self):
        with closing(history._open(self.root)) as db:
            db.execute("BEGIN IMMEDIATE")
            w = self.worker()
            w.receipts([self.row(1)], self.now)
            self.wait_for(w, errors=1, pending=1)
            w.receipts([self.row(2)], self.now)
            self.assertTrue(w.close())
            self.assertEqual(len(json.loads(self.path.read_bytes())), 2)
            db.rollback()
        self.assertTrue(self.worker().close())
        self.assertEqual(self.count(), 2)

    def test_transaction_rollback_restart_and_duplicate_replay(self):
        with closing(history._open(self.root)) as db:
            db.execute("""CREATE TRIGGER abort_second BEFORE INSERT ON events
                       WHEN NEW.receipt LIKE '%2' BEGIN SELECT RAISE(ABORT, 'test'); END""")
        w = self.worker()
        w.receipts([self.row(1), self.row(2)], self.now)
        self.assertTrue(w.close())
        self.assertEqual(w.delivery.view()["pending"], 2)
        self.assertEqual(self.count(), 0)
        saved = self.path.read_bytes()
        with closing(history._open(self.root)) as db:
            db.execute("DROP TRIGGER abort_second")
        w = self.worker()
        self.assertTrue(w.close())
        self.assertEqual(w.delivery.view()["recovered"], 2)
        self.assertEqual(self.count(), 2)
        self.assertFalse(self.path.exists())
        # Crash after successful commit but before unlink.
        self.path.write_bytes(saved)
        self.path.chmod(0o600)
        self.assertTrue(self.worker().close())
        self.assertFalse(self.path.exists())
        self.assertEqual(self.count(), 2)

    def test_private_replay_expiry_and_bad_inputs(self):
        data = delivery._record(self.row(1), self.now)
        self.path.write_text(json.dumps([dict(data, ts=self.now - 8 * 86400, start=None)]))
        self.path.chmod(0o600)
        self.assertTrue(self.worker().close())
        self.assertFalse(self.path.exists())
        self.assertEqual(self.count(), 0)
        for invalid in (b"invalid", b"[]" + b" " * delivery.MAX_BYTES,
                        json.dumps([dict(data, verb="SECRET")]).encode()):
            self.path.write_bytes(invalid)
            self.path.chmod(0o600)
            # The worker may take longer to close than the first retry delay.
            with patch.object(delivery, "time", wraps=time) as clock:
                clock.monotonic.return_value = 10.0
                w = self.worker()
                self.assertTrue(w.close())
            self.assertEqual(w.delivery.view()["errors"], 1)
            self.assertEqual(self.path.read_bytes(), invalid)
        self.path.unlink()
        self.path.symlink_to(self.marker)
        self.assertTrue(self.worker().close())
        self.assertTrue(self.path.is_symlink())
        self.marker.unlink()
        w = self.worker()
        w.receipts([self.row(2)], self.now)
        self.assertTrue(w.close())
        self.assertTrue(self.path.is_symlink())
        self.assertFalse(self.marker.exists())

    def test_replay_retry_boundary(self):
        self.path.write_bytes(b"invalid")
        queue = delivery.ReceiptDelivery(self.root)
        with patch.object(delivery, "time", wraps=time) as clock:
            clock.monotonic.return_value = 10.0
            self.assertTrue(queue.claim())
            queue.defer(failed=True)
            clock.monotonic.return_value = 10.499
            self.assertFalse(queue.claim())
            clock.monotonic.return_value = 10.5
            self.assertTrue(queue.claim())
            self.assertFalse(queue.claim())
        self.assertEqual(queue.view()["errors"], 1)

    def test_capacity_without_eviction_and_forged_fields(self):
        d = delivery.ReceiptDelivery(self.root)
        d.offer([None, {}, dict(self.row(1), state="SECRET"), dict(self.row(2), ts=self.now+2),
                 dict(self.row(3), ts=0)], self.now)
        self.assertEqual(d.view()["pending"], 0)
        for offset in range(0, delivery.LIMIT, 512):
            d.offer([self.row(i) for i in range(offset, offset+512)], self.now)
        d.offer([self.row(0), self.row(delivery.LIMIT)], self.now)
        self.assertEqual(d.view()["overflows"], 1)
        self.assertEqual(d.view()["pending"], delivery.LIMIT)
        self.assertIn(self.row(0)["id"], d.pending)
        self.assertNotIn(self.row(delivery.LIMIT)["id"], d.pending)

    def test_ui_truncation_does_not_limit_delivery(self):
        ledger = Ledger(self.root)
        s = dict(ts=self.now, cli14=[
            dict(id=i, start=self.now-4, state="Done", name="SECRET", app="cli", ts=self.now-2)
            for i in range(256)])
        now_ms = self.now * 1000
        operations = [[f"{i:032x}", now_ms, now_ms, "git", "clone", 0] for i in range(256)]
        shown = ledger.snapshot(s, dict(operationStatus="Observing", operationReceipts=operations), None, None)
        self.assertEqual(len(shown["history"]), 256)
        self.assertEqual(len(ledger.receipt_rows), 512)
        self.assertNotIn("receipt_rows", shown)
        w = self.worker()
        w.receipts(ledger.receipt_rows, self.now)
        self.assertTrue(w.close())
        self.assertEqual(self.count(), 512)
        self.assertNotIn(b"SECRET", (self.root / "connections131.sqlite").read_bytes())
