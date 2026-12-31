"""A short, memory-only handover for the existing five-second macOS sampler."""

from collections import deque
from contextlib import closing
from enum import Enum
import ctypes
import fcntl
import json
import os
from pathlib import Path
import secrets
import select
import socket
import sqlite3
import stat
import struct
import subprocess
import sys
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asterlane_core.operations import permission, require_history
from asterlane_core.private_files import private_file

VERSION = "samples151"
LIMIT = 1024 * 1024
GRACE = 35
INTERVAL = 5
RETRY_PERIODS = (1, 3, 12)
# One deadline includes cadence, nettop, process lookup and IPC. Leave
# scheduling headroom without extending the 17-second freshness threshold.
FRAME_TIMEOUT = 15


class Gap(Enum):
    """Local signals only. Never persist text from the peer or an exception."""
    TIMEOUT = "Source unavailable · collector timed out"
    DISCONNECTED = "Source unavailable · collector disconnected"
    ACCESS = "Source unavailable · collector permission changed"
    CONNECT = "Source unavailable · collector I/O error"
    INVALID = "Source unavailable · invalid collector frame"
    ABSENT = "Source unavailable · collector returned no sample"
    SEQUENCE = "Source unavailable · collector sequence changed"
    STALE = "Source unavailable · sample outside time window"
    LOCAL = "Source unavailable · local sampling failed"
    LOCAL_TIMEOUT = "Source unavailable · local sampling timed out"
    PROCESSING = "Source unavailable · sample processing failed"
    SWITCH = "Independent collector restored · new baseline"


def _normalize(raw):
    """Preserve the existing byte columns. Forward only explicit TCP closure."""
    lines = raw.splitlines()
    if lines and lines[0] == ",bytes_in,bytes_out,":
        # Older nettop without socket state. Blank counters remain unknown.
        return raw
    if not lines or lines[0] != ",state,bytes_in,bytes_out,":
        raise ValueError("Unrecognized nettop columns")
    result = []
    for line in lines[1:]:
        if not line:
            continue
        fields = line.rsplit(",", 4)
        if len(fields) != 5 or fields[4]:
            raise ValueError("Incomplete nettop row")
        label, state, rx, tx, _ = fields
        closed = (state == "Closed" and label.startswith(("tcp4 ", "tcp6 "))
                  and "<->" in label and not rx and not tx)
        result.append(",".join((label, rx, tx, "Closed" if closed else "")))
    return "\n".join(result)


def collect():
    from universal import traffic
    from asterlane_core.attribution import births

    raw = subprocess.check_output(
        ["/usr/bin/nettop", "-L", "1", "-n", "-x", "-J", "state,bytes_in,bytes_out"],
        timeout=5, stderr=subprocess.DEVNULL, text=True, errors="replace")
    clock = time.monotonic()
    raw = _normalize(raw)
    return raw, births(traffic(raw)), int(time.time()), clock


def peer(sock):
    uid, gid = ctypes.c_uint(), ctypes.c_uint()
    if ctypes.CDLL(None).getpeereid(sock.fileno(), ctypes.byref(uid), ctypes.byref(gid)) or uid.value != os.getuid():
        raise PermissionError()


def path(root):
    return root / (VERSION + ".sock")


def serve(root):
    os.umask(0o077)
    grant = require_history(root)
    target = path(root)
    with private_file(root / (VERSION + ".lock")) as lock, socket.socket(socket.AF_UNIX) as server:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            old = target.lstat()
            if old.st_uid != os.getuid() or not stat.S_ISSOCK(old.st_mode):
                raise PermissionError()
            target.unlink()
        except FileNotFoundError:
            pass
        server.bind(str(target))
        try:
            server.listen(1)
            epoch = secrets.token_hex(16)
            frames = deque(maxlen=8)
            due, expires = 0, time.monotonic() + GRACE
            seq = 0
            client = None
            while time.monotonic() < expires and permission(root) == grant:
                if time.monotonic() >= due:
                    seq += 1
                    try:
                        data = collect()
                        packet = json.dumps([epoch, seq, data], separators=(",", ":")).encode()
                    except (OSError, subprocess.SubprocessError, ValueError, OverflowError):
                        packet = b""
                    if permission(root) != grant:
                        break
                    if not packet or len(packet) > LIMIT:
                        packet = json.dumps([epoch, seq, None]).encode()
                    frames.append(struct.pack("!I", len(packet)) + packet)
                    due = time.monotonic() + INTERVAL
                    if client is not None:
                        try:
                            client.sendall(frames[-1])
                            expires = due + GRACE
                        except OSError:
                            client.close()
                            client = None
                watched = [client] if client is not None else [server]
                if not select.select(watched, [], [], min(.5, max(0, due-time.monotonic())))[0]:
                    continue
                if client is not None:
                    client.close()
                    client = None
                    continue
                client, _ = server.accept()
                try:
                    client.settimeout(.6)
                    peer(client)
                    if permission(root) != grant:
                        break
                    for frame in frames:
                        client.sendall(frame)
                    expires = time.monotonic() + GRACE
                except OSError:
                    client.close()
                    client = None
        finally:
            target.unlink(missing_ok=True)


