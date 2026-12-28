"""Passive network observations. Never turn a cache entry into proof of identity."""

import sys
import json
import time
import threading
import re
import sqlite3
import zlib
import os
import stat
from pathlib import Path
from collector90 import private
from links82 import label, number
from asterlane_core import arp
from asterlane_core.topology import arp_output
import evidence93
import physical94
import printer_services
import subprocess
import devices
import access91
import starlink91
import ipaddress


def read(p):
    if not stat.S_ISREG(p.lstat().st_mode):
        raise ValueError()
    with p.open("rb") as f:
        raw = f.read(262145)
    if len(raw) > 262144:
        raise ValueError()
    return json.loads(raw)


def recent(ts, t, limit=35):
    return type(ts) == int and -3 <= t - ts <= limit


def key(r):
    return (r["local"], r["port"], r["peer"], r["remote"])


def service(p):
    return {
        445: "SMB",
        22: "SSH",
        9999: "NAS web",
        443: "HTTPS",
        80: "HTTP",
        631: "IPP",
        9100: "Print",
        2049: "NFS",
        53: "DNS",
        548: "AFP",
        3389: "RDP",
    }.get(p, "TCP")


def nas(folder, t):
    paths = sorted(
        p
        for p in folder.glob("lan-??????????.json")
        if re.fullmatch(r"lan-\d{10}\.json", p.name) and int(p.stem[4:]) <= t + 3
    )
    if not paths:
        raise ValueError()
    # Directory listings over SMB can lag file creation. Only accept actually published, timestamp-checked samples.
    for _ in range(3):
        base = int(paths[-1].stem[4:])
        if t - base < 12:
            break
        for step in (12, 11, 10, 13, 9):
            candidate = folder / ("lan-%d.json" % (base + step))
            if base + step <= t and candidate.is_file():
                paths.append(candidate)
                break
        else:
            break

    def load(p):
        a = read(p)
        if a["ts"] != int(p.stem[4:]) or not recent(a["ts"], t, 65):
            raise ValueError()
        for r in a["sessions"]:
            if (
                not private(r["local"])
                or not private(r["peer"])
                or any(type(r[k]) != int or not 0 < r[k] < 65536 for k in ("port", "remote"))
            ):
                raise ValueError()
            for k in ("rx", "tx", "retry"):
                if k in r and (type(r[k]) != int or r[k] < 0):
                    raise ValueError()
        return a

    cur = load(paths[-1])
    if not recent(cur["ts"], t):
        raise ValueError()
    old = {}
    if len(paths) > 1:
        try:
            prev = load(paths[-2])
            dt = cur["ts"] - prev["ts"]
            if 1 <= dt <= 30:
                old = {key(r): r for r in prev["sessions"]}
        except (ValueError, KeyError, TypeError, OSError):
            pass
    links = []
    for r in cur["sessions"][:256]:
        before = old.get(key(r), {})
        diff = None
        if all(k in r and k in before and r[k] >= before[k] for k in ("rx", "tx", "retry")):
            diff = [round((r[k] - before[k]) / dt) for k in ("rx", "tx", "retry")]
        links.append([*key(r), diff, number(r.get("ms"))])
    return dict(
        ts=cur["ts"],
        neighbors=cur["neighbors"][:512],
        links=links,
        limited=bool(cur.get("limited")),
    )


