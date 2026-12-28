"""Versioned historical display decisions. No colors, text or identities cross storage."""

import re

from .measurements import fresh, numeric, storage_pair

CHANNELS = ("cpu", "gpu", "read", "write", "disk", "level", "net", "ssd",
            "physicalRx", "physicalTx", "lanRx", "lanTx", "wifiRx", "wifiTx")
RESOURCES = ("cpu", "gpu", "disk", "network", "battery", "storage")
STATES = {"normal": "8", "productive": "9", "warning": "a", "critical": "b"}


def valid(band):
    return (isinstance(band, list) and len(band) == 3 and type(band[0]) is int and band[0] == 1
            and isinstance(band[1], str) and re.fullmatch("[0-9abc]{14}", band[1]) is not None
            and isinstance(band[2], list) and len(band[2]) == 12
            and all(v is None or numeric(v) for v in band[2]))


def _usable(row, key, t):
    ttl = {"battery": 100, "gpu": 20}.get(key, 17)
    return (row.get("id") == key and row.get("state") in STATES
            and numeric(row.get("value")) and fresh(t, row.get("at"), ttl)
            and row.get("basis") != "Rate disagreement")


def _load(value, watch, high, maximum):
    if not all(numeric(x) for x in (value, watch, high, maximum)):
        return "0"
    if not 0 < watch < high <= maximum or value > maximum:
        return "0"
    return "3" if value >= high else "2" if value >= watch else "1"


def _link(s, c, band):
    radio = s.get("radio") or {}
    if not fresh(s["ts"], radio.get("stamp"), 120):
        return "00"
    groups = radio.get("groups", {})
    names = (groups.get("lan", []) + groups.get("wifi", [])
             if band == "physical" else groups.get(band, []))
    adapters = radio.get("adapters", {})
    active = [n for n in dict.fromkeys(names) if n in adapters and adapters[n][1] in ("active", "up")]
    if not active:
        return "00"
    name = active[0]
    link = ("network" if band == "physical" else "link:" + name)
    row = (c["resources"].get(link, {}) if band == "physical"
           else next((r for r in c.get("devices", []) if r.get("id") == link), {}))
    if (row.get("unit") != "B/s" or row.get("state") not in STATES
            or not numeric(row.get("value")) or row.get("basis") == "Rate disagreement"):
        return "00"
    values = [s.get(band + suffix) for suffix in ("Rx", "Tx")]
    cap = row.get("capacity")
    if len(active) != 1 or band == "wifi" or not cap:
        return "".join("6" if numeric(v) else "0" for v in values)
    rates = (s.get("links") or {}).get(name)
    speed = adapters[name][2]
    if (not numeric(speed) or cap != speed * 125000 or name not in groups.get("lan", [])
            or not rates or len(rates) != 2 or max(rates) != row["value"]):
        return "00"
    return "".join(_load(min(v, cap), cap * .8, cap * .9, cap)
                   if numeric(v, cap * 1.05) and rates[i] == v else "0"
                   for i, v in enumerate(values))


def _codes(s, c):
    rows = c["resources"]
    t = s["ts"]
    for key in ("cpu", "gpu"):
        r, value = rows.get(key, {}), s.get(key)
        if (not _usable(r, key, t) or r["unit"] != "%" or r.get("capacity") != 100
                or not numeric(value) or abs(value - r["value"]) > .51):
            yield "0"
            continue
        code = _load(value, r.get("watch"), r.get("high"), 100)
        if code != "0" and r["state"] == "critical":
            code = "5"
        elif code in ("1", "2") and r["state"] == "warning":
            code = "4"
        yield code
    r = rows.get("disk", {})
    read, write = s.get("read"), s.get("write")
    total = read + write if numeric(read) and numeric(write) else None
    for i, value in enumerate((read, write, total)):
        if (not _usable(r, "disk", t) or r.get("unit") != "B/s" or not numeric(value)
                or (i == 2 and r["value"] != total)):
            yield "0"
        elif r["state"] in ("warning", "critical"):
            yield STATES[r["state"]]
        elif r.get("capacity"):
            yield _load(value, r.get("watch"), r.get("high"), r["capacity"])
        else:
            yield "7" if r["state"] == "productive" else "6"
    r, b = rows.get("battery", {}), s.get("power") or {}
    level, net, current = b.get("level"), b.get("net"), b.get("current")
    charge = (STATES[r["state"]] if _usable(r, "battery", t) and r["unit"] == "%"
              and numeric(level, 100) and r["value"] == level else "0")
    yield charge
    if (type(net) not in (int, float) or not numeric(abs(net))
            or (type(current) in (int, float) and current * net < 0)):
        yield "0"
    elif charge == "8" and net < -1:
        yield "c" if b.get("ac") is True else "6"
    else:
        yield charge
    r = rows.get("storage", {})
    free = storage_pair(s.get("local"))[1]
    yield (STATES[r["state"]] if _usable(r, "storage", t) and r["unit"] == "B"
           and r["value"] == free and 0 < r["capacity"] >= free else "0")
    for band in ("physical", "lan", "wifi"):
        yield _link(s, c, band)


def encode(s):
    c = s.get("calibration124") or {}
    try:
        if c.get("ts") != s["ts"] or c.get("schema", 1) != 1 or not c.get("resources"):
            return None
        thresholds = [c["resources"].get(k, {}).get(field)
                      for k in RESOURCES for field in ("watch", "high")]
        band = [1, "".join(_codes(s, c)), thresholds]
        return band if valid(band) else None
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
        return None  # Always keep the measurements if optional grading failed.
