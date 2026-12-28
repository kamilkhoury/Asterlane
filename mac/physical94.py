"""Site-scoped physical and logical topology. Never infer reachability from shared subnets."""

import time
import re
import hashlib
import hmac
import ipaddress
import subprocess
import collections
from pathlib import Path
import managed94
from asterlane_core import arp as arp_cache
from asterlane_core.topology import arp_output
from links82 import label, number, ports
from sensors81 import readjson


def cmd(*args):
    return subprocess.check_output(
        args,
        timeout=3,
        stderr=subprocess.DEVNULL,
        env=dict(PATH="/usr/bin:/bin:/usr/sbin:/sbin", LC_ALL="C"),
    ).decode(errors="replace")


def valid(x):
    if not isinstance(x, str) or not re.fullmatch("[A-Za-z0-9_.-]{1,64}", x):
        raise ValueError()
    return x


def fresh(t, at, age=120):
    return type(at) == int and -3 <= t - at <= age


def parse(raw, routes, arp, hardware, default, secret, costs):
    portsByName = {
        name: kind for kind, name in re.findall(r"Hardware Port: ([^\n]+)\nDevice: (\w+)", hardware)
    }
    gateways = {i: g for g, i in re.findall(r"(?m)^default\s+([\d.]+)\s+\S+\s+(\w+)", routes)}
    # Retain the original spelling for existing site fingerprints, reject conflicts.
    bindings = arp_cache.inventory(arp, 0)[1]
    addresses = {
        (i, g): m.lower()
        for g, m, i in re.findall(r"\(([\d.]+)\) at ([\da-fA-F:]+) on (\w+)", arp)
        if (mac := arp_cache.unicast(m)) and bindings.get((g, i)) == {mac}
    }
    rows = []
    for block in re.split(r"\n(?=\w+: flags)", raw):
        i = block.split(":")[0]
        kind = portsByName.get(i, "")
        primary = i == default
        if i.startswith("lo") or not re.fullmatch(r"[a-zA-Z]+\d+", i):
            continue
        wifi = kind == "Wi-Fi"
        usb = any(x in kind.lower() for x in ("iphone", "android", "rndis"))
        medium = (
            "Wi-Fi"
            if wifi
            else "USB tether"
            if usb
            else "Tunnel"
            if i.startswith(("utun", "ppp"))
            else "Ethernet"
            if "base" in block or "Ethernet" in kind
            else kind or "Virtual"
        )
        cost = costs.get("wireless" if wifi else "default" if primary else "", {}) or {}
        if not cost.get("available"):
            cost = {}
        for address, mask in re.findall(r"\binet ([\d.]+).*?netmask (0x[0-9a-fA-F]+)", block)[:4]:
            try:
                net = ipaddress.ip_network(
                    (address, str(ipaddress.IPv4Address(int(mask, 16)))), strict=False
                )
            except ValueError:
                continue
            gateway = gateways.get(i, "")
            mac = addresses.get((i, gateway), "")
            speed = re.search(r"\b(\d+)base", block)
            key = str(net) + "|" + (gateway + "|" + mac if mac else i + "|unresolved")
            scope = hmac.new(secret, key.encode(), hashlib.sha256).hexdigest()[:20]
            rows.append(
                dict(
                    iface=i,
                    active="status: inactive" not in block and "UP" in block.split("\n")[0],
                    kind=medium,
                    address=address,
                    cidr=str(net),
                    gateway=gateway,
                    scope=scope,
                    pinned=bool(mac),
                    primary=primary,
                    speed=int(speed[1]) if speed else None,
                    duplex="Full"
                    if "full-duplex" in block
                    else "Half"
                    if "half-duplex" in block
                    else "",
                    expensive=cost.get("expensive"),
                    constrained=cost.get("constrained"),
                    tether=usb,
                )
            )
    return rows[:48]


