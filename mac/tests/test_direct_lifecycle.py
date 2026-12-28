"""Owned client lifetimes on disposable loopback HTTP and TLS services."""
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import threading
import unittest

import field10
import iot96
from asterlane_core import transport_delivery as delivery
from asterlane_core import transport_events as events

LOCAL = "127.0.0.1"


class Endpoint(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.visits.append(self.client_address)
        body = b'{"id":"private-test-node"}'
        self.send_response(200 if self.headers.get("Authorization", "") != "Bearer reject" else 401)
        self.send_header("Content-Length", str(len(body)))
        if self.path == "/release":
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def service(context=None):
    with ThreadingHTTPServer((LOCAL, 0), Endpoint) as server:
        server.visits = []
        if context:
            server.socket = context.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join(2)


class DirectLifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.marker = self.root / "record-connections"
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)
        self.rows = []
        events.enable(self.root, sink=lambda batch, lost: self.rows.extend(batch))
        self.addCleanup(events.disable)

    def kinds(self):
        return [r["kind"] for r in self.rows]

    def test_two_responses_one_socket_one_close(self):
        with service() as server, closing(events.LocalConnection(*server.server_address, timeout=2)) as c:
            for _ in range(2):
                c.request("GET", "/")
                with c.getresponse() as response:
                    self.assertTrue(response.read())
                self.assertEqual(self.kinds(), ["attempt", "connect"])
            self.assertEqual(len(server.visits), 2)
            self.assertEqual(len(set(server.visits)), 1)
            c.close()
        self.assertEqual(self.kinds(), ["attempt", "connect", "close"])
        self.assertEqual(len({r["flow_id"] for r in self.rows}), 1)

    def test_detached_body_survives_reconnect(self):
        with service() as server, closing(events.LocalConnection(*server.server_address, timeout=2)) as c:
            c.request("GET", "/release")
            with c.getresponse() as first:
                self.assertIsNone(c.sock)
                self.assertEqual(self.kinds(), ["attempt", "connect"])
                c.request("GET", "/")
                with c.getresponse() as second:
                    self.assertEqual(first.read(1), b"{")
                    self.assertTrue(second.read())
                    self.assertNotIn("close", self.kinds())
            self.assertEqual(self.rows[-1]["flow_id"], self.rows[0]["flow_id"])
        self.assertEqual(self.kinds(), ["attempt", "connect"] * 2 + ["close"] * 2)
        self.assertNotEqual(self.rows[-2]["flow_id"], self.rows[-1]["flow_id"])

    def test_revocation_while_persistent_client_is_open(self):
        with service() as server, closing(events.LocalConnection(*server.server_address, timeout=2)) as c:
            c.request("GET", "/")
            c.getresponse().read()
            self.marker.unlink()
            c.request("GET", "/")
            self.assertTrue(c.getresponse().read())
        self.assertEqual(self.kinds(), ["attempt", "connect"])

    def test_device_tls_and_private_replay(self):
        # Ephemeral certificate. The DNS name is deliberately unresolvable.
        cert, key, config = [self.root / name for name in ("cert", "key", "config")]
        config.write_text("[req]\ndistinguished_name=dn\nprompt=no\nx509_extensions=ext\n"
                          "[dn]\nCN=witness.invalid\n[ext]\nsubjectAltName=DNS:witness.invalid,IP:" + LOCAL + "\n")
        subprocess.run(["/usr/bin/openssl", "req", "-newkey", "rsa:2048", "-nodes", "-x509",
                        "-days", "1", "-config", config, "-keyout", key, "-out", cert],
                       check=True, timeout=10, stdin=subprocess.DEVNULL, capture_output=True)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        names = []
        tls.set_servername_callback(lambda sock, name, ctx: names.append(name))
        with service(tls) as server:
            port = server.server_port
            profile = dict(id="private-test-node", ip=LOCAL, port=port, cert=cert.read_text(), token="private-token")
            self.assertEqual(field10.call(profile), {"id": profile["id"]})
            # Exercise the checked-address call without relaxing the LAN-only pairing gate.
            hub = object.__new__(iot96.Hub)
            hub.ip, hub.port, hub.host = LOCAL, port, "witness.invalid"
            hub.ctx = ssl.create_default_context(cafile=cert)
            hub.token = "private-token"
            self.assertEqual(hub.call("private-resource"), {"id": profile["id"]})
            hub.token = "reject"
            with self.assertRaises(PermissionError):
                hub.call("private-resource")
            hub.host = "mismatch.invalid"
            with self.assertRaises(ssl.SSLCertVerificationError):
                hub.call("private-resource")
            self.assertEqual(len(server.visits), 3)
            self.assertEqual(names, [None, "witness.invalid", "witness.invalid", "mismatch.invalid"])
        self.assertEqual(self.kinds(), ["attempt", "connect", "close"] * 3 + ["attempt", "connect", "failed"])
        self.assertEqual({r["source"] for r in self.rows}, {"Paired device", "Home Assistant"})
        self.assertTrue(all(r["parent"] is None for r in self.rows))
        writer = delivery.TransportDelivery(self.root)
        writer.offer(self.rows, 0)
        saved = writer.prepare(writer.grant)
        self.assertEqual(len(saved), len(self.rows))
        replay = delivery.TransportDelivery(self.root)
        self.assertEqual(replay.prepare(replay.grant), saved)
        for value in ("private-", "Bearer", "reject", "witness.invalid", "mismatch.invalid", profile["cert"]):
            self.assertNotIn(value, str(saved))
