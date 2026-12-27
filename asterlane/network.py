"""Opt-in local interface evidence and user-supplied router snapshots."""

import ipaddress
import json
import os
import re
import socket
import stat
import time

import psutil

from .fabric import Fabric
from .operations import read_report


def address(value):
    try:
        if not isinstance(value, str):
            return None
        addr = ipaddress.ip_address(value)
        if addr.is_multicast or addr.is_unspecified or addr.is_loopback:
            return None
        return str(addr)
    except (TypeError, ValueError):
        return None


def label(value):
    return "".join(c for c in value[:80] if c.isprintable()) if isinstance(value, str) else ""


def bands(report, now):
    stamp = report.get("ts")
    rows = report.get("bands")
    if type(stamp) not in (float, int) or not 0 <= now - stamp <= 90:
        raise ValueError("Outdated router report")
    if not isinstance(rows, list) or len(rows) > 16:
        raise ValueError("Invalid bands")
    output = []
    budget = 512
    for row in rows:
        clients = row.get("clients", [])
        count = row.get("count")
        if type(count) is not int or not 0 <= count <= 65535 or not isinstance(clients, list):
            raise ValueError("Invalid client list")
        budget -= len(clients)
        if budget < 0:
            raise ValueError("Inventory too large")
        output.append(
            {
                "name": label(row.get("name")),
                "count": count,
                "clients": [
                    {
                        "name": label(c.get("name")),
                        "ip": address(c.get("ip")),
                        "vendor": label(c.get("vendor")),
                    }
                    for c in clients
                ],
            }
        )
    return output


def _listeners():
    rows = []
    for item in psutil.net_connections(kind="inet"):
        if not item.laddr or item.raddr:
            continue
        if item.type == socket.SOCK_STREAM and item.status != psutil.CONN_LISTEN:
            continue
        rows.append(
            {
                "pid": item.pid,
                "address": item.laddr.ip,
                "port": item.laddr.port,
                "protocol": "TCP" if item.type == socket.SOCK_STREAM else "UDP",
                "state": "Listening" if item.status == psutil.CONN_LISTEN else "Bound",
            }
        )
        if len(rows) == 512:
            break
    return rows


class Network:
    def __init__(self, router=None, listeners=False, encounters=False):
        self.fabric = Fabric(encounters)
        self.router = router
        self.listeners = listeners
        self.previous = {}
        self.last = 0

    def sample(self):
        now = time.monotonic()
        elapsed = now - self.last
        result = {
            "ts": int(time.time()),
            "interfaces": [],
            "printers": [],
            "sockets": [],
            "bands": [],
            "errors": [],
        }
        try:
            stats = psutil.net_if_stats()
            addresses = psutil.net_if_addrs()
            counters = psutil.net_io_counters(pernic=True, nowrap=False) or {}
            for name, interface in list(stats.items())[:128]:
                prior, current = self.previous.get(name), counters.get(name)

                def rate(field, prior=prior, current=current):
                    if not prior or not current or not 0 < elapsed <= 10:
                        return None
                    delta = getattr(current, field) - getattr(prior, field)
                    return round(delta / elapsed) if delta >= 0 else None

                result["interfaces"].append(
                    {
                        "name": label(name),
                        "up": interface.isup,
                        "speed": interface.speed if interface.speed > 0 else None,
                        "rx": rate("bytes_recv"),
                        "tx": rate("bytes_sent"),
                        "addresses": [
                            a.address
                            for a in addresses.get(name, [])
                            if a.family in (socket.AF_INET, socket.AF_INET6)
                        ][:12],
                    }
                )
            self.previous, self.last = counters, now
        except (psutil.Error, OSError, NotImplementedError):
            self.previous = {}
            result["errors"].append("Interface data unavailable")
        if self.listeners:
            try:
                result["sockets"] = _listeners()
                if len(result["sockets"]) == 512:
                    result["errors"].append("Showing at most 512 local endpoints")
            except (psutil.Error, OSError, NotImplementedError):
                result["errors"].append("Socket access unavailable")
        if self.router:
            try:
                report = read_report(self.router)
                result["bands"] = bands(report, time.time())
                result["routerAt"] = report["ts"]
                if "fabric" in report:
                    try:
                        private = read_report(self.router, private=True)
                        if private != report:
                            raise ValueError
                        result["fabric"] = self.fabric.collect(private["fabric"], time.time())
                    except (ValueError, OSError, TypeError):
                        result["errors"].append("Extended evidence requires a valid private report")
            except (OSError, AttributeError, TypeError, ValueError, RecursionError):
                result["errors"].append("Router snapshot missing, invalid or older than 90 seconds")
        return result


def _wireless_ids(report):
    ids = report.get("wireless", [])
    if (
        not isinstance(ids, list)
        or len(ids) > 128
        or not all(
            isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value) and int(value, 16)
            for value in ids
        )
    ):
        raise ValueError("Invalid wireless printer list")
    return set(ids)


def printer_links(path):
    """Only an explicit private file can express an operator confirmation."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_size > 16384
        ):
            raise ValueError("Expected a private printer list")
        raw = stream.read(16385)
        if (
            len(raw) != info.st_size
            or os.fstat(fd).st_mtime_ns != info.st_mtime_ns
            or not os.path.samestat(info, path.lstat())
        ):
            raise ValueError("Printer list changed")
    report = json.loads(raw)
    if not isinstance(report, dict) or "wireless" not in report:
        raise ValueError("Missing wireless printer list")
    return _wireless_ids(report)


def printer_view(stop, links=None, router=None):
    from .printer_services import discover

    wireless = {}
    stamp = None
    links_unavailable = False
    if router:
        try:
            report = read_report(router)
            wireless = dict.fromkeys(_wireless_ids(report), "router")
            stamp = report["ts"]
        except (OSError, TypeError, ValueError):
            pass
    if links:
        try:
            wireless.update(dict.fromkeys(printer_links(links), "operator"))
        except (OSError, TypeError, ValueError, RecursionError):
            links_unavailable = True
    return [
        {
            "name": p["title"],
            "wireless": p["wireless"],
            "linksUnavailable": links_unavailable,
            "wirelessAt": stamp if p["wireless"] == "router" else None,
            "host": p["host"],
            "ip": p["ip"],
            "port": p["port"],
            "configured": bool(p["queue"]),
            "ts": p["ts"],
        }
        for p in discover(stop, wireless)
    ]