def interfaces(costs=None, secret=None):
    if secret is None:
        secret = (Path.home() / "Library/Application Support/Asterlane/identity93.key").read_bytes()
    raw = cmd("/sbin/ifconfig", "-a")
    routes = cmd("/usr/sbin/netstat", "-rn", "-f", "inet")
    try:
        arp = arp_output(lambda: cmd("/usr/sbin/arp", "-an"))
    except (OSError, subprocess.SubprocessError, ValueError):
        arp = ""
    hw = cmd("/usr/sbin/networksetup", "-listallhardwareports")
    try:
        default = re.search(r"interface: (\w+)", cmd("/sbin/route", "-n", "get", "default"))[1]
    except Exception:
        default = ""
    return parse(raw, routes, arp, hw, default, secret, costs or {})


def normalize(data, t, locals94=()):
    if (
        not isinstance(data, dict)
        or len(data.get("networks", [])) > 48
        or len(data.get("links", [])) > 128
    ):
        raise ValueError()
    nets = {}
    edges = []
    total = 0
    for x in data.get("networks", []):
        key = valid(x["id"])
        if key in nets or key.startswith("local-"):
            raise ValueError()
        cidrs = [str(ipaddress.ip_network(a, strict=True)) for a in x.get("cidrs", [])[:16]]
        gateway = str(ipaddress.ip_address(x["gateway"])) if x.get("gateway") else ""
        if (
            gateway
            and cidrs
            and not any(ipaddress.ip_address(gateway) in ipaddress.ip_network(n) for n in cidrs)
        ):
            raise ValueError()
        points = []
        for z in x.get("devices", []):
            ip = ipaddress.ip_address(z["ip"])
            if not any(ip in ipaddress.ip_network(n) for n in cidrs):
                raise ValueError()
            points.append([str(ip), label(z.get("name")), label(z.get("medium"))])
        if len(set(a[0] for a in points)) != len(points):
            raise ValueError()
        total += len(points)
        if total > 1024:
            raise ValueError()
        nets[key] = dict(
            id=key,
            name=label(x.get("name")) or key,
            site=label(x.get("site")),
            cidrs=cidrs,
            gateway=gateway,
            provider=label(x.get("provider")),
            vlan=label(x.get("vlan")),
            kind=label(x.get("kind")),
            devices=points,
            source=label(x.get("source")) or "Declared",
            fresh=fresh(t, x.get("ts")),
            ts=x.get("ts") if type(x.get("ts")) == int else None,
            interfaces=[],
            switches=[],
        )
        for s in ports(x.get("switches", []), t):
            total += len(s["ports"])
            if total > 1536:
                raise ValueError()
            if fresh(t, s["ts"]):
                nets[key]["switches"].append(s)
    for x in data.get("links", []):
        a, b = x["from"], x["to"]
        if a == b:
            raise ValueError()
        if any(x not in nets and not re.fullmatch("local-[a-f0-9]{20}", valid(x)) for x in (a, b)):
            raise ValueError()
        if any(x not in nets and x not in locals94 for x in (a, b)):
            continue
        recent = fresh(t, x.get("ts"))
        state = (
            x.get("state")
            if recent and x.get("state") in ("up", "down", "degraded")
            else "unverified"
        )
        edges.append(
            dict(
                a=a,
                b=b,
                kind=label(x.get("kind")) or "Path",
                direction="both" if x.get("bidirectional") is True else "one-way",
                state=state,
                source=label(x.get("source")) or "Declared",
                speed=number(x.get("mbps")),
                latency=number(x.get("latencyMs")) if recent else None,
            )
        )
    return nets, edges


