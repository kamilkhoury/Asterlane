"""Local evidence, diagnostics and intervention review for Asterlane."""

import collections
import csv
import ipaddress
import json
import math
import os
import re
import statistics
import subprocess
import threading
import time

from asterlane_core.vm_observation import record as vm_record


def valid(v, lo=0, hi=math.inf):
    return type(v) in (int, float) and math.isfinite(v) and lo <= v <= hi


def age(t, stamp):
    return t - stamp if valid(stamp, 1, t) else None


def checks(s):
    t = s["ts"]
    rows = []

    def check(name, source, state, reason, stamp=None):
        rows.append([name, source, state, reason, age(t, t if stamp is None else stamp)])

    disk = s.get("storageCheck") or {}
    total, free = s["local"]
    if not valid(total, 1) or not valid(free, 0, total):
        check("Storage", "Home volume", "Conflict", "Invalid capacity")
    elif not disk or not valid(age(t, disk.get("at")), 0, 75):
        check(
            "Storage",
            "Home volume",
            "Pending" if not disk else "Stale",
            "APFS comparison unavailable",
            disk.get("at", 0),
        )
    else:
        ok = disk.get("match") and disk.get("total") == total
        diff = abs(disk["observed"] - disk["free"]) / 1048576
        check(
            "Storage",
            "APFS + disk usage",
            "Matched" if ok else "Conflict",
            f"{diff:.1f} MiB gap at paired read",
            disk["at"],
        )
    cpu = s.get("cpu")
    cores = [x for x in s.get("coresLive", []) if valid(x, 0, 100)]
    if not valid(cpu, 0, 100):
        check("CPU", "Mach ticks", "Pending" if cpu is None else "Conflict", "No valid interval")
    elif len(cores) == s.get("cores") and cores:
        gap = abs(cpu - statistics.mean(cores))
        check(
            "CPU",
            "Host + per-core ticks",
            "Matched" if gap <= 15 else "Conflict",
            f"{gap:.1f} pp difference",
        )
    else:
        check("CPU", "Mach ticks", "Single", "Per-core comparison unavailable")
    gpu = s.get("gpu")
    check(
        "GPU",
        "IOKit",
        "Single" if valid(gpu, 0, 100) else "Pending" if gpu is None else "Conflict",
        "Utilization range only",
    )
    ram = s.get("ram")
    ok = valid(ram, 1) and all(valid(s.get(k), 0, ram) for k in ("wired", "compressed"))
    check(
        "RAM",
        "vm_stat + sysctl",
        "Checked" if ok else "Pending" if not ram else "Conflict",
        "Component bounds against RAM",
    )
    b = s.get("power", {})
    stamp = b.get("stamp", 0)
    if not b or not valid(age(t, stamp), 0, 100):
        check("Battery", "IOKit", "Stale" if b else "Pending", "Awaiting fresh battery data", stamp)
    else:
        net = b.get("net")
        current = b.get("current")
        volts = b.get("voltage")
        if not valid(b.get("level"), 0, 100):
            check("Battery", "IOKit", "Conflict", "Charge outside bounds", stamp)
        elif valid(net, -500, 500) and valid(current, -50000, 50000) and valid(volts, 1, 30000):
            electric = current * volts / 1e6
            ok = abs(net - electric) <= max(5, 0.3 * max(abs(net), abs(electric)))
            check(
                "Battery",
                "Flow + current × voltage",
                "Matched" if ok else "Conflict",
                f"{net:+.1f} vs {electric:+.1f} W · sampling times vary",
                stamp,
            )
        else:
            check("Battery", "IOKit", "Single", "No paired current reading", stamp)
    radio = s.get("radio", {})
    stamp = radio.get("stamp", 0)
    group = radio.get("groups", {})
    names = group.get("lan", []) + group.get("wifi", [])
    if not valid(age(t, stamp), 0, 120):
        check(
            "Links",
            "Adapter inventory",
            "Stale" if stamp else "Pending",
            "Awaiting interfaces",
            stamp,
        )
    elif s.get("physicalRx") is None:
        check("Links", "Interface counters", "Pending", "No classified rate pair", stamp)
    else:
        ok = len(set(names)) == len(names) and all(
            abs(sum(s.get("links", {}).get(n, [0, 0])[i] for n in set(names)) - s["physical" + k])
            <= 1
            for i, k in enumerate(("Rx", "Tx"))
        )
        check(
            "Links",
            "Interface counters",
            "Checked" if ok else "Conflict",
            "Unique adapters and traffic totals",
            stamp,
        )
    return rows


