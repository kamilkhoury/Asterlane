"""Disposable history, independent of the running collector."""

from contextlib import closing
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from asterlane_core import connection_history as ch
from asterlane_core.history_read import Intake, changes, snapshot


class ReviewCases(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.marker = self.root / "record-connections"
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)
        self.t = int(time.time()) - 20

    def test_store_all_and_trace_only_original_socket(self):
        with closing(ch._open(self.root)) as db, db:
            for i in range(16):
                db.execute(ch.INSERT, ch.event(self.t-70-i, "activity", tool="git", pid=23, birth="1",
                           peer="1.1.1.1", proto="TCP", port=11000+i, remote=443, seconds=10, deltaTx=100000))
            for pid, port in ((1234, 443), (75, 1234)):
                db.execute(ch.INSERT, ch.event(self.t, "baseline", pid=pid, birth="777", port=port))
        w = ch.ConnectionHistory(self.root, threading.Event())
        for i in range(5):
            raw = "git.1234,0,0,\n" + "".join(
                f"tcp4 192.0.2.12:{53000+j}<->8.8.8.8:443,{i},{1000000*i},\n" for j in range(12))
            w.observe(raw, {1234: "903"}, self.t+i*5, 200+i*5)
        w.request('{"kind":"review"}')
        self.assertTrue(w.close())
        view = w.view(self.t+20)
        self.assertEqual(view["analysis"]["hidden"], 4)
        first = view["page"]
        self.assertEqual(len(first["rows"]), 8)
        with closing(ch._open(self.root)) as db:
            second = ch._page(db, ("review", "", first["next"], 2))
            self.assertEqual(len(second["rows"]), 4)
            cases = {r["caseId"] for r in first["rows"] + second["rows"]}
            self.assertEqual(len(cases), 12)
            self.assertTrue({r["caseId"] for r in view["analysis"]["reviews"]} <= cases)
            for case in cases:
                rows = ch._page(db, ("trace", case, 0, 3))["rows"]
                self.assertEqual([r["kind"] for r in rows], ["review", "activity"])
                self.assertEqual({(r["birth"],r["pid"]) for r in rows}, {("903",1234)})
                self.assertEqual(rows[0]["port"], rows[1]["port"])
            self.assertIn("error", ch._page(db, ("trace", "1234", 0, 4)))
            ch._trim(db, self.t+8*86400)
            self.assertFalse(db.execute("SELECT * FROM review_cases").fetchall())
            self.assertIn("error", ch._page(db, ("trace", case, 0, 4)))

    def test_inspect_once_off_writer_and_close(self):
        calls = []
        original = ch._page

        def probe(db, spec):
            calls.append((threading.current_thread().name, db.execute("PRAGMA query_only").fetchone()[0]))
            return original(db, spec)

        with patch.object(ch, "_page", probe):
            w = ch.ConnectionHistory(self.root, threading.Event())
            w.request('{"kind":"all"}')
            for i in range(6):
                w.observe("", {}, self.t+i, i+100)
            self.assertTrue(w.close())
            self.assertEqual(calls, [("History inspection", 1)])
            w.request("close")
            self.assertNotIn("page", w.view(self.t))
        with self.assertRaises(OSError):
            with snapshot(self.root):
                self.marker.unlink()

    def test_redacted_cursor_retention_and_projection(self):
        with closing(ch._open(self.root)) as db, db:
            with patch("asterlane_core.history_read.time.monotonic", return_value=100):
                intake = Intake(db)
            for i in range(70):
                db.execute(ch.INSERT, ch.event(self.t, "connect", peer="SECRET", pid=99))
            with patch("asterlane_core.history_read.time.monotonic", return_value=160):
                self.assertEqual(intake.measure(db, 7000, 604800), 6000)
        page = changes(self.root, 0, None)
        self.assertTrue(page["more"])
        self.assertNotIn("SECRET", str(page))
        self.assertEqual(len(page["events"]), 64)
        last = changes(self.root, page["since"], page["epoch"])
        self.assertEqual(len(last["events"]), 6)
        self.assertFalse(last["more"] or last["gap"])
        self.assertTrue(changes(self.root, 1, "bad")["gap"])
        with closing(ch._open(self.root)) as db, db:
            db.execute("DELETE FROM events")
        self.assertTrue(changes(self.root, 0, page["epoch"])["gap"])
        self.marker.unlink()
        with self.assertRaises(OSError):
            changes(self.root, 0, None)
