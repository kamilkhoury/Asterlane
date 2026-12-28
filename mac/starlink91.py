"""Read-only Starlink local gRPC. Fixed RPC and read request allowlist."""

import subprocess
import struct
import ipaddress
import time
import json
import re
from pathlib import Path


def var(n):
    b = b""
    while n >= 128:
        b += bytes([128 + (n & 127)])
        n >>= 7
    return b + bytes([n])


def msg(k, b=b""):
    return var(k * 8 + 2) + var(len(b)) + b


def fields(buf):
    pos = 0
    out = {}

    def num():
        nonlocal pos
        n = 0
        for j in range(10):
            b = buf[pos]
            pos += 1
            n |= (b & 127) << (7 * j)
            if b < 128:
                return n
        raise ValueError()

    while pos < len(buf):
        tag = num()
        k, t = divmod(tag, 8)
        if not k:
            raise ValueError()
        if t == 0:
            v = num()
        else:
            size = num() if t == 2 else {1: 8, 5: 4}[t]
            if size > len(buf) - pos:
                raise ValueError()
            v = buf[pos : pos + size]
            pos += size
        out.setdefault(k, []).append(v)
    return out


def get(d, k, default=b""):
    return d.get(k, [default])[0]


def text(d, k):
    return " ".join(get(d, k).decode(errors="replace").split())[:72]


def fetch(ip, request, method="SpaceX.API.Device.Device/Handle"):
    host = ipaddress.IPv4Address(ip)
    if not host.is_private or host.is_loopback or host.is_link_local or host.is_unspecified:
        raise ValueError()
    data = subprocess.run(
        [
            "/usr/bin/curl",
            "-q",
            "--noproxy",
            "*",
            "-fsS",
            "--max-filesize",
            "2097152",
            "--max-time",
            "4",
            "--http2-prior-knowledge",
            "-H",
            "content-type: application/grpc",
            "-H",
            "te: trailers",
            "--data-binary",
            "@-",
            "http://"
            + str(host)
            + (":" + ("9200" if ip == "192.168.100.1" else "9000"))
            + "/"
            + method,
        ],
        input=struct.pack(">BI", 0, len(request)) + request,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=5,
    ).stdout
    if len(data) < 5 or struct.unpack(">BI", data[:5]) != (0, len(data) - 5):
        raise ValueError()
    return fields(data[5:])


import math
import hashlib


def f32(d, k):
    if k not in d:
        return None
    n = struct.unpack("<f", get(d, k))[0]
    return round(n, 3) if math.isfinite(n) else None


def diag(ip):
    v = fields(get(fetch(ip, msg(6000)), 6000))
    if not get(v, 1) or not v.get(4):
        raise ValueError()
    return dict(
        pin=hashlib.sha256(get(v, 1)).hexdigest(),
        model=text(v, 2),
        counts=[sum(get(fields(x), i, 0) for x in v[4]) for i in (10, 11, 12)],
    )


from functools import lru_cache


@lru_cache(maxsize=1)
def registry92():
    try:
        return json.loads(Path(__file__).with_name("oui92.json").read_text())
    except (ValueError, OSError):
        return {}


def vendor92(mac):
    key = mac.replace(":", "").replace("-", "").upper()
    if re.fullmatch("[0-9A-F]{6}XXXXXX", key):
        key = key[:6] + "000000"
    if not re.fullmatch("[0-9A-F]{12}", key) or int(key[:2], 16) & 1 or int(key, 16) == 0:
        return ""
    if int(key[:2], 16) & 2:
        return "Locally assigned address"
    return registry92().get(key[:6], "")


