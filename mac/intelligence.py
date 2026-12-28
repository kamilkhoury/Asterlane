"""Local measurements, bounded trials and battery history. No process signals."""

from collections import deque
from statistics import median
import json
import math

G = 2**30
from asterlane_core.measurements import RESOURCES124, resource124, contention124


def num(x):
    return type(x) in (float, int) and math.isfinite(x)


def extend_power(r, b):
    data = b.get("BatteryData") or {}
    life = data.get("LifetimeData") or {}
    r["life"] = {
        k: v
        for k, v in life.items()
        if num(v)
        and k
        in (
            "MaximumChargeCurrent",
            "MaximumDischargeCurrent",
            "MinimumPackVoltage",
            "MaximumPackVoltage",
            "MaximumTemperature",
            "MinimumTemperature",
            "TemperatureSamples",
            "TotalOperatingTime",
            "AverageTemperature",
        )
    }
    r["cells"] = [v for v in data.get("CellVoltage", []) if num(v) and 0 < v < 6000]
    for k in [
        "DesignCycleCount9C",
        "NominalChargeCapacity",
        "AvgTimeToEmpty",
        "AvgTimeToFull",
        "TimeRemaining",
    ]:
        x = b.get(k)
        if num(x) and 0 < x < 65535:
            r[k] = x


