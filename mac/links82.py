"""Read-only route, LAN session summaries and authorized switch exports. No polling remote ports."""

import ipaddress
import sys
import time
import subprocess
import os
import threading
import collections
from pathlib import Path
from sensors81 import readjson


def command(*args):
    return subprocess.check_output(args, timeout=3, stderr=subprocess.DEVNULL).decode(
        errors="replace"
    )


def label(v):
    return " ".join(str(v or "").split())[:96]


def lan(ip):
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        return a.is_private and not (a.is_loopback or a.is_unspecified or a.is_multicast)
    except ValueError:
        return False


def parse(raw):
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) < 6 or parts[0] != "tcp4" or parts[5] != "ESTABLISHED":
            continue
        try:
            local, lp = parts[3].rsplit(".", 1)
            peer, rp = parts[4].rsplit(".", 1)
            if lan(peer):
                yield local, int(lp), peer, int(rp)
        except ValueError:
            continue


def sessions():
    if sys.platform == "darwin":
        from origin import socket_report

        from asterlane_core.topology import tcp_output
        report = socket_report(tcp_output(lambda: command("/usr/sbin/netstat", "-an", "-p", "tcp")))
        return list(parse(report))
    import psutil

    return [
        (x.laddr.ip, x.laddr.port, x.raddr.ip, x.raddr.port)
        for x in psutil.net_connections(kind="tcp")
        if x.raddr and x.status == "ESTABLISHED" and lan(x.raddr.ip)
    ]


def gateway():
    if sys.platform == "darwin":
        import observatory

        return observatory.default_route()
    if sys.platform.startswith("linux"):
        for line in Path("/proc/net/route").read_text().splitlines()[1:]:
            a = line.split()
            if a[1] == "00000000" and int(a[3], 16) & 1:
                return a[0], str(ipaddress.IPv4Address(bytes.fromhex(a[2])[::-1]))
    if os.name == "nt":
        out = command(
            str(Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"),
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "(Get-NetIPConfiguration | Where-Object IPv4DefaultGateway | Select-Object -First 1) | ForEach-Object { $_.InterfaceAlias; $_.IPv4DefaultGateway.NextHop }",
        ).splitlines()
        if len(out) == 2:
            return tuple(out)
    return None, None


def aggregate(rows):
    names = {
        22: "SSH",
        445: "SMB",
        443: "HTTPS",
        80: "HTTP",
        631: "IPP",
        9100: "Print",
        3389: "RDP",
        2049: "NFS",
        9999: "Management",
        53: "DNS",
    }
    counts = collections.Counter()
    for local, lp, peer, rp in rows:
        if not lan(peer) or not (0 < lp <= 65535 and 0 < rp <= 65535):
            continue
        key = (
            ("Local", lp)
            if lp in names and rp not in names
            else ("Peer", rp)
            if rp in names and lp not in names
            else ("Pair", str(lp) + " ↔ " + str(rp))
        )
        counts[peer, *key, names.get(key[1], "Unknown")] += 1
    return [[*k, v] for k, v in counts.most_common(128)]


def number(v, hi=1e16):
    return v if type(v) in (int, float) and 0 <= v <= hi else None


def ports(data, now):
    if not isinstance(data, list) or len(data) > 64:
        raise ValueError()
    devices = []
    ids = set()
    total = 0
    for device in data:
        name = label(device["name"])
        source = label(device["source"])
        ts = number(device["ts"], now + 10)
        if not name or name in ids or not ts or not source:
            raise ValueError()
        ids.add(name)
        seen = set()
        rows = []
        for p in device["ports"]:
            key = label(p["id"])
            total += 1
            if not key or key in seen or total > 1024:
                raise ValueError()
            seen.add(key)

            def state(k):
                return (
                    p.get(k)
                    if p.get(k) in ("up", "down", "testing", "dormant", "disabled")
                    else "unknown"
                )

            peers = p.get("clients", [])
            if type(peers) != list:
                raise ValueError()
            rows.append(
                dict(
                    id=key,
                    cable=p.get("cable")
                    if p.get("cable") in ("ok", "open", "short", "fault")
                    else "",
                    role=label(p.get("role")),
                    direct=p.get("direct") is True,
                    admin=state("admin"),
                    oper=state("oper"),
                    speed=number(p.get("mbps"), 1e7),
                    vlan=label(p.get("vlan")),
                    peer=label(p.get("lldp")),
                    clients=[label(a) for a in peers[:24]],
                    learned=len(peers),
                    errors=number(p.get("errors")),
                    rx=number(p.get("rxBps")),
                    tx=number(p.get("txBps")),
                    poe=number(p.get("poeW"), 1000),
                    description=label(p.get("description")),
                )
            )
        devices.append(
            dict(
                name=name,
                ts=ts,
                source=source,
                role=label(device.get("role")) or "Switch",
                ports=rows,
            )
        )
    return devices


class Links:
    def __init__(self, folder, stop):
        self.snapshot = {}
        self.folder = folder
        threading.Thread(target=self.loop, args=(stop,), daemon=True).start()

    def loop(self, stop):
        while not stop.is_set():
            v = {"ts": int(time.time()), "issues": [], "ports": [], "sessionsObserved": False}
            if sys.platform != "darwin":
                v["arpEvidence"] = dict(
                    state="Unsupported", count=None, ts=v["ts"], reason="Mac IPv4 observer unavailable"
                )
            try:
                v["interface"], v["gateway"] = gateway()
            except Exception:
                v["issues"].append("Route unavailable")
            try:
                v["sessions"] = aggregate(sessions())
                v["sessionsObserved"] = True
            except Exception:
                v["issues"].append("LAN session counters unavailable")
            try:
                f = self.folder / "ports82.json"
                if f.exists():
                    v["ports"] = ports(readjson(f), v["ts"])
            except Exception:
                v["issues"].append("Invalid port export · check ports82.json")
            self.snapshot = v
            stop.wait(10)