def attribution92(data, leases, event, ip):
    """Correlate only scoped, non-overlapping records valid at the event instant."""
    at = event["ts"]
    net = event.get("network")
    ref = event.get("eventId")

    def token(x):
        return isinstance(x, str) and bool(re.fullmatch(r"[a-zA-Z0-9._:-]{1,96}", x))

    def covers(x):
        return type(x.get("start")) == type(x.get("end")) == int and x["start"] <= at < x["end"]

    if not token(net) or ip == "Unattributed":
        return {}
    candidates = [x for x in leases.get(ip, []) if covers(x) and x.get("network") == net]
    if len(candidates) != 1:
        return dict(issue="Conflicting leases") if candidates else {}
    key = candidates[0].get("device")
    if not token(key):
        return {}
    result = {"device": key}
    links = [
        x
        for x in data.get("attachments", [])
        if x.get("device") == key and x.get("network") == net and covers(x)
    ]
    if len(links) > 1:
        result["issue"] = "Multiple attachment records"
    if len(links) == 1:
        x = links[0]
        medium = x.get("medium")
        if medium in ("Wi-Fi", "Wired") and label(x.get("source")):
            result.update(medium=medium, source=label(x["source"]))
            if medium == "Wi-Fi" and label(x.get("ap")):
                result["ap"] = label(x["ap"])
            if label(x.get("switch")) and label(x.get("port")):
                if medium == "Wired" and x.get("role") == "access" and x.get("direct") is True:
                    result["edge"] = "Access port"
                elif result.get("ap") and x.get("role") == "ap-uplink":
                    result["edge"] = "AP uplink"
                if result.get("edge"):
                    result["link"] = label(x["switch"]) + " / " + label(x["port"])
    if (
        token(ref)
        and sum(x.get("eventId") == ref and x.get("network") == net for x in data.get("events", []))
        == 1
    ):
        paths = [
            x
            for x in data.get("paths", [])
            if covers(x)
            and x.get("network") == net
            and x.get("eventId") == ref
            and x.get("device") == key
            and x.get("service") == event.get("service")
            and label(x.get("service"))
        ]
        if len(paths) == 1:
            x = paths[0]
            if (
                x.get("kind") in ("VPN", "Proxy", "Tor")
                and label(x.get("source"))
                and x.get("evidence") == "session-log"
            ):
                result["route"] = x["kind"]
                result["routeSource"] = label(x["source"])
        elif len(paths) > 1:
            result["routeIssue"] = "Multiple path records"
    return result


def audit(data, t, book):
    for field, cap in [("attachments", 1024), ("paths", 1024), ("leases", 2048), ("events", 256)]:
        rows = data.get(field, [])
        if (
            not isinstance(rows, list)
            or len(rows) > cap
            or not all(isinstance(x, dict) for x in rows)
        ):
            raise ValueError()
    if not recent(data["ts"], t, 120):
        raise ValueError()
    rows = []
    ids = {}
    for a in data.get("leases", [])[:2048]:
        if (
            private(a["ip"])
            and type(a["start"]) == type(a["end"]) == int
            and a["start"] <= a["end"]
        ):
            ids.setdefault(a["ip"], []).append(a)

    def identity(ip, at):
        matches = {
            label(x.get("name"))
            for x in ids.get(ip, [])
            if not x.get("network") and x["start"] <= at < x["end"]
        }
        return next(iter(matches)) if len(matches) == 1 else "Conflicting leases" if matches else ""

    for a in data.get("events", [])[:256]:
        if not recent(a["ts"], t, 300) or a["action"] not in (
            "upload",
            "download",
            "delete",
            "denied",
            "write",
            "rename",
            "connect",
        ):
            continue
        ip = private(a.get("ip")) or "Unattributed"
        path = str(a.get("file") or "")[:1024]
        scope = a.get("scope")
        digest = a.get("sha256")
        state = "No comparison"
        if (
            book
            and scope in ("Downloads", "Drive 1", "Local weights")
            and isinstance(a.get("file"), str)
        ):
            rec = book.rows.get(scope + "/" + a["file"])
            if rec:
                state = "Ledger " + rec["state"]
                if (
                    rec["state"] == "Recorded"
                    and isinstance(digest, str)
                    and re.fullmatch("[a-fA-F0-9]{64}", digest)
                ):
                    state = (
                        "Digest matches baseline"
                        if digest.lower() == rec["hash"]
                        else "Digest mismatch"
                    )
        rows.append(
            [
                ip,
                a["ts"],
                a["action"],
                label(a.get("account")),
                path,
                number(a.get("bytes")),
                identity(ip, a["ts"]) if ip != "Unattributed" and not a.get("network") else "",
                state,
                label(a.get("service")),
                attribution92(data, ids, a, ip),
            ]
        )
    return rows, {ip: identity(ip, t) for ip in ids if identity(ip, t)}


def reports(folder, t):
    found = {}
    for src in ("files", "smb"):
        try:
            p = max(folder.glob(src + "-??????????.json"))
            a = read(p)
            if (
                a["source"] != src
                or not recent(a["ts"], t, 100)
                or p.name != src + "-" + str(a["ts"]) + ".json"
            ):
                continue
            if type(a["count"]) != int or type(a["events"]) != list:
                continue
            clean = []
            for e in a["events"][:180]:
                if e["action"] not in ("upload", "delete", "connect", "denied") or not recent(
                    e["ts"], a["ts"], 300
                ):
                    continue
                clean.append(
                    dict(
                        file=str(e.get("file") or "")[:480],
                        account=label(e.get("account")),
                        ip=private(e.get("ip")),
                        action=e["action"],
                        ts=e["ts"],
                        bytes=number(e.get("bytes")),
                        service="UGOS Files" if src == "files" else "SMB",
                    )
                )
            found[src] = dict(
                ts=a["ts"], events=clean, count=a["count"], limited=bool(a.get("limited"))
            )
        except Exception:
            pass
    return found


