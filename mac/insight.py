"""Host observations. No packet contents, remote probes or network identifiers in history."""

import os
import re
import time
import subprocess
import json
import sys
import statistics
import math
import collections
import threading
from pathlib import Path
import devices as device_inventory
from asterlane_core.measurements import (
    WeakSignal,
    battery_level,
    current,
    numeric,
    record_flow,
    storage_pair,
)
from intelligence import resource124, contention124


def read(*args):
    return subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=10).decode(
        errors="replace"
    )


def label(n):
    return next(
        (
            l
            for prefix, l in [
                ("utun", "Tunnel"),
                ("tun", "Tunnel"),
                ("wg", "WireGuard"),
                ("bridge", "Bridge"),
                ("awdl", "Peer wireless"),
                ("llw", "Low latency Wi-Fi"),
                ("pdp", "Cellular"),
                ("wlan", "Wi-Fi"),
                ("wl", "Wi-Fi"),
                ("eth", "Ethernet"),
                ("en", "Network"),
                ("bt", "Bluetooth"),
                ("veth", "Virtual"),
                ("lo", "Loopback"),
            ]
            if n.lower().startswith(prefix)
        ),
        "Other",
    )


def bluetooth():
    if sys.platform == "darwin":
        x = json.loads(read("/usr/sbin/system_profiler", "SPBluetoothDataType", "-json"))[
            "SPBluetoothDataType"
        ][0]
        state = x["controller_properties"]["controller_state"].split("_")[-1]
        devices = []
        for obj in x.get("device_connected", []):
            for v in obj.values():
                rssi = v.get("device_rssi")
                if not re.fullmatch(r"-[0-9]{1,3}", str(rssi)):
                    rssi = None
                levels = [
                    str(v[k])
                    for k in v
                    if "battery" in k.lower() and re.fullmatch(r"\d+%?", str(v[k]))
                ]
                devices.append([rssi, levels])
        return dict(state=state, devices=devices, inventory=device_inventory.mac_bluetooth(x))
    if sys.platform.startswith("linux"):
        state = read("bluetoothctl", "show")
        connected = read("bluetoothctl", "devices", "Connected")
        return dict(
            state="on" if "Powered: yes" in state else "unknown",
            devices=[[None, []] for x in connected.splitlines() if x.startswith("Device ")],
        )
    if sys.platform == "win32":
        n = int(
            read(
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                '@(Get-NetAdapter -IncludeHidden | Where-Object {$_.InterfaceDescription -match "Bluetooth"}).Count',
            ).strip()
        )
        return dict(state="PAN adapter present" if n else "Unknown", devices=None)


def transport(name, kind, wifi):
    # Exclude overlays even when a vendor name contains the word Ethernet.
    n = name.casefold()
    k = kind.casefold()
    if n.startswith(
        (
            "utun",
            "tun",
            "tap",
            "lo",
            "veth",
            "vethernet",
            "bridge",
            "awdl",
            "llw",
            "wg",
            "vmnet",
            "vbox",
            "docker",
            "br-",
        )
    ) or re.search(r"virtual|bridge|tunnel|bluetooth|vpn", k):
        return
    if (
        name == wifi
        or re.search(r"wi[- ]?fi|wireless|802\.11", k)
        or n.startswith(("wl", "wi-fi", "wifi"))
    ):
        return "wifi"
    if re.search("ethernet|base-t|usb lan", k) or n.startswith(
        ("eth", "ethernet", "enp", "eno", "ens", "enx")
    ):
        return "lan"


