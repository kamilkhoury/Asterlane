"""Local USB Power Delivery observations. Never negotiate or alter a power source."""

from collections import deque
import ctypes
import os
import plistlib
import select
import subprocess
import sys
import threading
import time
from xml.parsers.expat import ExpatError


def _contract(option):
    if not isinstance(option, dict):
        return
    values = [option.get(k) for k in ("Max Power (mW)", "Voltage (mV)", "Max Current (mA)")]
    if all(type(x) is int and 0 < x <= top for x, top in zip(values, (500000, 60000, 10000))):
        watts, volts, amps = (x / 1000 for x in values)
        if abs(watts - volts * amps) <= max(.5, watts * .01):
            return watts, volts, amps


def elections(records):
    """Return selected contract or highest advertised offer, grouped by the named port."""
    if not isinstance(records, list):
        raise ValueError("No port registry")
    ports = {}
    conflict = False
    for r in records:
        if not isinstance(r, dict) or r.get("PowerSourceName") != "USB-PD":
            continue
        kind, n = r.get("ParentPortTypeDescription"), r.get("ParentPortNumber")
        if kind not in ("USB-C", "MagSafe 3") or type(n) is not int or not 0 <= n < 64:
            conflict |= bool(r.get("WinningPowerSourceOption"))
            continue
        name = f"USB-C {n}" if kind == "USB-C" else f"MagSafe 3 ({n})"
        options = r.get("PowerSourceOptions")
        offers = {_contract(o) for o in options} if isinstance(options, list) else set()
        offers.discard(None)
        winner = _contract(r.get("WinningPowerSourceOption"))
        if (r.get("WinningPowerSourceOption") is not None and winner not in offers) or name in ports:
            conflict = True
        if offers:
            watts, volts, amps = winner or max(offers)
            ports[name] = dict(name=name, watts=watts, volts=volts, amps=amps,
                               selected=winner is not None)
    rows = sorted(ports.values(), key=lambda p: p["name"])
    if conflict or len(rows) > 16 or sum(p["selected"] for p in rows) > 1:
        for p in rows:
            p["selected"] = False
        return "conflict", rows[:16]
    return ("selected" if any(p["selected"] for p in rows) else "unknown"), rows[:16]


def _read():
    data = subprocess.check_output(
        ["/usr/sbin/ioreg", "-r", "-a", "-c", "IOPortFeaturePowerSource", "-d", "1"],
        timeout=1.2, stderr=subprocess.DEVNULL,
    )
    return elections(plistlib.loads(data))


class Timeline:
    """Entries describe observed selections, including recoveries after another input took over."""

    def __init__(self):
        self.last = self.active = self.fallback = None
        self.events = deque(maxlen=24)

    def record(self, at, state, ports, mode):
        if self.last is not None and not 0 <= at - self.last <= 15:
            self.active = self.fallback = None
            if at < self.last:
                self.events.clear()
        self.last = at
        old = self.active
        new = next((p for p in ports if p["selected"]), None)
        if self.fallback and at - self.fallback[1] > 60:
            self.fallback = None
        if state in ("unavailable", "conflict"):
            self.active = self.fallback = None
        elif old != new:
            self.active = new
            if old or self.fallback:
                before = old or self.fallback[0]
                kind, seconds = "lost", None
                if new and self.fallback and new["name"] == self.fallback[0]["name"]:
                    kind = "recovery"
                    seconds = round(at - self.fallback[1], 3)
                    self.fallback = None
                elif new:
                    kind = "rating" if before["name"] == new["name"] else "switch"
                if old and not self.fallback and kind in ("lost", "switch"):
                    self.fallback = (old, at)
                self.events.appendleft({
                    "at": at, "kind": kind, "from": before["name"], "before": before["watts"],
                    "to": new and new["name"], "after": new and new["watts"], "seconds": seconds,
                })
        return dict(at=at, mode=mode, ports=ports, state=state,
                    events=[e for e in self.events if 0 <= at - e["at"] <= 600])


def _register():
    """Subscribe to adapter changes only. notify_cancel owns the descriptor."""
    try:
        lib = ctypes.CDLL(None)
        fd, token = ctypes.c_int(-1), ctypes.c_int()
        status = lib.notify_register_file_descriptor(
            b"com.apple.system.powermanagement.poweradapter", ctypes.byref(fd),
            0, ctypes.byref(token),
        )
        if status == 0:
            return lib, fd.value, token.value
    except (OSError, AttributeError):
        pass
    return None


class Watcher:
    def __init__(self):
        self.snapshot = None
        self.worker = None
        self.due = self.until = 0

    def _watch(self):
        reg = _register()
        timeline = Timeline()
        burst = 0
        try:
            while time.monotonic() < self.until:
                try:
                    state, ports = _read()
                except (OSError, subprocess.SubprocessError, ValueError, TypeError,
                        ExpatError, plistlib.InvalidFileException):
                    state, ports = "unavailable", []
                self.snapshot = timeline.record(round(time.time(), 3), state, ports,
                                                "notifications" if reg else "periodic")
                # Coalesce bursts. A quiet machine needs only a periodic cross-check.
                time.sleep(.2)
                if not reg:
                    time.sleep(7.8)
                    continue
                wait = .1 if time.monotonic() < burst else 7.8
                if select.select([reg[1]], [], [], wait)[0]:
                    if not os.read(reg[1], 4096):
                        break
                    burst = time.monotonic() + 1.7
        except (OSError, ValueError):
            pass
        finally:
            if reg:
                reg[0].notify_cancel(reg[2])

    def read(self, now, links):
        # Called under the host monitor lock. Only immutable snapshots cross threads.
        mono = time.monotonic()
        self.until = mono + 35
        if (sys.platform == "darwin" and mono >= self.due
                and not (self.worker and self.worker.is_alive())):
            self.due = mono + 20
            self.worker = threading.Thread(target=self._watch, daemon=True, name="Power source")
            try:
                self.worker.start()
            except RuntimeError:
                pass
        snap = self.snapshot
        if not snap or not 0 <= now - snap["at"] <= 12:
            return dict(state="unavailable", at=None, ports=[], events=[], mode="periodic")
        displays = {p["name"]: p.get("display") for p in links}
        return dict(snap, ports=[dict(p, display=displays.get(p["name"])) for p in snap["ports"]],
                    events=[e.copy() for e in snap["events"] if 0 <= now - e["at"] <= 600])
