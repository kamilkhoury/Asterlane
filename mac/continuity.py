"""Local admission and incident journal. Does not signal external programs."""

import collections
import json
import os
import statistics
from asterlane_core.measurements import battery_level, storage_pair

G = 2**30
PROFILES = {
    "Balanced": (78, 1),
    "Inference": (70, 6),
    "Build": (75, 3),
    "Production": (68, 8),
    "Transfer": (88, 1),
    "Calls": (65, 8),
    "Battery": (68, 10),
    "Performance": (90, 1),
    "Cooling": (65, 12),
    "Unattended": (88, 1),
    "Recovery": (60, 12),
}


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w") as f:
        json.dump(data, f, separators=(",", ":"))
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def forecast(series, limit, minimum):
    """Fit 15s medians, require sustained movement and consistent slope."""
    if len(series) < 6 or series[-1][0] - series[0][0] < 75:
        return None
    bins = {}
    for t, v in series:
        bins.setdefault(int((series[-1][0] - t) // 15), []).append((t, v))
    pts = [
        (statistics.mean(a for a, b in x), statistics.median(b for a, b in x))
        for x in bins.values()
        if len(x) >= 2
    ]
    if len(pts) < 5:
        return None
    x, y = zip(*pts)
    mx = statistics.mean(x)
    my = statistics.mean(y)
    xx = sum((a - mx) ** 2 for a in x)
    yy = sum((b - my) ** 2 for b in y)
    if not xx or not yy:
        return None
    xy = sum((a - mx) * (b - my) for a, b in pts)
    slope = xy / xx
    fit = xy * xy / xx / yy
    if slope < minimum or fit < 0.75 or series[-1][1] >= limit:
        return None
    if series[-1][1] < my or series[-1][1] < y[-1] - 15 * slope:
        return None
    eta = (limit - series[-1][1]) / slope
    if eta > 86400:
        return None
    # The range reflects observed half-window slopes, never a confidence interval.
    estimates = []
    for a, b in ((0, len(x)//2), (len(x)//2, len(x)-1)):
        if x[b] <= x[a] or y[b] <= y[a]:
            break
        estimates.append((limit - series[-1][1]) * (x[b]-x[a]) / (y[b]-y[a]))
    interval = None
    if len(estimates) == 2 and max(estimates) <= 86400 and all(
            0 < b[0]-a[0] <= 15 for a,b in zip(series,series[1:])):
        interval = [round(min(eta, *estimates)), round(max(eta, *estimates))]
    return dict(
        bounds=interval,
        seconds=round(eta, 1), rate=round(slope, 3), fit=round(fit, 3), span=round(max(x) - min(x))
    )


def choose(s):
    focus = s.get("focus", "").lower()
    if s.get("pressure") == "Critical" or s.get("held"):
        return "Recovery"
    if s.get("thermal") in ("Serious", "Critical"):
        return "Cooling"
    b = s.get("power", {})
    if b.get("ac") == False or "Battery" in s.get("flags", []):
        return "Battery"
    for pattern, profile in [
        ("zoom teams facetime meet webex", "Calls"),
        ("resolve premiere blender logic finalcut final-cut compressor", "Production"),
        ("code xcode studio terminal iterm", "Build"),
        ("hermes ollama", "Inference"),
    ]:
        if any(word in focus.replace(" ", "") for word in pattern.split()):
            return profile
    if (
        s.get("ai", {}).get("phase") in ("Reading prompt", "Generating")
        and s["ts"] - (s["ai"].get("stamp") or 0) < 20
    ):
        return "Inference"
    if (s.get("rx", 0) + s.get("tx", 0)) > 30e6:
        return "Transfer"
    return "Balanced"


def categories(jobs):
    groups = collections.Counter()
    for r in jobs:
        n = r[0].lower()
        kind = next(
            (
                k
                for k, words in [
                    ("Inference", "llama qwen hermes ollama"),
                    ("Virtual machines", "virtual docker lima"),
                    ("Development", "node python xcode code swift clang"),
                    ("Media", "video audio render obs quicktime"),
                    ("Browser", "safari chrome firefox webkit"),
                ]
                if any(w in n for w in words.split())
            ),
            "Other",
        )
        groups[kind] += r[6] or 0
    return dict(groups.most_common())


class Continuity:
    def __init__(self, d, db):
        self.db = db
        self.path = d / "policy.json"
        self.hist = collections.deque(maxlen=320)
        self.pwr = collections.deque(maxlen=10)
        self.config = dict(profile="Auto", reserve=8, planned=4, disk=25, burst=20)
        self.current = "Balanced"
        self.pending = None
        self.since = 0
        self.recover = 0
        self.prev = None
        self.journal = []
        self.compare = None
        self.change = None
        self.effects = []
        self.lastAction = 0
        self.nas = {}
        self.lost = {}
        self.lastPower = None
        self.results = {}
        if self.path.exists():
            try:
                self.configure(self.path.read_text(), False)
            except Exception:
                pass
        db.execute(
            "create table if not exists transitions(t integer,stage text,reason text,metrics text)"
        )
        db.execute("create table if not exists outcomes(t integer,report text)")
        self.journal = [
            list(x[:3]) + [json.loads(x[3])]
            for x in db.execute("select * from transitions order by rowid desc limit 25")
        ]
        self.effects = [
            json.loads(x[0])
            for x in db.execute("select report from outcomes order by rowid desc limit 15")
        ]

    def configure(self, data, save=True):
        x = json.loads(data)
        if x.get("profile") not in ["Auto", *PROFILES]:
            raise ValueError()
        for k, a, b in [
            ("reserve", 1, 512),
            ("planned", 0, 2048),
            ("disk", 1, 5000),
            ("burst", 5, 300),
        ]:
            if type(x.get(k)) != int or not a <= x[k] <= b:
                raise ValueError()
        new = {k: x[k] for k in self.config}
        if save:
            write_json(self.path, new)
        self.config = new

    def _mounts(self, s):
        # A failed capacity read is not a detach. Keep both the resolved and
        # original identities so a transient DNS failure does not raise a loss.
        shares = s.get("share95") or {}
        now = {}
        for name in set(s.get("nas") or {}) | set(shares):
            row = shares.get(name, {})
            keys = {row.get("identity") or name}
            keys.update(p["origin"] for p in row.get("paths", ()) if p.get("origin"))
            now[frozenset(keys)] = name
        present = set().union(*now)
        self.lost.update(self.nas)
        self.lost = {k: v for k, v in self.lost.items() if k.isdisjoint(present)}
        self.nas = now

    def evaluate(self, s):
        t = s["ts"]
        cfg = self.config
        ram = s.get("ram")
        b = s.get("power", {})
        p = s.get("pressure")
        disk = storage_pair(s.get("local"))[1]
        thermal = s.get("thermal")
        automatic = choose(s)
        target = automatic if cfg["profile"] == "Auto" else cfg["profile"]
        if self.pending != target:
            self.pending = target
            self.since = t
        if (
            not self.prev
            or target in ("Cooling", "Recovery")
            or t - self.since >= 10
            or cfg["profile"] != "Auto"
        ):
            self.current = target
        profile = self.current
        threshold, delay = PROFILES[profile]
        if self.hist and t - self.hist[-1][0] > 20:
            self.hist.clear()
            self.change = None
        used = (
            ram - s["available"]
            if ram and s.get("available") is not None
            else sum(s[k] for k in ("anonymous", "wired", "compressed"))
            if all(s.get(k) != None for k in ("anonymous", "wired", "compressed"))
            else None
        )
        head = max(0, ram - used) if ram and used != None else None
        guard = min(cfg["reserve"] * G, ram * 0.35) if ram else 0
        snap = dict(
            cpu=s.get("cpu"),
            gpu=s.get("gpu"),
            pressure=p,
            head=head,
            disk=disk,
            swap=s.get("swapOut"),
            thermal=thermal,
            charge=battery_level(t, b),
            rate=s.get("liveRate"),
            wait=s.get("wait"),
            active=len(s.get("control", {}).get("active", [])),
        )
        self.hist.append((t, snap))
        while self.hist and t - self.hist[0][0] > 600:
            self.hist.popleft()
        mem = (
            forecast([(a, -x["head"]) for a, x in self.hist if x["head"] is not None], -guard, 2**20)
            if head is not None else None
        )
        storage = (
            forecast(
                [(a, -x["disk"]) for a, x in self.hist if x["disk"] is not None],
                -cfg["disk"] * 1e9,
                1e6,
            )
            if disk is not None
            else None
        )
        stamp = b.get("stamp") or 0
        if snap["charge"] is not None and (not self.pwr or self.pwr[-1][0] != stamp):
            if self.pwr and (not 0 < stamp - self.pwr[-1][0] <= 160 or b.get("ac") != self.lastPower):
                self.pwr.clear()
            self.pwr.append((stamp, b["level"]))
            self.lastPower = b.get("ac")
        urgent = (s.get("limits124") or {}).get("urgent", 10)
        runway = None
        bounds = None
        if snap["charge"] is not None and len(self.pwr) >= 3:
            span = stamp - self.pwr[0][0]
            loss = self.pwr[0][1] - b["level"]
            if (
                span >= 120
                and loss >= 2
                and b["level"] > urgent
                and all(y[1] <= x[1] for x, y in zip(self.pwr, list(self.pwr)[1:]))
            ):
                runway = round((b["level"] - urgent) * span / loss)
                # Charge reports resolve to whole points. Bound total loss by one point.
                points = b["level"] - urgent
                bounds = [round(max(0, points - .5) * span / (loss+1)),
                          round((points + .5) * span / (loss-1))]
        if s.get("nasStamp") and -5 <= t - s["nasStamp"] <= 90:
            self._mounts(s)
        emergency = []
        warn = []
        watch = []
        if p == "Critical":
            emergency.append("Critical memory pressure")
        if thermal == "Critical":
            emergency.append("Critical thermal pressure")
        if disk is not None and disk < min(5e9, cfg["disk"] * 5e8):
            emergency.append("Emergency disk reserve")
        if s.get("diagnosis", {}).get("states", {}).get("battery") == "red":
            emergency.append("Urgent battery")
        if p == "Elevated":
            warn.append("Elevated memory pressure")
        if thermal == "Serious":
            warn.append("Serious thermal pressure")
        if not s.get("portable") and (
            p not in ("Normal", "Elevated", "Critical")
            or thermal in (None, "Unknown")
            or head is None
        ):
            warn.append("Waiting for telemetry")
        if disk is None:
            warn.append("Waiting for valid disk capacity")
        elif disk < cfg["disk"] * 1e9:
            warn.append("Disk reserve reached")
        if head != None and head < guard:
            warn.append("RAM reserve reached")
        if (s.get("swapOut") or 0) > cfg["burst"] * 1e6:
            watch.append("Rapid swap out")
        if len(self.hist) >= 5 and all(
            (x["swap"] or 0) > cfg["burst"] * 1e6 for _, x in list(self.hist)[-5:]
        ):
            warn.append("Sustained swap out")
        if "Battery" in s.get("flags", []):
            warn.append("Battery reserve")
        for name, f in [("RAM", mem), ("Disk", storage)]:
            if f and f["seconds"] <= 900:
                (warn if f["seconds"] < 180 else watch).append(name + " reserve approaching")
        if runway and runway <= 900:
            watch.append(f"Battery near {urgent}%")
        if self.lost:
            watch.append("Previously mounted storage missing")
        if s.get("wait", 0) and s["wait"] >= 30:
            watch.append("Inference client waiting")
        if emergency or warn:
            self.recover = t + 60
        stage = (
            "Emergency"
            if emergency
            else "Protect"
            if warn
            else "Recovery"
            if t < self.recover
            else "Caution"
            if watch
            else "Busy"
            if (s.get("cpu") or 0) >= threshold or (s.get("gpu") or 0) >= 90
            else "Ready"
        )
        block = stage in ("Protect", "Emergency", "Recovery")
        reasons = emergency + warn + watch or (
            ["Waiting for 60 seconds of stability"] if block else []
        )
        if self.prev != stage:
            row = [t, stage, " · ".join(reasons) or profile, snap]
            self.journal.insert(0, row)
            self.journal = self.journal[:25]
            self.db.execute("insert into transitions values(?,?,?,?)", (*row[:3], json.dumps(snap)))
            self.db.execute(
                "delete from transitions where rowid<=(select max(rowid)-500 from transitions)"
            )
            self.prev = stage
        s["admission"] = not block
        s["profile"] = profile
        s["profileDelay"] = delay
        s["cpuLimit"] = threshold
        self.results = dict(
            stage=stage,
            block=block,
            profile=profile,
            automatic=automatic,
            config=cfg,
            profiles=list(PROFILES),
            threshold=threshold,
            delay=delay,
            reason=reasons,
            head=head,
            guard=guard,
            used=used,
            budget=max(0, head - guard) if head != None else None,
            mem=mem,
            storage=storage,
            battery=runway, batteryBounds=bounds, urgentLevel=urgent,
            lost=sorted(self.lost.values()),
            journal=self.journal,
            effects=self.effects,
            groups=categories(s["jobs"]),
            recovery=max(0, self.recover - t) if stage == "Recovery" else 0,
        )
        return self.results

    def observe(self, s):
        t = s["ts"]
        active = len(s["control"]["active"])
        snap = self.hist[-1][1]
        snap["active"] = active
        snap["rate"] = s.get("liveRate")
        snap["wait"] = s.get("wait")
        if active and not self.lastAction and not self.change:
            self.change = t
        self.lastAction = active
        if self.change and t - self.change >= 30:

            def summary(a):
                def mean(k):
                    v = [x[k] for x in a if x[k] != None]
                    return round(statistics.mean(v), 2) if v else None

                return dict(
                    n=len(a),
                    **{k: mean(k) for k in ("cpu", "gpu", "head", "rate", "wait", "active")},
                )

            row = [
                self.change,
                summary([x for at, x in self.hist if self.change - 30 <= at < self.change]),
                summary([x for at, x in self.hist if self.change <= at <= t]),
            ]
            self.effects.insert(0, row)
            del self.effects[15:]
            self.db.execute("insert into outcomes values(?,?)", (t, json.dumps(row)))
            self.change = None
            self.db.execute(
                "delete from outcomes where rowid<=(select max(rowid)-200 from outcomes)"
            )