def client_inventory(status):
    # Association counts include clients without leases. Keep these out of IP joins.
    counts = [0, 0, 0]
    unresolved, candidates, seen = [], [], set()
    conflicts = set()
    records = status.get(3000, [])
    for c in map(fields, records[:512]):
        if get(c, 14, 0) == 3:
            continue
        link = get(c, 9, 0)
        if link in (1, 2, 3, 4):
            counts[min(link, 3) - 1] += 1
        name = text(c, 31) or text(c, 1)
        row = dict(
            vendor=vendor92(text(c, 2)),
            name=name if name.isprintable() else "",
            medium={1: "Wired", 2: "2.4 GHz", 3: "5 GHz", 4: "5 GHz"}.get(link, "Unknown"),
            signal=f32(c, 4) if link in (2, 3, 4) else None,
        )
        try:
            addr = ipaddress.ip_address(text(c, 3))
            if (
                not addr.is_private
                or addr.is_loopback
                or addr.is_multicast
                or addr.is_unspecified
                or addr.is_reserved
            ):
                raise ValueError()
        except ValueError:
            unresolved.append(dict(row, reason="No usable address"))
            continue
        ip = str(addr)
        if ip in seen:
            conflicts.add(ip)
        seen.add(ip)
        candidates.append((ip, row, bool(get(c, 46, 0))))
    missing = len(unresolved)
    rows = []
    for ip, row, lease in candidates:
        if ip in conflicts:
            unresolved.append(dict(row, reason="Address conflict"))
        else:
            rows.append(dict(row, ip=ip, lease=lease))
    return dict(
        clients=rows,
        detail=counts,
        missing=missing,
        conflicts=len(conflicts),
        unresolved=unresolved,
        truncated=len(records) > 512,
    )


def clients(status):
    data = client_inventory(status)
    return data["clients"], data["detail"], data["missing"], data["conflicts"]


def band_rates(status, rows, t, previous):
    # Byte counters are from the access point's perspective. Never infer wired rates by subtraction.
    now = {}
    last, old = previous if previous else (0, {})
    seconds = t - last
    for c in map(fields, status.get(3000, [])[:512]):
        if get(c, 14, 0) == 3 or get(c, 9, 0) not in (2, 3, 4):
            continue
        key = (text(c, 2), text(c, 3), get(c, 9, 0))
        if not key[0] or not key[1] or not get(c, 60, 0) or not get(c, 61, 0):
            continue
        pair = tuple(get(fields(get(c, k)), 1, 0) for k in (6, 5))
        if all(type(v) == int for v in pair):
            now[key] = pair
    for key, pair in now.items():
        if key not in old or not 1 <= seconds <= 30:
            continue
        delta = [round(8 * (v - b) / seconds) for v, b in zip(pair, old[key])]
        if min(delta) < 0:
            continue
        for row in rows:
            if row["ip"] == key[1]:
                row["bps"] = delta
    return t, now


def sample(config, cache=None):
    ip = config["gateway"]
    a = diag(ip)
    if a.pop("pin") != config["pin"]:
        raise ValueError()
    status = fields(get(fetch(ip, msg(1004)), 3004))
    if 3 not in status:
        raise ValueError()
    inventory = client_inventory(status)
    rows = inventory["clients"]
    t = int(time.time())
    if cache is not None:
        cache["prev"] = band_rates(status, rows, t, cache.get("prev"))
    bands = []
    for band in ["2.4 GHz", "5 GHz"]:
        valid = [c["bps"] for c in rows if c["medium"] == band and "bps" in c]
        bands.append(
            [sum(x[0] for x in valid), sum(x[1] for x in valid), len(valid)]
            if valid
            else [None, None, 0]
        )
    uptime = get(fields(get(status, 4)), 1, None)
    a.update(
        ts=t,
        firmware=text(fields(get(status, 3)), 3),
        uptime=uptime if type(uptime) == int else None,
        bands=bands,
        gateway=ip,
        match=a["counts"] == inventory["detail"],
        **inventory,
    )
    try:
        dish = fields(get(fetch("192.168.100.1", msg(1004)), 2004))
        down, up, latency = [f32(dish, k) for k in (1007, 1008, 1009)]
        if down != None and up != None and min(up, down) >= 0:
            a.update(down=down, up=up, latency=latency)
    except Exception:
        pass
    return a


def poll(owner, root, stop):
    cache = {}
    while not stop.is_set():
        try:
            p = root / "starlink91.json"
            if p.is_symlink() or p.stat().st_size > 1024:
                raise ValueError()
            config = json.loads(p.read_text())
            if not owner.source or owner.source[0].get("gateway") != config["gateway"]:
                raise ValueError()
            owner.router = sample(config, cache)
        except Exception:
            owner.router = None
        stop.wait(10 if owner.source else 2)
