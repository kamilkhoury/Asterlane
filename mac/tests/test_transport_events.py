"""Disposable loopback sockets and private in-memory transport event boundaries."""

import contextlib
import os
from pathlib import Path
import socket
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from asterlane_core import connection_history, transport_events as transport
from broker import LocalConnection


class TransportEventsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.marker = self.root / "record-connections"
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)
        transport.enable(self.root)
        self.addCleanup(transport.disable)

    def loopback(self):
        with socket.socket() as listener:
            listener.settimeout(2)
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            with contextlib.closing(LocalConnection("127.0.0.1", port, timeout=2)) as client:
                client.connect()
                local = client.sock.getsockname()[1]
                with listener.accept()[0] as server:
                    server.settimeout(2)
                    client.sock.sendall(b"x"*4096)
                    self.assertEqual(server.recv(4096, socket.MSG_WAITALL), b"x"*4096)
            return local, port

    def test_closed_client_survives_reopen_without_inferred_bytes(self):
        pair = self.loopback()
        history = connection_history.ConnectionHistory(self.root, threading.Event())
        history.transport(*transport.drain())
        self.assertTrue(history.close())
        self.assertEqual(transport.drain(), ([], 0))
        path = self.root / "connections131.sqlite"
        with contextlib.closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
            rows = db.execute("SELECT port,remote,kind,deltaRx,deltaTx,pid FROM events WHERE kind='connect'").fetchall()
            self.assertEqual(rows, [(*pair, "connect", None, None, os.getpid())])

    def test_disabled_revoked_and_failed_observer_cannot_interrupt_client(self):
        transport.disable()
        self.loopback()
        self.assertEqual(transport.drain(), ([], 0))
        transport.enable(self.root)
        with patch.object(transport, "_permission", side_effect=PermissionError):
            self.loopback()
        self.assertEqual(transport.drain(), ([], 0))
        transport.enable(self.root)
        self.loopback()
        self.marker.unlink()
        self.assertEqual(transport.drain(), ([], 0))

    def sample(self, *, identity="400", before="400", name="git", start=5,
               rx=5, tx=11, skipped=0, peer=False):
        data = (name, 25)
        sockets = {(25,): ()} if peer else {}
        transport.process_only({data: (5, 10)}, {data: (rx, tx)}, {25: before},
                               {25: identity}, ({}, start, start), (sockets, skipped), 10, 10)

    def test_process_delta_is_not_a_socket_and_names_are_bounded(self):
        self.sample(name="private executable")
        rows, dropped = transport.drain()
        self.assertEqual((len(rows), dropped), (1, 0))
        row = rows[0]
        self.assertEqual((row["kind"], row["deltaRx"], row["deltaTx"]), ("residual", 0, 1))
        self.assertNotIn("private executable", str(row))
        for field in ("local", "peer", "port", "remote", "receipt", "seconds"):
            self.assertIsNone(row[field])

    def test_gaps_identity_changes_and_resets_are_not_activity(self):
        for case in (dict(peer=True), dict(skipped=1), dict(identity="401"), dict(start=10),
                     dict(start=-10), dict(rx=4), dict(tx=10), dict(identity=None),
                     dict(before="ps-1", identity="ps-1")):
            self.sample(**case)
        self.assertEqual(transport.drain(), ([], 0))

    def test_bounded_queue_reports_cumulative_losses(self):
        for _ in range(transport.LIMIT+2):
            self.sample()
        rows, dropped = transport.drain()
        self.assertEqual((len(rows), dropped), (transport.LIMIT, 2))
        self.assertEqual(transport.drain(), ([], 2))
