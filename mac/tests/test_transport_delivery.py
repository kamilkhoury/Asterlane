"""Disposable callback pressure, database failure and recovery tests."""

from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from asterlane_core import connection_history as history
from asterlane_core import transport_delivery as delivery


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.marker = self.root / "record-connections"
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)
        self.path = self.root / "pending-transport.json"
        self.now = int(time.time())

    def worker(self):
        w = history.ConnectionHistory(self.root, threading.Event())
        self.addCleanup(w.close)
        return w

    def row(self, i, kind="connect", **extras):
        return history.event(self.now, kind, source="Local inference", app="Asterlane",
                             port=10000+i, flow_id=f"{i:032x}", **extras)

    def queue_full(self, n):
        with patch.object(threading.Thread, "start", lambda _: None):
            w = self.worker()
            for _ in range(16):
                w._put(("labels", []))
            w.transport([self.row(i) for i in range(n)], 1)
        w.worker.start()
        self.assertTrue(w.close())
        return w.view(self.now)["transportDelivery"]

    def wait_for(self, check):
        end = time.monotonic() + 3
        while time.monotonic() < end:
            if check():
                return
            time.sleep(.01)
        self.fail("Writer failed to reach expected condition")

    def test_full_queue_saturation_and_explicit_gap(self):
        for n in (255, 256, 257):
            with self.subTest(n=n):
                status = self.queue_full(n)
                self.assertEqual(status["committed"], n+1)
                self.assertEqual(status["overflows"], 1)
                self.assertEqual(status["pending"], 0)
                self.assertIsNotNone(status["lastCommit"])
                with closing(history._open(self.root)) as db, db:
                    self.assertEqual(db.execute("SELECT count(*) FROM events WHERE kind='connect'").fetchone()[0], n)
                    reason = db.execute("SELECT reason FROM events WHERE kind='gap'").fetchone()[0]
                    self.assertIn("1 transport events lost", reason)
                    db.execute("DELETE FROM events")

    def test_database_capacity(self):
        status = self.queue_full(delivery.LIMIT+4)
        self.assertEqual(status["overflows"], 5)
        self.assertEqual(status["committed"], delivery.LIMIT+1)
        with closing(history._open(self.root)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM events WHERE kind='gap'").fetchone()[0], 1)

    def test_locked_recovery_no_second_feed(self):
        with closing(history._open(self.root)) as db:
            db.execute("BEGIN EXCLUSIVE")
            w = self.worker()
            w.transport([self.row(1)])
            self.wait_for(lambda: w.outbox.view()["errors"] > 0)
            self.assertEqual(w.outbox.view()["durable"], 1)
            self.assertEqual(w.outbox.view()["oldestPending"], self.now)
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
            db.rollback()
        self.wait_for(lambda: w.outbox.view()["committed"] == 1)
        self.assertTrue(w.close())
        self.assertFalse(self.path.exists())
        self.assertEqual(w.outbox.view()["recovered"], 1)

    def test_before_and_after_commit_restart(self):
        with closing(history._open(self.root)) as db:
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT, 'reject'); END")
            w = self.worker()
            w.transport([self.row(1)])
            self.assertTrue(w.close())
            self.assertEqual(w.outbox.view()["committed"], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 0)
            db.execute("DROP TRIGGER fail")
            retry = self.path.read_bytes()
            w = self.worker()
            w.transport([self.row(2)])
            self.assertTrue(w.close())
            self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 2)
            # Simulate failure of unlink after SQLite commit but before acknowledgement.
            self.path.write_bytes(retry)
            self.path.chmod(0o600)
            self.assertTrue(self.worker().close())
            self.assertFalse(self.path.exists())
            self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 2)

    def test_exact_lifetime_and_operation_join(self):
        token = "d"*32
        operation = history.event(self.now, "operation", first=self.now, flow_id=token,
                                  source="Git", tool="git", parent="clone")
        w = self.worker()
        w.transport([self.row(1, "attempt"), self.row(1), self.row(2),
                     self.row(1, "close", tx=512, rx=0), operation])
        w.receipts([dict(id=token, source="Git", tool="git", verb="clone",
                         state="Exit 0", ts=self.now)], self.now)
        self.assertTrue(w.close())
        self.assertFalse(w.transport([self.row(3)]))
        w = self.worker()
        w.transport([operation])
        self.assertTrue(w.close())
        with closing(history._open(self.root)) as db:
            page = history._page(db, ("flow", f"{1:032x}", 0, 7))
            self.assertEqual([r["kind"] for r in page["rows"]], ["close", "connect", "attempt"])
            self.assertTrue(all("delivery" not in r for r in page["rows"]))
            self.assertEqual(page["rows"][0]["tx"], 512)
            sent = history._page(db, ("sent", "", 0, 7))["rows"]
            self.assertEqual([(r["kind"], r["tx"], r["deltaTx"]) for r in sent], [("close", 512, None)])
            self.assertIn("error", history._page(db, ("flow", "1", 0, 7)))
            page = history._page(db, ("flow", token, 0, 7))
            self.assertCountEqual([r["kind"] for r in page["rows"]], ["operation", "receipt"])
            db.execute("DELETE FROM events")
            self.assertGreater(db.execute("SELECT last FROM stream_floor").fetchone()[0], 0)

    def test_reject_malformed_and_changed_grants(self):
        box = delivery.TransportDelivery(self.root)
        box.offer([self.row(3, peer="SECRET"), self.row(4, reason="SECRET"),
                   self.row(5, local="fe80::1%SECRET"), self.row(1)], 0)
        box.finish()
        self.assertNotIn(b"SECRET", self.path.read_bytes())
        self.assertEqual(box.view()["overflows"], 3)
        original = self.path.read_bytes()
        self.marker.rename(self.root / "prior")
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)
        w = self.worker()
        self.assertTrue(w.close())
        self.assertEqual(self.path.read_bytes(), original)
        self.assertGreater(w.outbox.view()["errors"], 0)
        self.path.unlink()
        victim = self.root / "victim"
        victim.write_bytes(b"SECRET")
        self.path.symlink_to(victim)
        w = self.worker()
        self.assertTrue(w.close())
        self.assertTrue(self.path.is_symlink())
        self.assertGreater(w.outbox.view()["errors"], 0)

    def test_conflicting_identity_isolated_and_late_producer(self):
        operation = history.event(self.now, "operation", first=self.now, flow_id="f"*32,
                                  source="Git", tool="git", parent="clone")
        w = self.worker()
        w.transport([operation])
        self.assertTrue(w.close())
        stop = threading.Event()
        w = history.ConnectionHistory(self.root, stop)
        stop.set()
        time.sleep(.55)
        w.transport([dict(operation, parent="fetch"), self.row(1)])
        self.assertTrue(w.close())
        self.assertEqual(w.outbox.view()["errors"], 1)
        with closing(history._open(self.root)) as db:
            rows = db.execute("SELECT kind,parent FROM events ORDER BY id").fetchall()
            self.assertEqual([tuple(r) for r in rows], [("operation", "clone"), ("connect", None), ("gap", None)])

    def test_existing_ledger_migration(self):
        path = self.root / "connections131.sqlite"
        with closing(sqlite3.connect(path)) as db, db:
            path.chmod(0o600)
            cols = [k for k in history.COLUMNS if k not in ("flow_id", "delivery")]
            db.execute("CREATE TABLE events(id INTEGER PRIMARY KEY AUTOINCREMENT, " + ",".join(cols) + ")")
            db.execute("INSERT INTO events(ts,kind) VALUES(?, 'baseline')", (self.now,))
        with closing(history._open(self.root)) as db:
            record = db.execute("SELECT * FROM events").fetchone()
            self.assertEqual(record["kind"], "baseline")
            self.assertIsNone(record["flow_id"])
            self.assertIsNone(record["delivery"])
