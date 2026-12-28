"""Bound optional interface work to the existing sampling clock and consent."""
import threading
import time

from . import macos, network_coverage
from .operations import permission

WINDOW = 30
FRESH = 18
COOLDOWN = 60
# A counter read gets at most 0.2% of one core per five-second sample.
CPU_LIMIT = .010
WALL_LIMIT = .100


class Monitor:
    def __init__(self, root):
        self.root = root
        self._lock = threading.Lock()
        self._until = self._retry = self._last = 0
        self._generation = 0
        self._state = "idle"
        self._grant = self._prior = self._reading = self._cost = None

    def _stop(self, state):
        self._generation += 1
        self._until = 0
        self._grant = self._prior = self._reading = None
        self._state = state

    def _expire(self, now):
        if self._until and (now >= self._until or time.time() >= self._end_wall):
            self._stop("ended")
        if self._until and not 0 <= now - self._checkpoint < FRESH:
            self._stop("gap")

    def stop(self, reason="idle"):
        with self._lock:
            self._stop(reason)

    def start(self):
        grant = permission(self.root)
        with self._lock:
            now = time.monotonic()
            self._expire(now)
            if not grant:
                self._stop("off")
            elif not self._until and now >= self._retry:
                self._generation += 1
                self._grant = grant
                self._checkpoint = now
                self._until = now + WINDOW
                self._end_wall = time.time() + WINDOW
                self._state = "waiting"

    def view(self):
        with self._lock:
            now = time.monotonic()
            self._expire(now)
            if self._until and permission(self.root) != self._grant:
                self._stop("off")
            fresh = bool(self._last and 0 <= now - self._last < FRESH)
            return dict(state=self._state, active=bool(self._until), sample=self._reading,
                        ends=self._end_wall if self._until else None,
                        retryIn=max(0, round(self._retry-now)), costMs=self._cost if fresh else None,
                        capture="disabled")

    def sample(self, clock, busy):
        now = time.monotonic()
        with self._lock:
            self._expire(now)
            if now < self._retry:
                return None
            if busy or not 0 <= now - clock < .5:
                self._stop("busy" if busy else "gap")
                return None
            if self._until and permission(self.root) != self._grant:
                self._stop("off")
                return None

        cpu = time.thread_time()
        data = network_coverage.links(clock)
        cost = time.thread_time() - cpu
        end = time.monotonic()
        with self._lock:
            self._expire(end)
            self._cost = round(cost*1000, 3)
            self._last = end
            if cost > CPU_LIMIT or end-now > WALL_LIMIT:
                self._retry = end + COOLDOWN
                self._stop("cost")
                return None
            if not data:
                self._stop("unavailable")
                return None
            if not self._until and self._state in ("busy","cost","unavailable","off"):
                self._state = "idle"
        return {k: v for k, v in data.items() if k != "lo0"} or None

    def overview(self):
        """Reuse the overview snapshot. Never ask the physical reader for loopback."""
        start = time.monotonic()
        with self._lock:
            self._expire(start)
            if self._until and permission(self.root) != self._grant:
                self._stop("off")
            generation = self._generation if self._until else None
        if generation is None:
            return macos.network()
        rows = []
        try:
            return macos.network(loopback=rows.append)
        finally:
            with self._lock:
                end = time.monotonic()
                self._expire(end)
                if self._until and self._generation == generation:
                    if permission(self.root) != self._grant:
                        self._stop("off")
                    elif not 0 <= end - start < .5:
                        self._stop("gap")
                    else:
                        self._local(rows[0] if len(rows) == 1 else None, end, time.time())

    def _local(self, counters, end, wall):
        if counters is None:
            self._stop("unavailable")
            return
        if self._prior:
            old, then, stamp = self._prior
            dt = end - then
            if not 0 < dt < FRESH or abs(wall-stamp-dt) > 2:
                self._stop("gap")
                return
            if (getattr(old, "ifindex", None) != getattr(counters, "ifindex", None)
                    or any(b < a for a, b in zip(old, counters))):
                self._stop("reset")
                return
            # A packet traverses both ends of lo0. Report one direction only.
            self._reading = dict(ts=wall, seconds=round(dt,3), rx=counters[0]-old[0])
            self._state = "measuring"
        self._checkpoint = end
        self._prior = counters, end, wall
