"""Observations, not authorization to terminate a task."""


def reserve_title(level, urgent, flow, current):
    """Report the latest flow separately from the percentage history in the details."""
    title = f"{'Urgent' if urgent else 'Low'} · {level:g}%"
    if flow is None or (current and flow * current < 0):
        return title + " · Flow unconfirmed"
    if flow == 0:
        return title + " · Balanced"
    return title + (" · Charging" if flow > 0 else " · Discharging")


def direction(b, t, prior):
    pct = b.get("level")
    stamp = b.get("stamp") or 0
    if pct is None or not 0 <= t - stamp <= 100:
        return dict(
            arrow="?", trend="Stale", now="No fresh reading", history="Awaiting battery data"
        )
    delta = b.get("change5")
    base = pct - delta if delta != None else None
    duration = "over 5 min"
    if delta is None and prior:
        base = prior[1]
        delta = pct - base
        duration = "since previous reading"
    trend = (
        "Rising"
        if delta and delta > 0
        else "Falling"
        if delta and delta < 0
        else "Steady"
        if delta == 0
        else "Collecting"
    )
    arrow = dict(Rising="↑", Falling="↓", Steady="→", Collecting="·")[trend]
    flow = b.get("net")
    ac = b.get("ac")
    charging = b.get("charging")
    mixed = (
        flow != None
        and abs(flow) > 3
        and (
            flow * (b.get("current") or 0) < 0 or charging and flow < 0 or ac == False and flow > 0
        )
    )
    now = (
        "Mixed readings"
        if mixed
        else "Full"
        if b.get("fullCharge")
        else "Discharging"
        if ac == False or flow != None and flow < -1
        else "Charging"
        if charging
        else "Plugged in, no charge"
        if ac
        else "Unknown"
    )
    history = f"{base:g}% → {pct:g}% {duration}" if delta != None else "Collecting trend"
    return dict(arrow=arrow, trend=trend, now=now, history=history)


class Watch:
    def __init__(self):
        self.key = None
        self.previous = None
        self.since = None
        self.was_busy = False
        self.client_busy = {}
        self.quiet = None
        self.last = None
        self.hot = {}

    def sample(self, s, meta):
        t = s["ts"]
        jobs = s["jobs"]
        gpu = s["gpuJobs"]
        scores = gpu.get("scores", {})
        clients = s["clients"]
        a = s["ai"]
        if not s.get("processScanValid", True) or clients is None:
            self.__init__()
            return dict(
                state="Unknown",
                why="Process scan unavailable."
                if not s.get("processScanValid", True)
                else "Client telemetry unavailable.",
                quiet=0,
                elapsed=0,
                ms=None,
                clients=None,
                hot={},
            )
        model = [r for r in jobs if r[0] == "Qwen · Local"]
        fresh = 0 <= t - (a.get("stamp") or 0) < 15
        key = tuple(
            (r[1], meta.get(r[1], ["", None])[1]) for r in sorted(model, key=lambda r: r[1])
        )
        reset = key != self.key or self.last is None or not 0 < t - self.last <= 16
        if reset:
            self.since = t
            self.quiet = None
            self.previous = None
        if self.last is None or not 0 < t - self.last <= 16:
            self.hot = {}
        dt = 0 if reset else t - self.last
        self.last = t
        self.key = key
        covered = bool(model and gpu.get("available")) and all(
            str(r[1]) in scores and r[1] in meta for r in model
        )
        measured = sum(scores.get(str(r[1]), [0])[0] for r in model)
        busy = measured > 20 or any((r[12] or 0) > 5 for r in model)
        marker = (a.get("task"), a.get("phase"), a.get("tokens"), a.get("generated"))
        advance = (
            fresh
            and self.previous != None
            and marker != self.previous
            and a.get("phase") in ("Reading prompt", "Starting", "Generating")
        )
        self.previous = marker
        moving = any(c["state"] == "Receiving" for c in clients or [])
        # Idle time before a new computation is not evidence of a stall.
        if advance or moving or (busy and not self.was_busy):
            self.since = t
        # A dip is not progress. Count busy intervals for the same observed client.
        peers = {(c.get("pid"), c.get("generation"), c.get("name")) for c in clients}
        increment = dt if busy and self.was_busy else 0
        self.client_busy = {
            key: (
                self.client_busy[key] + increment
                if key in self.client_busy and not (reset or advance or moving)
                else 0
            )
            for key in peers
        }
        active_seconds = max(self.client_busy.values(), default=0)
        self.was_busy = busy
        age = t - self.since
        if (
            reset
            or busy
            or moving
            or advance
            or clients != []
            or not model
            or not covered
            or any(r[12] == None for r in model)
        ):
            self.quiet = None
        elif self.quiet is None:
            self.quiet = t
        quiet = t - self.quiet if self.quiet != None else 0
        if not model:
            state = "Stopped" if not clients else "Other backend"
            why = "No managed Qwen process observed."
        elif all(r[3].startswith("T") for r in model):
            state = "Suspended"
            why = "Memory remains allocated."
        elif advance or moving:
            state = "Progress"
            why = "Task counters advanced." if advance else "Client bytes increased."
        elif active_seconds >= 90:
            state = "Review"
            why = f"{active_seconds}s of computation without observed client progress. Check the request."
        elif age < 12 and not reset and a.get("phase") != "Released":
            state = "Observing"
            why = "Measuring progress."
        elif busy:
            state = "Review" if age >= 90 else "Computing"
            why = f"{age}s without observed output or token progress. Long prompts can do this."
        elif clients:
            state = "Connected"
            why = "An open connection alone does not prove work is advancing."
        elif clients is None:
            state = "Unknown"
            why = "Client telemetry unavailable."
        elif not covered:
            state = "Observing"
            why = "Model GPU coverage incomplete. Idle eligibility unavailable."
        elif quiet >= 120:
            state = "Idle candidate"
            why = f"{quiet}s without observed clients or significant compute. Check scheduled work."
        elif fresh and a.get("phase") == "Released":
            state = "Slot released"
            why = "The request ended. Success is unconfirmed."
        else:
            state = "Observing"
            why = "No confirmed completion signal."
        current = {}
        for r in jobs:
            if r[1] not in meta:
                continue
            k = (r[1], meta[r[1]][1])
            if (r[12] or 0) >= 70 or scores.get(str(r[1]), [0])[0] >= 250:
                current[k] = self.hot.get(k, t)
        self.hot = current
        return dict(
            state=state,
            why=why,
            quiet=quiet,
            elapsed=age,
            ms=round(measured, 1) if covered else None,
            clients=sorted(set(x["name"] for x in clients)) if clients != None else None,
            hot={pid: t - start for (pid, birth), start in current.items() if t - start >= 120},
        )
