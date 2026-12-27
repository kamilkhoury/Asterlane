"""Receive one opt-in sensor feed without opening or configuring any physical port."""

import hmac
import json
import os
import re
import select
import socket
import stat
import threading
import time

from .operations import number, text

MAX_FRAME = 65536


def _profile(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_nlink != 1
            or info.st_size > 4096
        ):
            raise ValueError("Expected a private MQTT profile")
        raw = stream.read(4097)
        if (
            len(raw) != info.st_size
            or info.st_mtime_ns != os.fstat(fd).st_mtime_ns
            or not os.path.samestat(info, os.lstat(path))
        ):
            raise ValueError("Profile changed")
    try:
        p = json.loads(raw)
    except RecursionError as exc:
        raise ValueError("Invalid MQTT profile") from exc
    if (
        not isinstance(p, dict)
        or p.get("kind", "mqtt") != "mqtt"
        or not isinstance(p.get("id"), str)
        or not re.fullmatch("[a-zA-Z0-9_-]{1,40}", p["id"])
        or type(p.get("port")) is not int
        or not 1024 <= p["port"] <= 65535
        or not isinstance(p.get("token"), str)
        or not re.fullmatch("[a-f0-9]{64}", p["token"])
    ):
        raise ValueError("Invalid MQTT profile")
    return p["id"], p["token"].encode(), p["port"]


def _rows(payload, source, now, serial=False):
    try:
        doc = json.loads(payload.decode("utf-8"))
    except RecursionError as exc:
        raise ValueError("Invalid telemetry") from exc
    if serial and isinstance(doc, list):
        doc = {"ts": now, "rows": doc}
    if (
        not isinstance(doc, dict)
        or not number(doc.get("ts"))
        or not 0 <= now - doc["ts"] <= 90
        or not isinstance(doc.get("rows"), list)
        or len(doc["rows"]) > 128
    ):
        raise ValueError("Invalid timestamp or count")
    readings = {}
    for row in doc["rows"]:
        if not isinstance(row, dict) or not row:
            raise ValueError("Invalid sample")
        key, ttl = row.get("id"), row.get("ttl", 60)
        group = row.get("category", "sensors")
        unit = row.get("unit", "")
        if (
            not isinstance(key, str)
            or not re.fullmatch("[a-zA-Z0-9_-]{1,40}", key)
            or key in readings
            or type(ttl) is not int
            or not 1 <= ttl <= 86400
            or group not in ("sensors", "radio")
            or not number(row.get("value"))
            or not isinstance(unit, str)
            or len(unit) > 18
            or text(unit) != unit
        ):
            raise ValueError("Invalid reading")
        readings[key] = (
            group,
            min(ttl, 90),
            {"source": source, "name": key, "unit": unit, "value": row["value"]},
        )
    return doc["ts"], tuple(readings.values())


def _take(peer, count, deadline, stopping):
    result = bytearray()
    while len(result) < count:
        if stopping() or time.monotonic() >= deadline:
            raise TimeoutError
        try:
            chunk = peer.recv(count - len(result))
        except TimeoutError:
            continue
        if not chunk:
            raise EOFError
        result.extend(chunk)
    return bytes(result)


def _packet(peer, stopping, idle):
    tag = _take(peer, 1, time.monotonic() + idle, stopping)[0]
    deadline = time.monotonic() + 5
    size = 0
    for shift in (0, 7, 14):
        byte = _take(peer, 1, deadline, stopping)[0]
        size |= (byte & 127) << shift
        if byte < 128:
            if size > MAX_FRAME or (shift and not byte):
                break
            return tag, _take(peer, size, deadline, stopping)
    raise ValueError("Invalid MQTT length")


def _field(data):
    end = 2 + int.from_bytes(data[:2], "big")
    if end > len(data):
        raise ValueError("Truncated field")
    return data[2:end], data[end:]