def traffic91(s, flows, addresses=None):
    if not flows or not recent(flows.get("ts"), s["ts"], 18):
        return {}
    jobs = {j[1]: j for j in s["jobs"]}
    out = []
    for pid, rx, tx, ip, peer, proto in flows.get("all91", []):
        j = jobs.get(pid)
        app = j[0] if j else "Kernel" if not pid else "Unmatched"
        exe = j[10] if j and len(j) > 10 else app
        cat = (
            "Update helper"
            if re.search("update|updater|sparkle|installcoordination", app + " " + exe, re.I)
            else "Command line"
            if re.fullmatch(
                "curl|wget|aria2c?|rsync|git.*|scp|sftp|brew|pip[0-9.]*|npm|ssh|rclone", exe, re.I
            )
            else "Kernel"
            if not pid
            else "Application / service"
        )
        name = exe.rsplit("/", 1)[-1]
        if re.fullmatch("brew|pip[0-9.]*|npm|pnpm|yarn|uv|cargo|softwareupdated", name, re.I):
            cat = "Package manager"
        elif re.fullmatch("Finder|copyfile|fileproviderd", name, re.I):
            cat = "File service"
        elif re.fullmatch(
            "Safari|firefox|Google Chrome|com.apple.WebKit.Networking|Microsoft Edge|Brave Browser",
            name,
            re.I,
        ):
            cat = "Browser / WebKit"
        addr = ipaddress.ip_address(peer)
        if addr.is_multicast or addr.is_loopback or addr.is_unspecified:
            continue
        out.append(
            [
                pid,
                label(app),
                label(exe),
                cat,
                peer,
                rx,
                tx,
                proto,
                "External" if addr.is_global else "Local / private",
                ip,
                (addresses or {}).get(ip),
            ]
        )
    return dict(ts=flows["ts"], seconds=flows.get("interval"), rows=out)


def router_status(router):
    if not router:
        return False
    if router.get("conflicts") or not router.get("match"):
        return "Conflict"
    if router.get("missing") or router.get("truncated"):
        return "Partial"
    return "Consistent"


def printer_scope(source, raw):
    if not source:
        return None
    gateway = source[0].get("gateway")
    mac = evidence93.neighbors(raw).get(gateway)
    return (gateway, mac) if mac else None


def wireless_printers(root):
    """Operator annotations are local evidence, never router associations."""
    from asterlane_core.permissions import private_bytes

    try:
        raw = private_bytes(root / "printer-links.json", 8192, secret=True)
        ids = json.loads(raw)["wireless"]
        if isinstance(ids, list) and len(ids) <= 128:
            return {
                value
                for value in ids
                if isinstance(value, str) and re.fullmatch("[a-f0-9]{32}", value)
            }
    except (OSError, TypeError, ValueError, KeyError, RecursionError):
        pass
    return set()


def read_arp():
    return arp_output(lambda: devices.command("/usr/sbin/arp", "-an"))


def cache_sample(now, errors):
    """An unavailable neighbor table must not discard the other address family."""
    try:
        raw = read_arp()
        observation = arp.inventory(raw, now)[0]
    except (OSError, subprocess.SubprocessError, ValueError):
        raw = ""
        observation = dict(state="Unavailable", count=None, ts=now, reason="IPv4 cache read failed")
    try:
        ipv6 = devices.command("/usr/sbin/ndp", "-an")
    except (OSError, subprocess.SubprocessError, ValueError):
        ipv6 = ""
        errors.append("IPv6 neighbor cache unavailable")
    return raw, devices.neighbors(raw + "\n" + ipv6), observation


