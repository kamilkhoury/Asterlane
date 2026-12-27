import json
import os
import secrets
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from asterlane.devices import DeviceFeed, _rows


def field(value):
    return len(value).to_bytes(2, "big") + value


def packet(tag, payload):
    length = len(payload)
    result = bytearray([tag])
    while length >= 128:
        result.append(128 | (length % 128))
        length //= 128
    result.append(length)
    return bytes(result) + payload


class ReadingTests(unittest.TestCase):
    def test_rejections(self):
        row = {"id": "zero", "value": 0}
        for rows in [
            [row, row],
            [{"id": "x", "value": True}],
            [{"id": "x", "value": 1, "ttl": 0}],
            [row] * 129,
            [None],
        ]:
            with self.assertRaises(ValueError):
                _rows(json.dumps(rows).encode(), "Source", 100, True)
        for stamp in (1, 101):
            with self.assertRaises(ValueError):
                _rows(json.dumps({"ts": stamp, "rows": [row]}).encode(), "Source", 100)


@unittest.skipUnless(os.name == "posix", "POSIX streams")
class DeviceTests(unittest.TestCase):
    def start(self, feed):
        stop = threading.Event()
        worker = threading.Thread(target=feed.run, args=(stop,), daemon=True)
        worker.start()

        def finish():
            stop.set()
            feed.close()
            worker.join(2)
            self.assertFalse(worker.is_alive())
            self.assertIsNone(feed.current())

        self.addCleanup(finish)

    def wait(self, feed):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            sample = feed.current()
            if sample:
                return sample
            time.sleep(0.01)
        self.fail("Feed remained unavailable")

    def test_serial_pty(self):
        import pty
        import termios

        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        original = termios.tcgetattr(slave)
        fd = os.open(os.ttyname(slave), os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
        self.addCleanup(os.close, fd)
        with self.assertRaises(ValueError):
            DeviceFeed.serial(slave)
        feed = DeviceFeed.serial(fd)
        self.start(feed)
        os.write(master, b'bad\n[{"id":"input","value":0,"ttl":1},')
        self.assertIsNone(feed.current())
        os.write(master, b'{"id":"power","category":"radio","value":-40,"unit":"dBm"}]\n')
        sample = self.wait(feed)
        self.assertEqual(sample["sensors"][0]["value"], 0)
        self.assertEqual(sample["radio"][0]["value"], -40)
        with patch("asterlane.devices.time.time", return_value=sample["ts"] + 2):
            self.assertEqual(feed.current()["sensors"], [])
        with patch("asterlane.devices.time.time", return_value=sample["ts"] + 91):
            self.assertIsNone(feed.current())
        feed.close()
        self.assertEqual(original, termios.tcgetattr(slave))
        self.assertFalse(os.get_blocking(fd))

    def test_private_profile(self):
        with tempfile.TemporaryDirectory() as root:
            file = Path(root) / "profile"
            file.write_text("{}")
            file.chmod(0o644)
            with self.assertRaisesRegex(ValueError, "private"):
                DeviceFeed.mqtt(file)

    def test_loopback_mqtt(self):
        secret = secrets.token_hex(32)
        with tempfile.TemporaryDirectory() as root:
            profile = Path(root) / "profile"
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                address = probe.getsockname()
            profile.write_text(json.dumps({"id": "desk", "port": address[1], "token": secret}))
            profile.chmod(0o600)
            feed = DeviceFeed.mqtt(profile)
            self.start(feed)
            with self.assertRaises(OSError):
                DeviceFeed.mqtt(profile)
        hello = bytes.fromhex("00044d51545404c2001e") + field(b"client") + field(b"desk")
        with socket.create_connection(address, timeout=2) as peer:
            peer.sendall(packet(16, hello + field(b"wrong")))
            self.assertEqual(peer.recv(4, socket.MSG_WAITALL), bytes.fromhex("20020005"))
        with socket.create_connection(address, timeout=2) as peer:
            peer.sendall(packet(16, hello + field(secret.encode())))
            self.assertEqual(peer.recv(4, socket.MSG_WAITALL), bytes.fromhex("20020000"))
            stamp = time.time()

            def publish(value):
                data = json.dumps({"ts": stamp, "rows": [{"id": "adc", "value": value}]}).encode()
                peer.sendall(packet(48, field(b"asterlane/desk") + data))

            publish(2)
            self.assertEqual(self.wait(feed)["sensors"][0]["value"], 2)
            self.assertNotIn(secret, json.dumps(feed.current()))
            publish(3)
            self.assertEqual(peer.recv(1), b"")
            self.assertEqual(feed.current()["sensors"][0]["value"], 2)
        with socket.create_connection(address, timeout=2) as slow:
            slow.sendall(bytes([16, 40]))
            time.sleep(0.2)
            feed.close()
            self.assertEqual(slow.recv(1), b"")
