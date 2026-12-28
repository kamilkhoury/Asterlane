"""One sample stream per instance, independent of the number of viewers."""

import json
import logging
import math
import sqlite3
import threading
import time
from collections import deque
from statistics import median

from . import __version__, __build__
from .host import Host

WINDOW = 900
STALE_AFTER = 8
METRICS = ("cpu", "gpu", "memory", "storage", "battery", "rx", "tx", "read", "write")


def _percentage(total, remaining):
    if total and remaining is not None and 0 <= remaining <= total:
        return 100 * (total - remaining) / total
    return None


def _reference(history):
    """Prior observations only. The nearest-rank p95 is not a device limit."""
    result = {}
    for key in METRICS:
        values = sorted(row[key] for row in history if row[key] is not None)
        if values:
            result[key] = {
                "count": len(values),
                "median": median(values),
                "p95": values[math.ceil(len(values) * 0.95) - 1],
                "peak": values[-1],
            }
    return result


class Monitor:
    def __init__(self, collector, clock=time.monotonic, wall=time.time):
        self.collector = collector
        self.host = Host()
        self.providers = []
        self.archive = None
        self.capacity = {}
        self.clock = clock
        self.wall = wall
        self._received = None
        self.history = deque(maxlen=WINDOW)
        self._since = {}
        self._sequence = 0
        self._lock = threading.Lock()
        self._frame = None
        self._stamp = None
        self._stop = threading.Event()

    def _alerts(self, point, plugged, now):
        alerts = []
        for metric, condition, duration, message in (
            (
                "cpu",
                point["cpu"] is not None and point["cpu"] >= 95,
                30,
                "Sustained high CPU activity. Review the busiest processes.",
            ),
            (
                "gpu",
                point.get("gpu") is not None and point["gpu"] >= 95,
                30,
                "Sustained high graphics load. Review device readings in System.",
            ),
            (
                "memory",
                point["memory"] is not None and point["memory"] >= 95,
                20,
                "Estimated available memory is at or below 5%.",
            ),
            (
                "storage",
                point["storage"] is not None and point["storage"] >= 95,
                10,
                "System volume has 5% or less available.",
            ),
            (
                "battery",
                plugged is False and point["battery"] is not None and point["battery"] <= 15,
                0,
                "Low battery on battery power. Connect a charger.",
            ),
        ):
            if not condition:
                self._since.pop(metric, None)
            elif now - self._since.setdefault(metric, now) >= duration:
                alerts.append({"metric": metric, "level": "warning", "message": message})
        for metric, limit in self.capacity.items():
            value = point.get(metric)
            if value is None or value < 0.95 * limit:
                self._since.pop(metric, None)
            elif now - self._since.setdefault(metric, now) >= 30:
                label = {"read": "Disk read", "write": "Disk write", "rx": "Receive", "tx": "Send"}[
                    metric
                ]
                alerts.append(
                    {
                        "metric": metric,
                        "level": "warning",
                        "message": f"{label} throughput reached 95% of the configured reference for 30 s. Check latency before intervening.",
                    }
                )
        return alerts

    def sample(self):
        """Called by one writer. Never hold the reader lock during collection."""
        data = self.collector.sample()
        now = self.clock()
        # Reject malformed samples before modifying the rolling window.
        json.dumps(data, allow_nan=False)
        point = {key: data.get(key) for key in METRICS}
        sources = [(provider.name, provider.current()) for provider in self.providers]
        for name, result in sources:
            if name == "graphics" and result:
                loads = (row.get("load") for row in result["devices"])
                point["gpu"] = max(
                    (v for v in loads if type(v) in (int, float) and 0 <= v <= 100),
                    default=None,
                )
        point.update(
            ts=data["ts"],
            memory=_percentage(data.get("ram"), data.get("available")),
            storage=_percentage(data.get("total"), data.get("free")),
        )
        if self.history and self._stamp is not None:
            delta = point["ts"] - self.history[-1]["ts"]
            elapsed = now - self._stamp
            if delta <= 0 or delta >= 1800 or abs(delta - elapsed) > STALE_AFTER:
                self.history.clear()
                self._since.clear()
            elif elapsed > STALE_AFTER:
                self._since.clear()
                self.history.append(dict.fromkeys(METRICS) | {"ts": point["ts"] - delta / 2})
        while self.history and point["ts"] - self.history[0]["ts"] >= 1800:
            self.history.popleft()
        reference = _reference(self.history)
        self.history.append(point)
        self._sequence += 1
        payload = dict(
            data,
            version=__version__, build=__build__,
            sequence=self._sequence,
            baseline=reference,
            capacity=self.capacity,
            history=list(self.history),
            alerts=self._alerts(point, data.get("plugged"), now),
        )
        payload["host"] = self.host.observe(data, point, payload["alerts"], now)
        if self.archive:
            try:
                payload["archive"] = self.archive.update(point, payload["host"]["events"])
                payload["incidents"] = self.archive.incidents
            except (sqlite3.Error, ValueError, OSError):
                payload.setdefault("errors", []).append("Private history")
        for name, result in sources:
            if result is None:
                payload.setdefault("errors", []).append(name)
            elif name == "printers":
                if "network" in payload:
                    payload["network"]["printers"] = result
            else:
                payload[name] = dict(result)
        # Encode once for every client. Age is added at read time.
        frame = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode()
        with self._lock:
            self._frame, self._stamp = frame, now
            self._received = self.wall()

    def snapshot(self):
        with self._lock:
            if self._frame is None:
                return None
            # A monotonic clock may stop while the host sleeps.
            age = max(0, self.clock() - self._stamp, self.wall() - self._received)
            return self._frame[:-1] + b',"age":' + str(round(age, 3)).encode() + b"}"

    def run(self):
        for provider in self.providers:
            threading.Thread(target=provider.run, args=(self._stop,), daemon=True).start()
        failed = False
        while not self._stop.is_set():
            start = self.clock()
            try:
                self.sample()
                failed = False
            except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RuntimeError):
                # Keep the last frame aging and avoid logging host details.
                if not failed:
                    logging.getLogger(__name__).warning(
                        "Sample unavailable. Retrying in two seconds."
                    )
                self._since.clear()
                failed = True
            self._stop.wait(max(0.5, 2 - (self.clock() - start)))

    @property
    def stopping(self):
        return self._stop

    def stop(self):
        self._stop.set()
