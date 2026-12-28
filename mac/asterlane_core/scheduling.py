"""Resource hysteresis and fair queue selection, independent of the collector."""

import collections

from .measurements import battery_level, record_flow, storage_pair


class ResourcePolicy:
    def __init__(self):
        self.since = {}
        self.powerSamples = collections.deque(maxlen=4)
        self.active = {}
        self.good = {}

    def reset_observations(self):
        """Drop timing evidence after sleep while keeping unresolved alerts."""
        self.since.clear()
        self.good.clear()
        self.powerSamples.clear()

    def update(self, s, reserve_bytes=None):
        t = s["ts"]
        b = s.get("power", {})
        fresh = record_flow(self.powerSamples, t, b)
        level = battery_level(t, b)
        discharge = (
            len(self.powerSamples) >= 2
            and all(x[1] < -1 for x in list(self.powerSamples)[-2:])
            and t - self.powerSamples[-2][0] < 190
        )
        charge = (
            len(self.powerSamples) >= 2
            and all(x[1] > 0 for x in list(self.powerSamples)[-2:])
            and t - self.powerSamples[-2][0] < 190
        )
        total, free = storage_pair(s.get("local"))
        reserve = reserve_bytes if reserve_bytes is not None else max(50e9, (total or 0) * 0.05)
        limits = s.get("limits124", {})
        tests = [
            (
                "Storage",
                free is not None and free < reserve,
                0,
                free is not None and free > reserve + 1e10,
                30,
            ),
            (
                "Memory",
                s.get("pressure") in ("Critical", "Elevated"),
                0 if s.get("pressure") == "Critical" else 15,
                s.get("pressure") == "Normal",
                60,
            ),
            (
                "Thermal",
                s.get("thermal") in ("Serious", "Critical"),
                0 if s.get("thermal") == "Critical" else 15,
                s.get("thermal") == "Nominal",
                60,
            ),
            (
                "Battery",
                level is not None and level <= limits.get("low", 20) and discharge,
                0 if level is not None and level <= limits.get("urgent", 10) else 30,
                level is not None
                and (
                    (level >= limits.get("low", 20) + 5 and charge)
                    or (level >= 95 and b.get("ac") and fresh and b["net"] >= 0)
                ),
                120,
            ),
        ]
        for key, hit, wait, ok, release in tests:
            if hit:
                self.since.setdefault(key, t)
                if t - self.since[key] >= wait:
                    self.active[key] = True
            else:
                self.since.pop(key, None)
            if ok and key in self.active:
                self.good.setdefault(key, t)
                if t - self.good[key] >= release:
                    self.active.pop(key)
                    self.good.pop(key)
            else:
                self.good.pop(key, None)
        flags = [k for k, *_ in tests if k in self.active]
        if (
            s.get("pressure", "Unknown") == "Unknown"
            or (b.get("level") is not None and level is None)
            or s.get("thermal", "Unknown") == "Unknown"
        ):
            flags.append("Telemetry")
        return flags


def pick(jobs, s, auto, pref, t):
    """Mark eligible jobs waiting and select one bounded unit of work."""
    ready = [
        j
        for j in jobs
        if j["state"] in ("Queued", "Running", "Waiting", "Retry") and j.get("retryAt", 0) <= t
    ]
    for j in ready:
        j["state"] = "Waiting"
    if auto and s.get("reserve120"):
        ready = [
            j
            for j in ready
            if j.get("served")
            or j["kind"] not in ("Verified copy", "Snapshot")
            or str(j.get("dest", "")).startswith("/Volumes/")
        ]
    level = s.get("chargePlan", {}).get("stage", 0)
    if level >= 3:
        ready = [
            j
            for j in ready
            if j["kind"] in ("Verified copy", "Snapshot", "SQLite backup") and j.get("served")
        ]
    if not ready:
        return None, 0
    if s.get("admission") is False or s.get("journalFailure"):
        return None, 0
    if auto and (s.get("flags") or t - s.get("ts", 0) > 15):
        return None, 0
    if auto and pref == "Balanced":
        pref = s.get("target", "Balanced")

    def score(j):
        age = t - j.get("served", j["since"])
        return (age > 900, j["pin"] > t, j["kind"] == pref, min(900, age) // 30, -j["since"])

    winner = max(ready, key=score)
    delay = 0.006 if winner["kind"] == "SHA-256" else 0.001
    if auto:
        delay *= max(
            16 if s.get("gpuJobs", {}).get("limited") else 10 if s.get("yielding") else 1,
            s.get("profileDelay", 1),
        )
    # SMB already blocks for network I/O. Skip a second idle wait on a healthy, clear queue.
    if (
        auto
        and winner["kind"] == "Verified copy"
        and len(ready) == 1
        and not level
        and str(winner.get("dest", "")).startswith("/Volumes/")
        and s.get("pressure") == "Normal"
        and s.get("thermal") == "Nominal"
        and s.get("power", {}).get("ac")
        and s.get("cpu", 100) is not None
        and s.get("cpu", 100) < 65
        and delay == 0.001
        and not s.get("wait")
        and s.get("profile") in ("Balanced", "Transfer")
        and s.get("admission")
    ):
        delay = 0
    return winner, delay + [0, 0.015, 0.08, 0.16][level]


def preview(jobs, sample, automatic, preference, now):
    """Rank currently eligible jobs on copies. No mutation or claimed start time."""
    candidates = [dict(j) for j in jobs if j["state"] in ("Queued", "Running", "Waiting", "Retry")]
    # Bound the cost for large queues. The scheduler still evaluates every job.
    if len(candidates) > 128:
        return {"count": len(candidates), "limited": True}
    waiting = [j for j in candidates if now - j.get("served", j["since"]) > 900]
    signatures = set()
    repeats = 0
    for job in candidates:
        if not job.get("path"):
            continue
        key = (job["kind"], job["path"], job.get("dest"))
        repeats += key in signatures
        signatures.add(key)
    order = []
    for _ in range(min(8, len(candidates))):
        winner, _ = pick(candidates, sample, automatic, preference, now)
        if winner is None:
            break
        order.append(winner["id"])
        candidates.remove(winner)
    return dict(count=len(candidates) + len(order), order=order, duplicates=repeats,
                waiting=len(waiting), deferred=len(candidates) if len(order) < 8 else None)
