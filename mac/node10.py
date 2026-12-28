"""Asterlane Node companion. Run on the controller, never started by the viewer."""

import argparse
import hmac
import http.server
import ipaddress
import json
import os
import re
import secrets
import ssl
import subprocess
import time
from pathlib import Path


def init(folder, name, ip, port, led=None):
    addr = ipaddress.IPv4Address(ip)
    if not any(
        addr in ipaddress.ip_network(c)
        for c in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")
    ):
        raise ValueError("Use a private address")
    if not re.fullmatch("[A-Za-z0-9_-]{1,40}", name) or not 1024 <= port <= 65535:
        raise ValueError("Invalid name or port")
    if led and not re.fullmatch("[A-Za-z0-9:_-]{1,60}", led):
        raise ValueError("Invalid LED")
    folder.mkdir(mode=0o700)
    conf = folder / "openssl.cnf"
    conf.write_text(
        "[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n[dn]\nCN="
        + ip
        + "\n[ext]\nsubjectAltName=IP:"
        + ip
        + "\nbasicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\n"
    )
    subprocess.run(
        [
            "openssl",
            "req",
            "-new",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "365",
            "-config",
            str(conf),
            "-keyout",
            str(folder / "key.pem"),
            "-out",
            str(folder / "cert.pem"),
        ],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    p = dict(
        id=name,
        kind="node",
        ip=ip,
        port=port,
        token=secrets.token_hex(32),
        cert=(folder / "cert.pem").read_text(),
        control=bool(led),
    )
    (folder / "pair.json").write_text(json.dumps(p))
    (folder / "pair.json").chmod(0o600)
    if led:
        (folder / "indicator").write_text(led)
    return p


def server(folder):
    p = json.loads((folder / "pair.json").read_text())
    led = None
    if p.get("control"):
        name = (folder / "indicator").read_text()
        if not re.fullmatch("[A-Za-z0-9:_-]{1,60}", name):
            raise ValueError
        led = Path("/sys/class/leds") / name
        if (led / "max_brightness").read_text().strip() != "1" or "[none]" not in (
            led / "trigger"
        ).read_text():
            raise ValueError("Dedicated binary indicator required")

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.serve(False)

        def do_POST(self):
            self.serve(True)

        def serve(self, change):
            if self.path != "/state" or not hmac.compare_digest(
                self.headers.get("Authorization", "").encode(), ("Bearer " + p["token"]).encode()
            ):
                return self.send_error(403)
            try:
                if change:
                    if not led or not 1 <= int(self.headers.get("Content-Length", "0")) <= 256:
                        return self.send_error(403)
                    a = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                    if (
                        not self.server.led_ready()
                        or a["old"] != self.server.read_led()
                        or type(a["old"]) != int
                        or a["old"] not in (0, 1)
                    ):
                        return self.send_error(409)
                    (led / "brightness").write_text(str(1 - a["old"]))
                source = folder / "readings.json"
                if source.exists():
                    if source.stat().st_size > 65536:
                        raise ValueError
                    doc = json.loads(source.read_bytes())
                else:
                    doc = {"rows": [], "ts": time.time()}
                data = json.dumps(
                    dict(
                        id=p["id"],
                        rows=doc["rows"],
                        ts=doc["ts"],
                        indicator=self.server.read_led()
                        if led and self.server.led_ready()
                        else None,
                    ),
                    allow_nan=False,
                ).encode()
            except Exception:
                return self.send_error(503)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    class Local(http.server.HTTPServer):
        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(4)
            return ctx.wrap_socket(sock, server_side=True), addr

        def led_ready(self):
            return (
                "[none]" in (led / "trigger").read_text()
                and (led / "max_brightness").read_text().strip() == "1"
            )

        def read_led(self):
            return int((led / "brightness").read_text())

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(folder / "cert.pem", folder / "key.pem")
    return Local((p["ip"], p["port"]), Handler)


if __name__ == "__main__":
    os.umask(0o077)
    a = argparse.ArgumentParser()
    a.add_argument("action", choices=["init", "serve"])
    a.add_argument("folder", type=Path)
    a.add_argument("--name", default="station")
    a.add_argument("--ip")
    a.add_argument("--port", type=int, default=9443)
    a.add_argument("--indicator")
    args = a.parse_args()
    if args.action == "init":
        init(args.folder, args.name, args.ip, args.port, args.indicator)
    else:
        server(args.folder).serve_forever()
