"""Adaptive read deadlines. Only the current owned socket can be interrupted."""

import sys
import threading
import time
import socket
import math
import errno
import statistics
import collections
import contextlib
from email.utils import parsedate_to_datetime


def limits(intervals=(), attempt=0, protected=False):
    # Seconds per 1 MiB read. Until two blocks arrive allow a slow first byte.
    typical = statistics.median(intervals) if len(intervals) >= 2 else 4
    seconds = max(24, math.ceil(8 + 6 * typical))
    if intervals:
        seconds = max(seconds, math.ceil(3 * max(intervals)))
    seconds = min(180, (seconds + min(4, attempt) * 12) * (2 if protected else 1))
    return max(8, seconds // 2), seconds


def backoff(attempt, latency=0, protected=False, headers=None):
    delay = min(
        120,
        round(
            (2 + min(12, max(0, latency) * 3))
            * 2 ** min(6, max(0, attempt))
            * (2 if protected else 1)
        ),
    )
    val = headers.get("Retry-After") if headers else None
    if val:
        try:
            seconds = (
                int(val)
                if val.isdigit()
                else math.ceil(parsedate_to_datetime(val).timestamp() - time.time())
            )
        except (TypeError, OverflowError, ValueError):
            seconds = 0
        if seconds > 900:
            raise ValueError("Server requested extended wait. Retry later.")
        delay = max(delay, seconds)
    return delay


def transient(e):
    return isinstance(e, (ConnectionError, TimeoutError)) or (
        isinstance(e, OSError)
        and (
            e.errno
            in (
                errno.ENOTCONN,
                errno.EIO,
                errno.ESTALE,
                errno.ETIMEDOUT,
                errno.ECONNRESET,
                errno.ECONNABORTED,
                errno.ENETUNREACH,
                errno.EHOSTUNREACH,
                errno.EPIPE,
                errno.EAGAIN,
                errno.EINTR,
            )
            or str(e) == "Volume offline"
        )
    )


def protected(client):
    p = client.config()
    return bool(
        p.get("cap")
        or p.get("reason")
        in (
            "SSH traffic protected",
            "Slow destination writes",
            "Metered route",
            "Resource pressure",
            "Link near capacity",
        )
    )


class Stalled(TimeoutError):
    pass


_guard = threading.Lock()
_live = set()


def view():
    with _guard:
        values = [w.snapshot for w in _live if w.snapshot]
    return dict(
        adaptive112=1,
        watch112=sum(v[2] for v in values),
        warn112=min((v[0] for v in values), default=0),
        deadline112=max((v[1] for v in values), default=0),
    )


class Watch:
    def __init__(self, client, attempt=0, notify=None):
        self.client = client
        self.attempt = attempt
        self.notify = notify
        self.samples = collections.deque(maxlen=10)
        self.snapshot = None
        self.waiting = None
        self.expired = False
        self.lock = threading.Lock()
        self.done = threading.Event()

    def monitor(self):
        while not self.done.wait(0.5):
            with self.lock:
                if not self.waiting:
                    continue
                start, warn, deadline = self.waiting
                elapsed = time.monotonic() - start
                if elapsed >= warn and not self.snapshot[2]:
                    self.snapshot = (warn, deadline, True)
                    if self.notify:
                        self.notify(state="Waiting for data", deadline=deadline)
                    print(
                        "Read watch",
                        warn,
                        "seconds · deadline",
                        deadline,
                        file=sys.stderr,
                        flush=True,
                    )
                if elapsed >= deadline:
                    self.expired = True
                    if self.sock is not None:
                        with contextlib.suppress(OSError, ValueError):
                            self.sock.shutdown(socket.SHUT_RDWR)
                    return

    def blocks(self, response, iterator):
        raw = getattr(response, "raw", response)
        fp = getattr(raw, "_fp", raw)
        self.sock = getattr(getattr(getattr(fp, "fp", None), "raw", None), "_sock", None)
        with _guard:
            _live.add(self)
        th = threading.Thread(target=self.monitor, daemon=True)
        th.start()
        try:
            while True:
                warn, deadline = limits(self.samples, self.attempt, protected(self.client))
                if self.sock is not None:
                    with contextlib.suppress(OSError, ValueError):
                        self.sock.settimeout(deadline + 2)
                with self.lock:
                    start = time.monotonic()
                    self.waiting = (start, warn, deadline)
                    self.snapshot = (warn, deadline, False)
                try:
                    block = next(iterator, None)
                finally:
                    with self.lock:
                        self.waiting = None
                        self.snapshot = None
                        if self.expired:
                            raise Stalled("No block before adaptive deadline")
                if not block:
                    return
                self.samples.append(time.monotonic() - start)
                yield block
        finally:
            self.done.set()
            with _guard:
                _live.discard(self)