def network_summary(s):
    r = s.get("radio", {})
    wifi = (r.get("wifi") or {}).get("name")
    links = s.get("links", {})
    groups = {"lan": [], "wifi": []}
    for n, (kind, state, speed) in r.get("adapters", {}).items():
        family = transport(n, kind, wifi)
        if (
            not family
            and re.fullmatch(r"en[0-9]+", n)
            and speed
            and not re.search("bridge|virtual|bluetooth|thunderbolt|tunnel", kind, re.I)
        ):
            family = "lan"
        if re.search(r"bluetooth.*pan|personal area network", kind, re.I) or re.fullmatch(
            r"bnep[0-9]+", n
        ):
            family = "bt"
        if family:
            groups.setdefault(family, []).append(n)
    r["groups"] = groups
    for group, names in groups.items():
        names.sort(
            key=lambda n: (
                n != r.get("route"),
                r["adapters"][n][1] not in ("active", "up"),
                -sum(links.get(n, [0, 0])),
                n,
            )
        )
    if not r.get("stamp") or s["ts"] - r["stamp"] > 120:
        return
    for group, names in list(groups.items()) + [("physical", groups["lan"] + groups["wifi"])]:
        if not names or any(
            n not in links and r["adapters"][n][1] not in ("inactive", "down") for n in names
        ):
            continue
        measured = [links[n] for n in names if n in links]
        if measured:
            for i, axis in enumerate(["Rx", "Tx"]):
                s[group + axis] = round(sum(x[i] for x in measured))
    if s.get("portable") and "physicalRx" in s:
        s.update(rx=s["physicalRx"], tx=s["physicalTx"])


class Radios:
    def __init__(self):
        self.current = {}
        self.wifi = {}
        self.prev = {}

    def refresh(self):
        out = dict(stamp=int(time.time()), adapters={}, route=None, neighbors=None, bt=None)
        try:
            if sys.platform == "darwin":
                try:
                    out["route"] = re.search(
                        r"interface: (\S+)", read("/sbin/route", "-n", "get", "default")
                    )[1]
                except Exception:
                    pass
                ports = dict(
                    (n, l)
                    for l, n in re.findall(
                        r"Hardware Port: (.+)\nDevice: (\S+)",
                        read("/usr/sbin/networksetup", "-listallhardwareports"),
                    )
                )
                for iface in re.split(r"\n(?=\w+: flags)", read("/sbin/ifconfig", "-a")):
                    n = iface.split(":")[0]
                    status = re.search(r"status: (\S+)", iface)
                    speed = re.search(r"(\d+)(g?)base", iface, re.I)
                    if not re.fullmatch(r"[\w.-]+", n) or n.startswith("lo"):
                        continue
                    kind = ports.get(n, label(n))
                    state = status[1] if status else ("up" if "UP," in iface else "down")
                    out["adapters"][n] = [
                        kind,
                        state,
                        int(speed[1]) * (1000 if speed[2] else 1) if speed else None,
                    ]
                # Map.view supplies the IPv4 count from the same observation as the network map.
            elif sys.platform.startswith("linux"):
                out["route"] = next(
                    (
                        l.split()[0]
                        for l in Path("/proc/net/route").read_text().splitlines()[1:]
                        if l.split()[1] == "00000000"
                    ),
                    None,
                )
                out["neighbors"] = sum(
                    1
                    for l in Path("/proc/net/arp").read_text().splitlines()[1:]
                    if l.split()[2] == "0x2"
                )
            elif sys.platform == "win32":
                out["neighbors"] = len(
                    re.findall(
                        r"\d+\.\d+\.\d+\.\d+\s+(?:[\da-fA-F]{2}-){5}[\da-fA-F]{2}\s+dynamic",
                        read("arp", "-a"),
                    )
                )
                out["route"] = read(
                    "powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    "(Get-NetRoute -DestinationPrefix 0.0.0.0/0 | Sort-Object RouteMetric | Select-Object -First 1).InterfaceAlias",
                ).strip()
        except Exception:
            pass
        try:
            out["bt"] = bluetooth()
        except Exception:
            pass
        self.current = dict(out, devices=self.current.get("devices"))
        try:
            self.current = dict(out, devices=device_inventory.local(out["bt"]))
        except Exception:
            self.current = dict(out, devices=dict(issues=["Inventory unavailable"]))

    def start(self):
        def monitor():
            while True:
                self.refresh()
                time.sleep(45)

        threading.Thread(target=monitor, daemon=True).start()

    def sockets(self, t, meta, port):
        from origin import socket_report

        # A suppressed report or incomplete client row breaks wait continuity.
        previous, self.prev = self.prev, {}
        try:
            raw = socket_report(read("/usr/sbin/netstat", "-anv", "-p", "tcp"))
        except (OSError, subprocess.SubprocessError, ValueError):
            return None
        fresh = {}
        report = []
        endpoints = (f"127.0.0.1.{port}", f"::1.{port}")
        for line in raw.splitlines():
            x = line.split()
            if len(x) < 5 or x[4] not in endpoints:
                continue
            if len(x) < 6:
                return None
            if x[5] != "ESTABLISHED":
                continue
            if len(x) < 15:
                return None
            try:
                pid = int(x[10].rsplit(":", 1)[-1])
                rx = int(x[6])
                tx = int(x[7])
            except ValueError:
                return None
            if pid <= 0 or rx < 0 or tx < 0:
                return None
            path = meta.get(pid, [""])[0]
            name = (
                "Hermes"
                if "Hermes Agent.app/" in path or "/Hermes-Agent/" in path
                else "VM / Lima"
                if path.endswith("/limactl")
                else "Other local client"
            )
            key = (pid, x[3], x[13])
            old = previous.get(key)
            since = old[0] if old and rx == old[1] and tx >= old[2] else t
            fresh[key] = (since, rx, tx)
            state = (
                "Receiving"
                if old and rx > old[1]
                else "No reply yet"
                if tx >= 512 and rx == 0
                else "Quiet"
            )
            report.append(
                dict(name=name, pid=pid, generation=x[13], state=state, rx=rx, tx=tx, seconds=t - since)
            )
        self.prev = fresh
        return report