def run(*args, timeout=4):
    return subprocess.check_output(
        args, timeout=timeout, stderr=subprocess.DEVNULL, env=dict(os.environ, LC_ALL="C")
    ).decode(errors="replace")


def default_route():
    text = run("/sbin/route", "-n", "get", "default", timeout=2)
    fields = dict(re.findall(r"(?m)^\s*(interface|gateway):\s*(\S+)", text))
    return fields["interface"], fields.get("gateway", "")


def local_router(route):
    name, host = route
    if not re.fullmatch(r"en\d+", name):
        return False
    try:
        ip = ipaddress.IPv4Address(host)
    except ValueError:
        return False
    return any(
        ip in ipaddress.ip_network(b) for b in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    )


def ping_stats(raw):
    m = re.search(r"(\d+) packets transmitted, (\d+) packets received", raw)
    if not m or not int(m[1]):
        raise ValueError()
    sent, received = map(int, m.groups())
    values = [float(x) for x in re.findall(r"time[=<]([\d.]+) ms", raw)]
    diffs = [abs(x - y) for x, y in zip(values, values[1:])]
    return dict(
        sent=sent,
        replies=received,
        loss=round(100 * (sent - received) / sent, 1),
        latency=round(statistics.mean(values), 2) if values else None,
        jitter=round(statistics.mean(diffs), 2) if diffs else None,
    )


def parse_net(raw):
    it = csv.reader(raw.splitlines())
    head = next(it)
    indices = [head.index(k) for k in ("bytes_in", "bytes_out", "re-tx")]
    result = {}
    for fields in it:
        if not fields:
            continue
        name, sep, pid = fields[0].rpartition(".")
        if not sep or not pid.isdecimal():
            continue
        try:
            values = tuple(int(fields[i]) for i in indices)
        except (ValueError, IndexError):
            continue
        if min(values) >= 0:
            result[int(pid)] = (name[:90], values)
    return result


def changes(old, new, dt):
    if not 0 < dt < 30:
        return []
    data = []
    for pid, (name, counters) in new.items():
        if pid not in old or old[pid][0] != name:
            continue
        delta = [a - b for a, b in zip(counters, old[pid][1])]
        if min(delta) < 0 or not any(delta):
            continue
        data.append([name, pid, *[round(x / dt, 1) for x in delta]])
    return sorted(data, key=lambda r: -(r[2] + r[3]))


