"""Exercise direct evidence, sampled counters and operation receipts together."""
from contextlib import closing
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest

from asterlane_core.connection_history import ConnectionHistory, _open, _page, event
from asterlane_core.transfer_ledger import operation


class TransferEvidenceTests(unittest.TestCase):
    def test_short_events_survive_reopen_and_keep_their_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            marker = root / "record-connections"
            marker.write_bytes(b"on\n")
            os.chmod(marker, 0o600)
            log = ConnectionHistory(root, threading.Event())
            now = int(time.time())
            key = "1" * 32
            git = operation(["2" * 32, now * 1000 - 80, now * 1000, "git", "clone", 0])
            https = dict(id=key, state="Saved", source="Managed HTTPS", ts=now)
            try:
                log.transport([
                    event(now, "connect", app="Asterlane", pid=210, birth="333",
                          source="Managed HTTPS", parent=key, port=12001),
                    event(now, "connect", app="Asterlane", pid=210, birth="333",
                          source="Managed HTTPS", parent="3" * 32, port=12002),
                    event(now, "residual", deltaTx=2048, deltaRx=0, app="git")
                ], 2)
                log.attribute(now, {210:"333"}, {210:dict(kind="Git", tool="git")})
                for _ in range(2):
                    log.receipts({"history":[git, https]}, now)
            finally:
                self.assertTrue(log.close())
            with closing(_open(root)) as db:
                def read(kind):
                    return _page(db, (kind, "", 0, 1))["rows"]
                self.assertEqual(len(read("all")), 6)
                self.assertEqual(len(read("gap")), 1)
                self.assertEqual({r["port"]: r["outcome"] for r in read("connect")},
                                 {12001:"Saved", 12002:None})
                self.assertEqual(read("sent"), read("residual"))
                self.assertIsNone(read("sent")[0]["peer"])
                self.assertEqual(read("received"), [])
                self.assertEqual(read("both"), [])
                self.assertEqual(read("residual")[0]["deltaTx"], 2048)
                self.assertEqual(read("git")[0]["tool"], "git")
                self.assertEqual(read("git")[0]["parent"], "clone")