def publish_arp(s, sample):
    fabric = s.get("fabric")
    if not isinstance(fabric, dict):
        return
    now = s["ts"]
    if not sample:
        sample = dict(state="Unavailable", count=None, ts=None, reason="Waiting for IPv4 cache")
    elif not 0 <= now - sample["ts"] <= 35:
        sample = dict(state="Unavailable", count=None, ts=sample["ts"], reason="IPv4 cache outside interval")
    # Links.snapshot is shared with the background sampler. Never modify its timestamp.
    fabric["network82"] = dict(fabric.get("network82") or {}, arpEvidence=sample)
    if isinstance(s.get("radio"), dict):
        s["radio"]["neighbors"] = sample["count"] if sample["state"] == "Observed" else None


def poll_printers(owner, stop):
    while not stop.is_set():
        try:
            raw = read_arp()
            scope = printer_scope(owner.source, raw)
            if not scope:
                owner.printers = None
                stop.wait(5)
                continue
            started = int(time.time())
            printers = printer_services.discover(stop, wireless_printers(owner.root))
            owner.printers = scope, started, printers
        except (OSError, ValueError, NotImplementedError, subprocess.SubprocessError):
            owner.printers = None
        stop.wait(45)


def merge_printers(view, source, raw, discovery):
    """Attach fresh print advertisements separately from router and ARP identities."""
    if not discovery:
        return
    scope, stamp, records = discovery
    if (
        not scope
        or not recent(stamp, view["ts"], 90)
        or view.get("gateway") != scope[0]
        or printer_scope(source, raw) != scope
    ):
        return
    view["printerAt"] = stamp
    cache = evidence93.neighbors(raw)
    nodes = {node["ip"]: node for node in view["rows"]}
    for printer in records:
        ip = printer["ip"]
        if not private(ip) or not recent(printer["ts"], view["ts"], 90):
            continue
        node = nodes.get(ip)
        if node is None:
            if len(nodes) >= 512:
                view["alerts"].append(["", "Print service inventory truncated"])
                break
            node = dict(ip=ip, via=[], sessions=[], events=[], sessionTimes=[], first=stamp)
            nodes[ip] = node
            view["rows"].append(node)
        identity = node.setdefault(
            "identity93",
            dict(
                title="",
                model="",
                rank=0,
                evidence=[],
                services=[],
                jobs=[],
                first=None,
                previous="",
            ),
        )
        if "Conflicting device records" in identity["evidence"] or (
            identity["rank"] >= 2
            and identity["title"]
            and identity["title"].casefold() != printer["title"].casefold()
        ):
            view["alerts"].append([ip, "Conflicting print service identities"])
            continue
        node["via"].append("Bonjour print service")
        mac = cache.get(ip)
        node["printer"] = dict(
            printer, neighborVendor=starlink91.vendor92(mac.hex()) if mac else ""
        )
        identity["title"] = printer["title"]
        identity["rank"] = max(2, identity["rank"])
        identity["evidence"].append("Bonjour print service")
        identity["services"] = sorted(set(identity["services"]) | set(printer["services"]))


