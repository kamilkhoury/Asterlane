"""Read-only power evidence. Never feed derived values back into charge controls."""

from collections import deque
from xml.parsers.expat import ExpatError
import math
import plistlib
import subprocess
import threading
import time

from .supply import Watcher


def _valid(n, low=0, high=500):
    return type(n) in (int, float) and low <= n <= high and math.isfinite(n)


def _counter(n):
    return n if type(n) is int and 0 <= n < 2**64 else None


def _adapters(raw):
    """Ratings are competing sources. Their array index is not a chassis port."""
    selected = raw.get("BestAdapterIndex")
    options = raw.get("AppleRawAdapterDetails")
    active = raw.get("AdapterDetails")
    if not isinstance(options, list) or not options:
        options, selected = [active], 0
    result = []
    for i, option in enumerate(options[:16]):
        if not isinstance(option, dict):
            continue
        watts, mv, ma = (option.get(k) for k in ("Watts", "AdapterVoltage", "Current"))
        if not _valid(watts, 1):
            continue
        chosen = (type(selected) is int and i == selected and isinstance(active, dict)
                  and active.get("Watts") == watts and raw.get("ExternalConnected") is True
                  and all((k not in option and k not in active)
                          or (_valid(option.get(k), 1, limit) and option[k] == active.get(k))
                          for k, limit in (("AdapterVoltage", 60000), ("Current", 10000))))
        result.append(dict(watts=watts, selected=chosen,
                           volts=mv / 1000 if _valid(mv, 1, 60000) else None,
                           amps=ma / 1000 if _valid(ma, 1, 10000) else None))
    return result


def _port_rows(records):
    rows = []
    for r in records:
        if not isinstance(r, dict):
            continue
        kind, index = r.get("PortTypeDescription"), r.get("PortNumber")
        if kind not in ("USB-C", "MagSafe 3") or type(index) is not int or not 0 <= index < 64:
            continue
        active, links = r.get("ConnectionActive"), r.get("TransportsActive")
        rows.append(dict(
            name=f"USB-C {index}" if kind == "USB-C" else f"MagSafe 3 ({index})",
            active=active if type(active) is bool else None,
            display="DisplayPort" in links if isinstance(links, list) else None,
            connections=_counter(r.get("ConnectionCount")), plugs=_counter(r.get("Plug Event Count")),
        ))
    return rows[:16]


class Ports:
    """Slow bounded sampler. Only one worker can run and the fast sampler never waits."""

    def __init__(self):
        self.snapshot = (None, [])
        self.gate = threading.Lock()
        self.due = 0

    def _capture(self):
        try:
            data = subprocess.check_output(
                ["/usr/sbin/ioreg", "-r", "-a", "-c", "IOPort", "-d", "1"],
                timeout=1.5, stderr=subprocess.DEVNULL,
            )
            self.snapshot = int(time.time()), _port_rows(plistlib.loads(data))
        except (OSError, subprocess.SubprocessError, ValueError, TypeError,
                ExpatError, plistlib.InvalidFileException):
            pass  # Age the last good observation. An unreadable registry is not a disconnect.
        finally:
            self.gate.release()

    def read(self, now):
        if time.monotonic() >= self.due and self.gate.acquire(blocking=False):
            self.due = time.monotonic() + 15
            try:
                threading.Thread(target=self._capture, daemon=True, name="Power ports").start()
            except RuntimeError:
                self.gate.release()
        at, rows = self.snapshot
        return (at, rows) if at is not None and 0 <= now - at <= 45 else (None, [])


def _counters(raw):
    p = raw.get("PowerTelemetryData")
    if not isinstance(p, dict):
        return None
    keys = ("SystemPowerInAccumulatorCount", "SystemLoadAccumulatorCount",
            "AccumulatedSystemPowerIn", "AccumulatedSystemLoad")
    values = tuple(_counter(p.get(k)) for k in keys)
    if None not in values:
        return values


