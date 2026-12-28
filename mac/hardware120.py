"""Read-only hardware inventory. Remote observations are never control targets."""

import sys
import time
import subprocess as sp
import json
import threading
import hashlib
import ipaddress
import math
import collections
import statistics
from bandwidth107 import atomic
from downloads85 import read, peers120


def clean(x, n=88):
    return "".join(c for c in str(x if x is not None else "")[:n] if c.isprintable()).strip()


def number(x, hi=100):
    return type(x) in (float, int) and math.isfinite(x) and 0 <= x <= hi


def fresh(t, x, ttl):
    return number(x, 10**11) and -2 <= t - x <= ttl


def key(x):
    return hashlib.sha256(x.encode()).hexdigest()[:24]


def inspect():
    data = {"omitted": 0}
    if sys.platform != "darwin":
        return data
    try:
        v = json.loads(
            sp.check_output(
                ["/usr/sbin/system_profiler", "SPDisplaysDataType", "-json"], timeout=12
            )
        )["SPDisplaysDataType"]
        data["displays"] = [
            (
                clean(d.get("_name")),
                clean(d.get("_spdisplays_pixels") or d.get("_spdisplays_resolution")),
                clean(d.get("spdisplays_connection_type")),
                clean(d.get("_spdisplays_displayID")),
            )
            for g in v
            for d in g.get("spdisplays_ndrvs", [])
        ]
        data["omitted"] += max(0, len(data["displays"]) - 32)
        data["displays"] = data["displays"][:32]
        data["displayAt"] = int(time.time())
        if len(v) == 1:
            data["cores"] = int(v[0].get("sppci_cores", 0)) or None
    except (OSError, ValueError, TypeError, KeyError, sp.SubprocessError):
        pass
    try:
        data["ane"] = b"H11ANEIn" in sp.check_output(
            ["/usr/sbin/ioreg", "-r", "-c", "H11ANEIn", "-d", "1"], timeout=3
        )
        data["aneAt"] = int(time.time())
    except (OSError, sp.SubprocessError):
        pass
    try:
        tree = json.loads(
            sp.check_output(["/usr/sbin/system_profiler", "SPUSBHostDataType", "-json"], timeout=10)
        )["SPUSBHostDataType"]
        data["usb"] = []
        pending = [(x, None) for x in reversed(tree)]
        while pending:
            x, parent = pending.pop()
            label = clean(x.get("_name"))
            if parent is not None:
                if len(data["usb"]) >= 96:
                    data["omitted"] += 1
                else:
                    data["usb"].append(
                        [
                            label,
                            clean(x.get("USBKeyLocationID")),
                            clean(x.get("USBDeviceKeyVendorName")),
                            clean(x.get("USBDeviceKeyLinkSpeed")),
                            parent,
                        ]
                    )
            pending.extend((child, label) for child in reversed(x.get("_items", [])))
        data["usbAt"] = int(time.time())
    except (OSError, ValueError, TypeError, AttributeError, KeyError, sp.SubprocessError):
        pass
    try:
        lines = sp.check_output(
            ["/usr/bin/lpstat", "-h", "localhost", "-p"],
            timeout=4,
            env={"LC_ALL": "C"},
            text=True,
            stderr=sp.DEVNULL,
        )
        data["queues"] = [
            (clean(a.split()[1]), clean(a.split()[2]))
            for a in lines.splitlines()
            if a.startswith("printer ") and len(a.split()) >= 3
        ]
        data["omitted"] += max(0, len(data["queues"]) - 64)
        data["queues"] = data["queues"][:64]
    except (OSError, ValueError, sp.SubprocessError):
        pass
    data["ts"] = int(time.time())
    return data