class Speeds:
    def __init__(self, path, db):
        self.path = path
        self.db = db
        self.workers = {}
        self.latest = None
        self.tail = None
        self.phase_event = None
        self.built = {}
        self.series = []
        self.dirty = True
        db.execute(
            "create table if not exists throughput(src text, pos integer, model text, kind text, rate real, tokens integer, duration real, clock text, seen integer, primary key(src,pos))"
        )
        self.offset = 0
        self.src = None

    def activity(self, t):
        """Historical lines describe the log. Only observed appends establish activity."""
        if not self.path.is_file():
            self.tail = self.phase_event = None
            return {}
        with self.path.open("rb") as f:
            stat = os.fstat(f.fileno())
            src = str(stat.st_ino) + "-" + str(getattr(stat, "st_birthtime", 0))
            start = max(0, stat.st_size - 65536)
            f.seek(start)
            data = f.read(stat.st_size - start)
        data = data[: data.rfind(b"\n") + 1]
        end = start + len(data)
        prior = self.tail
        if prior:
            pos = prior[1] - start
            if (
                prior[0] != src
                or pos < len(prior[3])
                or pos > len(data)
                or data[pos - len(prior[3]) : pos] != prior[3]
            ):
                prior = self.phase_event = None
        self.tail = (src, end, t, data[-64:])
        r = dict(logUpdated=int(stat.st_mtime), stamp=0)
        r["cancels"] = data.count(b"cancel task,")
        for raw in reversed(data.splitlines(keepends=True)):
            end -= len(raw)
            line = raw.decode(errors="ignore")
            task = re.search(r"task (\d+) \|", line)
            if task and "phase" not in r:
                if "stop processing" in line:
                    r["phase"] = "Released"
                elif "n_gen =" in line:
                    r["phase"] = "Generating"
                elif "prompt processing" in line:
                    r["phase"] = "Reading prompt"
                elif "launch_slot_" in line:
                    r["phase"] = "Starting"
                if "phase" in r:
                    r["task"] = task[1]
                    r["event"] = f"{src}:{end}"
                    if prior and 0 <= t - prior[2] < 15 and prior[1] <= end and r["logUpdated"] <= t:
                        self.phase_event = (r["event"], r["logUpdated"])
                    if self.phase_event and self.phase_event[0] == r["event"]:
                        r["stamp"] = self.phase_event[1]
            for key, pat in [
                ("gen", r"tg =\s*([\d.]+) t/s"),
                ("prefill", r"([\d.]+) tokens per second"),
                ("tokens", r"n_tokens =\s*(\d+)"),
                ("progress", r"progress = ([\d.]+)"),
                ("generated", r"n_gen =\s*(\d+)"),
            ]:
                if (
                    key not in r
                    and (key != "prefill" or "prompt processing" in line)
                    and (
                        key not in ("tokens", "progress", "generated")
                        or (task and task[1] == r.get("task"))
                    )
                    and (v := re.search(pat, line))
                ):
                    r[key] = float(v[1])
            if "gen" in r and "prefill" in r and "phase" in r and "tokens" in r:
                break
        return r

    def update(self, t):
        if self.path.is_file():
            stat = self.path.stat()
            src = str(stat.st_ino) + "-" + str(getattr(stat, "st_birthtime", 0))
            if self.src != src or stat.st_size < self.offset:
                self.offset = 0
                self.src = src
                self.workers = {}
                self.latest = None
            if stat.st_size > self.offset:
                new = self.offset > 0
                with self.path.open("rb") as f:
                    f.seek(self.offset)
                    rows = []
                    for raw in f:
                        if not raw.endswith(b"\n"):
                            break
                        pos = self.offset
                        self.offset += len(raw)
                        if b"load_model: loading model " in raw:
                            a = re.search(rb"^\[(\d+)\].*loading model '([^']+)'", raw)
                            if a:
                                self.workers[a[1]] = Path(a[2].decode(errors="replace")).name[:100]
                        if b"print_timing:" not in raw:
                            continue
                        a = re.match(
                            rb"^\[(\d+)\] (\d+\.\d+\.\d+\.\d+) .*?task +(\d+) \|\s+(.*)", raw
                        )
                        if not a or a[1] not in self.workers:
                            continue
                        model = self.workers[a[1]]
                        body = a[4]
                        clock = a[1].decode() + " · +" + a[2].decode() + " · #" + a[3].decode()
                        if body.startswith(b"n_gen"):
                            m = re.search(rb"tg_3s =\s*([\d.]+)", body)
                            if not m:
                                continue
                            kind = "burst"
                            rate = float(m[1])
                            n = 0
                            sec = 0
                            self.latest = dict(
                                event=f"{src}:{pos}",
                                model=model,
                                rate=rate,
                                clock=clock,
                                task=a[3].decode(),
                                ts=t,
                            ) if new else None
                        else:
                            m = re.match(
                                rb"(prompt )?eval time =\s*([\d.]+) ms /\s*(\d+) tokens .*?([\d.]+) tokens per second",
                                body,
                            )
                            if not m:
                                continue
                            kind = "prompt" if m[1] else "decode"
                            rate = float(m[4])
                            n = int(m[3])
                            sec = float(m[2]) / 1000
                            if sec <= 0 or n <= 0:
                                continue
                        if math.isfinite(rate) and rate > 0:
                            rows.append(
                                (src, pos, model, kind, rate, n, sec, clock, t if new else None)
                            )
                    if rows:
                        self.db.executemany(
                            "insert or ignore into throughput values(?,?,?,?,?,?,?,?,?)", rows
                        )
                        self.dirty = True
        if self.dirty and (not self.built or t < 10 or t - getattr(self, "refreshed", 0) >= 15):
            self.dirty = False
            self.refreshed = t
            for (model,) in self.db.execute("select distinct model from throughput"):
                stats = {}
                for k, clause in [
                    ("burst", "kind='burst'"),
                    ("decode", "kind='decode'"),
                    ("sustained", "kind='decode' and duration>=60"),
                    ("prompt", "kind='prompt'"),
                ]:
                    items = list(
                        self.db.execute(
                            "select rate,tokens,duration,clock,seen from throughput where model=? and "
                            + clause
                            + " order by rate",
                            (model,),
                        )
                    )
                    if not items:
                        continue
                    rates = [a[0] for a in items]
                    total = sum(a[1] for a in items)
                    seconds = sum(a[2] for a in items)
                    stats[k] = dict(
                        count=len(items),
                        avg=round(statistics.mean(rates) if not seconds else total / seconds, 2),
                        median=round(statistics.median(rates), 2),
                        p95=rates[math.ceil(0.95 * len(rates)) - 1],
                        peak=items[-1],
                        tokens=total,
                    )
                self.built[model] = stats
        return dict(records=self.built, latest=self.latest)


