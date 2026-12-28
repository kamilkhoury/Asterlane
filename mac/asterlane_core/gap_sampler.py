"""Passive CPU and RAM history during missed collector intervals."""
from collections import deque
import ctypes as C
import os
import threading
import time

from .bands import CHANNELS, _load, valid


def memory():
    from .macos import L, sysval

    # HOST_VM_INFO64 rev1. Word offsets from mach/vm_statistics.h, including
    # the 64-bit cumulative counters before compressor and anonymous page counts.
    words = (C.c_uint32 * 40)()
    count = C.c_uint32(len(words))
    if L.host_statistics64(L.mach_host_self(), 4, words, C.byref(count)) or count.value < 38:
        return {}
    page = os.sysconf("SC_PAGE_SIZE")
    total = sysval("hw.memsize")
    wired, compressed, anonymous = (page * words[i] for i in (3, 32, 35))
    used = wired + compressed + anonymous
    if not (page > 0 and total and 0 < used <= total < 2**53):
        return {}
    pressure = {1: "Normal", 2: "Elevated", 4: "Critical"}.get(
        sysval("kern.memorystatus_vm_pressure_level"))
    return dict(ram=total, ramUsed=used, wired=wired, compressed=compressed, pressure=pressure)


def capture(stop):
    from .macos import ticks

    start, wall = time.monotonic(), time.time()
    try:
        before = ticks()
    except ValueError:
        before = None
    if stop.wait(0.4):
        return None
    try:
        after = ticks()
    except ValueError:
        after = None
    try:
        data = memory()
    except (OSError, ValueError):
        data = {}
    now, elapsed = time.time(), time.monotonic() - start
    if not 0.35 <= elapsed < 2 or abs(now - wall - elapsed) > 0.5:
        return None
    if before and after and len(before) == len(after) == 4:
        delta = [b - a for a, b in zip(before, after)]
        if min(delta) >= 0 and sum(delta):
            data["cpu"] = round(100 * (1 - delta[2] / sum(delta)), 1)
    return (int(now), data) if data else None


def grade(point, source):
    # Only the most recent worker can supply limits. Do not carry a previous
    # contention verdict or an unrelated device's calibration into this interval.
    if point.get("ram") and source.get("ram") == point["ram"]:
        point["ramGuard"] = source.get("ramGuard")
    band = source.get("band")
    if valid(band) and "cpu" in point:
        limits = band[2][:2]
        code = _load(point["cpu"], *limits, 100)
        if code != "0":
            point["band"] = [1, code + "0" * (len(CHANNELS) - 1), limits + [None] * 10]


class DelayedSamples:
    """No database, calibration or controller access on the observer thread."""

    def __init__(self, stop):
        self.stop = stop
        self.lock = threading.Lock()
        self.pending = deque(maxlen=90)
        self.last = time.monotonic()
        self.source = None
        threading.Thread(target=self._run, daemon=True, name="Delayed history").start()

    def _run(self):
        while not self.stop.is_set():
            with self.lock:
                last = self.last
            delay = last + 6 - time.monotonic()
            if delay > 0:
                self.stop.wait(delay)
                continue
            try:
                row = capture(self.stop)
                with self.lock:
                    if row and last == self.last:
                        stamp, point = row
                        if self.source and 0 < stamp - self.source[0] <= 60:
                            grade(point, self.source[1])
                        self.pending.append((stamp, dict(point, passive=True)))
            except Exception:
                # A missing optional reading cannot interrupt primary collection.
                pass
            self.stop.wait(1.6)

    def ready(self, stamp):
        with self.lock:
            previous = self.source[0] if self.source else 0
            return [(t, data) for t, data in self.pending if max(previous, stamp - 300) < t < stamp]

    def committed(self, stamp, row):
        with self.lock:
            self.last = time.monotonic()
            if self.source and stamp < self.source[0]:
                self.pending.clear()
            while self.pending and self.pending[0][0] <= stamp:
                self.pending.popleft()
            self.source = (stamp, row)
