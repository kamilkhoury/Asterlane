"""Read-only HTTP interface bound to one ephemeral loopback address."""

import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/dashboard.css": ("dashboard.css", "text/css; charset=utf-8"),
    "/dashboard.js": ("dashboard.js", "text/javascript; charset=utf-8"),
}


for component in ("network", "host", "workbench"):
    for extension, mime in (("css", "text/css"), ("js", "text/javascript")):
        filename = f"{component}.{extension}"
        ASSETS["/" + filename] = filename, mime + "; charset=utf-8"


class Dashboard(ThreadingHTTPServer):
    def __init__(self, monitor):
        root = files("asterlane").joinpath("static")
        self.assets = {
            path: (root.joinpath(name).read_bytes(), mime) for path, (name, mime) in ASSETS.items()
        }
        self.monitor = monitor
        self.token = secrets.token_urlsafe(32)
        self._slots = threading.BoundedSemaphore(12)
        super().__init__(("127.0.0.1", 0), Handler)
        self.authority = f"127.0.0.1:{self.server_port}"
        self.url = f"http://{self.authority}/#{self.token}"

    def handle_error(self, request, client_address):
        # Browsers frequently disconnect when a tab closes.
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


class Handler(BaseHTTPRequestHandler):
    timeout = 4

    def log_message(self, *args):
        pass

    def send_error(self, code, message=None, explain=None):
        self.reply(code)

    def reply(self, status, data=b"", mime="text/plain"):
        self.send_response_only(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        )
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        if data:
            self.wfile.write(data)

    def do_GET(self):
        server = self.server
        origins = self.headers.get_all("Origin", [])
        if self.headers.get_all("Host") != [server.authority] or (
            origins and origins != ["http://" + server.authority]
        ):
            return self.reply(403)
        if self.path in server.assets:
            return self.reply(200, *server.assets[self.path])
        if self.path != "/api/snapshot":
            return self.reply(404)
        auth = self.headers.get_all("Authorization", [])
        if (
            len(auth) != 1
            or not auth[0].isascii()
            or not secrets.compare_digest(auth[0], "Bearer " + server.token)
        ):
            return self.reply(401)
        frame = server.monitor.snapshot()
        if frame is None:
            return self.reply(503)
        self.reply(200, frame, "application/json")