def frame(t, source, feed, controller, cache, book, router=None, reports91=None, apps=None):
    net, flows, local, ports = source[:4]
    batch = source[4] if len(source) > 4 else {}
    flowAt = batch.get("flowAt", (apps or {}).get("ts"))
    if not recent(flowAt, t, 18):
        flows = []
        flowAt = None
    wiredAt = batch.get("wiredAt")
    wired = batch.get("wired") if recent(wiredAt, t, 18) else None
    nodes = {}
    warn = []

    def add(ip, origin):
        node = nodes.setdefault(ip, dict(ip=ip, via=[], sessions=[], events=[]))
        if origin not in node["via"]:
            node["via"].append(origin)
        return node

    if not recent(net.get("ts"), t):
        net = {}
        ports = []
    if private(net.get("gateway")):
        add(net["gateway"], "Default gateway")
    for kind, addr, iface, *rest in cache:
        for ip in addr.split(", "):
            if private(ip):
                add(ip, "Mac cache · " + iface)
    for ip, side, p, app, count in net.get("sessions", []):
        if private(ip):
            add(ip, "Mac TCP")["sessions"].append(
                ["Mac", app, str(p), side, count, None, None, None]
            )
    for name, ip, rx, tx in flows:
        if private(ip):
            add(ip, "Mac traffic")["sessions"].append(
                ["Mac", label(name), "", "Process", 1, rx, tx, None]
            )
    if feed and recent(feed["ts"], t):
        for ip, status, iface in feed["neighbors"]:
            if private(ip):
                add(ip, "NAS cache · " + label(status))
        for own, p, ip, rp, diff, rtt in feed["links"]:
            dest = add(own, "NAS endpoint")
            row = add(ip, "NAS TCP")
            row["sessions"].append(
                [
                    "NAS",
                    service(p) if p < 10000 else service(rp),
                    str(p) + " ↔ " + str(rp),
                    own,
                    1,
                    *(diff or [None] * 3),
                    rtt,
                ]
            )
            dest["sessions"].append(
                ["Client", service(p), str(p), ip, 1, *(diff or [None] * 3), rtt]
            )
            if diff and diff[2] > 100000 and diff[2] > 0.02 * diff[1]:
                warn.append([ip, "High retransmissions · check link quality"])
        if feed["limited"]:
            warn.append(["", "NAS feed truncated"])
    else:
        feed = None
    if router and recent(router.get("ts"), t, 30) and router.get("gateway") == net.get("gateway"):
        for c in router["clients"]:
            row = add(c["ip"], "Router · " + c["medium"])
            row["radio91"] = c
            if c["name"]:
                row["name"] = c["name"]
        if router_status(router) == "Conflict":
            warn.append(["", "Router inventory discrepancy"])
        elif router_status(router) == "Partial":
            warn.append(["", "Partial router address coverage"])
        router = {k: v for k, v in router.items() if k != "clients"}
    else:
        router = None
    events, leases = controller or ([], {})
    events = list(events)
    auditStats = {}
    for src, report in (reports91 or {}).items():
        if recent(report.get("ts"), t, 90):
            incoming, _ = audit(report, t, None)
            events.extend(incoming)
            auditStats[src] = {k: report[k] for k in ("ts", "count", "limited")}
    events.sort(key=lambda r: -r[1])
    for ip, name in leases.items():
        add(ip, "Lease").setdefault("name", name)
    for ip, *event in events:
        add(ip, "Service log")["events"].append(event)
        if (
            event[1] in ("denied", "delete")
            and not any(x[0] == ip and x[1].startswith(event[1]) for x in warn)
            or event[6] == "Digest mismatch"
        ):
            warn.append([ip, event[1] + " · " + event[6]])
    count = 0
    port_observed = False
    for switch in ports:
        if not recent(switch["ts"], t, 120):
            continue
        port_observed = True
        for p in switch["ports"]:
            count += 1
            name = switch["name"] + " / " + p["id"]
            for ip in p["clients"]:
                if private(ip):
                    add(ip, "Port · " + name + " · " + p["oper"])
            if p["speed"] and max(p.get("rx") or 0, p.get("tx") or 0) * 8 >= p["speed"] * 900000:
                warn.append(["", name + " ≥90% link load"])
    for node in nodes.values():
        node["sessionTimes"] = [
            feed["ts"]
            if row[0] in ("NAS", "Client")
            else flowAt
            if row[3] == "Process"
            else net.get("ts")
            for row in node["sessions"]
        ]
    ordered = sorted(
        nodes.values(),
        key=lambda n: (
            -len(n["events"]),
            -sum((s[5] or 0) + (s[6] or 0) for s in n["sessions"]),
            -len(n["sessions"]),
            n["ip"],
        ),
    )
    if len(ordered) > 512:
        warn.append(["", "Showing first 512 addresses"])
    return dict(
        ts=t,
        flowAt=flowAt,
        wiredAt=wiredAt if wired else None,
        wired92=wired or [None, None],
        omitted120=max(0, len(ordered) - 512),
        router=router,
        audit91=auditStats,
        apps91=apps if apps and recent(apps.get("ts"), t, 18) else {},
        mac=local,
        nas=feed and feed["ts"],
        ports=count,
        portObserved=port_observed,
        controller=bool(controller),
        rows=ordered[:512],
        alerts=warn[:64],
        route=net.get("interface"),
        gateway=net.get("gateway"),
        macAt=net.get("ts"),
    )


def plot92(v):
    r = v.get("router") or {}
    groups = r.get("bands") or [[None, None, 0]] * 2
    parts = [
        g[:2] if g[2] and g[2] == r["counts"][i + 1] and r.get("match") else [None, None]
        for i, g in enumerate(groups)
    ]
    return [
        v["ts"],
        r.get("down"),
        r.get("up"),
        *v.get("wired92", [None, None]),
        *parts[0],
        *parts[1],
    ]