class Diagnosis:
    def __init__(self, db, folder):
        self.db = db
        self.folder = folder
        self.since = {}
        self.previous = {}
        self.power = collections.deque(maxlen=6)
        self.trail = collections.deque(maxlen=300)
        self.limits = {
            "cpu": 90,
            "wait": 30,
            "drain": 10,
            "wifi": -70,
            "low": 20,
            "urgent": 10,
            "repeat": 5,
            "sound": 1,
            "extra": 0,
            "diskGB": 0,
        }
        self.battery = collections.deque(maxlen=120)
        self.weak_signal = WeakSignal()
        self.preference_receipt = None
        self.path = folder / "thresholds.json"
        if self.path.exists():
            try:
                self.configure(self.path.read_text(), False)
            except Exception:
                pass
        db.execute(
            "create table if not exists incident(t integer,code text,level text,summary text)"
        )
        db.execute(
            "create table if not exists records(metric text primary key,lo real,lt integer,hi real,ht integer,total real,n integer)"
        )
        self.records = {k: list(r) for k, *r in db.execute("select * from records")}

    def apply_preferences(self, raw):
        # The reader thread owns edits. A stale form must not overwrite a later save.
        values = json.loads(raw)
        request = values.pop("_request", None)
        expected = values.pop("_expected", None)
        if not isinstance(request, str) or not re.fullmatch("[0-9a-f]{32}", request):
            raise ValueError("Missing request id")
        state = "rejected"
        try:
            if expected != self.limits:
                state = "conflict"
            elif set(values) == set(self.limits):
                self.configure(json.dumps(values))
                state = "unconfirmed"
                if json.loads(self.path.read_text()) == values:
                    state = "saved"
        finally:
            self.preference_receipt = {"request": request, "state": state}
        return state

    def configure(self, raw, save=True):
        data = {**self.limits, **json.loads(raw)}
        for name, low, high in [
            ("cpu", 60, 99),
            ("wait", 10, 300),
            ("drain", 2, 60),
            ("wifi", -90, -45),
            ("low", 5, 80),
            ("urgent", 1, 40),
            ("repeat", 1, 60),
            ("sound", 0, 1),
            ("extra", 0, 1),
            ("diskGB", 0, 10000),
        ]:
            if type(data.get(name)) != int or not low <= data[name] <= high:
                raise ValueError()
        if data["urgent"] >= data["low"]:
            raise ValueError()
        updated = {k: data[k] for k in self.limits}
        if save:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(updated))
            tmp.replace(self.path)
        self.limits = updated

    def assess(self, s):
        t = s["ts"]
        b = s["power"]
        limits = self.limits.copy()
        findings = []
        states = {}
        issues = {}
        if self.trail and t - self.trail[-1][0] > 16:
            self.since.clear()
            self.trail.clear()

        def duration(k, hit):
            if not hit:
                self.since.pop(k, None)
                return 0
            return t - self.since.setdefault(k, t)

        def add(k, level, title, why, action, page):
            states[k] = level
            findings.append(
                dict(key=k, level=level, title=title, why=why, action=action, page=page)
            )
            if level in ("red", "amber", "violet"):
                issues[k] = (level, title)

        p = s.get("pressure")
        cpu = s.get("cpu")
        gpu = s.get("gpu")
        a = s["ai"]
        c = s.get("clients")
        wait = max(
            [
                r["seconds"]
                for r in c or []
                if r["name"] == "Hermes" and r["state"] == "No reply yet"
            ]
            or [0]
        )
        s["wait"] = wait if c is not None else None
        other = any(r["name"] != "Hermes" and r["state"] == "Receiving" for r in c or [])
        if wait >= limits["wait"]:
            add(
                "wait",
                "red" if wait >= 2 * limits["wait"] else "amber",
                "Hermes has received no bytes for " + str(wait) + "s",
                "A local request sent data. "
                + (
                    "Another client is receiving data."
                    if other
                    else "The server may be processing a prompt or serving an earlier request."
                ),
                "Check client activity before submitting another request.",
                "inference",
            )
        if wait >= 5 and other:
            add(
                "overlap",
                "violet",
                "Clients overlap",
                "Another client received data while a Hermes connection was waiting.",
                "Compare client counters. This does not prove queue order.",
                "inference",
            )
        if s.get("thermal") in ("Serious", "Critical"):
            add(
                "thermal",
                "red",
                "Thermal pressure · " + s["thermal"],
                "macOS reports a thermal limit.",
                "Defer intensive work and check cooling.",
                "system",
            )
        if p in ("Elevated", "Critical"):
            swap = s.get("swapOut")
            why = "Swap out %.1f MB/s" % (swap / 1e6) if numeric(swap) else "Swap out unavailable"
            # Report measured contributors without inferring guest activity or cause.
            scope = s.get("vm121")
            if scope and scope.get("ts") == t:
                observed = [row for row in scope["rows"] if numeric(row["footprint"])]
                if observed:
                    largest = max(observed, key=lambda row: row["footprint"])
                    why += " · Largest observed VM host footprint %.2f GiB (PID %d)" % (
                        largest["footprint"] / 2**30, largest["pid"])
            add(
                "memory",
                "red" if p == "Critical" else "amber",
                p + " memory pressure",
                why,
                "Review footprint and growth before loading more weights.",
                "jobs",
            )
        cpuInfo = resource124(s, "cpu")
        gpuInfo = resource124(s, "gpu")
        high = duration("cpu", cpu is not None and cpu >= limits["cpu"])
        confirmed = cpu is not None and cpu >= limits["cpu"] and contention124(s, "cpu")
        distress = duration("cpuDistress", confirmed)
        if (
            confirmed
            and type(cpuInfo.get("duration")) in (int, float)
            and 0 <= cpuInfo["duration"] < math.inf
        ):
            distress = cpuInfo["duration"]
        if distress >= 10:
            add(
                "cpu",
                "red" if distress >= 30 and contention124(s, "cpu", True) else "amber",
                "CPU contention · " + str(distress) + "s",
                cpuInfo.get("reason") or "Sustained load with corroborating pressure.",
                "Review top jobs and priority changes.",
                "priorities",
            )
        elif high >= 10:
            add(
                "cpu",
                "blue",
                "CPU active · " + str(round(cpu)) + "%",
                cpuInfo.get("reason") or "CPU activity alone cannot establish contention.",
                "Compare workload progress and response times.",
                "priorities",
            )
        if contention124(s, "gpu"):
            add(
                "gpu",
                "red" if contention124(s, "gpu", True) else "amber",
                "GPU contention",
                gpuInfo.get("reason") or "Concurrent work and sustained pressure.",
                "Review GPU activity and workload progress.",
                "inference",
            )
        elif gpuInfo.get("state") == "productive" and gpu is not None:
            add(
                "gpu",
                "blue",
                "GPU active · " + str(round(gpu)) + "%",
                gpuInfo.get("reason") or "High utilization alone is expected during inference.",
                "Compare with generation speed.",
                "inference",
            )
        stamp = b.get("stamp") or 0
        fresh = record_flow(self.power, t, b)
        level = battery_level(t, b)
        if fresh and b.get("current") and abs(b["net"]) > 3 and b["net"] * b["current"] < 0:
            add(
                "mismatch",
                "violet",
                "Power sensors disagree",
                "Instant current and reported battery flow point in different directions.",
                "Wait for the next sensor refresh before drawing conclusions.",
                "system",
            )
        if fresh and b.get("ac") and b["net"] <= -limits["drain"]:
            sustained = (
                len(self.power) >= 2
                and t - self.power[-2][0] < 190
                and self.power[-2][1] <= -limits["drain"]
            )
            add(
                "power",
                "red" if sustained and level is not None and level <= limits["low"] else "amber",
                "Battery supplying %.1f W on AC" % (-b["net"]),
                "Two fresh discharge readings."
                if sustained
                else "One reading. Waiting for confirmation.",
                "Compare measured input with system demand.",
                "system",
            )
        ac = b.get("ac")
        net = b.get("net") if fresh else None
        from lifecycle import direction

        if self.battery and (
            level is None
            or self.battery[-1][2] != ac
            or not 0 <= stamp - self.battery[-1][0] <= 155
        ):
            self.battery.clear()
        prior = next((v for v in reversed(self.battery) if v[0] < stamp), None)
        view = direction(dict(b, level=level, net=net), t, prior)
        b.update(view)
        life = s.get("life", {})
        if life.get("state") in ("Review", "Idle candidate"):
            add(
                "runtime",
                "amber",
                "Qwen · " + life["state"],
                life["why"],
                "Inspect clients and current work before stopping.",
                "inference",
            )
        if level is not None:
            if not self.battery or self.battery[-1][0] != stamp:
                self.battery.append((stamp, level, ac, b.get("charging"), net))
            recent = [r for r in self.battery if stamp - r[0] <= 180]
            rising = len(recent) > 1 and recent[-1][1] > recent[-2][1]
            falling = any(r[1] > level for r in recent)
            stalled = stamp - recent[0][0] >= 55 and all(r[3] == False for r in recent)
            draining = net != None and net < -1
            urgent = level <= limits["urgent"]
            uncertain = ac and b.get("charging") == False and not rising
            unsafe = ac == False or (
                not rising and (draining or falling or stalled or (urgent and uncertain))
            )
            if level <= limits["low"] and unsafe:
                why = (
                    "External power is disconnected."
                    if ac == False
                    else "Charge is falling on external power."
                    if ac and falling
                    else "External power is connected but charging is unconfirmed."
                    if ac
                    else "Battery power is declining."
                )
                action = "Save work now. " if urgent else "Save your progress. "
                action += (
                    "Connect a charger."
                    if ac == False
                    else "Check the charger and cable. Reduce demand until charge rises."
                )
                title = (
                    ("Urgent" if urgent else "Low")
                    + " · "
                    + str(round(level))
                    + "% "
                    + view["arrow"]
                    + " "
                    + view["trend"]
                    + " · "
                    + view["now"]
                )
                add(
                    "battery",
                    "red" if urgent else "amber",
                    title,
                    why,
                    view["history"] + ". " + action,
                    "system",
                )
            elif level <= limits["low"] and view["trend"] == "Rising" and view["now"] == "Charging":
                add(
                    "recovering",
                    "blue",
                    f"Low · {level:g}% ↑ Rising · Charging",
                    view["history"],
                    "Keep power connected.",
                    "system",
                )
        elif b.get("level") is not None:
            add(
                "sensor",
                "gray",
                "Battery reading is stale",
                "No current power reading.",
                "Verify power in the system battery menu.",
                "system",
            )
        total, free = storage_pair(s.get("local"))
        validStorage = free is not None
        reserve = max(5e9, min(50e9, 0.1 * total), 0.05 * total) if validStorage else None
        if limits["diskGB"]:
            reserve = 2 * limits["diskGB"] * 1e9
        if validStorage and free < reserve:
            add(
                "disk",
                "red" if free < reserve / 2 else "amber",
                "Low storage reserve",
                "%.1f GB available" % (free / 1e9),
                "Check the largest folders.",
                "storage",
            )
        rssi = self.weak_signal.update(s, limits["wifi"])
        if rssi is not None:
            add(
                "wifi",
                "amber",
                "Weak Wi-Fi signal",
                str(rssi) + " dBm for at least 15 seconds.",
                "Check the active route before switching adapters.",
                "network",
            )
        if s.get("control", {}).get("errors"):
            add(
                "scheduler",
                "red",
                "Priority change unverified",
                "An OS check failed.",
                "Inspect the affected process.",
                "priorities",
            )
        latest = s.get("speed", {}).get("latest") or {}
        validRate = (
            s.get("processScanValid") is True
            and isinstance(s.get("clients"), list)
            and life.get("state") in ("Observing", "Progress", "Connected", "Computing", "Review")
            and latest.get("task") not in (None, "")
            and latest.get("task") == a.get("task")
            and latest.get("event") is not None
            and latest["event"] == a.get("event")
            and current(t, a.get("stamp"), 15)
            and a["stamp"] > 0 and t - a["stamp"] < 15
            and a.get("phase") == "Generating"
            and numeric(latest.get("rate"))
            and latest["rate"] >= 0
            and current(t, latest.get("ts"), 10)
            and t - latest["ts"] < 10
            and not s.get("held")
        )
        output = latest["rate"] if validRate else None
        s["liveRate"] = output
        if output is not None and high >= 10:
            ref = [
                v
                for _, x, v, m in self.trail
                if v and x != None and x < 75 and m == latest.get("model")
            ]
            if len(ref) >= 8 and output < statistics.median(ref) * 0.65:
                add(
                    "slow",
                    "violet",
                    "Slower output during CPU load",
                    "%.1f vs %.1f t/s at lower CPU use." % (output, statistics.median(ref)),
                    "Inspect CPU competition. Different prompts also affect speed.",
                    "jobs",
                )
        self.trail.append((t, cpu, output, latest.get("model")))
        while self.trail and t - self.trail[0][0] > 600:
            self.trail.popleft()
        if not findings:
            add(
                "ok",
                "green" if p == "Normal" and cpu != None else "gray",
                "No sustained alerts" if cpu != None else "Collecting samples",
                "Only available sensors are evaluated.",
                "Review current readings and trends.",
                "system",
            )
        findings.sort(
            key=lambda x: ["red", "amber", "violet", "blue", "gray", "green"].index(x["level"])
        )
        for k, (level, title) in issues.items():
            if self.previous.get(k) != level:
                self.db.execute("insert into incident values(?,?,?,?)", (t, k, level, title))
        for k in self.previous.keys() - issues.keys():
            self.db.execute(
                "insert into incident values(?,?,?,?)", (t, k, "gray", "Signal ended · " + k)
            )
        self.previous = {k: v[0] for k, v in issues.items()}
        self.db.execute("delete from incident where rowid <= (select max(rowid)-500 from incident)")
        metrics = {
            k: s.get(k)
            for k in [
                "cpu",
                "gpu",
                "gpuMem",
                "compressed",
                "swap",
                "read",
                "write",
                "rx",
                "tx",
                "wait",
            ]
        }
        metrics.update(ssd=free)
        if fresh and level is not None and getattr(self, "last", 0) != stamp:
            self.last = stamp
            metrics.update({k: b.get(k) for k in ["input", "load", "level", "net", "temp"]})
        for k, v in metrics.items():
            if v is None:
                continue
            row = self.records.setdefault(k, [v, t, v, t, 0, 0])
            if v < row[0]:
                row[:2] = v, t
            if v > row[2]:
                row[2:4] = v, t
            row[4] += v
            row[5] += 1
            self.db.execute("insert or replace into records values(?,?,?,?,?,?,?)", (k, *row))
        return dict(
            findings=findings,
            states=states,
            limits=limits,
            records=self.records,
            incidents=list(
                self.db.execute("select t,level,summary from incident order by rowid desc limit 35")
            ),
        )
