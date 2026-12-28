"""Bounded host trends for new coordinated starts. No guest or job identity input."""

from collections import deque
from itertools import pairwise
from math import ceil
from statistics import median

from .measurements import current, numeric

GIB = 1 << 30
RAM_FLOOR = 2 * GIB
RAM_SOFT = 8 * GIB
FRESH = 7
HORIZON = 30


def _eta(rows, index, movement):
    """Seconds to exhaust a margin, only for sustained, still advancing trends."""
    duration = rows[-1][0] - rows[0][0]
    delta = rows[0][index] - rows[-1][index]
    if len(rows) < 5 or duration < 8 or delta < movement or rows[-1][index] <= 0:
        return None
    rates = [(a[index] - b[index]) / (b[0] - a[0]) for a, b in pairwise(rows)]
    if rates[-1] <= 0 or sum(r > 0 for r in rates) * 4 < len(rates) * 3:
        return None
    rate = min(delta / duration, median(rates))
    seconds = rows[-1][index] / rate
    return ceil(seconds) if seconds <= HORIZON else None


class Demand:
    def __init__(self):
        self.rows = deque(maxlen=HORIZON + 1)
        self._reset()

    def _reset(self):
        self.rows.clear()
        self.context = None
        self.previous = {}
        self.cap = 2
        self.recovery = None

    def sample(self, s, limits, automatic, now):
        stamp, cpu = s.get("ts"), s.get("cpu")
        memory = s.get("continuity") or {}
        budget = memory.get("budget")
        hard, soft = limits.get("hard"), limits.get("soft")
        context = (hard, soft, memory.get("guard"), s.get("ram"), automatic)
        valid = (
            current(now, stamp, FRESH)
            and numeric(cpu, 100) and numeric(budget)
            and numeric(hard, 100) and numeric(soft, 100) and 0 < soft < hard
            and not limits.get("conflict")
            and s.get("pressure") in ("Normal", "Elevated", "Critical")
            and not any(r[2] == "Conflict" and r[0] in ("CPU", "RAM")
                        for r in s.get("checks", []))
        )
        if not valid or context != self.context or (
            self.rows and not 0 < stamp - self.rows[-1][0] <= FRESH
        ):
            self._reset()
        result = dict(ts=stamp, automatic=automatic, samples=0, span=0, cap=2,
                      cpuLimit=hard, ramFloor=RAM_FLOOR, cpuEta=None, ramEta=None)
        if not valid:
            return dict(result, state="Unknown", reason="Fresh host readings unavailable")
        self.context = context
        self.rows.append((stamp, hard - cpu, budget - RAM_FLOOR))
        while stamp - self.rows[0][0] > HORIZON:
            self.rows.popleft()
        span = stamp - self.rows[0][0]
        cpu_eta, ram_eta = _eta(self.rows, 1, 4), _eta(self.rows, 2, GIB // 4)
        result.update(samples=len(self.rows), span=span, cpuEta=cpu_eta, ramEta=ram_eta)

        # Separate confirmations keep alternating CPU and RAM spikes from combining.
        risks = {}
        for name, eta, near in (("CPU", cpu_eta, cpu >= soft),
                                ("RAM", ram_eta, budget < RAM_SOFT)):
            if eta is not None:
                risks[name] = 0 if eta <= 12 and near else 1
        confirmed = {k: max(v, self.previous[k]) for k, v in risks.items() if k in self.previous}
        self.previous = risks
        target = min(confirmed.values(), default=2)
        if target > self.cap:
            if self.recovery is None:
                self.recovery = stamp
            if stamp - self.recovery >= 6:
                self.cap += 1
                self.recovery = None if self.cap == target else stamp
        else:
            self.cap = target
            self.recovery = None

        if cpu >= hard or budget < RAM_FLOOR:
            # The current host gate already has priority over any trend.
            state, reason = "Hold", "CPU at launch limit" if cpu >= hard else "RAM below launch floor"
        elif self.recovery is not None:
            state, reason = "Recovering", "Checking sustained improvement"
        elif confirmed:
            state = "Hold" if self.cap == 0 else "Watch"
            names = [k for k, v in confirmed.items() if v == target]
            reason = " + ".join(names) + " approaching launch limit"
        elif risks:
            state, reason = "Watch", "Awaiting a second trend reading"
        elif len(self.rows) < 5 or span < 8:
            state, reason = "Learning", "Collecting consecutive host readings"
        else:
            state, reason = "Clear", "No sustained approach to launch limits"
        return dict(result, state=state, reason=reason, cap=0 if state == "Hold" else self.cap)


def ceiling(health, now):
    """An expired projection cannot restrict a new start or relax any existing gate."""
    item = health.get("demand122")
    if (isinstance(item, dict) and item.get("automatic") is True
            and item.get("ts") == health.get("ts") and current(now, item.get("ts"), FRESH)
            and type(item.get("cap")) is int and item["cap"] in (0, 1)
            and item.get("state") in ("Watch", "Hold", "Recovering")):
        return item["cap"]
    return 2
