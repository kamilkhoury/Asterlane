"""Use isolated private history and loopback only. Never access the user's home."""

from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import stat
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from asterlane_core import connection_history as history
from asterlane_core import operations as ops
from asterlane_core import curl_report as report
from asterlane_core import transport_delivery
from asterlane_core.transfer_ledger import Ledger


class CurlReport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.marker = self.root / "record-connections"
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)
        self.target = self.root / "private-output"
        self.args = ["/usr/bin/curl", "--output", str(self.target)]
        self.path = self.root / report.FILE

    def ledger(self):
        now = time.time()
        ledger = Ledger(self.root)
        snapshot = ledger.snapshot(dict(ts=now), dict(ts=now, operationStatus="Observing",
            operationReceipts=ops.load(self.root / ops.FILENAME)), None, None)
        return ledger, snapshot

    @unittest.skipUnless(Path("/usr/bin/curl").exists(), "System curl unavailable")
    def test_short_get_to_receipt_and_deduplication(self):
        peers = []
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                peers.append(self.client_address)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"private body")

            def log_message(self, *args):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as http:
            http.timeout = 3
            thread = threading.Thread(target=http.handle_request)
            thread.start()
            url = f"http://127.0.0.1:{http.server_port}/secret-path?request=private"
            with patch.dict(os.environ, {"no_proxy": "127.0.0.1", "NO_PROXY": "127.0.0.1"}):
                self.assertEqual(ops.run(self.root, self.args + [url], report=True), 0)
            thread.join(4)
            self.assertFalse(thread.is_alive())
        self.assertEqual(self.target.read_bytes(), b"private body")
        self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        ledger, snapshot = self.ledger()
        event, = report.events(self.root, ledger.receipt_rows)
        self.assertEqual(event["remote"], http.server_port)
        self.assertEqual((event["local"], event["port"]), peers[0])
        self.assertEqual(event["parent"], snapshot["commands"][0]["id"])
        self.assertEqual(report.events(self.root, ()), [])
        for _ in range(2):
            worker = history.ConnectionHistory(self.root, threading.Event())
            worker.receipts(ledger.receipt_rows, time.time())
            worker.transport(ledger.starts + [event])
            self.assertTrue(worker.close())
        with closing(history._open(self.root)) as db:
            rows = history._page(db, ("flow", event["parent"], 0, 1))["rows"]
            self.assertCountEqual([r["kind"] for r in rows], ["operation", "receipt", "connect"])
            self.assertEqual(next(r["outcome"] for r in rows if r["kind"] == "connect"), "Exit 0")
        for path in self.root.iterdir():
            if path != self.target and path.is_file():
                raw = path.read_bytes()
                for secret in (b"secret-path", b"private body", b"private-output", b"request=private"):
                    self.assertNotIn(secret, raw)
        self.marker.unlink()
        self.assertFalse(report.events(self.root, ledger.receipt_rows))

    def test_validation_and_exclusive_destination(self):
        allowed = self.args + ["https://example.org/data"]
        report.validate(allowed)
        for bad in (allowed + ["--insecure"], ["curl"] + allowed[1:],
                    self.args + ["http://example.org"], self.args + ["https://alice@example.org"],
                    self.args + ["--config"], self.args + ["file:///a"], self.args + ["https://a:bad"],
                    self.args[:2] + ["-", allowed[-1]]):
            with self.assertRaises(ValueError):
                report.validate(bad)
        self.target.write_bytes(b"existing")
        with patch("subprocess.Popen") as proc:
            self.assertNotEqual(ops.run(self.root, allowed, report=True), 0)
            self.assertEqual(self.target.read_bytes(), b"existing")
            self.target.unlink()
            self.target.symlink_to(self.marker)
            self.assertNotEqual(ops.run(self.root, allowed, report=True), 0)
            self.assertEqual(self.marker.read_bytes(), b"on\n")
            proc.assert_not_called()

    def test_peer_validation_and_ambiguous_reports(self):
        self.assertEqual(report.parse(b"1 ::1 49152 ::1 443"), ["::1", 49152, "::1", 443])
        for raw in (b"", b"0 ::1 1 ::1 1", b"2 ::1 1 ::1 1", b"1 ::1 1 :: 443",
                    b"1 ::1 0 ::1 443", b"1 ::1 1 ::1 65536", b"1 ::1 1 ::1 443 leaked",
                    b"1 ::1 1 127.0.0.1 443", b"1 ::1 1 ::1%en0 443"):
            with self.assertRaises(ValueError):
                report.parse(raw)

    def test_replay_and_malformed_reports(self):
        uid = "e" * 32
        now = time.time_ns() // 1000000
        self.assertTrue(ops.save(self.root, [[uid, now, now, "curl", "command", 0]],
                                 (uid, ["::1", 12345, "::1", 443])))
        ledger, _ = self.ledger()
        row, = report.events(self.root, ledger.receipt_rows)
        box = transport_delivery.TransportDelivery(self.root)
        box.offer([row], 0)
        self.assertTrue(box.claim())
        batch = box.prepare(ops.permission(self.root))
        restored = transport_delivery.TransportDelivery(self.root)
        self.assertEqual(restored.prepare(ops.permission(self.root)), batch)
        restored.ack(batch, 1, 0)
        restored.offer([row], 0)
        self.assertFalse(restored.claim())
        for fields in (dict(tx=1), dict(app="Other"), dict(remote=0), dict(local="secret"),
                       dict(parent="a" * 32), dict(proto="UDP"), dict(pid=42)):
            with self.assertRaises(ValueError):
                transport_delivery._clean(dict(row, **fields), time.time())
        self.path.unlink()
        self.path.symlink_to(self.marker)
        with self.assertRaises(OSError):
            report.events(self.root, ledger.receipt_rows)

    def test_reader_rechecks_replaced_or_malformed_content(self):
        import json

        uid = "a" * 32
        now = time.time_ns() // 1000000
        self.assertTrue(ops.save(self.root, [[uid, now, now, "curl", "command", 0]],
                                 (uid, ["::1", 12345, "::1", 443])))
        reader = report.Reader()
        ledger, _ = self.ledger()
        with patch.object(report, "_load", wraps=report._load) as load:
            for _ in range(2):
                self.assertEqual(len(report.events(self.root, ledger.receipt_rows, reader)), 1)
            self.assertEqual(load.call_count, 1)
        doc = json.loads(self.path.read_bytes())
        next(iter(doc["rows"].values()))[3] = -1
        self.path.write_text(json.dumps(doc))
        with self.assertRaises(ValueError):
            report.events(self.root, ledger.receipt_rows, reader)
        self.marker.unlink()
        self.assertEqual(report.events(self.root, ledger.receipt_rows, reader), [])
