"""Short-lived connections from owned clients, separate from sampled byte counts."""

from functools import partial
import http.client
import ipaddress
import os
import re
import secrets
import socket
import struct
import sys
import threading
import time

from .connection_history import _permission, event
from .transfer_origin import classify_name
from .transport_delivery import DIRECT_SOURCES

LIMIT = 256
_lock = threading.Lock()
_root = _sink = _grant = None
_session = object()
_pending = []
_dropped = 0


def enable(root, sink=None):
    """A production sink only enqueues. Standalone clients can drain manually."""
    global _root, _sink, _grant, _session, _dropped
    with _lock:
        _root = _sink = None
        _session = object()
        _pending.clear()
        _grant = _permission(root)
        _root, _sink = root, sink
        _dropped = 0


def disable():
    global _root, _sink, _session
    with _lock:
        _root = _sink = None
        _session = object()
        _pending.clear()


def _allowed():
    root = _root
    if root is None:
        return False
    try:
        if _permission(root) == _grant:
            return True
    except OSError:
        pass
    disable()
    return False


def _put(row, session=None):
    global _dropped
    with _lock:
        if _root is None or (session is not None and session is not _session):
            return
        if _sink is not None:
            try:
                _sink([row], _dropped)
            except Exception:
                _dropped += 1
        elif len(_pending) < LIMIT:
            _pending.append(row)
        else:
            _dropped += 1


def drain(*, final=False):
    global _root, _sink, _session
    if not _allowed():
        return [], _dropped
    with _lock:
        if final:
            _root = _sink = None
            _session = object()
        batch = _pending.copy()
        _pending.clear()
        return batch, _dropped


def seal():
    return drain(final=True)


def _address(endpoint):
    host, port = endpoint[:2]
    ip = ipaddress.ip_address(host.split("%")[0])
    if ip.is_unspecified or not 0 < port < 65536:
        raise ValueError("Incomplete socket endpoint")
    return str(ip), port


def _totals(sock):
    # Darwin netinet/tcp.h, TCP_CONNECTION_INFO. Only read this socket's
    # cumulative transport counters. Never substitute application body sizes.
    if sys.platform != "darwin" or sock is None:
        return None, None
    try:
        data = sock.getsockopt(socket.IPPROTO_TCP, 0x106, 256)
        tx, rx = struct.unpack_from("=Q16xQ", data, 64)
        if max(tx, rx) < 2**53:
            return tx, rx
    except (OSError, ValueError, struct.error):
        pass
    return None, None


class _Flow:
    """One handle per owned connection. A transaction may follow several redirects."""

    def __init__(self, source, operation=None, *, accepted=False, attempted=True):
        self.session = _session
        self.accepted = accepted
        self.response = False
        self.released = False
        self.fields = None
        try:
            if source not in DIRECT_SOURCES or not _allowed():
                return
            from .macos import usage
            token = usage(os.getpid())
            parent = operation if (source == "Managed HTTPS" and isinstance(operation, str)
                                   and re.fullmatch(r"[a-f0-9]{32}", operation)) else None
            self.fields = dict(flow_id=secrets.token_hex(16), first=int(time.time()),
                               app="Asterlane", pid=os.getpid(), proto="TCP", source=source,
                               birth=str(token[0]) if token and token[0] else None, parent=parent)
            if attempted and not accepted:
                self._emit("attempt", "Client attempt")
        except Exception:
            self.fields = None  # The observer must never fail or retry a client request.

    def _emit(self, kind, reason, **extra):
        if self.fields and self.session is _session and _allowed():
            _put(event(int(time.time()), kind, **self.fields, reason=reason, **extra), self.session)

    def opened(self, sock):
        if not self.fields:
            return
        try:
            if sock.type != socket.SOCK_STREAM or sock.family not in (socket.AF_INET, socket.AF_INET6):
                self.fields = None
                return
            local, port = _address(sock.getsockname())
            peer, remote = _address(sock.getpeername())
            self.fields.update(local=local, port=port, peer=peer, remote=remote)
            self._emit("connect", "Broker accepted TCP" if self.accepted else "Client connected")
        except Exception:
            self.fields = None

    def finish(self, sock, *, failed=False):
        if not self.fields:
            return
        try:
            tx, rx = _totals(sock)
            if failed:
                self._emit("failed", "Connection failed", tx=tx, rx=rx)
            else:
                self._emit("close", "Broker closed" if self.accepted else "Client closed", tx=tx, rx=rx)
        except Exception:
            pass
        finally:
            self.fields = None


