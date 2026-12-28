"""Read-only SNMPv3 adapter for explicitly configured local switch management IPs."""

import os
import subprocess
import re
import ipaddress
import stat
import time
from links82 import label

OIDS = {
    "name": "1.3.6.1.2.1.1.5",
    "model": "1.3.6.1.2.1.1.1",
    "if": "1.3.6.1.2.1.31.1.1.1.1",
    "oper": "1.3.6.1.2.1.2.2.1.8",
    "speed": "1.3.6.1.2.1.31.1.1.1.15",
    "base": "1.3.6.1.2.1.17.1.4.1.2",
    "fdb": "1.3.6.1.2.1.17.4.3.1.2",
    "errors": "1.3.6.1.2.1.2.2.1.14",
}


def values(oid, lines):
    result = {}
    for line in lines.splitlines():
        a, sep, b = line.partition(" = ")
        a = a.lstrip(".")
        if not sep or not a.startswith(oid + ".") or "No Such" in b:
            continue
        index = a[len(oid) + 1 :]
        if not re.fullmatch(r"[0-9.]{1,80}", index):
            continue
        result[index] = label(re.sub(r"^[A-Za-z0-9-]+: ", "", b).strip('"'))
        if len(result) > 4096:
            raise ValueError()
    return result


def number(x):
    return int(x) if isinstance(x, str) and x.isdigit() and len(x) <= 12 else None


def normalize(tables, spec, now):
    t = tables
    ports = {}
    for idx, title in t["if"].items():
        if not title or not idx.isdigit():
            continue
        ports[idx] = dict(
            id=title,
            oper={"1": "up", "2": "down", "3": "testing", "5": "dormant"}.get(
                t["oper"].get(idx), "unknown"
            ),
            mbps=number(t["speed"].get(idx)),
            errors=number(t["errors"].get(idx)),
            clients=[],
        )
    for addr, bridge in t["fdb"].items():
        parts = addr.split(".")
        idx = t["base"].get(bridge)
        if (
            idx not in ports
            or len(parts) != 6
            or not all(p.isdigit() and int(p) < 256 for p in parts)
            or int(parts[0]) & 1
        ):
            continue
        ports[idx]["clients"].append(":".join("%02x" % int(x) for x in parts))
    if not ports:
        raise ValueError()
    return dict(
        name=label(spec.get("name") or t["name"].get("0") or spec["host"]),
        ts=now,
        model=t["model"].get("0", ""),
        source="SNMPv3 authPriv",
        ports=list(ports.values())[:256],
    )


def poll(root, spec, iface, read, stop):
    # Verify binding again before every request. No credentials in arguments.
    host = ipaddress.IPv4Address(spec["host"])
    profile = spec["profile"]
    if (
        not host.is_private
        or host.is_loopback
        or host.is_link_local
        or host.is_unspecified
        or host.is_multicast
        or host not in ipaddress.ip_network(iface["cidr"])
    ):
        raise ValueError()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", profile):
        raise ValueError()
    folder = root / "snmp94" / profile
    for p in (root / "snmp94", folder, folder / "snmp.conf"):
        if p.is_symlink() or p.stat().st_uid != os.getuid() or p.stat().st_mode & 0o077:
            raise ValueError()
    if not stat.S_ISREG((folder / "snmp.conf").stat().st_mode):
        raise ValueError()
    tables = {}
    for k, oid in OIDS.items():
        if stop.is_set() or not any(
            a["scope"] == spec["scope"]
            and a["iface"] == iface["iface"]
            and a["active"]
            and a["primary"]
            and a["kind"] == "Ethernet"
            for a in read()
        ):
            raise ValueError()
        args = [
            "/usr/bin/snmpwalk",
            "-v3",
            "-l",
            "authPriv",
            "-t",
            "1",
            "-r",
            "0",
            "-On",
            "-Oe",
            "udp:" + str(host),
            "." + oid,
        ]
        data = subprocess.check_output(
            args,
            stderr=subprocess.DEVNULL,
            timeout=5,
            env=dict(
                PATH="/usr/bin:/bin",
                LC_ALL="C",
                SNMPCONFPATH=str(folder),
                MIBS="",
                NETSNMP_PERSISTENT_DIR=str(folder),
            ),
        )
        tables[k] = values(oid, data[:1048576].decode(errors="replace"))
    return normalize(tables, spec, int(time.time()))
