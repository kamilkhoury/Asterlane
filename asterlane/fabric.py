"""Read-only collector evidence. A link is never inferred from a shared address."""

import re
from collections import deque

from .operations import number

# Names are aliases. No raw logs, serial numbers, coordinates or filesystem paths.
_FIELDS = {
    "links": ("device switch port medium", "speed"),
    "flows": ("client server service", "port pid"),
    "writes": ("client server volume actor object", "bytes"),
    "profiles": ("device model", "cpu gpu memory temperature lanes generation pid load"),
    "volumes": ("device volume disk epoch", "total free read written temperature"),
    "radio": ("station receiver band", "signal"),
    "sensors": ("device sensor unit", "value"),
}
_LIMITS = {
    "speed": (0, 10**7),
    "port": (1, 65535),
    "pid": (1, 2**31 - 1),
    "cpu": (1, 10**6),
    "gpu": (1, 10**6),
    "temperature": (-100, 250),
    "lanes": (1, 128),
    "generation": (1, 32),
    "signal": (-250, 100),
    "load": (0, 100),
    "value": (-1e15, 1e15),
}
_REQUIRED = {
    "flows": ("port",),
    "radio": ("signal",),
    "sensors": ("value",),
    "volumes": ("total", "free", "read", "written"),
}


def _observation(kind, raw, now):
    if not isinstance(raw, dict) or not number(raw.get("ts")) or not 0 <= now - raw["ts"] <= 90:
        raise ValueError
    labels, values = _FIELDS[kind]
    row = {"ts": raw["ts"]}
    for key in ["source", *labels.split()]:
        name = raw.get(key)
        if not isinstance(name, str) or not re.fullmatch(r"[\w%°µ][\w .:@%°µ+-]{0,63}", name):
            raise ValueError
        row[key] = name
    for key in values.split():
        if key not in raw and key not in _REQUIRED.get(kind, ()):
            continue
        value = raw.get(key)
        lo, hi = _LIMITS.get(key, (0, 2**53 - 1))
        if not number(value) or not lo <= value <= hi:
            raise ValueError
        if key not in ("temperature", "signal", "value", "load") and type(value) is not int:
            raise ValueError
        row[key] = value
    if kind == "volumes" and (not row["total"] or row["free"] > row["total"]):
        raise ValueError
    if kind == "profiles" and ("pid" in row) != ("load" in row):
        raise ValueError
    return row


class Fabric:
    def __init__(self, encounters=False):
        self.previous = {}
        self.history = deque(maxlen=128) if encounters else None
        self.latest = {}

    def collect(self, data, now):
        if not isinstance(data, dict):
            raise TypeError
        result = {"rejected": 0}
        volumes = {}
        conflicts = set()
        for kind in _FIELDS:
            rows = data.get(kind, [])
            if not isinstance(rows, list) or len(rows) > 128:
                raise ValueError
            result[kind] = []
            for raw in rows:
                try:
                    row = _observation(kind, raw, now)
                except ValueError:
                    result["rejected"] += 1
                    continue
                if kind == "volumes":
                    key = row["source"], row["device"], row["volume"]
                    if key in volumes:
                        conflicts.add(key)
                    volumes[key] = row
                else:
                    result[kind].append(row)

        for key in conflicts:
            volumes.pop(key)
        result["rejected"] += len(conflicts)
        for key, row in volumes.items():
            before = self.previous.get(key)
            if before and all(before[k] == row[k] for k in ("disk", "epoch")):
                dt = row["ts"] - before["ts"]
                counters = ("read", "written")
                if dt < 0 or (dt == 0 and any(row[k] != before[k] for k in counters)):
                    result["rejected"] += 1
                    volumes[key] = before
                    continue
                if dt == 0:
                    for field in ("rx", "tx"):
                        row[field] = before.get(field)
                elif 1 <= dt <= 90 and all(row[k] >= before[k] for k in counters):
                    row["rx"] = round((row["read"] - before["read"]) / dt)
                    row["tx"] = round((row["written"] - before["written"]) / dt)
            result["volumes"].append(row)
        self.previous = volumes
        if self.history is not None:
            current = {}
            for kind in ("radio", "links", "sensors"):
                for row in result[kind]:
                    key = (kind, row["source"], *(row[k] for k in _FIELDS[kind][0].split()))
                    current[key] = row["ts"]
                    if row["ts"] > self.latest.get(key, -1):
                        self.history.append(dict(row, kind=kind))
            self.latest = current
            result["history"] = list(reversed(self.history))
        return result
