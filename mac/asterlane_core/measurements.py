"""Shared passive measurement contract. Unit and confidence travel with the value."""

import hashlib

SCHEMA = 1


def numeric(x, hi=1e20):
    return type(x) in (int, float) and 0 <= x <= hi


def fresh(t, x, age):
    return numeric(x) and -2 <= t - x <= age


def pair(a, b, combine=sum):
    return combine((a, b)) if numeric(a) and numeric(b) else None


def key(*parts):
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:24]


def percent(x):
    return x if numeric(x, 100) else None


def label(x):
    return "".join(c for c in str(x or "")[:72] if c.isprintable()).strip()


def resource(identifier, name, value, unit, source, at, group="", basis="Observed", capacity=None):
    ok = value is not None
    return {
        "id": identifier,
        "label": name,
        "value": value,
        "unit": unit,
        "source": source,
        "at": at if ok else None,
        "group": group,
        "basis": basis,
        "capacity": capacity,
        "state": "normal" if ok else "unknown",
        "confidence": "medium" if ok else "none",
        "reason": "Current observation" if ok else "No current reliable measurement",
        "contention": False,
        "baseline": None,
        "p95": None,
        "peak": None,
        "count": 0,
        "watch": None,
        "high": None,
    }


def resource124(s, key):
    # Snapshot-local evidence only. A gap cannot inherit the previous decision.
    snapshot = s.get("calibration124")
    if not isinstance(snapshot, dict) or not numeric(s.get("ts")) or snapshot.get("ts") != s["ts"]:
        return {}
    if not numeric(snapshot.get("ts")):
        return {}
    schema = snapshot.get("schema", 0)
    if type(schema) is not int or schema not in (0, SCHEMA):
        return {}
    resources = snapshot.get("resources")
    row = resources.get(key) if isinstance(resources, dict) else None
    if not isinstance(row, dict) or row.get("state") not in (
        "normal",
        "productive",
        "warning",
        "critical",
    ):
        return {}
    if key in ("cpu", "gpu"):
        value = s.get(key)
        if (
            not numeric(value, 100)
            or not numeric(row.get("value"), 100)
            or abs(row["value"] - value) > 0.51
        ):
            return {}
        if schema:
            if (
                row.get("unit") != "%"
                or row.get("id") != key
                or row.get("confidence") not in ("medium", "high")
            ):
                return {}
            if not fresh(s["ts"], row.get("at"), 20 if key == "gpu" else 0):
                return {}
            if key == "cpu" and s["ts"] != row["at"]:
                return {}
    return row


def contention124(s, key, critical=False):
    row = resource124(s, key)
    return (
        row.get("contention") is True
        and row.get("confidence") in ("medium", "high")
        and (row.get("state") == "critical" or not critical and row.get("state") == "warning")
    )


RESOURCES124 = {
    "CPU": "cpu",
    "GPU": "gpu",
    "Disk I/O": "disk",
    "Network": "network",
    "Memory": "memory",
    "Storage": "storage",
    "Battery": "battery",
    "Thermal": "thermal",
}


def admission(s):
    # Limits for starting additional work. Separate from fault diagnosis.
    cpu = resource124(s, "cpu")
    high = cpu.get("high")
    if not numeric(high, 99) or high < 60:
        high = 90
    watch = cpu.get("watch")
    if not numeric(watch) or not 0 < watch < high:
        watch = min(78, high - 5)
    ceiling = s.get("cpuLimit")
    if not numeric(ceiling, 100) or not ceiling:
        ceiling = 78
    # Legacy portable collectors do not publish a calibration frame.
    return {
        "soft": min(ceiling, watch),
        "hard": min(99, high + 5),
        "compute": high,
        "conflict": ("calibration124" in s and not cpu) or not numeric(s.get("cpu"), 100),
    }


def current(now, stamp, max_age):
    """Only observed time counts for decisions. Clock skew is not a sample."""
    return numeric(stamp) and numeric(now) and 0 <= now - stamp <= max_age


def battery_level(now, power):
    if current(now, power.get("stamp"), 100):
        return percent(power.get("level"))


def storage_pair(local):
    """Validate both byte counters together before reporting a free-space value."""
    if isinstance(local, (tuple, list)) and len(local) == 2:
        total, free = local
        if numeric(total) and total > 0 and numeric(free, total):
            return total, free
    return None, None


def wifi_observation(snapshot):
    radio = snapshot.get("radio") or {}
    wifi = radio.get("wifi") or {}
    stamp = wifi.get("stamp", radio.get("stamp"))
    signal = wifi.get("signal")
    if current(snapshot["ts"], stamp, 60) and type(signal) in (float, int) and -120 < signal < 0:
        # Never retain a raw network identifier in the incident ledger.
        source = key(*(wifi.get(field) for field in ("name", "channel", "ssid", "bssid")))
        return source, stamp, signal


class WeakSignal:
    """Require separate samples spanning the interval on the same association."""

    def __init__(self):
        self.previous = None

    def update(self, snapshot, limit):
        observation = wifi_observation(snapshot)
        if not observation or observation[2] > limit:
            self.previous = None
            return None
        source, stamp, signal = observation
        if self.previous:
            identity, start, last = self.previous
            if source == identity and 0 <= stamp - last <= 60:
                self.previous = source, start, stamp
                return signal if stamp - start >= 15 else None
        self.previous = source, stamp, stamp
        return None


def runtime_recovery(snapshot):
    """A connection or an idle period alone cannot establish useful work."""
    jobs, clients = snapshot.get("jobs"), snapshot.get("clients")
    if (
        snapshot.get("processScanValid") is not True
        or not isinstance(jobs, list)
        or not isinstance(clients, list)
    ):
        return None
    state = (snapshot.get("life") or {}).get("state")
    ids = (snapshot.get("control") or {}).get("ids") or {}
    workers = [row[1] for row in jobs if row[0] == "Qwen · Local"]
    if state == "Stopped" and not workers and not clients:
        return "stopped"
    if state == "Progress" and workers:
        births = [(pid, ids.get(pid, ids.get(str(pid)))) for pid in workers]
        if all(birth for _, birth in births):
            return key(sorted(births))


def sensor_stamp(now, device):
    """A fresh poll of cached data must not advance a sensor's recovery."""
    observed = device.get("observed")
    if device.get("blocked") or not device.get("online") or not current(now, observed, 25):
        return None
    stamp = device.get("ts", observed)
    if not current(now, stamp, 25):
        return None
    for row in device.get("rows", []):
        if row.get("state") not in ("In range", "Observed") or not numeric(row.get("ttl")):
            return None
        if not current(now, row.get("ts"), row["ttl"]):
            return None
        stamp = min(stamp, row["ts"])
    return stamp


def record_flow(history, now, power):
    """Use distinct charge samples from the same power source only."""
    stamp, flow, ac = power.get("stamp"), power.get("net"), power.get("ac")
    if not current(now, stamp, 100) or type(flow) not in (int, float) or not -1e20 < flow < 1e20:
        history.clear()
        return False
    if history and (history[-1][2] != ac or not 0 <= stamp - history[-1][0] <= 155):
        history.clear()
    if not history or history[-1][0] != stamp:
        history.append((stamp, flow, ac))
    return True