class Network:
    def __init__(self, root, stop):
        self.off = root / "gateway-probes-off"
        self.stop = stop
        self.current = {}
        self.route = None
        self.probe = {}
        self.last = 0
        self.prev = {}
        self.events = collections.deque(maxlen=8)
        self.busy = False
        self.next_ping = 0
        self.generation = 0

    def toggle(self, on):
        if on:
            self.off.unlink(missing_ok=True)
        else:
            self.off.touch(mode=0o600)
        self.generation += 1
        self.next_ping = 0
        self.probe = {}

    def update_route(self, route, t):
        if route != self.route:
            if self.route is not None:
                a, b = self.route[0], route[0]
                self.events.appendleft(
                    [t, a, b, "Gateway changed" if a == b else "Interface changed"]
                )
            self.route = route
            self.generation += 1
            self.probe = {}
            self.next_ping = 0

    def measure(self, route, gen):
        try:
            p = subprocess.run(
                ["/sbin/ping", "-n", "-c", "4", "-W", "800", route[1]],
                capture_output=True,
                timeout=7,
                env=dict(os.environ, LC_ALL="C"),
            )
            result = ping_stats(p.stdout.decode(errors="replace"))
            if default_route() != route:
                return
            if gen == self.generation and not self.off.exists():
                self.probe = dict(result, at=int(time.time()), generation=gen)
        except Exception:
            pass
        finally:
            self.busy = False

    def refresh(self):
        t = int(time.time())
        err = []
        try:
            route = default_route()
        except Exception:
            route = None
            err.append("Route unavailable")
            if self.route and self.route[0] != "Unavailable":
                self.update_route(("Unavailable", ""), t)
        if route:
            self.update_route(route, t)
            if (
                not self.busy
                and not self.off.exists()
                and local_router(route)
                and time.monotonic() >= self.next_ping
            ):
                self.busy = True
                self.next_ping = time.monotonic() + 60
                threading.Thread(
                    target=self.measure, args=(route, self.generation), daemon=True
                ).start()
        try:
            rows = parse_net(
                run("/usr/bin/nettop", "-P", "-n", "-L", "1", "-J", "bytes_in,bytes_out,re-tx")
            )
            now = time.monotonic()
            dt = now - self.last
            delta = changes(self.prev, rows, dt)
            ready = bool(self.prev and rows and 0 < dt < 30)
            self.prev = rows
            self.last = now
        except Exception:
            err.append("Process counters unavailable")
            ready = False
            delta = []
            self.prev = {}
        self.current = dict(
            at=t,
            route=route[0] if route else None,
            eligible=bool(route and local_router(route)),
            events=list(self.events),
            apps=delta[:12],
            ready=ready,
            errors=err,
            retrans=round(sum(r[4] for r in delta), 1) if ready else None,
        )

    def view(self, t):
        result = self.current.copy()
        probe = self.probe
        enabled = not self.off.exists()
        if (
            enabled
            and result.get("route")
            and probe.get("generation") == self.generation
            and valid(age(t, probe.get("at")), 0, 90)
        ):
            result["probe"] = probe
        result["enabled"] = enabled
        if not valid(age(t, result.get("at")), 0, 18):
            result.update(
                apps=[],
                ready=False,
                retrans=None,
                route=None,
                errors=["Waiting for network counters"],
            )
            result.pop("probe", None)
        return result

    def loop(self):
        while not self.stop.is_set():
            try:
                self.refresh()
            except Exception:
                self.current = {}
            self.stop.wait(5)


def disk_health(info):
    smart = info.get("SMARTDeviceSpecificKeysMayVaryNotGuaranteed", {})
    return dict(
        status=info.get("SMARTStatus"),
        wear=smart.get("PERCENTAGE_USED"),
        errors=smart.get("MEDIA_ERRORS_0"),
        spare=smart.get("AVAILABLE_SPARE"),
        threshold=smart.get("AVAILABLE_SPARE_THRESHOLD"),
    )


def prognosis(days, field, target, sign, minimum):
    points = [(day, v[field]) for day, v in days if valid(v.get(field))]
    if len(points) < 7 or points[-1][0] - points[0][0] < 6:
        return None
    x, y = zip(*points)
    mx, my = statistics.mean(x), statistics.mean(y)
    slope = sum((u - mx) * (v - my) for u, v in points) / sum((u - mx) ** 2 for u in x)
    if slope * sign < minimum:
        return None
    fit = 1 - sum((v - my - slope * (u - mx)) ** 2 for u, v in points) / sum(
        (v - my) ** 2 for v in y
    )
    if fit < 0.8:
        return None
    days_left = (target - y[-1]) / slope
    if not 0 <= days_left <= 180:
        return None
    return round(days_left)


