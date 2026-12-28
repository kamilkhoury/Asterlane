"""Command starts, receipts and restart boundaries in isolated private roots."""

from contextlib import closing
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from asterlane_core import command_activity as commands
from asterlane_core import connection_history as ch
from asterlane_core import operations
from asterlane_core import transfer_ledger
from asterlane_core.history_read import changes


class ActivityTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.flag = self.root / "record-connections"
        self.flag.write_bytes(b"on\n")
        self.flag.chmod(0o600)
        self.grant = operations.permission(self.root)
        self.start = time.time_ns() // 1000000
        self.key = "b"*32
        self.args = self.root, self.grant, self.key, self.start, "git", "clone"

    def test_live_identity_and_separate_outcome(self):
        with patch.object(commands, "_birth", return_value=4321):
            commands.record(*self.args, "Local project")
            items, starts = commands.summary(self.root, [], time.time())
            self.assertEqual(items[0]["state"], "Running")
            self.assertNotIn("Local project", str(starts))
        with patch.object(commands, "_birth", return_value=1234):
            self.assertEqual(commands.summary(self.root, [], time.time())[0][0]["state"], "Incomplete")
        receipt = [self.key, self.start, self.start, "git", "clone", 0]
        with self.assertRaises(ValueError):
            commands.record(*self.args, "Local project", verified_files=1)
        self.assertTrue(operations.save(self.root, [receipt]))
        commands.record(*self.args, "Local project", verified_files=1)
        ledger = transfer_ledger.Ledger(self.root)
        now = time.time()
        frame = ledger.snapshot(dict(ts=now),dict(ts=now,operationStatus="Observing",
                                operationReceipts=[receipt]),None,None)
        record, = frame["commands"]
        self.assertEqual((record["name"], record["state"], record["files"]), ("Local project","Exit 0",1))
        self.assertTrue(record["verified"])
        for _ in range(2):
            writer = ch.ConnectionHistory(self.root,threading.Event())
            writer.transport(ledger.starts)
            writer.receipts(ledger.receipt_rows,now)
            self.assertTrue(writer.close())
        with closing(ch._open(self.root)) as db:
            page = ch._page(db,("flow",record["id"],0,1))
            self.assertEqual(sorted(r["kind"] for r in page["rows"]),["operation","receipt"])
        change = changes(self.root,0,None)
        self.assertNotIn("Local project",str(change))
        self.assertIn(record["id"],[item.get("flowId") for item in change["events"]])
        self.flag.unlink()
        self.assertEqual(commands.summary(self.root, [receipt], now), ([],[]))

    def test_untrusted_label(self):
        for label in ("https://invalid", "../name", "key=value", "user@host", "x"*65):
            with self.assertRaises(ValueError):
                commands.record(*self.args,label)

    def test_adjacent_epoch_only(self):
        now = int(time.time()) - 15
        def row(n):
            return f"git.75,1,1,\ntcp4 192.0.2.8:53000<->198.51.100.2:443,0,{n},\n"
        for epoch,seq,n in [("a",1,0),("a",2,10),("a",4,30),("b",5,40)]:
            writer = ch.ConnectionHistory(self.root,threading.Event())
            writer.observe(row(n),{75:"210"},now+seq*3,100+seq*3,cursor=(epoch,seq),
                           seed=(row(n-10),{75:"210"},now+(seq-1)*3,100+(seq-1)*3) if n else None)
            self.assertTrue(writer.close())
        with closing(ch._open(self.root)) as db:
            self.assertEqual(db.execute("SELECT sum(deltaTx) FROM events").fetchone()[0],10)
            self.assertEqual(db.execute("SELECT count(*) FROM events WHERE kind='gap'").fetchone()[0],2)