class Battery:
    def __init__(self, db):
        self.db = db
        self.last = None
        self.view = {}
        db.execute(
            "create table if not exists battery70(t integer primary key,level real,temp real,net real,load real,adapter real,ac integer,cycles integer,health text,full real)"
        )
        if (
            not db.execute("select 1 from battery70 limit 1").fetchone()
            and db.execute("select 1 from sqlite_master where name='sample'").fetchone()
        ):
            for t, raw in db.execute("select t,v from sample order by t"):
                b = json.loads(raw)
                if num(b.get("level")):
                    self.save(
                        t, {k: b.get(k) for k in ("level", "temp", "net", "load", "input", "ac")}
                    )
            db.commit()

    def save(self, t, b):
        self.db.execute(
            "insert or replace into battery70 values (?,?,?,?,?,?,?,?,?,?)",
            [int(t // 60) * 60]
            + [
                b.get(k)
                for k in (
                    "level",
                    "temp",
                    "net",
                    "load",
                    "input",
                    "ac",
                    "cycles",
                    "maximum",
                    "full",
                )
            ],
        )

    def update(self, s):
        t = s["ts"]
        b = s["power"]
        minute = t // 60
        if self.last == minute:
            return self.view
        db = self.db
        if num(b.get("level")) and num(b.get("stamp")) and 0 <= t - b["stamp"] <= 100:
            self.save(t, b)
        db.execute(
            "create table if not exists days70(day text primary key,lo real,hi real,peak real,draw real,n integer,cycles integer,health text,full real)"
        )
        db.execute(
            """insert or replace into days70 select date(t,'unixepoch','localtime'),min(level),max(level),max(temp),round(avg(case when load>=0 then load end),2),count(*),max(cycles),min(health),min(full) from battery70 where t>=? group by 1""",
            (0 if self.last is None else t - 172800,),
        )
        db.execute("delete from battery70 where t<?", (t - 31 * 86400,))
        db.commit()
        days = db.execute("select * from days70 order by day desc limit 3660").fetchall()
        recent = db.execute(
            "select t,level,temp,net,case when load>=0 then load end,adapter,ac from battery70 where t>=? order by t",
            (t - 86400,),
        ).fetchall()
        spans = []
        last = 0
        hours = 0
        incoming = outgoing = 0
        for ts, level, temp, net, load, adapter, ac in recent:
            if ac == None:
                last = 0
                continue
            if not spans or ts - last != 60 or spans[-1][2] != ac:
                spans.append([ts, ts, ac, level, level])
            else:
                spans[-1][1] = ts
                spans[-1][4] = level
                if num(net):
                    hours += 1
                    incoming += max(0, net) / 60
                    outgoing += max(0, -net) / 60
            last = ts
        self.view = dict(
            days=days,
            points=recent,
            known=sum(p[6] in (0, 1) for p in recent),
            invalid=db.execute(
                "select count(*) from battery70 where t>=? and load<0", (t - 86400,)
            ).fetchone()[0],
            sessions=spans[-20:][::-1],
            minutes=hours,
            inWh=round(incoming, 2),
            outWh=round(outgoing, 2),
        )
        self.last = minute
        return self.view


def assess(s):
    b = s.get("power") or {}
    c = s.get("continuity") or {}
    o = s.get("origin") or {}
    system = o.get("system") or {}
    jobs = s.get("jobs", [])
    g = (s.get("gpuJobs") or {}).get("scores", {})

    def top(fn):
        v, r = max(((fn(r) or 0, r) for r in jobs), default=(0, None), key=lambda x: x[0])
        if not r or v <= 0:
            return "No measured leader"
        item = o.get("rows", {}).get(r[1])
        kind = item[1] if item else r[10]
        return (
            str(r[0])[:65]
            + " · "
            + str(kind)[:42]
            + " #"
            + str(r[1])
            + (" · SSH" if item and item[2] != "Unconfirmed" else "")
        )

    rows = {}

    def add(key, x, unit, detail):
        resource = RESOURCES124.get(key)
        evidence = resource124(s, resource) if resource else {}
        # Only compare rates and utilization to their own calibrated watch value.
        # Reserve, inventory and safety readings have no synthetic pressure index.
        threshold = evidence.get("watch")
        value = evidence.get("value")
        score = None
        if (
            resource in ("cpu", "gpu", "disk", "network")
            and num(value)
            and num(threshold)
            and threshold > 0
            and num(x)
        ):
            score = round(value / threshold * 100, 1)
        if evidence.get("reason"):
            detail += " · " + str(evidence["reason"])[:180]
        rows[key] = [round(x, 2) if num(x) else None, unit, score, detail]

    add("CPU", s.get("cpu"), "%", top(lambda r: r[12] if len(r) > 12 and r[12] != None else r[4]))
    add("GPU", s.get("gpu"), "%", top(lambda r: g.get(str(r[1]), [0])[0]))
    ws = next((g.get(str(r[1]), [None])[0] for r in jobs if r[10] == "WindowServer"), None)
    add("Display", ws, "ms/s", "WindowServer · shared composition")
    mem = c.get("budget")
    add("Memory", mem / G if num(mem) else None, "GiB over reserve", top(lambda r: r[6]))
    d = s.get("local") or [None, None]
    free = d[1]
    add(
        "Storage",
        free / 1e9 if num(free) else None,
        "GB free",
        "Local volume · automatic deletion disabled",
    )
    io = [s.get(k) for k in ("read", "write")]
    add(
        "Disk I/O",
        sum(io) / 1e6 if all(map(num, io)) else None,
        "MB/s",
        top(lambda r: (r[7] or 0) + (r[8] or 0)),
    )
    traffic = system.get("traffic") or []
    lead = (traffic[0][0] + " · all interfaces") if traffic else "No process attribution"
    radio = s.get("radio") or {}
    rate = resource124(s, "network").get("value")
    add("Network", rate * 8 / 1e6 if num(rate) else None, "Mbps peak direction", lead)
    for name, k in [("Ethernet", "lan"), ("Wi-Fi", "wifi"), ("Bluetooth PAN", "bt")]:
        pair = [s.get(k + x) for x in ("Rx", "Tx")]
        add(
            name,
            max(pair) * 8 / 1e6 if all(map(num, pair)) else None,
            "Mbps peak direction",
            "Interface counters",
        )
    bt = radio.get("bt") or {}
    add(
        "Bluetooth",
        len(bt["devices"]) if isinstance(bt.get("devices"), list) else None,
        "connected",
        "Radio · " + str(bt.get("state", "unknown")),
    )
    fresh = num(b.get("stamp")) and 0 <= s["ts"] - b["stamp"] <= 100
    add("Battery", b.get("level") if fresh else None, "%", b.get("now") or "Charge reserve")
    add(
        "Power",
        b.get("net") if fresh else None,
        "W net",
        "Adapter deficit"
        if b.get("ac") and (b.get("net") or 0) < 0
        else "External power"
        if b.get("ac")
        else "Battery supply",
    )
    heat = s.get("thermal")
    add(
        "Thermal",
        {"Nominal": 0, "Fair": 1, "Serious": 2, "Critical": 3}.get(heat),
        "of 3",
        heat or "Unknown",
    )
    add(
        "Inference",
        s.get("wait"),
        "s waiting",
        (s.get("ai") or {}).get("phase") or "No measured request",
    )
    lost = c.get("lost") or []
    add("NAS", len(lost) if s.get("nas") != None else None, "missing", "Previously mounted shares")
    return rows


def eligible(j, t):
    return (
        j.get("kind") in ("Inventory", "Duplicates", "SHA-256")
        and j.get("state") in ("Running", "Waiting", "Queued")
        and j.get("pin", 0) <= t
        and "dest" not in j
    )


def _mounted_scan(s, path):
    for share in (s.get("share95") or {}).values():
        for mount in share.get("paths", ()):
            if mount.get("at") and -5 <= s["ts"] - mount["at"] <= 60:
                if path.startswith(mount["path"] + "/"):
                    return True
    return any(
        path.startswith("/Volumes/" + name + "/")
        for name in (s.get("nas") or {})
        if not (s.get("share95") or {}).get(name, {}).get("paths")
    )


class Loop:
    def __init__(self, db):
        self.db = db
        self.history = {}
        self.trial = None
        self.last = None
        self.cool = 0
        db.execute(
            "create table if not exists trials70(t integer primary key,resource text,action text,before real,after real,result text,context text,until integer)"
        )
        self.reload()

    def reload(self):
        self.events = self.db.execute("select * from trials70 order by t desc limit 100").fetchall()

    def finish(self, t, outcome):
        a = self.trial
        self.trial = None
        self.cool = t + 45
        avg = round(median(a["after"]), 2) if a["after"] else None
        wait = 90 if outcome == "Improved" else 1800 if outcome == "Ineffective" else 180
        self.db.execute(
            "insert or replace into trials70 values(?,?,?,?,?,?,?,?)",
            (t, a["key"], a["action"], a["base"], avg, outcome, a["context"], t + wait),
        )
        self.db.execute("delete from trials70 where t<(select max(t)-7776000 from trials70)")
        self.db.commit()
        self.reload()

    def step(self, s, queue, ack, draw):
        t = s["ts"]
        rows = assess(s)
        ctrl = s.get("control", {})
        gap = self.last != None and not 0 < t - self.last <= 12
        if getattr(self, "profile", s.get("profile")) != s.get("profile"):
            gap = True
        self.profile = s.get("profile")
        if gap:
            self.history = {}
        self.last = t
        context = (
            str(s.get("profile"))
            + " / "
            + str(s["power"].get("ac"))
            + " / "
            + str(s.get("focus", ""))[:40]
        )
        safe = bool(
            ctrl.get("enabled")
            and s.get("mode") == "Adaptive"
            and s.get("admission")
            and not s.get("journalFailure")
            and not s.get("held")
            and not ctrl.get("errors")
            and not s.get("flags")
            and not any(
                r[2] in ("Conflict", "Stale")
                for r in s.get("checks", [])
                if r[0] in ("RAM", "GPU", "CPU", "Battery")
            )
            and s.get("thermal") in ("Nominal", "Fair")
            and s.get("pressure") == "Normal"
        )
        cand = []
        for k, r in rows.items():
            hist = self.history.setdefault(k, deque(maxlen=6))
            resource = RESOURCES124.get(k)
            evidence = resource124(s, resource) if resource else {}
            if r[2] == None or not contention124(s, resource):
                hist.clear()
            else:
                hist.append((t, r[2]))
            sustained = (
                len(hist) >= 4
                and hist[-1][0] - hist[0][0] >= 6
                and all(x >= 100 for _, x in list(hist)[-4:])
            )
            status = (
                "Unavailable"
                if r[0] == None
                else "Sustained"
                if sustained
                else evidence.get("state", "measured").capitalize()
            )
            if k == "Bluetooth" and r[0] != None:
                status = "Inventory"
            r.append(status)
            if sustained:
                if k in ("Storage", "NAS", "Bluetooth", "Thermal", "Battery"):
                    r.append("Continuity safeguards · review")
                    continue
                scans = [
                    j
                    for j in queue
                    if eligible(j, t)
                    and (
                        k != "Network"
                        or _mounted_scan(s, j.get("path", ""))
                    )
                ]
                action = (
                    "Pace scan"
                    if scans and k not in ("Display", "GPU")
                    else "Limit redraws"
                    if draw.get("background") and k not in ("Network", "Disk I/O")
                    else None
                )
                if not safe or not action:
                    r.append("Protected · no safe trial")
                    continue
                prior = next(
                    (e for e in self.events if (e[1], e[2], e[6]) == (k, action, context)), None
                )
                if prior and prior[7] > t:
                    r.append("Cooldown · " + prior[5])
                    continue
                cand.append((r[2], k, action, scans[0]["id"] if scans else None))
                r.append("Eligible")
            else:
                r.append("Observe")
        a = self.trial
        if a:
            key = a["key"]
            metric = rows[key][2]
            scan = a["action"] == "Pace scan"
            valid = (
                any(j["id"] == a["job"] and eligible(j, t) for j in queue)
                if scan
                else draw.get("background")
            )
            observed = ack if scan else draw.get("ack")
            if gap or not safe or not valid or context != a["context"] or metric == None:
                self.finish(t, "Interrupted")
            elif t - a["start"] >= 8 and observed != a["start"]:
                self.finish(t, "Unconfirmed")
            elif observed == a["start"]:
                a["after"].append(metric)
                if metric > a["base"] * 1.25:
                    self.finish(t, "Ineffective")
                elif t - a["start"] >= 20:
                    outcome = (
                        "Unconfirmed"
                        if len(a["after"]) < 3
                        else "Improved"
                        if median(a["after"]) <= a["base"] * 0.9
                        else "Ineffective"
                    )
                    self.finish(t, outcome)
        elif cand and t >= self.cool:
            _, key, action, job = max(cand)
            self.trial = dict(
                start=t,
                key=key,
                action=action,
                base=median([x for _, x in list(self.history[key])[-4:]]),
                context=context,
                job=job,
                after=[],
            )
        a = self.trial
        if a:
            rows[a["key"]][-1] = a["action"] + " · checking"
        return dict(rows=rows, active=dict(a) if a else None, events=self.events[:12], safe=safe)
