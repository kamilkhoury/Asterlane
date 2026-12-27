"""Bounded host diagnostics. No controller or process mutation surface."""

import os
import sys
from collections import deque
from statistics import fmean

import psutil


def _read(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except (psutil.Error, OSError, NotImplementedError, ValueError):
        return None


def _machine():
    platform = {
        "darwin": "macOS",
        "win32": "Windows",
        "linux": "Linux",
    }.get(sys.platform, sys.platform)
    architecture = os.uname().machine if hasattr(os, "uname") else None
    return {
        "platform": platform,
        "architecture": architecture,
        "physical": _read(psutil.cpu_count, logical=False),
        "logical": _read(psutil.cpu_count),
        "booted": _read(psutil.boot_time),
    }


class Host:
    """Keep transitions separate from resource history and private process labels."""

    def __init__(self):
        self.machine = _machine()
        self._events = deque(maxlen=100)
        self._active = {}
        self._cores = deque(maxlen=30)
        self._previous = None
        self._next_id = 0

    def _close(self, key, state, ts):
        event = self._active.pop(key)
        event.update(state=state, end=ts)
        self._events.appendleft(event)

    def observe(self, data, point, alerts, now):
        ts = point["ts"]
        cores = data.get("cores") or []
        if self._previous:
            elapsed = now - self._previous[0]
            delta = ts - self._previous[1]
            if not 0 < elapsed <= 8 or not 0 < delta <= 8:
                self._cores.clear()
                for key in list(self._active):
                    self._close(key, "gap", self._previous[1])
        self._previous = now, ts

        if self._cores and len(self._cores[-1]) != len(cores):
            self._cores.clear()
        self._cores.append(cores)
        statistics = []
        for i, readings in enumerate(zip(*self._cores)):
            measured = [v for v in readings if v is not None]
            statistics.append(
                {
                    "index": i,
                    "samples": len(measured),
                    "mean": round(fmean(measured), 1) if measured else None,
                    "peak": max(measured, default=None),
                }
            )

        current = {row["metric"] for row in alerts}
        for key in list(self._active):
            if key not in current:
                unknown = point.get(key) is None or (
                    key == "battery" and data.get("plugged") is None
                )
                self._close(key, "unknown" if unknown else "cleared", ts)
        for row in alerts:
            key = row["metric"]
            if key not in self._active:
                self._next_id += 1
                self._active[key] = {
                    "id": self._next_id,
                    "metric": key,
                    "start": ts,
                    "state": "active",
                    "message": row["message"],
                }
        return {
            "machine": self.machine,
            "cores": statistics,
            "events": [item.copy() for item in self._active.values()] + list(self._events),
        }