def audit_cost(s, dt, work_ms):
    bypid = {r[1]: r for r in s["jobs"]}
    root = os.getpid()
    ids = {root}
    parent = os.getppid()
    if parent in bypid and bypid[parent][10] == "Asterlane":
        ids.add(parent)
    while True:
        more = {pid for pid, r in bypid.items() if r[2] in ids} - ids
        if not more:
            break
        ids.update(more)
    jobs = [bypid[i] for i in ids if i in bypid]

    def total(i):
        v = [r[i] for r in jobs if len(r) > i and valid(r[i])]
        return round(sum(v), 3) if v else None

    # Process CPU is in one-core units. Keep missing counters out of the numerator.
    measured = [r[12] for r in jobs if len(r) > 12 and valid(r[12])]
    cpu = round(sum(measured), 3) if measured else None
    cores = s.get("cores")
    share = None
    if type(cores) is int and cores > 0 and valid(cpu, 0, 100 * cores):
        share = round(cpu / cores, 4)
    return dict(
        tasks=len(jobs),
        cpuTasks=len(measured),
        cpu=cpu,
        cpuHost=share,
        rss=total(5),
        watts=total(13),
        # Publication updates ms after the review journal has captured its sample.
        preReviewMs=work_ms,
        ms=work_ms,
        interval=round(dt, 2) if 0 < dt < 30 else None,
        write=total(8),
    )


def energy(jobs):
    rows = sorted(
        ([r[10], r[1], r[13]] for r in jobs if len(r) > 13 and valid(r[13])), key=lambda x: -x[2]
    )
    return dict(
        rows=rows[:10], total=round(sum(r[2] for r in rows), 4) if rows else None, n=len(rows)
    )


def baseline(history, frame):
    result = []
    for k, floor in [
        ("cpu", 10),
        ("gpu", 10),
        ("watts", 5),
        ("head", 1),
        ("rate", 3),
        ("traffic", 1),
    ]:
        vals = [x[k] for x in history if valid(x.get(k))]
        med = statistics.median(vals) if len(vals) >= 20 else None
        v = frame.get(k)
        outlier = False
        if med is not None and valid(v):
            mad = statistics.median(abs(x - med) for x in vals)
            outlier = (med - v if k in ("head", "rate") else v - med) > max(floor, 4.5 * mad)
        result.append([k, len(vals), med, v, outlier])
    return result


def verdict(frames, t):
    before = [f for f in frames if t - 30 <= f["t"] < t]
    after = [f for f in frames if t <= f["t"] <= t + 35]
    measures = {}
    for k in ("cpu", "gpu", "head", "watts", "rate", "wait", "cost"):

        def mean(group):
            vals = [f[k] for f in group if valid(f.get(k))]
            if len(vals) >= 3:
                return round(statistics.mean(vals), 2)

        a, b = mean(before), mean(after)
        if a != None and b != None:
            measures[k] = [a, b]
    reason = "Mixed or small change"
    if any(len(g) < 3 or g[-1]["t"] - g[0]["t"] < 15 for g in (before, after)):
        reason = "Insufficient coverage"
    elif len({(r["profile"], r["ac"], r["route"]) for r in before + after}) > 1:
        reason = "Conditions changed"
    elif any(len({tuple(r["controls"]) for r in group}) > 1 for group in (before, after)):
        reason = "Overlapping changes"
    elif not measures:
        reason = "No comparable readings"
    else:
        signs = set()
        for k, (a, b) in measures.items():
            scale = {
                "cpu": 5,
                "gpu": 5,
                "head": 0.5,
                "watts": 3,
                "rate": 2,
                "wait": 3,
                "cost": 100,
            }[k]
            if abs(b - a) >= scale:
                signs.add((b > a) == (k in ("head", "rate")))
        if signs == {True}:
            reason = "Favorable shift"
        if signs == {False}:
            reason = "Adverse shift"
    return dict(label=reason, pairs=measures)