def _interval(previous, current):
    """Accumulator values sum mW observations, not joules. Require common coverage."""
    if not previous:
        return None
    start, old = previous
    end, new = current
    count, loads, incoming, demand = (b - a for a, b in zip(old, new))
    if not (0 < end - start <= 90 and 0 < count == loads <= 10000):
        return None
    supply, draw = incoming / count / 1000, demand / count / 1000
    if _valid(supply) and _valid(draw):
        return dict(at=end, seconds=end - start, count=count,
                    input=round(supply, 2), load=round(draw, 2), net=round(supply - draw, 2))


class Monitor:
    def __init__(self):
        self.previous = self.mean = self.rating = self.attached = None
        self.ports = {}
        self.candidate = None
        self.events = deque(maxlen=24)
        self.discharge = deque(maxlen=180)
        self.last = self.transition = self.snapshot = None

    def _event(self, at, kind, port=None, count=1, before=None, after=None):
        self.events.appendleft(dict(at=at, kind=kind, port=port, count=count,
                                    before=before, after=after))

    def _changes(self, now, r, port_at, ports, candidate):
        ac, rated = r.get("ac"), r.get("rated")
        if type(ac) is bool:
            if self.attached is not None and self.attached != ac:
                self._event(now, "attached" if ac else "detached")
                self.transition = now
                self.rating = self.candidate = self.previous = self.mean = None
                self.discharge.clear()
            self.attached = ac
        if ac is True and _valid(rated, 1):
            if self.rating is not None and (
                self.rating != rated or
                candidate is not None and self.candidate is not None and candidate != self.candidate
            ):
                kind = "rating" if self.rating != rated else "source"
                self._event(now, kind, before=self.rating, after=rated)
                self.transition = now
                self.discharge.clear()
            self.rating, self.candidate = rated, candidate
        for row in ports:
            old = self.ports.get(row["name"])
            n = row["connections"]
            if (old and old["active"] is True and row["active"] is True and
                    n is not None and old["connections"] is not None and n > old["connections"]):
                self._event(port_at, "reconnect", row["name"], n - old["connections"])
        self.ports = {row["name"]: row for row in ports}

    def _measure(self, stamp, counters):
        point = (stamp, counters) if counters else None
        if point == self.previous:
            return
        mean = _interval(self.previous, point) if point else None
        # A mean spanning a change is valid history, not a forecast for the new supply.
        if mean and self.transition is not None and mean["at"] - mean["seconds"] < self.transition:
            mean["mixed"] = True
        if not mean or mean["net"] >= -2 or mean.get("mixed"):
            self.discharge.clear()
        else:
            self.discharge.append(mean)
            while self.discharge[0]["at"] <= stamp - 180:
                self.discharge.popleft()
        self.mean, self.previous = mean, point

    def _minutes(self, r):
        """Conditional estimate from measured pack capacity, voltage and recent drain."""
        level, full, mv = (r.get(k) for k in ("level", "full", "voltage"))
        if not (_valid(level, 5.01, 100) and _valid(full, 100, 50000) and _valid(mv, 1000, 30000)):
            return None
        if sum(x["seconds"] for x in self.discharge) < 30:
            return None
        samples = sum(x["count"] for x in self.discharge)
        drain = sum(-x["net"] * x["count"] for x in self.discharge) / samples
        wh = full * mv / 1e6 * (level - 5) / 100
        return round(60 * wh / drain)

    def observe(self, r, raw, now, port_at=None, ports=(), topology=None):
        if self.last is not None and not 0 <= now - self.last <= 90:
            self.__init__()
        self.last = now
        stamp = r.get("stamp")
        age = now - stamp if _valid(stamp, 1, now) else None
        state = ("unknown" if age is None else "stale" if age > 90 else
                 "held" if age > 10 else "fresh")
        valid = state in ("fresh", "held")
        adapters = _adapters(raw) if valid else []
        selected = next((a for a in adapters if a["selected"]), None)
        candidate = None
        if selected and isinstance(raw.get("AppleRawAdapterDetails"), list):
            candidate = (raw.get("BestAdapterIndex"), selected["volts"], selected["amps"])
        # Power paths and battery telemetry have independent timestamps. A stale
        # battery cannot establish an adapter change or refresh a forecast.
        conflict = (r.get("ac") is True and bool(raw.get("AppleRawAdapterDetails")) and
                    (not selected or r.get("rated") != selected["watts"]))
        if topology and topology["state"] == "selected" and state == "fresh":
            winner = next(p for p in topology["ports"] if p["selected"])
            # A port update can precede the battery sample. Do not present
            # conflicting contracts as a single concurrent measurement.
            if conflict or r.get("ac") is False or selected and any(
                selected[k] is not None and selected[k] != winner[k]
                for k in ("watts", "volts", "amps")
            ):
                topology = dict(topology, state="conflict",
                                ports=[dict(p, selected=False) for p in topology["ports"]])
        held_change = state == "held" and (
            self.attached is not None and r.get("ac") != self.attached or
            self.rating is not None and r.get("rated") != self.rating or
            self.candidate is not None and candidate != self.candidate
        )
        if not valid or conflict:
            self.rating = self.candidate = self.attached = None
        self._changes(now, r if state == "fresh" and not conflict else {},
                      port_at, ports, candidate)
        observed = topology["events"] if topology else []
        if observed and (self.transition is None or observed[0]["at"] > self.transition):
            self.transition = observed[0]["at"]
            self.discharge.clear()
        self._measure(stamp, _counters(raw) if valid and not conflict and not held_change else None)
        notes, minutes = [], None
        events = sorted((e for e in self.events if 0 <= now - e["at"] <= 600),
                        key=lambda e: -e["at"])
        if (len(observed) >= 2 or
                sum(e["kind"] in ("source", "rating", "attached", "detached") for e in events) >= 2):
            notes.append("source_changes")
        if sum(e["count"] for e in events if e["kind"] == "reconnect") >= 2:
            notes.append("reconnections")
        supply, draw, flow, rated = (r.get(k) for k in ("input", "load", "net", "rated"))
        if not valid:
            notes.append(state)
        elif conflict:
            notes.append("mismatch")
        elif not (_valid(supply) and _valid(draw) and _valid(flow, -500)):
            notes.append("unknown")
        elif abs(supply - draw - flow) > max(2, draw * .05):
            notes.append("mismatch")
        else:
            if r.get("ac") is False:
                notes.append("unplugged")
            seconds = sum(x["seconds"] for x in self.discharge)
            count = sum(x["count"] for x in self.discharge)
            if flow < -2 and type(r.get("ac")) is bool and seconds >= 30 and count >= 10:
                if r["ac"]:
                    notes.append("deficit")
                    demand = sum(x["load"] * x["count"] for x in self.discharge) / count
                    if _valid(rated, 1) and demand > rated + 2:
                        notes.append("above_capacity")
                minutes = self._minutes(r)
        # Historical display only. Do not overwrite raw fields or renew time on a poll.
        if (age is not None and age <= 180 and _valid(supply) and _valid(draw)
                and _valid(flow, -500) and abs(supply - draw - flow) <= max(2, draw * .05)
                and (self.snapshot is None or stamp > self.snapshot["stamp"])):
            self.snapshot = dict(stamp=stamp, input=supply, load=draw, net=flow)
        if self.snapshot and not 0 <= now - self.snapshot["stamp"] <= 180:
            self.snapshot = None
        return dict(age=age, state=state, average=self.mean, adapters=adapters, supply=topology,
                    lastSample=self.snapshot.copy() if self.snapshot else None,
                    sourceChangedAt=self.transition,
                    ports=list(ports), portAt=port_at, events=events, diagnosis=notes,
                    minutes=minutes)


_monitor = Monitor()
_ports = Ports()
_watcher = Watcher()
_lock = threading.Lock()


def observe(r, raw):
    """Append isolated evidence after legacy readings have been collected."""
    with _lock:
        current = time.time()
        now = int(current)
        port_at, ports = _ports.read(now)
        topology = _watcher.read(current, ports) if "ExternalConnected" in raw else None
        r["intelligence"] = _monitor.observe(r, raw, now, port_at, ports, topology)
