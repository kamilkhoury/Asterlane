"""One opt-in serial stream or loopback MQTT 3.1.1 ingestion endpoint per profile."""

import json
import hmac
import os
import socket
import threading
import time


def take(c, n):
    b = bytearray()
    while len(b) < n:
        part = c.recv(n - len(b))
        if not part:
            raise EOFError
        b.extend(part)
    return bytes(b)


def packet(c):
    tag = take(c, 1)[0]
    n = 0
    for shift in (0, 7, 14):
        v = take(c, 1)[0]
        n += (v & 127) << shift
        if not v & 128 and n <= 65536:
            return tag, take(c, n)
    raise ValueError


def field(b):
    n = int.from_bytes(b[:2], "big")
    if len(b) < n + 2:
        raise ValueError
    return b[2 : 2 + n], b[n + 2 :]


class Source:
    def __init__(self, p):
        self.p = p
        self.stopped = threading.Event()
        self.last = None
        self.stream = None
        self.peer = None
        if p["kind"] == "mqtt":
            self.stream = socket.socket()
            self.stream.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.stream.bind(("127.0.0.1", p["port"]))
            self.stream.listen(2)
            self.stream.settimeout(0.5)
            threading.Thread(target=self.run, daemon=True).start()
        else:
            import termios
            import tty
            import fcntl

            check101(p["port"])
            self.fd = os.open(p["port"], os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK | os.O_NOFOLLOW)
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.attrs = termios.tcgetattr(self.fd)
                tty.setraw(self.fd, termios.TCSANOW)
                attrs = termios.tcgetattr(self.fd)
                attrs[4] = attrs[5] = termios.B115200
                termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
                self.buf = b""
            except Exception:
                os.close(self.fd)
                raise

    def run(self):
        while not self.stopped.is_set():
            try:
                c, _ = self.stream.accept()
                self.peer = c
                with c:
                    c.settimeout(5)
                    tag, b = packet(c)
                    if tag != 16 or b[:8] != b"\x00\x04MQTT\x04\xc2":
                        raise ValueError
                    _, b = field(b[10:])
                    user, b = field(b)
                    pw, b = field(b)
                    if (
                        b
                        or user != self.p["id"].encode()
                        or not hmac.compare_digest(pw, self.p["token"].encode())
                    ):
                        c.sendall(b"\x20\x02\x00\x05")
                        continue
                    c.sendall(b"\x20\x02\x00\x00")
                    c.settimeout(65)
                    while not self.stopped.is_set():
                        tag, b = packet(c)
                        if tag == 224:
                            break
                        if tag == 192 and not b:
                            c.sendall(b"\xd0\x00")
                            continue
                        if tag != 48:
                            raise ValueError
                        topic, payload = field(b)
                        if topic != ("asterlane/" + self.p["id"]).encode():
                            raise ValueError
                        self.last = json.loads(payload)
                        self.stopped.wait(0.05)
            except (OSError, EOFError, ValueError, RecursionError):
                continue

    def get(self):
        if not self.stream:
            try:
                self.buf += os.read(self.fd, 65536)
            except BlockingIOError:
                pass
            if len(self.buf) > 131072:
                self.buf = b""
                raise ValueError
            chunks = self.buf.split(b"\n")
            self.buf = chunks[-1]
            for line in chunks[:-1]:
                try:
                    self.last = dict(ts=time.time(), rows=json.loads(line))
                except ValueError:
                    continue
        if self.last is None:
            raise OSError
        return self.last

    def close(self):
        self.stopped.set()
        if self.stream:
            self.stream.close()
            if self.peer:
                try:
                    self.peer.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        else:
            import termios

            try:
                termios.tcsetattr(self.fd, termios.TCSANOW, self.attrs)
            except OSError:
                pass
            finally:
                os.close(self.fd)


def usb101():
    """Map USB callout paths to product names without touching the ports."""
    import subprocess
    import plistlib
    import sys

    if sys.platform != "darwin":
        return {}
    out = {}

    def visit(node, parent=""):
        product = node.get("USB Product Name", parent)
        if not isinstance(product, str):
            product = parent
        path = node.get("IOCalloutDevice")
        if isinstance(path, str) and path.startswith("/dev/cu.usb"):
            out[path] = product[:80]
        for child in node.get("IORegistryEntryChildren", []):
            visit(child, product)

    try:
        for root in plistlib.loads(
            subprocess.check_output(
                ["/usr/sbin/ioreg", "-a", "-l", "-r", "-c", "IOUSBHostDevice"], timeout=3
            )
        ):
            visit(root)
    except Exception:
        return {}
    return out


def excluded101(name):
    return any(
        x in name.casefold()
        for x in ("monitor control", "display control", "monitor hub", "ups control")
    )


def check101(path):
    if not path.startswith("/dev/cu.usb"):
        return
    product = usb101().get(path)
    if not product or excluded101(product):
        raise ValueError("Unidentified or reserved USB interface")
