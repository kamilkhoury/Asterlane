import http.client
import json
import threading
import unittest

from asterlane import __version__
from asterlane.collector import Collector
from asterlane.monitor import Monitor
from asterlane.server import Dashboard


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.monitor = Monitor(Collector())
        self.server = Dashboard(self.monitor)
        self.auth = "Bearer " + self.server.token
        worker = threading.Thread(target=self.server.serve_forever, args=(0.02,))
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join, 2)
        self.addCleanup(self.server.shutdown)

    def request(self, path="/api/snapshot", method="GET", **headers):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=3)
        try:
            conn.request(method, path, headers=headers)
            response = conn.getresponse()
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
            self.assertIn("frame-ancestors 'none'", response.getheader("Content-Security-Policy"))
            return response.status, response.read()
        finally:
            conn.close()

    def test_public_files_contain_no_access_token(self):
        for path in ("/", "/dashboard.js", "/dashboard.css"):
            status, data = self.request(path)
            self.assertEqual(status, 200)
            self.assertNotIn(self.server.token.encode(), data)
        self.assertEqual(self.request("/not-a-file")[0], 404)
        self.assertEqual(self.request(method="POST")[0], 501)

    def test_isolation(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        with Dashboard(self.monitor) as second:
            self.assertNotEqual(self.server.server_port, second.server_port)
            self.assertEqual(self.request(Authorization="Bearer " + second.token)[0], 401)
        self.assertEqual(self.request()[0], 401)
        self.assertEqual(self.request(Host="invalid.example", Authorization=self.auth)[0], 403)
        self.assertEqual(self.request(Origin="null", Authorization=self.auth)[0], 403)
        self.assertEqual(self.request(Authorization=self.auth)[0], 503)

    def test_live_read_only(self):
        self.monitor.sample()
        for _ in range(2):
            status, data = self.request(
                Authorization=self.auth, Origin="http://" + self.server.authority
            )
            self.assertEqual(status, 200)
            frame = json.loads(data)
            self.assertEqual(frame["version"], __version__)
            self.assertEqual(frame["sequence"], 1)
            self.assertEqual(frame["jobs"], [])
            self.assertFalse(frame["processes"])