def history92(db, end):
    return [
        plot92(json.loads(zlib.decompress(v)))
        for (v,) in db.execute(
            "select v from frames where t between ? and ? order by t limit 200", (end - 1800, end)
        )
    ]


class Map:
    def __init__(self, root, stop, monitor):
        self.root = root
        self.stop = stop
        self.monitor = monitor
        self.live = {}
        self.source = None
        self.arp_sample = None
        self.target = 0
        self.past = None
        self.first = 0
        self.error = ""
        self.feed = None
        self.router = None
        self.reports = {}
        self.apps = {}
        self.access = {}
        self.trend = []
        self.replay = []
        self.wired = [None, None]
        self.profiles92 = {}
        self.model92 = []
        self.cost94 = {}
        self.physical94 = {}
        self.changed94 = []
        if monitor and sys.platform == "darwin":
            threading.Thread(target=physical94.poll, args=(self, stop), daemon=True).start()
        self.printers = None
        if monitor and sys.platform == "darwin":
            threading.Thread(target=poll_printers, args=(self, stop), daemon=True).start()
        self.discovery93 = (0, {}, {})
        self.web93 = []
        self.ledger93 = []
        if monitor and sys.platform == "darwin":
            threading.Thread(target=evidence93.poll, args=(self, stop), daemon=True).start()
        if monitor:
            threading.Thread(target=access91.poll, args=(self, root, stop), daemon=True).start()
        if monitor:
            threading.Thread(target=starlink91.poll, args=(self, root, stop), daemon=True).start()
        if monitor and monitor.drive:
            threading.Thread(target=self.watch, daemon=True).start()
        threading.Thread(target=self.loop, daemon=True).start()

    def watch(self):
        drive = self.monitor.drive
        folder = drive / "Asterlane-Network"
        while not self.stop.is_set():
            feed, records, web = None, {}, []
            try:
                if drive.is_mount() and folder.resolve(strict=True) == folder:
                    now = int(time.time())
                    # Missing session data does not invalidate independent audit sources.
                    records = reports(folder, now)
                    web = evidence93.web_reports(folder, now, read)
                    feed = nas(folder, now)
            except (OSError, ValueError, KeyError, IndexError, TypeError, RuntimeError):
                pass
            self.feed, self.reports, self.web93 = feed, records, web
            self.stop.wait(6)

    def view(self, s, flows, addresses=None):
        if sys.platform == "darwin":
            publish_arp(s, self.arp_sample)
        self.cost94 = ((s.get("radio") or {}).get("wifi") or {}).get("paths94") or {}
        self.apps = traffic91(s, flows, addresses)
        jobs = {j[1]: j[0] for j in s["jobs"]}
        rates = (
            [
                (
                    "Kernel · PID 0" if pid == 0 else jobs.get(pid, "Unmatched PID " + str(pid)),
                    ip,
                    rx,
                    tx,
                )
                for pid, rx, tx, ip in flows.get("lan90", [])
            ]
            if flows and recent(flows.get("ts"), s["ts"], 18)
            else []
        )
        net = (s.get("fabric") or {}).get("network82") or {}
        self.wired = [s[k] * 8 if number(s.get(k)) != None else None for k in ("lanRx", "lanTx")]
        sensors = (s.get("fabric") or {}).get("sensors") or {}
        storage = [
            x
            for x in sensors.get("devices", [])
            if x.get("drive92") and recent(x.get("ts"), s["ts"], 90) and not x.get("failed")
        ]
        self.profiles92 = dict(
            interfaces={k: v for k, v in (addresses or {}).items() if private(k)},
            host=dict(
                model=self.model92, cores=s.get("cores"), ram=s.get("ram"), gpu=s.get("gpuCount")
            ),
            storage=storage[:16],
        )
        batch = dict(
            flowAt=(flows or {}).get("ts"),
            wiredAt=s["ts"],
            wired=self.wired,
            profiles=self.profiles92,
            apps=self.apps,
        )
        self.source = (net, rates, s["downloads85"].get("ip"), net.get("ports", []), batch)
        return dict(
            changed94=self.changed94,
            ledger93=self.ledger93,
            trend92=self.replay if self.target else self.trend,
            current91=self.apps,
            live=self.live,
            first=self.first,
            past=self.past,
            target=self.target,
            error=self.error,
        )

    def loop(self):
        try:
            try:
                self.model92 = devices.command(
                    "/usr/sbin/sysctl", "-n", "hw.model", "machdep.cpu.brand_string"
                ).splitlines()[:2]
            except Exception:
                pass
            path = self.root / "network90.sqlite"
            if path.is_symlink():
                raise ValueError()
            db = sqlite3.connect(path)
            os.chmod(path, 0o600)
            db.execute("CREATE TABLE IF NOT EXISTS frames(t INTEGER PRIMARY KEY, v BLOB)")
            db.execute("create table if not exists changes94(t integer, event text)")
            db.execute("create index if not exists changes94time on changes94(t)")
            previous94 = None
            evidence93.transaction_db(db)
            importError = ""
            try:
                evidence93.import_once(self.root, db, read)
            except Exception:
                importError = "History import failed"
            try:
                registry = evidence93.Registry(self.root, db)
            except Exception:
                registry = None
            self.trend = history92(db, int(time.time()))
            active = set()
            seen = {}
            previous = None
            cache = []
            last = 0
            while not self.stop.wait(0.5):
                target = self.target
                if target != previous:
                    previous = target
                    self.replay = history92(db, target) if target else []
                    hit = (
                        db.execute(
                            "SELECT v FROM frames WHERE t BETWEEN ? AND ? ORDER BY t DESC LIMIT 1",
                            (target - 20, target),
                        ).fetchone()
                        if target
                        else None
                    )
                    self.past = json.loads(zlib.decompress(hit[0])) if hit else None
                now = int(time.time())
                if not self.source or now - last < 10:
                    continue
                last = now
                errors = [importError] if importError else []
                ctl = None
                raw, cache, self.arp_sample = cache_sample(now, errors)
                try:
                    ctl = audit(
                        read(self.root / "audit90.json"),
                        now,
                        getattr(self.monitor, "book", None)
                        if not getattr(self.monitor, "fail", None)
                        else None,
                    )
                except FileNotFoundError:
                    pass
                except Exception:
                    errors.append("Audit export invalid or stale")
                source = self.source
                reports93 = self.reports
                batch = source[4] if len(source) > 4 else {}
                try:
                    v = frame(
                        now,
                        source,
                        self.feed,
                        ctl,
                        cache,
                        None,
                        self.router,
                        reports93,
                        batch.get("apps"),
                    )
                except Exception:
                    self.error = "Source rejected"
                    self.feed = None
                    continue
                if recent(self.access.get("ts"), now, 60):
                    v["access91"] = self.access
                for n in v["rows"]:
                    ip = n["ip"]
                    if ip not in active and self.live and n["sessions"]:
                        v["alerts"].append([ip, "New active address this run"])
                    if n["sessions"]:
                        active.add(ip)
                    seen.setdefault(ip, now)
                    n["first"] = seen[ip]
                if len(seen) > 4096:
                    active.clear()
                    seen = {r["ip"]: r["first"] for r in v["rows"]}
                v["profiles92"] = (
                    batch.get("profiles", {}) if recent(batch.get("wiredAt"), now, 35) else {}
                )
                try:
                    evidence93.ports(v, source, raw)
                    if registry:
                        registry.enrich(v, raw, self.discovery93)
                    else:
                        errors.append("Identity registry unavailable")
                except Exception:
                    errors.append("Identity or switch data unavailable")
                try:
                    merge_printers(v, source, raw, self.printers)
                except (TypeError, ValueError, KeyError):
                    errors.append("Printer evidence unavailable")
                try:
                    batches = [b for b in self.web93 if recent(b[0], now, 100)]
                    v["http93"] = len(batches)
                    if any(b[2] for b in batches):
                        v["httpLimited93"] = True
                    files = [
                        e
                        for e in reports93.get("files", {}).get("events", [])
                        if e["action"] == "upload"
                    ]
                    for ip, at, op, user, path, size, _, _, service, *_ in (ctl or ([], {}))[0]:
                        if op in ("upload", "write"):
                            files.append(
                                dict(
                                    ts=at,
                                    account=user,
                                    ip=ip,
                                    file=path,
                                    bytes=size,
                                    service=service,
                                )
                            )
                    evidence93.transactions(db, now, files, [row for b in batches for row in b[1]])
                    self.ledger93 = evidence93.ledger(db, now)
                except Exception:
                    errors.append("Upload history unavailable")
                    self.ledger93 = []
                try:
                    g, previous94 = physical94.combine(v, self.physical94, raw, previous94)
                    v["fabric94"] = g
                    for event in g["changes"]:
                        db.execute("insert into changes94 values(?,?)", (now, json.dumps(event)))
                    db.execute("delete from changes94 where t<?", (now - 604800,))
                    db.execute(
                        "delete from changes94 where rowid in (select rowid from changes94 order by t desc limit -1 offset 5000)"
                    )
                    self.changed94 = [
                        json.loads(x[0])
                        for x in db.execute("select event from changes94 order by t desc limit 160")
                    ]
                except Exception:
                    errors.append("Topology sample rejected")
                self.trend = [r for r in self.trend[-190:] if now - 1800 <= r[0] < now] + [
                    plot92(v)
                ]
                self.live = v
                self.error = " · ".join(errors)
                with db:
                    db.execute(
                        "INSERT OR REPLACE INTO frames VALUES(?,?)",
                        (now, zlib.compress(json.dumps(v).encode(), 2)),
                    )
                    db.execute("DELETE FROM frames WHERE t<?", (now - 604800,))
                    if (
                        db.execute("pragma page_count").fetchone()[0]
                        - db.execute("pragma freelist_count").fetchone()[0]
                    ) * db.execute("pragma page_size").fetchone()[0] > 160000000:
                        db.execute(
                            "DELETE FROM frames WHERE t IN (SELECT t FROM frames ORDER BY t LIMIT 500) AND t<?",
                            (now - 300,),
                        )
                    self.first = db.execute("SELECT min(t) FROM frames").fetchone()[0]
        except Exception:
            self.error = "Network archive unavailable"


