"""Transient, read-only SMB evidence for every local dashboard layout."""

import re
import time

from .measurements import numeric
from .smb_sessions import MountCache

LIMIT = 32


def _fresh(wall, stamp, ttl):
    return numeric(stamp) and stamp > 0 and 0 <= wall - stamp < ttl


def _physical(radio):
    """Use the existing hardware classification, never the default route as proof."""
    groups = radio.get("groups", {})
    adapters = {}
    for key, label in (("lan", "Ethernet"), ("wifi", "Wi-Fi")):
        for name in groups.get(key, ()):
            info = radio["adapters"].get(name)
            if (re.fullmatch(r"en[0-9]{1,4}", name) and info and info[1] == "active"
                    and name not in groups.get("wifi" if key == "lan" else "lan", ())):
                adapters[name] = label
    return adapters


def _speed(value):
    return value if numeric(value, 1_000_000) and value else None


def _activity(deltas, interval):
    # A peer may have several kernel sockets. A missing baseline invalidates its sum.
    if deltas and None not in deltas.values():
        rx, tx = (sum(axis) / interval for axis in zip(*deltas.values()))
        if numeric(rx, 2**53 - 1) and numeric(tx, 2**53 - 1):
            # A single byte in a long sample rounds to zero B/s but is still activity.
            return round(rx), round(tx), "moving" if rx or tx else "quiet"
    return None, None, "unknown"


def view(s, frame, addresses, mapped_at):
    """Count a shared peer only once. No address, account or file path goes to the UI."""
    now, wall = time.monotonic(), time.time()
    result = dict(ts=s["ts"], expires=s["ts"] + 9, status="unavailable", rows=[],
                  flows=[], preferred=None, wiredCount=None, wiredSpeed=None, interval=None, omitted=0)
    result["default"] = None
    inventory = s.get("share95")
    if not isinstance(inventory, dict) or not _fresh(wall, s.get("nasStamp"), 90):
        return result
    result.update(status="ready", expires=min(result["expires"], s["nasStamp"] + 90))
    names = set()
    for mount in inventory.values():
        if mount.get("kind") != "smbfs":
            continue
        for item in mount["paths"]:
            mount = item["path"]
            name = mount.removeprefix("/Volumes/")
            if (name == mount or not re.fullmatch(r"[^/@:]{1,96}", name)
                    or not name.isprintable() or name in {".", ".."}
                    or re.search(r"(?:\d{1,3}\.){3}\d{1,3}", name)):
                result["omitted"] += 1
            else:
                names.add(name)
    result["omitted"] += max(0, len(names) - LIMIT)
    radio = s.get("radio") or {}
    adapters = {}
    reason = "No current physical adapter observation."
    if _fresh(wall, radio.get("stamp"), 120):
        result["expires"] = min(result["expires"], radio["stamp"] + 120)
        adapters = _physical(radio)
        route = radio.get("route") or ""
        if re.fullmatch(r"(?:en|utun|bridge|ppp|ipsec)[0-9]{1,4}", route):
            result["default"] = route
        wired = [n for n, kind in adapters.items() if kind == "Ethernet"]
        if radio.get("adapters") and "lan" in radio.get("groups", {}):
            result["wiredCount"] = len(wired)
        if len(wired) == 1:
            result["preferred"] = wired[0]
        elif route in wired:
            result["preferred"] = route
        if result["preferred"]:
            result["wiredSpeed"] = _speed(radio["adapters"][result["preferred"]][2])
        if adapters:
            reason = "No current SMB socket sample."

    sample, sessions = frame
    paths, peers = {}, {}
    if sample and names and adapters:
        observed, (stamp, interval, deltas) = sample
        if _fresh(wall, stamp, 9) and numeric(interval, 18) and interval >= .05:
            reason = "No current match between SMB sessions, sockets and local addresses."
            paths, expiry = MountCache.resolve(observed, sessions, addresses, mapped_at, now, wall)
            if paths:
                reason = "No matching active SMB session in the current sample."
                result.update(ts=stamp, interval=round(interval, 2),
                              expires=min(result["expires"], stamp + 9, wall + expiry - now))
                for peer, members in sessions[1].items():
                    for name in members:
                        peers.setdefault(name, []).append(peer)

    details = getattr(sessions[1], "details", {}) if paths else {}
    indices = {}
    for name in sorted(names)[:LIMIT]:
        row = dict(name=name, state="unknown", via=None, kind=None, speed=None, flow=None,
                   channels=None, multichannel=None, activity="unknown", reason=reason)
        result["rows"].append(row)
        routes = paths.get(name, set())
        if routes:
            row["channels"], row["multichannel"] = details.get(name, (None, None))
            row["reason"] = "No unique match between SMB sockets and active physical adapters."
        if len(routes - {None}) > 1 or len(peers.get(name, ())) > 1:
            row.update(state="multiple", reason="Multiple SMB paths. No single link confirmed.")
            continue
        if len(routes) != 1 or not routes.issubset(adapters):
            continue
        peer, = peers[name]
        sockets = len(deltas.get(peer, {}))
        if not sockets or (name in details and (not row["channels"] or row["channels"] > sockets)):
            row["reason"] = "The socket sample does not cover all reported SMB channels."
            continue
        via = next(iter(routes))
        kind = adapters[via]
        speed = radio["adapters"][via][2]
        if kind == "Wi-Fi":
            wifi = radio.get("wifi") or {}
            speed = None
            if wifi.get("name") == via and _fresh(wall, wifi.get("stamp"), 6):
                speed = wifi.get("speed")
                result["expires"] = min(result["expires"], wifi["stamp"] + 6)
        count = len(sessions[1][peer])
        if peer not in indices:
            rx, tx, activity = _activity(deltas.get(peer), interval)
            indices[peer] = len(result["flows"]), activity
            result["flows"].append(dict(rx=rx, tx=tx, count=count, sockets=sockets))
        index, activity = indices[peer]
        row.update(state="shared" if count > 1 else "observed", reason=None,
                   via=via, kind=kind, flow=index, activity=activity, speed=_speed(speed))
    return result
