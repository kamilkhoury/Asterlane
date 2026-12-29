"""Pace background NAS readers under one host budget."""
from __future__ import annotations

from math import ceil, inf, isfinite, nextafter
from threading import Lock
from time import monotonic, time
from typing import NamedTuple

MIB = 1 << 20
BASE = 8
TRIAL = 12
SLOW_READ = .35


def _number(n):
    return type(n) in (int, float) and isfinite(n)


def power_evidence(power):
    """A missing five-minute delta is distinct from a measured plateau."""
    watts, current, delta = (power.get(k) for k in ("net", "current", "change5"))
    return (_number(watts) and _number(current) and _number(delta)
            and -100 <= delta <= 100 and (watts == 0 or current * watts > 0))


def _channel(sample, view, mounts, wall, paths):
    """Associate the entire shared budget with exactly one current SMB adapter."""
    unknown = dict(view, uncertain=True)
    seen = set()
    for mount in mounts:
        routes = paths.get(mount)
        if not routes:
            return unknown
        seen.update(routes)
    if len(seen) != 1:
        return unknown
    name = seen.pop()
    radio = sample.get("radio") or {}
    adapter = (radio.get("adapters") or {}).get(name)
    link = (sample.get("links") or {}).get(name)
    if (not name or not name.startswith("en") or not name[2:].isdigit()
            or not adapter or adapter[1] != "active" or not link
            or not 0 <= wall - radio.get("stamp", 0) < 120):
        return unknown
    rx, tx = link
    if not all(_number(n) and n >= 0 for n in (rx, tx)):
        return unknown
    speed = adapter[2]
    wifi = radio.get("wifi") or {}
    wireless = name == wifi.get("name")
    if wireless:
        cost = (sample.get("costs94") or {}).get("wireless") or {}
        rate = wifi.get("speed")
        if (not 0 <= wall - wifi.get("stamp", 0) < 6 or not _number(rate) or rate <= 0
                or cost.get("available") is not True or cost.get("wifi") is not True
                or cost.get("expensive") is not False or cost.get("constrained") is not False):
            return unknown
        # A transmit PHY rate is only a planning hint. Reserve airtime and let measured
        # link load, file service time, competing transfers and power lower the limit.
        speed = rate * .5
    if not _number(speed) or speed <= 0:
        return unknown
    return dict(view, route=name, speed=speed, rx=rx, tx=tx, wireless=wireless)


def _path(sample, view, mount, wall, paths=None):
    """Use observed SMB attribution when available. Never combine interface counters."""
    if not mount:
        return view
    seen = set()
    mounts = set(mount) if isinstance(mount, tuple) else {mount}
    if paths is not None:
        return _channel(sample, view, mounts, wall, paths)
    observed = set()
    for row in (sample.get("downloads85") or {}).get("connections", ()):
        proof = row.get("smb124")
        matched = mounts.intersection(proof.get("names", ())) if proof else set()
        if matched and 0 <= wall - row["ts"] < 20 and 0 <= proof["age"] + wall - row["ts"] < 20:
            observed.update(matched)
            seen.add(row.get("via"))
    radio = sample.get("radio") or {}
    if not seen:
        # A sole active physical route is sufficient when the SMB peer is not sampled.
        active = [name for name, data in (radio.get("adapters") or {}).items()
                  if len(data) >= 2 and data[1] == "active"]
        if active == [view["route"]] and 0 <= wall - radio.get("stamp", 0) < 120:
            return view
        return dict(view, uncertain=True)
    links = sample.get("links") or {}
    candidates = []
    for name in seen:
        if name == view["route"] and name:
            candidates.append(view)
            continue
        adapter = (radio.get("adapters") or {}).get(name)
        if name and adapter and len(adapter) >= 3 and 0 <= wall - radio.get("stamp", 0) < 120:
            rx, tx = links.get(name, (None, None))
            candidates.append(dict(view, route=name, speed=adapter[2], rx=rx, tx=tx))
    if len(seen) == len(candidates) == 1 and observed == mounts:
        return candidates[0]
    slowest = min([view, *candidates], key=lambda x: x.get("speed") or inf)
    return dict(slowest, uncertain=True)