def _connect(root):
    require_history(root)
    target = path(root)
    st = target.lstat()
    if not stat.S_ISSOCK(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise PermissionError()
    sock = socket.socket(socket.AF_UNIX)
    try:
        sock.settimeout(1)
        sock.connect(str(target))
        peer(sock)
        return sock
    except BaseException:
        sock.close()
        raise


def attach(root, stop):
    require_history(root)
    if len(os.fsencode(path(root))) >= 104:
        raise OSError("Collector path too long")
    try:
        return _connect(root)
    except (FileNotFoundError, ConnectionRefusedError):
        child = subprocess.Popen([sys.executable, "-IB", str(Path(__file__).resolve()), str(root)],
                                 start_new_session=True, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):
            if stop.wait(.05):
                raise InterruptedError()
            try:
                return _connect(root)
            except (FileNotFoundError, ConnectionRefusedError):
                if child.poll() is not None:
                    break
        raise OSError("Collector unavailable")


def _read(sock, size, stop, deadline):
    data = bytearray()
    while len(data) < size:
        remaining = deadline - time.monotonic()
        if stop.is_set() or remaining <= 0:
            raise TimeoutError()
        if select.select([sock], [], [], min(.4, remaining))[0]:
            chunk = sock.recv(size - len(data))
            if not chunk:
                raise EOFError()
            data.extend(chunk)
    if time.monotonic() > deadline:
        raise TimeoutError()
    return data


def committed(root):
    from asterlane_core.history_read import snapshot

    try:
        with snapshot(root) as db:
            row = db.execute("SELECT epoch,seq FROM sample_cursor WHERE slot=1").fetchone()
            return tuple(row) if row else None
    except (OSError, sqlite3.Error):
        return None


def frames(root, stop):
    """Return fresh observations and replay only after an exact committed sample."""
    grant = require_history(root)
    last = committed(root)
    with closing(attach(root, stop)) as sock:
        previous = None
        cursor = None
        delivered = False
        while not stop.is_set():
            deadline = time.monotonic() + FRAME_TIMEOUT
            size, = struct.unpack("!I", _read(sock, 4, stop, deadline))
            if not 0 < size <= LIMIT:
                raise ValueError()
            epoch, seq, data = json.loads(_read(sock, size, stop, deadline))
            if (require_history(root) != grant or not isinstance(epoch, str) or len(epoch) != 32
                    or type(seq) is not int or seq <= 0):
                raise ValueError()
            if cursor and (cursor[0] != epoch or cursor[1] + 1 != seq):
                previous = None
                delivered = False
                yield Gap.SEQUENCE
            cursor = epoch, seq
            if last and last[0] == epoch and seq < last[1]:
                continue
            if data is None:
                previous = None
                delivered = False
                yield Gap.ABSENT
                continue
            if not isinstance(data, list) or len(data) != 4:
                raise ValueError()
            raw, tokens, stamp, clock = data
            if (not isinstance(raw, str) or not isinstance(tokens, dict) or type(stamp) is not int
                    or type(clock) not in (float, int)):
                raise ValueError()
            if not (0 <= time.monotonic()-clock <= 17 and 0 <= time.time()-stamp <= 18):
                previous = None
                if delivered:
                    delivered = False
                    yield Gap.STALE
                continue
            item = raw, {int(k): v for k,v in tokens.items()}, stamp, clock
            if last == (epoch, seq):
                previous = item
                continue
            delivered = True
            yield item, cursor, previous
            previous = None


def stream(history, stop):
    """Keep sampling locally during bounded reattachment. Never bridge collectors."""
    grant = permission(history.root) if history is not None else None
    retries = periods = 0
    local_clock = None
    local_valid = False
    while not stop.is_set():
        if history is not None and (not grant or permission(history.root) != grant):
            history.status["collector"] = "unavailable"
            yield Gap.ACCESS
            return
        if history is None or periods:
            if history is not None:
                history.status["collector"] = "local"
                if periods > 0:
                    periods -= 1
            try:
                data = collect()
                local_clock = data[3]
                local_valid = True
                if stop.is_set():
                    return
                if history is not None and permission(history.root) != grant:
                    continue
                yield data, None, None
            except (OSError, subprocess.SubprocessError, ValueError, OverflowError) as exc:
                if stop.is_set():
                    return
                # A failed fallback must not allow the ring to replay pre-gap traffic.
                local_clock = time.monotonic()
                local_valid = False
                yield Gap.LOCAL_TIMEOUT if isinstance(exc, subprocess.TimeoutExpired) else Gap.LOCAL
            stop.wait(INTERVAL)
            continue
        consecutive = 0
        try:
            for sample in frames(history.root, stop):
                if stop.is_set():
                    return
                if permission(history.root) != grant:
                    raise PermissionError()
                if isinstance(sample, Gap):
                    consecutive = 0
                    history.status["collector"] = "unavailable"
                    yield sample
                    continue
                if local_clock is not None:
                    # A surviving sampler may replay a ring overlapping the fallback.
                    if sample[0][3] <= local_clock:
                        continue
                    if local_valid:
                        yield Gap.SWITCH
                    if stop.is_set() or permission(history.root) != grant:
                        return
                    sample = sample[0], sample[1], None
                    local_clock = None
                consecutive += 1
                if consecutive >= 2:
                    retries = 0
                history.status["collector"] = "independent"
                yield sample
            return
        except (OSError, ValueError, TypeError, EOFError, RecursionError, OverflowError) as exc:
            if stop.is_set():
                return
            history.status["collector"] = "unavailable"
            if isinstance(exc, TimeoutError):
                yield Gap.TIMEOUT
            elif isinstance(exc, (EOFError, ConnectionError)):
                yield Gap.DISCONNECTED
            elif isinstance(exc, PermissionError):
                yield Gap.ACCESS
            elif isinstance(exc, OSError):
                yield Gap.CONNECT
            else:
                yield Gap.INVALID
            if permission(history.root) != grant:
                return
            # A permanently broken sampler must not cause a relaunch loop.
            periods = RETRY_PERIODS[retries] if retries < len(RETRY_PERIODS) else -1
            retries += 1


if __name__ == "__main__":
    serve(Path(sys.argv[1]))
