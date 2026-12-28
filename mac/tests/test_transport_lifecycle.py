"""Real disposable client/server streams. No system settings or external requests."""

import contextlib
import http.client
import http.server
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import broker
import inference121
from asterlane_core import transport_events as tr


class Endpoint(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        data = b'{"choices":[{"message":{"content":"private reply","role":"assistant"},"finish_reason":"stop"}]}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@contextlib.contextmanager
def serving(server):
    with server:
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join(3)


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.marker = self.root / "record-connections"
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)
        self.rows = []
        tr.enable(self.root, sink=lambda batch, drops: self.rows.extend(batch))
        self.addCleanup(tr.disable)

    def test_owned_counters_and_seal(self):
        with socket.socket() as srv:
            srv.bind(("127.0.0.1", 0))
            srv.listen()
            srv.settimeout(3)
            with contextlib.closing(tr.LocalConnection(*srv.getsockname(), timeout=2)) as cli:
                cli.connect()
                with srv.accept()[0] as peer:
                    peer.settimeout(2)
                    cli.sock.sendall(b"a"*4096)
                    self.assertEqual(peer.recv(4096, socket.MSG_WAITALL), b"a"*4096)
                    peer.sendall(b"b"*257)
                    self.assertEqual(cli.sock.recv(257, socket.MSG_WAITALL), b"b"*257)
                cli.close()
        self.assertEqual([r["kind"] for r in self.rows], ["attempt","connect","close"])
        self.assertEqual(len({r["flow_id"] for r in self.rows}), 1)
        end = self.rows[-1]
        if sys.platform == "darwin":
            self.assertEqual((end["tx"],end["rx"]), (4096,257))
        self.assertIsNone(end["deltaTx"])
        self.assertEqual(tr.seal(), ([],0))
        self.assertEqual(tr.drain(), ([],0))

    def test_inference_response_owns_final_byte_count(self):
        with serving(http.server.HTTPServer(("127.0.0.1",0), Endpoint)) as port:
            answer, _ = inference121._request(port, "private model", False, {"kind":"cpu"})
            self.assertEqual(answer,"private reply")
        self.assertEqual([r["kind"] for r in self.rows], ["attempt","connect","close"])
        self.assertNotIn("private",str(self.rows))
        if sys.platform == "darwin":
            self.assertGreater(self.rows[-1]["rx"], 90)
            self.assertGreater(self.rows[-1]["tx"], 100)

    def test_broker_client_and_accepted_halves_stay_separate(self):
        with serving(http.server.HTTPServer(("127.0.0.1",0), Endpoint)) as port:
            service = broker.make(port, 0, b"interactive", b"background",lambda:dict(block=False))
            with serving(service) as proxy:
                with contextlib.closing(http.client.HTTPConnection("127.0.0.1",proxy,timeout=3)) as c:
                    c.request("POST","/v1/chat/completions", b'{"messages":[],"model":"lok"}',
                              headers={"Authorization":"Bearer interactive"})
                    with c.getresponse() as reply:
                        self.assertEqual(reply.status, 200)
                        self.assertIn(b"private reply",reply.read())
        self.assertEqual(len({r["flow_id"] for r in self.rows}),2)
        self.assertEqual(sorted(r["reason"] for r in self.rows if r["kind"]=="close"),
                         ["Broker closed","Client closed"])
        self.assertNotIn("interactive",str(self.rows))
        self.assertNotIn("private reply",str(self.rows))

    def test_failed_tcp_and_tls_are_different(self):
        with socket.socket() as srv:
            srv.bind(("127.0.0.1",0))
            with self.assertRaises(OSError):
                tr.LocalConnection(*srv.getsockname(),timeout=2).connect()
            self.assertEqual([r["kind"] for r in self.rows],["attempt","failed"])
            self.rows.clear()
            srv.listen()
            srv.settimeout(2)

            def reject():
                with srv.accept()[0] as peer:
                    peer.settimeout(2)
                    peer.recv(1024)
                    peer.sendall(b"not TLS")

            responder = threading.Thread(target=reject,daemon=True)
            responder.start()
            with contextlib.closing(tr.ManagedConnection(*srv.getsockname(),timeout=2,operation="e"*32)) as cli:
                with self.assertRaises(OSError):
                    cli.connect()
            responder.join(3)
        self.assertEqual([r["kind"] for r in self.rows],["attempt","connect","failed"])
        self.assertEqual({r["parent"] for r in self.rows},{"e"*32})
        self.assertEqual(len({r["flow_id"] for r in self.rows}),1)

    def test_missing_counters_and_revocation(self):
        with socket.socket() as srv:
            srv.bind(("127.0.0.1",0))
            srv.listen()
            with contextlib.closing(tr.LocalConnection(*srv.getsockname(), timeout=2)) as cli:
                cli.connect()
                srv.accept()[0].close()
                with patch.object(tr,"_totals",return_value=(None,None)):
                    cli.close()
            self.assertIsNone(self.rows[-1]["tx"])
            with contextlib.closing(tr.LocalConnection(*srv.getsockname(), timeout=2)) as cli:
                cli.connect()
                srv.accept()[0].close()
                self.marker.unlink()
            self.assertEqual(self.rows[-1]["kind"],"connect")
            self.assertEqual(tr.seal(),([],0))