def beacons(root, a, t):
    path = root / ("adjacent94-" + a["iface"] + ".json")
    if not path.exists():
        return [], "Capture not running"
    try:
        x = readjson(path)
        if x["scope"] != a["scope"] or not fresh(t, x["ts"], 370):
            return [], "Previous capture expired"
        hits = {}
        for r in x["rows"][:32]:
            if (
                r["protocol"] not in ("LLDP", "CDP")
                or type(r["ttl"]) != int
                or not 0 <= r["ttl"] <= 300
            ):
                continue
            key = (label(r["device"]), label(r["port"]), r["protocol"])
            if not r["ttl"] or not fresh(t, r["ts"], r["ttl"]):
                hits.pop(key, None)
                continue
            hits[key] = dict(
                name=label(r["name"]),
                model=label(r["model"]),
                port=key[1],
                protocol=key[2],
                bridge=r["bridge"] is True,
                until=r["ts"] + r["ttl"],
            )
        return list(hits.values()), "Observed" if hits else "No current advertisement"
    except Exception:
        return [], "Invalid capture"


def groups(local, config, t, root):
    nets, edges = normalize(
        config, t, {"local-" + a["scope"] for a in local if a["active"] and a["pinned"]}
    )
    bindings = config.get("bindings", {})
    for a in local:
        key = "local-" + a["scope"]
        meta = bindings.get(a["scope"], {}) if a["pinned"] else {}
        n = nets.setdefault(
            key,
            dict(
                id=key,
                name=label(meta.get("name")) or a["cidr"],
                site=label(meta.get("site")) or "This Mac",
                cidrs=[a["cidr"]],
                gateway=a["gateway"],
                provider=label(meta.get("provider")),
                vlan=label(meta.get("vlan")),
                kind=label(meta.get("kind")),
                interfaces=[],
                devices=[],
                source="Local interface",
                fresh=True,
                ts=t,
                switches=[],
            ),
        )
        if a["kind"] == "Ethernet":
            a["neighbors"], a["capture"] = beacons(root, a, t)
        if meta.get("hotspot") is True:
            a["tether"] = True
        n["interfaces"].append(a)
    return nets, edges


def poll(owner, stop):
    last = 0
    cached = []
    errors = []
    prior = {}
    while not stop.is_set():
        try:
            t = int(time.time())
            root = owner.root
            secret = (root / "identity93.key").read_bytes()
            local = interfaces(owner.cost94, secret)
            try:
                prior = traffic(local, cmd("/usr/sbin/netstat", "-ibn"), t, prior)
            except Exception:
                prior = {}
            p = root / "topology94.json"
            issues = []
            try:
                config = readjson(p) if p.exists() else {}
                nets, edges = groups(local, config, t, root)
            except Exception:
                config = {}
                nets, edges = groups(local, {}, t, root)
                issues.append("Invalid topology export")
            allowed = {
                a["scope"]: a
                for a in local
                if a["active"]
                and a["pinned"]
                and a["primary"]
                and a["kind"] == "Ethernet"
                and not a["tether"]
                and a["expensive"] is not True
                and a["constrained"] is not True
            }
            specs = config.get("snmp", [])
            if not isinstance(specs, list) or len(specs) > 8:
                issues.append("Invalid switch settings")
                specs = []
            if specs and t - last >= 60:
                last = t
                cached = []
                errors = []
                for spec in specs:
                    if stop.is_set():
                        return
                    try:
                        a = allowed[spec["scope"]]
                        row = managed94.poll(
                            root, spec, a, lambda: interfaces(owner.cost94, secret), stop
                        )
                        cached.append((a["scope"], row))
                    except Exception:
                        errors.append("Switch unavailable or outside trusted Ethernet scope")
            if specs:
                issues.extend(errors)
                for k, s in cached:
                    if k in allowed and fresh(t, s["ts"]):
                        nets["local-" + k]["switches"].extend(ports([s], t))
            owner.physical94 = dict(ts=t, nets=list(nets.values()), links=edges, issues=issues)
        except Exception:
            owner.physical94 = dict(
                ts=int(time.time()), nets=[], links=[], issues=["Network sample unavailable"]
            )
        stop.wait(10)