def connected(sock, source, operation=None, *, accepted=False):
    flow = _Flow(source, operation, accepted=accepted, attempted=False)
    flow.opened(sock)
    return flow


class _Response(http.client.HTTPResponse):
    def __init__(self, sock, *args, flow, **kwargs):
        self._flow, self._owner = flow, sock
        super().__init__(sock, *args, **kwargs)
        flow.response = True

    def _close_conn(self):
        # A persistent client keeps the socket after a response ends. For a
        # detached response the last readable descriptor belongs to this file.
        self._flow.response = False
        if self._flow.released:
            self._flow.finish(self._owner)
        super()._close_conn()


class _Observed:
    _flow = None
    operation = None
    source = "Local inference"

    def connect(self):
        flow = self._flow = _Flow(self.source, self.operation)
        dial = self._create_connection

        def open_tcp(*args, **kwargs):
            sock = dial(*args, **kwargs)
            flow.opened(sock)
            return sock

        # Scope this hook to one owned client. Record TCP before TLS so a
        # failed handshake cannot obscure an established transport.
        self._create_connection = open_tcp
        try:
            super().connect()
        except BaseException:
            flow.finish(self.sock, failed=True)
            raise
        finally:
            self._create_connection = dial
        self.response_class = partial(_Response, flow=flow)

    def close(self):
        if self._flow:
            self._flow.released = True
            if not self._flow.response:
                self._flow.finish(self.sock)
        super().close()


class LocalConnection(_Observed, http.client.HTTPConnection):
    def dial(self, sock):
        """Keep the inference deadline tied to the caller's original socket."""
        flow = self._flow = _Flow(self.source)
        try:
            sock.connect((self.host, self.port))
        except BaseException:
            flow.finish(None, failed=True)
            raise
        self.sock = sock
        flow.opened(sock)
        self.response_class = partial(_Response, flow=flow)


class DeviceConnection(_Observed, http.client.HTTPSConnection):
    source = "Paired device"


class HubConnection(_Observed, http.client.HTTPSConnection):
    source = "Home Assistant"

    def __init__(self, host, port, *, address, context, timeout):
        super().__init__(host, port, context=context, timeout=timeout)

        def checked_address(_destination, *args, **kwargs):
            # Dial only the validated LAN address. Keep host for TLS and HTTP.
            return socket.create_connection((address, port), *args, **kwargs)

        self._create_connection = checked_address


class ManagedConnection(_Observed, http.client.HTTPSConnection):
    source = "Managed HTTPS"

    def __init__(self, *args, operation=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.operation = operation


def process_only(old, current, before, births, previous, parsed, ts, clock):
    """Process growth without corresponding socket movement. Never infer a peer."""
    prior, stamp, tick = previous[:3]
    sockets, skipped = parsed
    if (skipped or (len(previous) > 3 and previous[3]) or tick is None or not 0 < clock - tick <= 18
            or not 0 < ts - stamp <= 18 or not _allowed()):
        return
    # A persistent idle socket is compatible with local IPC or another short flow.
    # An opening, closure, owner change or reset makes attribution ambiguous.
    changed = {k[0] for k in prior.keys() | sockets.keys() if prior.get(k) != sockets.get(k)}
    visible = {k[0] for k in sockets}
    for key, (rx, tx) in current.items():
        name, pid = key
        birth = births.get(pid)
        if (pid in changed or key not in old or pid <= 1 or pid == os.getpid()
                or not isinstance(birth, str) or not re.fullmatch(r"[1-9][0-9]{0,20}", birth)
                or before.get(pid) != birth):
            continue
        r, w = old[key]
        if not (0 <= r <= rx < 2**53 and 0 <= w <= tx < 2**53 and (rx > r or tx > w)):
            continue
        tag = classify_name(name)
        reason = ("Process counters advanced while visible sockets were idle" if pid in visible
                  else "Process counters advanced without a visible socket")
        _put(event(ts, "residual", first=stamp, pid=pid, birth=birth,
                   app=tag["tool"], tool=tag["tool"], source=tag["kind"],
                   deltaRx=rx-r, deltaTx=tx-w, reason=reason))
