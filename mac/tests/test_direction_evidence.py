"""Exercise local history filters against isolated records, without opening a socket."""
import sqlite3
import unittest

from asterlane_core import connection_history as history


class DirectionTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE events (id INTEGER PRIMARY KEY," + ",".join(history.COLUMNS) + ")")

    def insert(self, kind, **fields):
        return self.db.execute(history.INSERT, history.event(1, kind, **fields)).lastrowid

    def ids(self, kind, query="", before=0):
        page = history._page(self.db, (kind, query, before, 1))
        return [row["id"] for row in page["rows"]]

    def test_direction_uses_the_correct_counter_family(self):
        for kind in ("baseline", "reset", "receipt", "connect", "attempt"):
            self.insert(kind, rx=4, tx=5, bytes=100)
        self.insert("close")
        self.insert("failed", rx=0, tx=0)
        self.insert("activity", rx=1, tx=1, deltaRx=0, deltaTx=0)
        sent = self.insert("activity", rx=50, tx=5, deltaRx=0, deltaTx=2)
        received = self.insert("close", rx=41, tx=0)
        failed = self.insert("failed", rx=None, tx=12)
        process = self.insert("residual", deltaRx=23, deltaTx=1)
        socket = self.insert("close", rx=4096, tx=64)
        self.assertEqual(self.ids("received"), [socket, process, received])
        self.assertEqual(self.ids("sent"), [socket, process, failed, sent])
        self.assertEqual(self.ids("both"), [socket, process])
        self.assertEqual(self.ids("activity"), [sent, sent-1])

    def test_search_and_cursor_apply_to_both_branches(self):
        a = self.insert("residual", app="curl", deltaTx=3)
        self.insert("activity", app="git", deltaTx=2)
        b = self.insert("close", app="curl", tx=45)
        self.insert("close", app="git", tx=3)
        self.assertEqual(self.ids("sent", "curl"), [b, a])
        self.assertEqual(self.ids("sent", "curl", b), [a])
        self.assertEqual(self.ids("sent", "' OR 1=1"), [])