def _physical(view):
    """Apply these limits even if workload or power protection returns early."""
    speed = view.get("speed")
    if not _number(speed) or speed <= 0:
        return BASE
    capacity = speed * 125000
    ceiling = capacity * .76
    for field, fraction, threshold in (("ssh", .25, 32768), ("active", .40, 0), ("tx", .40, 2*MIB)):
        if _number(view.get(field)) and view[field] > threshold:
            ceiling = min(ceiling, capacity * fraction)
    for field in ("rx", "tx", "external", "ssh"):
        n = view.get(field)
        if not _number(n) or n < 0:
            ceiling = min(ceiling, BASE * MIB)
        elif field in ("external", "ssh") or n >= capacity * .9:
            ceiling = min(ceiling, max(0, capacity - n))
    # Below one 4 KiB block per second, wait for the next network sample.
    return int(ceiling) / MIB if ceiling >= 4096 else 0


class _Charge(NamedTuple):
    stamp: float
    level: float
    watts: float
    current: float
    stored: int | None
    gap: int | None
    plateau: bool
    charging: bool


def _status():
    return dict(stage=None, stamp=None, age=None, level=None, net=None,
                count=0, span=0, gain=None, goal=None, probe=False, next=None, clock=None)


class _FullReading(NamedTuple):
    stamp: float
    stored: int
    deficit: int
    watts: float
    current: float

    @property
    def negative(self):
        return self.watts < 0 or self.current < 0