class DeviceFeed:
    """A dashboard provider. Only the receiving thread owns the active endpoint."""

    name = "instruments"

    def __init__(self, source, stream, token=None):
        self.source = source
        self._stream = stream
        self._token = token
        self._latest = None
        self._closed = threading.Event()
        self._lock = threading.Lock()

    @classmethod
    def mqtt(cls, path):
        if os.name != "posix":
            raise ValueError("Private profiles require POSIX")
        source, token, port = _profile(path)
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.bind(("127.0.0.1", port))
            listener.listen(2)
            listener.settimeout(0.2)
            return cls(source, listener, token)
        except OSError:
            listener.close()
            raise

    @classmethod
    def serial(cls, fd):
        if os.name != "posix" or type(fd) is not int or not 3 <= fd < 1024:
            raise ValueError("Use a dedicated, inherited POSIX descriptor")
        import fcntl

        flags = fcntl.fcntl(fd, fcntl.F_GETFL)
        if (
            flags & os.O_ACCMODE != os.O_RDONLY
            or not flags & os.O_NONBLOCK
            or not (os.isatty(fd) or stat.S_ISFIFO(os.fstat(fd).st_mode))
        ):
            raise ValueError("Expected a read-only nonblocking terminal or pipe")
        return cls("Serial", os.fdopen(os.dup(fd), "rb", buffering=0))

    def current(self):
        latest = self._latest
        if not latest or self._closed.is_set():
            return None
        stamp, rows = latest
        age = time.time() - stamp
        if not 0 <= age <= 90:
            return None
        result = {"ts": stamp, "sensors": [], "radio": []}
        for group, ttl, row in rows:
            if age <= ttl:
                result[group].append(row)
        return result if result["sensors"] or result["radio"] else None

    def _session(self, peer, stopping):
        peer.settimeout(0.2)
        tag, data = _packet(peer, stopping, 5)
        if tag != 16 or data[:8] != bytes.fromhex("00044d51545404c2"):
            raise ValueError("Expected MQTT 3.1.1 clean session")
        client, rest = _field(data[10:])
        user, rest = _field(rest)
        password, rest = _field(rest)
        if (
            rest
            or not client
            or user != self.source.encode()
            or not hmac.compare_digest(password, self._token)
        ):
            peer.sendall(bytes.fromhex("20020005"))
            return
        peer.sendall(bytes.fromhex("20020000"))
        while not stopping():
            tag, data = _packet(peer, stopping, 65)
            if tag == 224 and not data:
                return
            if tag == 192 and not data:
                peer.sendall(bytes.fromhex("d000"))
            elif tag == 48:
                topic, body = _field(data)
                if topic != b"asterlane/" + user:
                    raise ValueError("Unregistered topic")
                observation = _rows(body, self.source, time.time())
                if self._latest and observation[0] <= self._latest[0]:
                    raise ValueError("Repeated observation")
                self._latest = observation
            else:
                raise ValueError("Unsupported packet")
            self._closed.wait(0.05)

    def _serial(self, stream, stopping):
        pending = b""
        while not stopping():
            if not select.select([stream], [], [], 0.2)[0]:
                continue
            data = stream.read(MAX_FRAME)
            if data is None:
                continue
            if not data:
                return
            lines = (pending + data).split(b"\n")
            pending = lines.pop()
            if len(pending) > MAX_FRAME:
                return
            # Use the last complete frame. Never accumulate a backlog of stale lines.
            if lines and len(lines[-1]) <= MAX_FRAME:
                try:
                    self._latest = _rows(lines[-1], self.source, time.time(), serial=True)
                except ValueError:
                    self._latest = None
            self._closed.wait(0.02)

    def run(self, stop):
        with self._lock:
            stream, self._stream = self._stream, None
        if stream is None:
            return

        def stopping():
            return stop.is_set() or self._closed.is_set()

        try:
            with stream:
                if self._token is None:
                    self._serial(stream, stopping)
                    return
                while not stopping():
                    try:
                        peer, _ = stream.accept()
                        with peer:
                            self._session(peer, stopping)
                    except TimeoutError:
                        continue
                    except (OSError, ValueError, EOFError):
                        self._closed.wait(0.1)
        except (OSError, ValueError):
            pass
        finally:
            self.close()

    def close(self):
        self._closed.set()
        with self._lock:
            if self._stream is not None:
                self._stream.close()
                self._stream = None