def combine(v, sample, raw, previous):
    import copy
    import evidence93

    t = v["ts"]
    if not sample or not fresh(t, sample.get("ts"), 35):
        return dict(nets=[], links=[], issues=["Waiting for route inventory"], changes=[]), previous
    g = copy.deepcopy(sample)
    events = []
    seen = {}
    prev = previous or {}
    primary = None
    for n in g["nets"]:
        if any(a["primary"] and a["active"] for a in n["interfaces"]):
            primary = n

    def observe(key, value, desc):
        seen[key] = value
        if key in prev and prev[key] != value:
            events.append([t, desc, prev[key], value])
        elif prev and key not in prev:
            events.append([t, desc, "Unobserved", value])

    observe(
        "route",
        primary["name"] + " · " + primary["id"][-6:] if primary else "No IPv4 default",
        "Default network",
    )
    for n in g["nets"]:
        scope = n["id"]
        tag = n["name"] + " · "
        direct = collections.defaultdict(list)
        for a in n["interfaces"]:
            observe(
                scope + "@" + a["iface"],
                a["address"]
                + " · "
                + ("offline" if not a["active"] else "primary" if a["primary"] else "alternate")
                + (" · metered" if a["expensive"] else "")
                + (" · low data" if a["constrained"] else ""),
                tag + a["iface"],
            )
            if a["speed"] and a["active"]:
                observe(
                    scope + "@speed" + a["iface"],
                    str(a["speed"]) + " Mbps",
                    tag + a["iface"] + " speed",
                )
            a["neighbors"] = [r for r in a.get("neighbors", []) if r["until"] > t]
        if n is primary and n["gateway"] == v.get("gateway"):
            if v.get("router") and any(a["pinned"] for a in n["interfaces"]):
                n["provider"] = "Starlink"
                n["router"] = v["router"].get("model")
                n["devices"] = [
                    [
                        r["ip"],
                        (r.get("identity93") or {}).get("title") or r.get("name", ""),
                        r["radio91"]["medium"],
                    ]
                    for r in v["rows"]
                    if "radio91" in r
                ]
            n["legacy"] = True
        if not n["devices"] and n["interfaces"]:
            n["devices"] = [
                [a["address"], "This Mac · " + a["iface"], a["kind"]] for a in n["interfaces"]
            ]
        panels = []
        portsByName = {}
        for sw in n.pop("switches"):
            if not fresh(t, sw["ts"]):
                continue
            device = sw["name"]
            tab = dict(
                name=device,
                source=sw["source"],
                ts=sw["ts"],
                ports=[],
                kind="Managed" if sw["source"] == "SNMPv3 authPriv" else "Controller export",
            )
            panels.append(tab)
            portsByName[device] = tab
            tmp = dict(ts=t, rows=[], alerts=[])
            evidence93.ports(
                tmp,
                [{"ts": t}, None, None, [sw]],
                raw if n is primary and len([x for x in g["nets"] if x["interfaces"]]) == 1 else "",
            )
            for p, q in zip(tmp["switches93"], sw["ports"]):
                p.update(
                    errors=q["errors"],
                    rx=q["rx"],
                    tx=q["tx"],
                    cable=q.get("cable", ""),
                    admin=q["admin"],
                    poe=q["poe"],
                )
                tab["ports"].append(p)
        if n.get("legacy"):
            for p in v.get("switches93", []):
                key = p["switch"]
                if key not in portsByName:
                    portsByName[key] = dict(
                        name=key, source=p["source"], ts=p["ts"], ports=[], kind="Controller export"
                    )
                    panels.append(portsByName[key])
                if not any(x["port"] == p["port"] for x in portsByName[key]["ports"]):
                    portsByName[key]["ports"].append(dict(p))
        evidence = []
        wireless = {
            row[0] for row in n["devices"] if re.search(r"GHz|Wi-Fi|wireless", row[2], re.I)
        }
        for tab in panels:
            for p in tab["ports"]:
                key = scope + "|" + tab["name"] + "|" + p["port"]
                desc = tag + tab["name"] + " / " + p["port"]
                observe(key, p["state"] + " · " + str(p["speed"] or "?") + " Mbps", desc)
                issues = []
                if p["role"] == "Direct access":
                    for addr in p["clients"]:
                        direct[addr].append(p)
                if p["state"] == "down" and p.get("admin") == "up":
                    issues.append("Admin up, link down")
                if p.get("cable") in ("open", "short", "fault"):
                    issues.append("Reported cable fault")
                if (
                    p["speed"]
                    and max(p.get("rx") or 0, p.get("tx") or 0) * 8 >= p["speed"] * 900000
                ):
                    issues.append("At least 90% utilization")
                if p.get("errors") is not None:
                    k = "errors:" + key
                    seen[k] = p["errors"]
                    if k in prev and p["errors"] > prev[k]:
                        issues.append("Errors +" + str(p["errors"] - prev[k]))
                p["issues"] = issues
                if issues and prev.get("health:" + key) != issues:
                    events.append([t, desc, "Health", ", ".join(issues)])
                seen["health:" + key] = issues
        for ip, entries in direct.items():
            if len(entries) > 1 or ip in wireless:
                for p in entries:
                    p["role"] = "Conflict"
                    p["issues"].append("Inconsistent endpoint evidence")
            else:
                p = entries[0]
                observe(
                    scope + "|client|" + ip,
                    p["switch"] + " / " + p["port"],
                    tag + ip + " attachment",
                )
        for a in n["interfaces"]:
            for adv in a["neighbors"]:
                evidence.append(
                    [
                        a["iface"],
                        adv["name"],
                        adv["port"],
                        adv["protocol"],
                        "Bridge advertised" if adv["bridge"] else "Neighbor",
                        adv["model"],
                    ]
                )
                observe(
                    scope + "|adj|" + a["iface"] + "|" + adv["protocol"],
                    adv["name"] + " / " + adv["port"],
                    tag + a["iface"] + " neighbor",
                )
        n["panels"] = panels
        n["evidence"] = evidence
        n["gap"] = bool(
            any(a["kind"] == "Ethernet" and a["active"] for a in n["interfaces"])
            and not evidence
            and not panels
        )
    for link in g["links"]:
        observe(
            "link|" + link["a"] + "|" + link["b"] + "|" + link["kind"],
            link["state"],
            link["a"] + " → " + link["b"],
        )
    for key in prev.keys() - seen.keys():
        if not key.startswith(("health:", "errors:")):
            events.append([t, key, "Last observed", "No current evidence"])
    g["changes"] = events[:64]
    g["primary"] = primary["id"] if primary else ""
    return g, seen


def traffic(local, raw, t, prior):
    # Link totals include LAN traffic. Never bridge counter resets or a change in network scope.
    counters = {}
    next_sample = {}
    for line in raw.splitlines():
        parts = line.split()
        if (
            len(parts) >= 10
            and parts[2].startswith("<Link#")
            and parts[-5].isdigit()
            and parts[-2].isdigit()
        ):
            counters[parts[0].rstrip("*")] = (int(parts[-5]), int(parts[-2]))
    for a in local:
        key = (a["scope"], a["iface"])
        total = counters.get(a["iface"])
        if total is None or not a["active"]:
            continue
        old = prior.get(key)
        start = t
        used = [0, 0]
        if old and 0 < t - old[0] <= 45 and all(x >= y for x, y in zip(total, old[1])):
            start = old[2]
            delta = [x - y for x, y in zip(total, old[1])]
            used = [x + y for x, y in zip(old[3], delta)]
            a.update(rates=[round(x / (t - old[0])) for x in delta], used=used, since=start)
        next_sample[key] = (t, total, start, used)
    return next_sample