class ReadBudget:
    def __init__(self, mount=None):
        self.mount = mount
        self.decision = (0, BASE, "Measuring headroom")
        self.route = self.stamp = None
        self.next_raise = 0
        self._slow_lock = Lock()
        self._slow = (-inf, 0)
        self.charge = []
        self.full_window: list[_FullReading] = []
        self.competitors = {}
        self._snapshot = (0, self.decision, _status())

    def slow_read(self, now, duration=1):
        # Only delayed reads take a lock. Two lanes can report overlapping stalls.
        if duration < SLOW_READ:
            return
        with self._slow_lock:
            last, until = self._slow
            hold = 10 if duration >= 1 or now - last <= 10 else 2
            newest = max(last, now)
            self._slow = (newest, max(until, newest + hold))

    def current(self, now):
        expiry, target, reason = self.decision
        if now >= expiry:
            return min(BASE, target), "Waiting for fresh telemetry"
        _, until = self._slow
        if now < until:
            return min(BASE, target), "Slow NAS read"
        if self._snapshot[0] < until:
            return min(BASE, target), "Waiting for fresh telemetry"
        return target, reason

    def explain(self, now):
        """Read the last complete controller decision, separate from per-file limits."""
        observed, (expiry, target, reason), details = self._snapshot
        if not observed <= now < expiry:
            return dict(_status(), fresh=False, target=min(BASE, target), reason="Waiting for fresh telemetry",
                        release="Need current power and network samples.")
        result = dict(details, fresh=details["age"] is not None, target=target, reason=reason)
        elapsed = now - observed
        if result["age"] is not None:
            result["age"] += elapsed
        if result["next"] is not None:
            result["next"] = max(0, ceil(result["next"] - elapsed))
        last, until = self._slow
        if now < until:
            result.update(target=min(BASE, target), reason="Slow NAS read",
                          release=f"Allow {until - last:.0f} seconds without another slow block.",
                          next=ceil(until - now), clock="NAS review")
        elif observed < until:
            result.update(target=min(BASE, target), reason="Waiting for fresh telemetry",
                          release="Wait for a fresh link sample after the slow read.",
                          next=None, clock=None)
        return result

    def observe(self, sample, stage, now=None, wall=None, *, paths=None):
        now = monotonic() if now is None else now
        wall = time() if wall is None else wall
        target, _ = self.current(now)
        info = _status()
        physical = BASE
        try:
            evidence_expiry = inf
            routes = None
            if self.mount and paths is not None:
                routes, evidence_expiry = paths
                if now >= evidence_expiry:
                    routes = {}
            view = _path(sample, sample["bandwidth107"], self.mount, wall, routes)
            physical = _physical(view)
            stamp = view["ts"]
            # Wi-Fi rate adaptation does not change the interface identity.
            route = (view["route"], "wifi" if view.get("wireless") else view["speed"],
                     view.get("uncertain", False))
            if not _number(stamp) or not 0 <= wall - stamp < 6 or not route[0]:
                raise ValueError
            if (now >= self.decision[0] or self.route != route or self.stamp is None
                    or not 0 <= stamp - self.stamp < 6):
                target = min(target, BASE)
                self.next_raise = now + 4
                self.charge.clear()
                self.competitors.clear()
            if self._snapshot[2]["stage"] != stage or now < self._snapshot[0]:
                self.charge.clear()
            ceiling, reason, info["release"] = self._ceiling(sample, view, stage, wall, target, now, info)
        except (TypeError, ValueError, IndexError, KeyError, AttributeError, OverflowError):
            self.decision = (0, min(target, BASE, physical), "Missing telemetry")
            self._snapshot = (now, self.decision, _status())
            self.route = None
            self.full_window.clear()
            self.charge.clear()
            return
        if physical < ceiling or not physical:
            ceiling = physical
            reason = "Link capacity" if physical else "Waiting for link capacity"
            info.update(release="Awaiting spare network capacity.", probe=False)
        info["capacity"] = physical
        fresh = self.stamp != stamp
        self.route, self.stamp = route, stamp
        if ceiling < target:
            target = ceiling
            self.next_raise = now + 8
        elif fresh and now >= max(self.next_raise, self._slow[1]) and target < ceiling:
            target = min(ceiling, target + max(4, target // 2))
            self.next_raise = now + 4
        if target < ceiling and self.next_raise > now:
            info.update(next=ceil(self.next_raise - now), clock="Link review")
        expiry = now + 6 - (wall - stamp)
        if info["age"] is not None:
            # Battery freshness includes the 100-second boundary. Network expiry does not.
            expiry = min(expiry, nextafter(now + (100 - info["age"]), inf))
        if routes is not None and not view.get("uncertain"):
            expiry = min(expiry, evidence_expiry)
            medium = "Wi-Fi estimate" if view["wireless"] else "link rate"
            info["release"] += f' SMB on {view["route"]} · {medium}.'
        self.decision = (expiry, target, reason)
        self._snapshot = (now, self.decision, info)

    def _full_ac(self, p, info):
        """Distinguish an isolated near-zero sample from sustained battery draw."""
        rows = self.full_window
        stored, full, mv = (p.get(k) for k in ("actual", "full", "voltage"))
        watts, current, delta = p.get("net"), p.get("current"), p.get("change5")
        if not (info["level"] == 100 and p.get("fullCharge") is True
                and p.get("charging") is False and _number(delta) and delta == 0
                and type(stored) is int and type(full) is int and 0 < full < 1_000_000
                and full * .99 <= stored <= full and _number(mv) and 0 < mv < 100_000
                and _number(watts) and _number(current) and watts * current >= 0):
            rows.clear()
            return False
        # Both sensors must fit 0.3% of capacity per hour, capped at 250 mW.
        bound = min(.25, .003 * full * mv / 1_000_000)
        if max(abs(watts), abs(current) * mv / 1_000_000) > bound:
            rows.clear()
            return False
        r = _FullReading(info["stamp"], stored, full - stored, watts, current)
        if rows and r != rows[-1]:
            last = rows[-1]
            if not 0 < r.stamp - last.stamp <= 100 or stored < last.stored or r.deficit > last.deficit:
                rows.clear()
        if not rows or r != rows[-1]:
            rows.append(r)
            del rows[:-3]
        span = r.stamp - rows[0].stamp
        info.update(count=len(rows), span=span)
        if len(rows) < 3 or span < 90 or sum(x.negative for x in rows) > 1:
            return False
        info["gain"] = min(stored - rows[0].stored, rows[0].deficit - r.deficit)
        return True

    def _power_share(self, p, stage, wall, info):
        def hold(reason, release):
            self.charge.clear()
            self.full_window.clear()
            return 0, reason, release

        if type(stage) is not int or stage not in range(4):
            return hold("Unknown power stage", "Wait for the system power plan.")
        info["stage"] = stage
        stamp, watts, current = p.get("stamp"), p.get("net"), p.get("current")
        if not _number(stamp) or stamp < 0 or not 0 <= wall - stamp <= 100:
            return hold("Power reading unavailable", "Need a battery sample at most 100 seconds old.")
        info.update(stamp=stamp, age=wall-stamp)
        level = p.get("level")
        if _number(level) and 0 <= level <= 100:
            info["level"] = level
        if _number(watts):
            info["net"] = watts
        if p.get("ac") is not True:
            return hold("AC power unconfirmed", "Wait for external power.")
        if stage:
            self.full_window.clear()
        if stage == 3:
            return hold("Checkpoint protection", "Wait for the system power plan to ease.")
        # AC-only desktops can lack battery counters. A charging trial cannot.
        if (stage or level is not None or "net" in p or "current" in p) and not (
                _number(watts) and _number(current)):
            return hold("Power sensors incomplete", "Need both battery power and current.")
        if stage == 0:
            self.charge.clear()
            if self._full_ac(p, info):
                return 1, "Stable full charge on AC", "Stored charge is steady. Repeated draw restores protection."
            if self.full_window and self.full_window[-1].negative:
                if sum(r.negative for r in self.full_window) > 1:
                    return 0, "Repeated battery draw", "Wait for steady full charge on AC."
                return 0, "Checking full charge", "Need three stable battery readings over at least 90 seconds."
        if (watts or 0) < 0 or (current or 0) < 0:
            return hold("Battery losing charge", "Wait for positive power and current on AC.")
        if level is not None and (not power_evidence(p) or p["change5"] < 0):
            return hold("Unstable charge trend", "Wait for a steady or rising five-minute trend.")
        if stage == 0:
            return 1, "Adaptive link budget", "Following available capacity."
        if info["level"] is None or level < 40:
            return hold("Battery reserve", "Need a confirmed charge of at least 40%.")
        full, stored = p.get("full"), p.get("actual")
        if type(full) is int and type(stored) is int and 0 < stored <= full < 1_000_000:
            gap = full - stored
            info["goal"] = max(2, ceil(full / 1000))
        else:
            stored = gap = None
        # A displayed 100% can still hide a discharge. Require raw evidence and
        # only admit zero flow when the battery explicitly reports a full charge.
        active = p.get("charging") is True and watts > 0 and current > 0
        charging = active and watts >= 2
        plateau = (stage == 1 and level == 100 and p["change5"] == 0
                   and gap is not None and gap <= full * .05
                   and (active or (p.get("fullCharge") is True and watts == current == 0)))
        if not charging and not plateau:
            return hold("Weak charging", "Need active charging at +2 W or more and positive current.")
        reading = _Charge(stamp, level, watts, current, stored, gap, plateau, charging)
        if self.charge:
            prev = self.charge[-1]
            if stamp < prev.stamp or (stamp == prev.stamp and reading != prev):
                return hold("Conflicting battery samples", "Wait for consistent sensor timestamps.")
            if stamp - prev.stamp > 100 or (stored is None) != (prev.stored is None):
                self.charge.clear()
            elif level < prev.level or (stored is not None and prev.stored is not None and
                                        (stored < prev.stored or gap > prev.gap)):
                return hold("Stored charge fell", "Wait for fresh, nondeclining charge readings.")
        if not self.charge or self.charge[-1] != reading:
            self.charge = [x for x in self.charge[-11:] if stamp - x.stamp <= 300] + [reading]
        rows = self.charge
        span = stamp - rows[0].stamp
        info.update(count=len(rows), span=span)
        # A recalibration can change full and stored together. Require both
        # rising stored charge and a shrinking deficit, across distinct samples.
        if all(x.stored is not None for x in rows):
            info["gain"] = min(stored - rows[0].stored, rows[0].gap - gap)
        if stage == 1 and len(rows) >= 2:
            info["plateau"] = len(rows) >= 3 and span >= 90 and all(x.plateau for x in rows)
            lower = min(rows[-2].watts, watts)
            if lower >= 4:
                return (.5 * min(1, lower / 16), "Charging · reduced budget",
                        "Two readings at +4 W or more. Higher budgets require stronger charging.")
            if info["plateau"]:
                # This is an independent, capped trial, not a stored-gain probe.
                return 0, "Steady full charge on AC", "Stored charge remains steady."
        if not charging:
            return 0, "Checking full charge", "Need 3 steady full-charge readings over 90 seconds on AC."
        if (len(rows) >= 3 and span >= 90 and all(x.charging for x in rows)
                and info["gain"] is not None
                and info["gain"] >= info["goal"] and stored > rows[-2].stored > rows[0].stored
                and gap < rows[-2].gap < rows[0].gap):
            info["probe"] = True
            return .15, "Stored charge recovery", "Trial up to 12 MiB/s while stored charge keeps rising."
        if stage == 2 and span < 90:
            info.update(next=ceil(90 - span), clock="Trial window")
        rule = ("Two readings at +4 W or more" if stage == 1 else
                "Below goal, normal recovery needs 90 s of stable charge and two readings at +8 W")
        if stored is None:
            info.update(next=None, clock=None)
            return 0, "Capacity unavailable", rule + ". Trial needs raw stored and full capacity."
        return 0, "Checking charge gain", rule + ". Trial needs 3 readings over 90 s with continued gain."

    def _withdraw(self, info):
        self.charge.clear()
        info.update(count=0, span=0, gain=None, probe=False, plateau=False, next=None, clock=None)

    def _ceiling(self, s, v, stage, wall, target, now, info):
        fallback = BASE
        share, reason, release = self._power_share(s["power"], stage, wall, info)
        if v.get("uncertain"):
            self._withdraw(info)
            return min(BASE, target), "NAS path unconfirmed", "Need one fresh interface for the mounted share."
        if v["enabled"] is not True or v["mode"] != "Auto":
            self._withdraw(info)
            return fallback, "Automatic pacing off", "Automatic pacing requires Auto mode."
        if s.get("held") or s.get("responseHold122"):
            self._withdraw(info)
            return fallback, "Active workload hold", "Wait for the protected workload to finish."
        if (s.get("chargePlan") or {}).get("stale"):
            self.full_window.clear()
            self._withdraw(info)
            return fallback, "Power reading unavailable", "Wait for consistent power samples."
        if not share and not info.get("plateau"):
            return fallback, reason, release
        cost = (s.get("costs94") or {}).get("default") or {}
        if cost.get("expensive") or cost.get("constrained"):
            if info["probe"] or info.get("plateau"):
                self._withdraw(info)
            return fallback, "Restricted connection", "Wait for an unrestricted link."
        cpu, speed, rx, tx, ssh, external, active = (
            s["cpu"], v["speed"], v["rx"], v["tx"], v["ssh"], v["external"], v["active"]
        )
        if speed <= 0 or any(not _number(n) or n < 0
                             for n in (cpu, speed, rx, tx, ssh, external, active)):
            raise ValueError
        capacity = speed * 125000
        normal = min(256, capacity * .76 / MIB)
        limit = max(2, int(normal * share))
        if stage == 1 and not info["probe"]:
            # Cap the 8 MiB/s fallback and the plateau trial at the usual
            # half-share. Ordinary strong charging can still qualify for more.
            limit = max(limit, min(BASE, int(normal * .5)))
            if info.get("plateau") and limit < TRIAL:
                limit = max(limit, min(TRIAL, int(normal * .5)))
                reason = "Steady full charge on AC"
                release = "Up to 12 MiB/s while stored charge and AC power remain steady."
        if info["probe"]:
            limit = min(limit, TRIAL)
        if s["pressure"] != "Normal" or s["thermal"] != "Nominal" or cpu >= 75:
            if info["probe"] or info.get("plateau"):
                self._withdraw(info)
            why = ("Memory pressure" if s["pressure"] != "Normal" else
                   "Thermal pressure" if s["thermal"] != "Nominal" else "CPU demand")
            return min(fallback, limit, target), why, "Need normal memory, nominal thermals and CPU below 75%."
        if cpu > 60:
            adjusted = max(BASE, int(limit * (75 - cpu) / 15))
            if adjusted < limit:
                limit, reason, release = adjusted, "CPU demand", "Full CPU headroom returns at 60% load or less."

        # Yield on entry, then reserve room for sustained work. Brief quiet gaps
        # in bursty SSH sessions must not retrigger the entry penalty every tick.
        new_work = False
        for kind, busy in (("SSH", ssh > 32768), ("transfers", active or tx > 2 * MIB)):
            if busy:
                if now >= self.competitors.get(kind, -1):
                    new_work = True
                self.competitors[kind] = now + 8
            elif now >= self.competitors.get(kind, -1):
                self.competitors.pop(kind, None)
        if new_work:
            self.next_raise = max(self.next_raise, now + 4)
            info.update(next=ceil(self.next_raise - now), clock="Link review")
            return min(fallback, limit, target), "Other transfers first", "Wait for a fresh link sample after yielding."

        if self.competitors:
            protected = "SSH" in self.competitors
            shared = max(2, int(capacity * (.25 if protected else .40) / MIB))
            if shared < limit:
                limit = shared
                reason = "Sharing with SSH" if protected else "Sharing with transfers"
                if stage:
                    reason = "Charging · " + reason
                release = "Reserve bandwidth until other traffic is quiet for 8 seconds."
        if external > MIB:
            # External traffic may be arriving over another adapter. Leave extra reserve.
            spare = max(2, min(64, int((capacity * .60 - external) / MIB)))
            if spare < limit:
                limit, reason = spare, "Sharing with downloads"
                release = "Wait for spare download capacity."
        # Interface bytes include SMB read-ahead. Never subtract logical hash bytes.
        load = max(rx, tx) / capacity
        link = "Need link load below 65%." if self.competitors else "Need link load below 80%."
        if load >= .90:
            return min(limit, max(2, target // 2)), "Busy link", link
        if load >= (.75 if self.competitors else .80):
            return min(limit, max(2, int(target * .85))), "Sharing the link", link
        if self.competitors and load >= .65:
            return min(limit, target), "Reserving link headroom", link
        return limit, reason, release


class ReadWindow:
    """One file's measured service time, pace and active throughput."""

    def __init__(self, started):
        self.start = started
        self.amount = self.busy = self.credit = 0
        self.cap = self.previous = None
        self.history = ()

    def sample(self, now, stamp, amount, busy):
        self.amount += amount
        self.busy += busy
        elapsed = now - self.start
        if elapsed < 5:
            return
        if elapsed <= 10 and 0 < self.busy <= elapsed and self.amount > 0:
            # Storage capacity excludes deliberate waits. Forecasts must include them.
            if self.amount >= 8 * MIB:
                self.cap = max(2, int(.85 * self.amount / self.busy / MIB))
            if self.history and stamp <= self.history[-1][0]:
                self.history = ()
            self.history = self.history[-11:] + ((stamp, self.amount, elapsed),)
        else:
            self.cap = None
            self.history = ()
        self.start = now
        self.amount = self.busy = 0

    def delay(self, amount, busy, target):
        # Recover at most one block of timing jitter. Never bank a long stall or
        # borrow headroom from a prior rate after a power or congestion response.
        period = amount / (target * MIB)
        if target != self.previous or busy >= SLOW_READ:
            self.credit = 0
        self.previous = target
        wait = period - busy - self.credit
        self.credit = min(period, max(0, -wait)) if busy < SLOW_READ else 0
        return max(0, wait)