class Review:
    def __init__(self, db):
        self.db = db
        self.request = 0
        self.mark = False
        self.pending = []
        db.execute("CREATE TABLE IF NOT EXISTS evidence53(t INTEGER PRIMARY KEY,frame TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS events53(t INTEGER PRIMARY KEY,reason TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS effect53(t INTEGER PRIMARY KEY,item TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS health53(day INTEGER PRIMARY KEY,item TEXT)")
        self.samples = collections.defaultdict(lambda: collections.deque(maxlen=360))
        self.last = {}
        self.recent = collections.deque(maxlen=60)
        self.prev = None
        self.high = set()
        self.lastPrune = 0
        self.events = []
        self.outcomes = []
        self.lastRoute = 0
        for t, raw in db.execute(
            "select t,frame from evidence53 order by t desc limit 4000"
        ).fetchall()[::-1]:
            self.learn(json.loads(raw))
        self.refresh()

    def refresh(self):
        self.events = self.db.execute(
            "select t,reason from events53 order by t desc limit 24"
        ).fetchall()
        self.outcomes = [
            json.loads(r)
            for (r,) in self.db.execute("select item from effect53 order by t desc limit 8")
        ]

    def learn(self, f):
        k = f["profile"]
        if f["t"] - self.last.get(k, -100) >= 10:
            self.samples[k].append(f)
            self.last[k] = f["t"]

    def health(self, s):
        t = s["ts"]
        day = t // 86400
        b = s["power"]
        d = s.get("storageCheck", {})
        if getattr(self, "healthAt", 0) > t - 60 and (
            getattr(self, "healthKey", None) == (b.get("healthAt"), d.get("at"))
        ):
            return self.healthState
        self.healthKey = b.get("healthAt"), d.get("at")
        drive = d.get("health", {}) if valid(age(t, d.get("at")), 0, 90) else {}
        m = re.search(r"([0-9]+)%", str(b.get("maximum")))
        cap = int(m[1]) if m and valid(age(t, b.get("healthAt")), 0, 680) else None
        state = {"capacity": cap, **drive}
        if drive or cap is not None:
            existing = self.db.execute("select item from health53 where day=?", (day,)).fetchone()
            saved = json.loads(existing[0]) if existing else {}
            saved.update({k: v for k, v in state.items() if v != None})
            self.db.execute("insert or replace into health53 values(?,?)", (day, json.dumps(saved)))
        days = [
            (i, json.loads(v))
            for i, v in self.db.execute(
                "select day,item from health53 where day>=? order by day", (day - 89,)
            )
        ]
        alerts = []
        if (drive.get("errors") or 0) > 0:
            alerts.append("Media errors recorded · check backups")
        if drive.get("status") == "Failing":
            alerts.append("SMART failure warning")
        if (drive.get("wear") or 0) >= 90:
            alerts.append("SSD wear threshold reached")
        if (
            drive.get("spare") != None
            and drive.get("threshold") != None
            and drive["spare"] < drive["threshold"]
        ):
            alerts.append("Spare below threshold")
        if cap != None and cap <= 80:
            alerts.append("Battery capacity at or below 80%")
        self.healthAt = t
        self.healthState = dict(
            state,
            days=len(days),
            alerts=alerts,
            at=t,
            wearDays=prognosis(days, "wear", 90, 1, 0.02) if drive.get("wear") != None else None,
            batteryDays=prognosis(days, "capacity", 80, -1, 0.02) if cap != None else None,
        )
        return self.healthState

    def update(self, s, network, cost):
        t = s["ts"]
        ctrl = s["control"]
        p = s["power"]
        c = s["continuity"]
        profile = s["profile"]
        conflicts = [k for k, _, v, *_ in s["checks"] if v in ("Conflict", "Stale")]
        active = sorted(ctrl["active"])
        stage = s["chargePlan"]["stage"]
        pause = not s["admission"]
        state = [len(active), stage, pause]
        busy = max((r for r in s["jobs"] if valid(r[12])), key=lambda r: r[12], default=None)
        frame = dict(
            t=t,
            profile=profile,
            cpu=s.get("cpu") if "CPU" not in conflicts else None,
            gpu=s.get("gpu") if "GPU" not in conflicts else None,
            watts=p.get("load") if "Battery" not in conflicts else None,
            head=round(c["head"] / 2**30, 2)
            if valid(c.get("head")) and "RAM" not in conflicts
            else None,
            rate=s.get("liveRate") if s.get("ai", {}).get("phase") == "Generating" else None,
            wait=s.get("wait"),
            traffic=round((s["physicalRx"] + s["physicalTx"]) / 1e6, 3)
            if valid(s.get("physicalRx")) and "Links" not in conflicts
            else None,
            controls=state,
            ac=p.get("ac"),
            route=network.get("route"),
            stage=c["stage"],
            thermal=s["thermal"],
            cost=cost.get("preReviewMs", cost["ms"]),
            top=busy[10][:64] if busy else None,
            topCpu=busy[12] if busy else None,
            issues=conflicts,
            latency=network.get("probe", {}).get("latency"),
        )
        # Preserve only the current reduced observation, never a previous VM sample.
        vm = vm_record(s.get("vm121"), t)
        if vm is not None:
            frame["vm121"] = vm
        if self.recent and (t - self.recent[-1]["t"] > 20 or t <= self.recent[-1]["t"]):
            self.recent.clear()
            self.pending.clear()
            self.prev = None
            self.high = set()
        self.recent.append(frame)
        self.samples[profile] = collections.deque(
            (r for r in self.samples[profile] if 0 < t - r["t"] <= 86400), maxlen=360
        )
        usual = baseline(self.samples[profile], frame)
        problems = {r["key"] for r in s["diagnosis"]["findings"] if r["level"] == "red"}
        if c["stage"] in ("Protect", "Emergency"):
            problems.add(c["stage"])
        if "Storage" in conflicts:
            problems.add("Storage check")
        if s["thermal"] in ("Serious", "Critical"):
            problems.add("Thermal pressure")
        trigger = sorted(problems - self.high)
        self.high = problems
        if network.get("events") and network["events"][0][0] > self.lastRoute:
            self.lastRoute, a, b, note = network["events"][0]
            trigger.append(note + " · " + a + " → " + b)
        if self.mark:
            trigger.append("Manual bookmark")
            self.request = t
            self.mark = False
        now = (active, stage, pause)
        if self.prev is not None and now != self.prev:
            changed = []
            if active != self.prev[0]:
                changed.append("Priority leases " + str(len(active)))
            if stage != self.prev[1]:
                changed.append("Power stage " + str(stage))
            if pause != self.prev[2]:
                changed.append("Queue held" if pause else "Queue released")
            for old in self.pending:
                old["overlap"] = True
            self.pending.append(dict(t=t, action=" · ".join(changed)))
        self.prev = now
        db = self.db
        refresh = False
        if t - self.lastPrune >= 300:
            for table, horizon in [
                ("events53", 86360),
                ("evidence53", 86400),
                ("effect53", 86400 * 7),
            ]:
                db.execute("delete from " + table + " where t<?", (t - horizon,))
            db.execute("delete from health53 where day<?", (t // 86400 - 89,))
            self.lastPrune = t
            refresh = True
        if t - getattr(self, "saved", 0) >= 5 or trigger:
            db.execute("insert or replace into evidence53 values(?,?)", (t, json.dumps(frame)))
            self.learn(frame)
            self.saved = t
        if trigger:
            db.execute("insert or replace into events53 values(?,?)", (t, " · ".join(trigger)))
            refresh = True
        for item in self.pending[:]:
            if t - item["t"] < 30:
                continue
            item.update(verdict(self.recent, item["t"]))
            if item.get("overlap"):
                item["label"] = "Overlapping changes"
            db.execute("insert or replace into effect53 values(?,?)", (item["t"], json.dumps(item)))
            self.pending.remove(item)
            refresh = True
        health = self.health(s)
        db.commit()
        if refresh:
            self.refresh()
        selected = (
            self.request
            if self.request in [i for i, _ in self.events]
            else self.events[0][0]
            if self.events
            else None
        )
        frames = (
            [
                json.loads(row)
                for (row,) in db.execute(
                    "select frame from evidence53 where t between ? and ? order by t",
                    (selected - 30, selected + 30),
                )
            ]
            if selected
            else []
        )
        return dict(
            network=network,
            baseline=usual,
            events=self.events,
            frames=frames,
            selected=selected,
            effects=self.outcomes,
            pending=len(self.pending),
            health=health,
            energy=energy(s["jobs"]),
            cost=cost,
            hot=sum(r["thermal"] in ("Critical", "Serious") for r in self.recent),
            samples=len(self.recent),
        )