def quality(s):
    t = s["ts"]
    checks = []

    def check(name, method, ok, stamp=None, expiry=18):
        at = t if stamp is None else stamp
        checks.append(
            [
                name,
                method,
                ok if isinstance(ok, str) else "In range" if ok else "Unavailable",
                at,
                expiry,
            ]
        )

    check("CPU", "Mach tick delta", number(s.get("cpu"), 100) != None)
    check("GPU", "AGX utilization", number(s.get("gpu"), 100) != None)
    check("Memory", "Kernel pressure", s.get("pressure") in ("Normal", "Elevated", "Critical"))
    check(
        "Disk I/O", "Block driver delta", all(number(s.get(x)) != None for x in ("read", "write"))
    )
    check(
        "Network",
        "Interface byte deltas",
        all(number(s.get(x)) != None for x in ("physicalRx", "physicalTx")),
    )
    power = s.get("power") or {}
    check(
        "Battery",
        "Charge level",
        number(power.get("level"), 100) != None,
        power.get("stamp") or 0,
        100,
    )
    disk = s.get("storageCheck") or {}
    check(
        "Storage",
        "APFS vs filesystem",
        "Consistent" if disk.get("match") else "Review" if disk else False,
        disk.get("at", 0),
        120,
    )
    d = s.get("downloads85") or {}
    b = d.get("browser", [])
    known = sum(x.get("total") != None for x in b)
    check(
        "Browser",
        "Published byte counters",
        str(known) + " of " + str(len(b)) + " totals" if b else "No partials",
        d.get("ts", 0),
    )
    for key, title in [("mirror", "GLM"), ("deep95", "DeepSeek")]:
        m = d.get(key)
        if m:
            check(
                title,
                "Manifest receipts",
                "Conflict" if m.get("mismatch") else "Complete" if m.get("complete") else "Partial",
                d.get("ts") if m.get("complete") else m["ts"],
                120,
            )
    a = (s.get("network90") or {}).get("live") or {}
    r = a.get("router") or {}
    check("Router", "Diagnostic vs client counts", router_status(r), r.get("ts", 0), 35)
    check("WAN", "Terminal counters", "Reported" if "down" in r else False, r.get("ts", 0), 35)
    check(
        "Switch", "Managed port export", "Reported" if a.get("ports") else False, a.get("ts", 0), 35
    )
    for key in ("files", "smb"):
        q = a.get("audit91", {}).get(key, {})
        check("NAS " + key, "Filtered log", "Reporting" if q else False, q.get("ts", 0), 90)
    check(
        "NAS",
        "TCP counters",
        "Observed" if a.get("nas") and t - a["nas"] <= 20 else "Delayed" if a.get("nas") else False,
        a.get("nas", 0) or 0,
        35,
    )
    return checks
