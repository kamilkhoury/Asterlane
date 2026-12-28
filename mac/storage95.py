"""Provenance-bound share measurements and read-only hub observations."""

import hashlib
import os
import re
import subprocess
from ipaddress import IPv4Address
import time
import math
import json
import stat
from pathlib import Path


# A session-local key keeps account names and endpoint identifiers out of snapshots.
_MOUNT_KEY = os.urandom(16)


def _local_endpoint(cmd, host, cache):
    if host not in cache and len(cache) < 4:
        cache[host] = host
        try:
            result = cmd("/usr/bin/dscacheutil", "-q", "host", "-a", "name", host, timeout=1)
            addresses = {
                str(IPv4Address(line.partition(":")[2].strip()))
                for line in result.splitlines() if line.startswith("ip_address:")
            }
            if len(addresses) == 1:
                cache[host] = addresses.pop()
        except (ValueError, OSError, subprocess.SubprocessError):
            pass
    return cache.get(host, host)


def _binding(mapping, key):
    pair = mapping.get(key)
    if isinstance(pair, list) and len(pair) == 2 and all(isinstance(x, str) and x for x in pair):
        return tuple(pair)


def _mount_id(kind, account, endpoint):
    key = json.dumps([kind, account, endpoint]).encode()
    return hashlib.blake2b(key, key=_MOUNT_KEY, digest_size=16).hexdigest()


def _reading(cmd, source, path):
    try:
        line = cmd("/bin/df", "-k", path, timeout=3).splitlines()[-1]
        if line.startswith(source + " ") and line.endswith(" " + path):
            fields = line[len(source):-len(path)].split()
            if len(fields) == 7:
                total, used, free = [int(x) * 1024 for x in fields[:3]]
                if total > 0 and min(used, free) >= 0 and used + free <= total:
                    return dict(total=total, used=used, free=free, at=int(time.time()))
    except (ValueError, IndexError, OSError, subprocess.SubprocessError):
        pass
    return {}


def shares(cmd, folder):
    try:
        mapping = json.loads((folder / "volume95.json").read_text())
        if not isinstance(mapping, dict):
            mapping = {}
    except (OSError, ValueError):
        mapping = {}
    groups, cache = {}, {}
    for line in cmd("/sbin/mount").splitlines():
        match = re.fullmatch(r"(.+?) on (/Volumes/.+?) [(](smbfs|nfs|afpfs|webdav)[,)].*", line)
        if not match:
            continue
        source, path, kind = match.groups()
        endpoint, account, binding = source, "", None
        original = source
        if kind == "smbfs":
            authority, _, share = source.lstrip("/").partition("/")
            account, _, host = authority.rpartition("@")
            original = endpoint = host + "/" + share
            binding = _binding(mapping, endpoint)
            # Only resolve local service names. Ambiguous answers stay separate.
            if share and re.fullmatch(r"[A-Za-z0-9_.-]+[.]local[.]?", host, re.I):
                target = _local_endpoint(cmd, host, cache) + "/" + share
                mapped = _binding(mapping, target)
                if not binding or not mapped or binding == mapped:
                    endpoint, binding = target, binding or mapped
        identity = _mount_id(kind, account, endpoint)
        row = groups.setdefault(identity, dict(kind=kind, identity=identity, paths=[]))
        if binding:
            row.update(host=binding[0], volume=binding[1])
        row["paths"].append(
            dict(path=path, origin=_mount_id(kind, account, original), **_reading(cmd, source, path))
        )

    found, meta = {}, {}
    for row in groups.values():
        # Keep the preferred mount deterministic even if its own read fails.
        row["paths"].sort(key=lambda p: (len(p["path"]), p["path"]))
        primary = row["paths"][0]
        name = Path(primary["path"]).name
        meta[name] = row
        if "at" in primary:
            found[name] = [primary["total"], primary["free"]]
            row.update(at=primary["at"], used=primary["used"])
    return found, meta, int(time.time())


def counters(raw):
    out = {}
    if isinstance(raw, dict):
        for name, r in list(raw.items())[:64]:
            if not re.fullmatch("/volume[0-9]+", name) or not isinstance(r, dict):
                continue
            if not re.fullmatch("dm-[0-9]+", str(r.get("dev"))):
                continue
            if (
                all(type(r.get(k)) is int and 0 <= r[k] < 2**64 for k in ["r", "w"])
                and type(r.get("t")) in (int, float)
                and 0 < r["t"] < 1e11
            ):
                out[name] = {k: r[k] for k in ["dev", "t", "r", "w"]}
    return out


def rates(now, prev):
    for key, r in now.get("volumeIO", {}).items():
        old = prev.get("volumeIO", {}).get(key)
        if not old or old["dev"] != r["dev"]:
            continue
        dt = r["t"] - old["t"]
        if dt == 0 and all(r[k] == old.get(k) for k in ("r", "w")) and now["ts"] == prev["ts"]:
            r.update(old)
        elif (
            1 <= dt <= 120
            and abs(now["ts"] - prev["ts"] - dt) <= 3
            and all(r[k] >= old[k] for k in ("r", "w"))
        ):
            r.update(
                read=round((r["r"] - old["r"]) / dt),
                write=round((r["w"] - old["w"]) / dt),
                interval=round(dt, 1),
            )


def hub(folder):
    path = folder / "iot95.json"
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError
        with path.open("rb") as f:
            b = f.read(1048577)
        if len(b) > 1048576:
            raise ValueError
        items = json.loads(b)
        if not isinstance(items, list) or len(items) > 2048:
            raise ValueError
        seen = set()
        rows = []
        for item in items:
            if not isinstance(item, dict):
                raise ValueError
            name = item["id"]
            v = item["value"]
            ts = item["ts"]
            ttl = item.get("ttl", 120)
            if not isinstance(name, str) or not name.strip() or len(name) > 128 or name in seen:
                raise ValueError
            if (
                type(v) not in (str, int, float, bool)
                or len(str(v)) > 96
                or type(v) == float
                and not math.isfinite(v)
            ):
                raise ValueError
            if (
                type(ts) not in (float, int)
                or not 0 < ts <= time.time() + 5
                or type(ttl) != int
                or not 1 <= ttl <= 86400
            ):
                raise ValueError
            seen.add(name)
            rows.append(
                [name, v, str(item.get("unit", ""))[:15], ts, ttl, str(item.get("area", ""))[:48]]
            )
        return dict(rows=rows)
    except FileNotFoundError:
        return {}
    except Exception:
        return dict(error=True)