class Inventory:
    def __init__(self, root, stop=None):
        self.file = root / "hardware120.json"
        self.memo = read(self.file, 2000000) if self.file.exists() else {}
        self.bad = not isinstance(self.memo, dict) or any(
            not isinstance(v, dict)
            or not number(v.get("last"), 10**11)
            or not number(v.get("first"), 10**11)
            for v in self.memo.values()
        )
        if self.bad:
            self.memo = {}
        self.report = {}
        self.saved = 0
        self.history = collections.deque(maxlen=180)
        if stop:

            def poll():
                while not stop.is_set():
                    self.report = inspect()
                    if stop.wait(120):
                        break

            threading.Thread(target=poll, daemon=True).start()

    def reserve(self, s):
        # Admissions only. Neither network peers nor claimed NAS measurements can trigger this.
        t = s["ts"]
        free = (s.get("local") or [None, None])[1]
        if not number(free, 10**17):
            return False
        old = getattr(self, "held", False)
        self.floor = s.get("floor120", 25)
        self.held = free < self.floor * 10**9
        if self.held != old:
            self.change = (t, free, self.held)
        return self.held

    def sample(self, s):
        t = s["ts"]
        f = s.get("fabric") or {}
        net = (s.get("network90") or {}).get("live") or {}
        rows = []
        alerts = []
        rep = self.report
        hw = s.get("hw") or {}

        def add(
            group,
            k,
            label,
            source,
            stamp,
            ttl,
            values,
            target="",
            trust="Observed",
            identity="",
            ip="",
        ):
            uid = key(group + "/" + str(k))
            prev = self.memo.get(uid)
            if not isinstance(prev, dict):
                prev = {}
            live = fresh(t, stamp, ttl)
            signature = key(identity) if identity else ""
            conflict = bool(signature and prev.get("sig") and prev["sig"] != signature)
            if conflict:
                trust = "Identity change · review"
                alerts.append(clean(label) + " · identity changed")
            if live:
                self.memo[uid] = dict(
                    first=prev.get("first", stamp), last=stamp, sig=prev.get("sig") or signature
                )
            rows.append(
                dict(
                    id=uid,
                    group=group,
                    label=clean(label) or "Unidentified",
                    source=source,
                    ts=stamp,
                    first=prev.get("first", stamp),
                    live=live,
                    trust=trust,
                    target=target,
                    ip=ip,
                    values=[
                        [a, clean(b, 170) if b is not None and b != "" else "Unavailable"]
                        for a, b in values
                    ],
                )
            )

        cards = f.get("cards") or []
        single = cards[0] if len(cards) == 1 and cards[0].get("backend") == "Metal" else {}
        at = s.get("gpuAt", t)
        pulse = fresh(t, at, 20)
        count = s.get("gpuCount") if pulse else None
        reported = rep.get("cores") if fresh(t, rep.get("displayAt", rep.get("ts")), 180) else None
        if type(count) != int or not 0 < count <= 1024:
            count = None
        if type(reported) != int or not 0 < reported <= 1024:
            reported = None
        count = count or single.get("cores")
        disagreement = bool(single.get("coreConflict") or count and reported and count != reported)
        if disagreement:
            alerts.append("GPU core counts disagree · inspect sources")
            if single:
                single.update(cores=None, coreConflict=True)
        ane = bool(rep.get("ane") and fresh(t, rep.get("aneAt", rep.get("ts")), 180))
        metrics = {}
        for field, k, high, factor in [("gpu", "load", 100, 1), ("gpuMem", "used", 10**16, 2**20)]:
            if pulse and number(s.get(field), high):
                metrics.update({field: s[field], field + "At": at, field + "Source": "AGX pulse"})
            elif number(single.get(k), high / factor) and fresh(
                t, single.get("metricTimes", {}).get(k), 20
            ):
                metrics.update(
                    {
                        field: single[k] * factor,
                        field + "At": single["metricTimes"][k],
                        field + "Source": single["metricSources"][k],
                    }
                )
        add(
            "Host",
            "mac",
            s.get("chip") or hw.get("model") or "This host",
            "Local kernel",
            t,
            8,
            [
                ("CPU threads", s.get("cores")),
                ("Performance cores", hw.get("pcores")),
                ("Efficiency cores", hw.get("ecores")),
                ("Thermal state", s.get("thermal")),
                ("Memory pressure", s.get("pressure")),
                ("Neural Engine", "Driver present · load unavailable" if ane else None),
            ],
            "system",
            "Local",
        )
        for i, c in enumerate(f.get("cards") or []):
            stamps = c.get("metricTimes") or {}
            add(
                "Graphics",
                c.get("id") or i,
                c.get("name"),
                clean(c.get("backend")),
                min(stamps.values(), default=f.get("stamp")),
                20,
                [
                    ("Bus", c.get("bus")),
                    ("Activity", str(c["load"]) + "%" if number(c.get("load")) else None),
                    ("Memory in use", str(c["used"]) + " MiB" if c.get("used") != None else None),
                    (
                        "Reported jobs",
                        len(c["jobs"]) if c.get("jobs") or "jobs" in stamps else None,
                    ),
                    ("Activity source", (c.get("metricSources") or {}).get("load")),
                    ("Memory source", (c.get("metricSources") or {}).get("used")),
                ],
                "graphics",
                "Local",
            )
        for i, (name, res, link, ident) in enumerate(rep.get("displays", [])):
            add(
                "Displays",
                ident or i,
                name,
                "System Profiler",
                rep.get("displayAt", rep.get("ts")),
                180,
                [("Pixels", res), ("Connection", link), ("Display session", ident)],
                "graphics",
                "Local",
            )
        for i, (name, loc, vendor, speed, parent) in enumerate(rep.get("usb", [])):
            add(
                "USB",
                loc or i,
                name,
                "System Profiler",
                rep.get("usbAt", rep.get("ts")),
                180,
                [
                    ("Manufacturer", vendor),
                    ("Connected through", parent),
                    ("Link report", speed),
                    ("Location", loc),
                ],
                "system",
                "Local port",
                name + vendor,
            )
        for name, status in rep.get("queues", []):
            add(
                "Printers",
                name,
                name,
                "Local print queue",
                rep.get("ts"),
                180,
                [
                    ("Configured queue", name),
                    ("Queue state", "Disabled" if status == "disabled" else "Configured"),
                    ("Physical availability", None),
                ],
                "network",
                "Queue only",
            )
        sensors = f.get("sensors") or {}
        for i, r in enumerate(sensors.get("devices") or []):
            add(
                "Storage & sensors",
                r.get("source120", r.get("name")),
                r.get("name"),
                "Collector report",
                None if r.get("failed") else r.get("ts"),
                90,
                [
                    ("Model", r.get("model")),
                    ("Processor", r.get("cpu")),
                    ("CPU activity", str(r["cpuPct"]) + "%" if number(r.get("cpuPct")) else None),
                    ("Memory · GiB", r.get("ramGiB")),
                    ("Available · GiB", r.get("availableGiB")),
                    ("Storage counters", len(r["volumeIO"]) if "volumeIO" in r else None),
                    ("Source", r.get("source")),
                ],
                "storage",
                "Reported · read only",
                clean(r.get("model")),
            )
        ips = (net.get("profiles92") or {}).get("interfaces", {})
        seen = set()
        field = s.get("field10") or {}
        omitted = (
            rep.get("omitted", 0)
            + net.get("omitted120", 0)
            + max(0, len(net.get("rows", [])) - 512)
        )
        omitted += max(0, len(field.get("devices", [])) - 96) + max(
            0, len(field.get("ports", [])) - 32
        )
        for r in net.get("rows", [])[:512]:
            try:
                ip = str(ipaddress.ip_address(r.get("ip")))
            except ValueError:
                continue
            if ip in ips or ip in seen:
                continue
            seen.add(ip)
            a = r.get("identity93") or {}
            services = a.get("services") or []
            label = a.get("title") or r.get("name") or ip
            model = clean(a.get("model"))
            isrouter = ip == net.get("gateway")
            if isrouter:
                model = clean((net.get("router") or {}).get("model")) or model
            group = (
                "Gateway"
                if isrouter
                else "Print services"
                if any("ipp" in str(v) or "printer" in str(v) for v in services)
                else "Network"
            )
            stamp = max(
                (x for x in r.get("sessionTimes", []) if x is not None), default=net.get("ts")
            )
            add(
                group,
                ip,
                label,
                "Network map · indirect evidence"
                if not r.get("sessions")
                else "Network map · session",
                stamp,
                35,
                [
                    ("Address", ip),
                    ("Model", model),
                    ("Evidence", " · ".join(map(str, a.get("evidence", [])[:4]))),
                    ("Path", " · ".join(map(str, r.get("via", [])[:5]))),
                    ("Services", ", ".join(map(str, services[:6]))),
                    ("Sessions", len(r.get("sessions", []))),
                    ("Hardware telemetry", None),
                ],
                "network",
                "Unverified · read only",
                model,
                ip,
            )
        for x in (s.get("field10") or {}).get("devices", [])[:96]:
            add(
                "Controllers",
                x.get("id"),
                x.get("id"),
                "Field adapter",
                x.get("ts"),
                60,
                [
                    ("Type", x.get("kind")),
                    ("Zone", x.get("zone")),
                    ("Channels", len(x.get("rows", []))),
                ],
                "iot",
                "Blocked" if x.get("blocked") else "Configured · inspect pairing",
                clean(x.get("uid")),
            )
        peers = peers120(self.file.parent, (s.get("downloads85") or {}).get("peers", []), t)
        omitted += max(0, len(peers) - 64)
        for i, p in enumerate(peers[:64]):
            v = p.get("view") or {}
            add(
                "Peer reports",
                p.get("identity120") or p.get("name"),
                p.get("name"),
                "Exchange snapshot",
                v.get("ts"),
                45,
                [
                    ("Route", v.get("route")),
                    ("Active mirror references", len(v.get("activeRefs113") or [])),
                ],
                "downloads",
                "Read only",
            )
        for port in (s.get("field10") or {}).get("ports", [])[:32]:
            add(
                "USB serial",
                port,
                port,
                "Serial enumeration",
                (s.get("field10") or {}).get("portScan120"),
                65,
                [
                    (
                        "Product",
                        ((s.get("field10") or {}).get("products", {}).get(port) or {}).get(
                            "product"
                        ),
                    )
                ],
                "iot",
                "Observed · no port opened",
            )
        if s.get("reserve120"):
            alerts.append("Local reserve · new local copies deferred in Adaptive mode")
        if s.get("flags"):
            alerts.append("Adaptive holds · " + ", ".join(map(str, s["flags"])))
        if s.get("admission") is False:
            alerts.append("Continuity is holding queue admission")
        if "Storage" in (s.get("flags") or []):
            alerts.append("Storage requires 30 s above reserve + 10 GB. Other holds may persist.")
        if len(self.memo) > 1024:
            self.memo = dict(sorted(self.memo.items(), key=lambda z: z[1]["last"])[-768:])
        if not self.bad and t - self.saved >= 30:
            try:
                atomic(self.file, self.memo)
                self.saved = t
            except OSError:
                self.bad = True
        if self.bad:
            alerts.append("Inventory journal unavailable · history not saved")
        free = (s.get("local") or [None, None])[1]
        if not number(free, 10**17) or (self.history and not 0 < t - self.history[-1][0] <= 35):
            self.history.clear()
        if number(free, 10**17):
            self.history.append((t, free))
        eta = None
        if len(self.history) >= 10 and t - self.history[0][0] >= 60:
            samples = list(self.history)
            gaps = [
                (b[1] - a[1]) / (b[0] - a[0])
                for a, b in zip(samples, samples[5:])
                if 0 < b[0] - a[0] <= 35
            ]
            if len(gaps) >= 5 and sum(v < 0 for v in gaps) >= 0.8 * len(gaps):
                rate = -statistics.median(gaps)
                if rate > 1048576:
                    eta = round(max(0, free - s.get("floor120", 25) * 10**9) / rate)
        if eta != None and eta < 1800:
            alerts.append("Local storage may reach the reserve in under 30 min")
        bw = s.get("bandwidth107") or {}
        d = (s.get("downloads85") or {}).get("deep95") or {}
        chain = [
            ("Host", s.get("thermal") or "Unknown"),
            ("Memory", s.get("pressure") or "Unknown"),
            ("Route", bw.get("route") or "Unknown"),
            ("Managed streams", str(bw.get("active", "—"))),
            ("Mirror", d.get("phase") or "No current report"),
        ]
        actual = read(self.file.parent / "bandwidth107.json", 16384) or {}
        checked = bool(
            isinstance(actual, dict)
            and fresh(t, bw.get("ts"), 8)
            and all(
                actual.get(k) == bw.get(k) for k in ("ts", "enabled", "streams", "copies", "cap")
            )
        )
        if bw and not checked:
            alerts.append("Policy readback unavailable or changed · check Downloads")
        return dict(
            floor=s.get("floor120", 25),
            change=getattr(self, "change", None),
            rows=rows,
            counts=dict(displayed=len(rows), total=len(rows) + omitted, truncated=omitted),
            alerts=alerts[:12],
            cores=None if disagreement else count or reported,
            agx=count,
            profiler=reported,
            ane=ane,
            **metrics,
            chain=chain,
            eta=eta,
            policy=bw.get("reason") or "No policy reading",
            checked=checked,
            sources=len(seen),
        )
