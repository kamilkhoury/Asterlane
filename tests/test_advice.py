import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from asterlane.advice import REPLIES, request
from asterlane.operations import local_model


class Service(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(401 if self.server.locked and self.path == "/v1/models" else 200)
        self.end_headers()
        self.wfile.write(b'{"status":"ok","data":[{"id":"local"}]}')

    def do_POST(self):
        self.server.last = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(
            json.dumps({"choices": [{"message": {"content": self.server.answer}}]}).encode()
        )


class AdviceTests(unittest.TestCase):
    def test_local_only(self):
        with HTTPServer(("127.0.0.1", 0), Service) as server:
            server.locked = True
            worker = threading.Thread(target=server.serve_forever, args=(0.02,))
            worker.start()
            try:
                self.assertTrue(local_model(server.server_port)["restricted"])
                with self.assertRaises(ValueError):
                    request(server.server_port, "cpu")
                self.assertFalse(hasattr(server, "last"))
                server.locked = False
                server.answer = "REVIEW"
                self.assertEqual(request(server.server_port, "cpu"), REPLIES["REVIEW"])
                self.assertEqual(
                    set(server.last), {"messages", "temperature", "stream", "max_tokens"}
                )
                server.answer = "unexpected"
                with self.assertRaises(KeyError):
                    request(server.server_port, "disk")
                with self.assertRaises(ValueError):
                    request(server.server_port, "private")
            finally:
                server.shutdown()
                worker.join()
