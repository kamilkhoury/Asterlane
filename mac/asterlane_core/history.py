"""Local aggregate history. Each sampler owns its cache and connection."""

import json
from pathlib import Path

import downloads85
from .bands import encode, valid
from .measurements import numeric, storage_pair
from .update_window import merge_worker


HOUR = 3600
WEEK = 604800


def _memory(total, used, guard, pressure):
    # Byte counts cross a JavaScript bridge. The configured reserve can be fractional.
    if type(total) is not int or not 0 < total < 2**53:
        total = None
    if total is None or type(used) is not int or not 0 <= used <= total:
        used = None
    if total is None or not numeric(guard, total):
        guard = None
    if pressure not in ("Normal", "Elevated", "Critical"):
        pressure = None
    return dict(ram=total, ramUsed=used, ramGuard=guard, pressure=pressure)


def memory_fields(s):
    c = s.get("continuity")
    if not isinstance(c, dict):
        c = {}
    return _memory(s.get("ram"), c.get("used"), c.get("guard"), s.get("pressure"))


def _stored_memory(row):
    # Earlier samples did not retain the estimate. Never reconstruct it from swap or cache.
    return _memory(row.get("ram"), row.get("ramUsed"), row.get("ramGuard"), row.get("pressure"))


def archive88(db, s, restore=False):
    # Keep only anonymous aggregate download observations in the existing local history DB.
    t = s["ts"]
    d = s.get("downloads85") or {}
    m = d.get("mirror") or {}
    items = d.get("browser") or []
    db.execute("create table if not exists downloads88(t integer primary key,v text)")
    sample = (
        [
            len(items),
            sum(x["size"] for x in items),
            m.get("verified"),
            m.get("total"),
            sum(x.get("speed") or 0 for x in items)
            if any(x.get("speed") is not None for x in items)
            else None,
        ]
        if 0 <= t - d.get("ts", 0) <= 15 and not d.get("flags")
        else None
    )
    if sample is not None:
        ds = d.get("deep95") or {}

        def valid106(x):
            return x.get("complete") or 0 <= t - x.get("ts", 0) < 120

        if not valid106(m):
            sample[2] = sample[3] = None
        sample.extend([ds.get("verified"), ds.get("total")] if valid106(ds) else [None, None])
        sample.extend([x.get("partial") if valid106(x) else None for x in (m, ds)])
        db.execute(
            "insert or replace into downloads88 values(?,?)", (t // 60 * 60, json.dumps(sample))
        )
        s["transfer88"] = [t // 60 * 60, sample]
    if restore or t % 60 < 5:
        db.execute("delete from downloads88 where t<?", (t - WEEK,))
    db.commit()
    if restore:
        keys = ["cpu", "gpu", "read", "write", "level", "physicalRx", "physicalTx"]
        keys.extend(("ram", "ramUsed", "ramGuard", "pressure"))
        data, recent, bands = [], [], []
        for n, v in db.execute(
            "SELECT t,substr(CAST(v AS BLOB),1,8193) FROM sample WHERE t BETWEEN ? AND ? ORDER BY t",
            (t - WEEK, t),
        ):
            obj = _point(v)
            if obj is None:
                continue
            data.append([n] + [obj.get(k) for k in keys])
            if n >= t - HOUR:
                recent.append([n, obj])
            elif "band" in obj:
                bands.append([n, obj["band"]])
        s["archive88"] = data
        s["recent116"] = recent
        s["bands116"] = bands
        try:
            s["mirror88"] = recovered88(t)
        except (KeyError, OverflowError, AttributeError, TypeError, ValueError, OSError):
            s["mirror88"] = []
        s["transfers88"] = [
            [n, values]
            for n, v in db.execute(
                "SELECT t,substr(CAST(v AS BLOB),1,8193) FROM downloads88 WHERE t BETWEEN ? AND ? ORDER BY t",
                (t - WEEK, t),
            )
            if isinstance(values := _decode(v), list)
            and 1 <= len(values) <= 9
            and all(x is None or numeric(x) for x in values)
        ]


def recovered88(now):
    from datetime import datetime

    rows = {}
    for worker, col in [("GLM53", 2), ("DS1214", 5)]:
        try:
            service = downloads85.model_service(Path.home(), worker)
        except (OSError, ValueError):
            continue
        feed = downloads85.read(service / "status.json") if service else None
        if not feed:
            continue
        sums = {}
        size = 0
        for group in feed["files"].values():
            for row in group.values():
                minute = int(datetime.fromisoformat(row["verified"]).timestamp()) // 60 * 60
                if minute <= now:
                    sums[minute] = sums.get(minute, 0) + int(row["size"])
        if sum(sums.values()) != feed["verifiedBytes"]:
            continue
        for minute, add in sorted(sums.items()):
            size += add
            if minute >= now - WEEK:
                rows.setdefault(minute, [None] * 7)[col : col + 2] = [size, feed["totalBytes"]]
    return sorted(rows.items())


WINDOWS = {"1h": HOUR, "24h": 86400, "7d": WEEK}
FIELDS = [
    "physicalRx",
    "physicalTx",
    "lanRx",
    "lanTx",
    "wifiRx",
    "wifiTx",
    "btRx",
    "btTx",
    "cpu",
    "gpu",
    "swap",
    "compressed",
    "wired",
    "read",
    "write",
    "rx",
    "tx",
    "swapOut",
    "wait",
    "liveRate",
    "gpuMem",
]
POWER = ("load", "rawLoad", "input", "temp", "level", "ac", "net")
MEASUREMENTS = frozenset((*FIELDS, *POWER, "gen", "ssd"))


def _decode(raw):
    # Isolate a damaged row without rewriting it or dropping adjacent observations.
    if raw is None or len(raw) > 8192:
        return None
    try:
        return json.loads(raw)
    except (ValueError, RecursionError):
        return None


def _value(key, value):
    if key == "ac":
        return value if type(value) is bool else None
    if key in ("net", "temp", "rawLoad", "input"):
        return value if type(value) in (int, float) and numeric(abs(value)) else None
    return value if numeric(value, 100 if key in ("cpu", "gpu", "level") else 1e20) else None


def _point(raw):
    row = _decode(raw)
    if not isinstance(row, dict):
        return None
    point = {k: _value(k, v) for k, v in row.items() if k in MEASUREMENTS}
    point.update(_stored_memory(row))
    if valid(row.get("band")):
        point["band"] = row["band"]
    for flag in ("handoff", "overlap", "passive"):
        if row.get(flag) is True:
            point[flag] = True
    return point


def overlap_points(db, t):
    rows = db.execute("SELECT t,substr(CAST(v AS BLOB),1,8193) FROM sample "
                      "WHERE t BETWEEN ? AND ? ORDER BY t", (t - 30, t - 1))
    return [[at, p] for at, raw in rows if (p := _point(raw))
            and (p.get("handoff") or p.get("overlap"))]


def aggregate(s):
    data = {key: _value(key, s.get(key)) for key in FIELDS}
    data.update(memory_fields(s))
    data.update({key: _value(key, s["power"].get(key)) for key in POWER})
    inference = s.get("ai") or {}
    data["ssd"] = storage_pair(s.get("local"))[1]
    generating = (
        not s["held"]
        and inference.get("phase") == "Generating"
        and 0 <= s["ts"] - (inference.get("stamp") or 0) < 30
    )
    data["gen"] = _value("gen", inference.get("gen")) if generating else None
    band = encode(s)
    if band is not None:
        data["band"] = band
    return data


def _compact(db, t):
    # The display needs one observation per older minute. Keep every displaced
    # observation, byte-for-byte, in the same transaction until normal expiry.
    db.execute("CREATE TABLE IF NOT EXISTS sample_cold116(t INTEGER NOT NULL,v TEXT)")
    db.execute("CREATE INDEX IF NOT EXISTS cold116_time ON sample_cold116(t)")
    db.execute("DELETE FROM sample_cold116 WHERE t<?", (t - WEEK,))
    db.execute("DELETE FROM sample WHERE t<?", (t - WEEK,))
    excess = (
        " WHERE t<? AND t NOT IN "
        "(SELECT MAX(t) FROM sample WHERE t<? GROUP BY t/60)"
    )
    cutoff = (t - HOUR, t - HOUR)
    db.execute("INSERT INTO sample_cold116 SELECT t,v FROM sample" + excess, cutoff)
    db.execute("DELETE FROM sample" + excess, cutoff)


class History:
    def __init__(self, db, *, stop=None):
        self.delayed = None
        if stop is not None:
            from .gap_sampler import DelayedSamples
            self.delayed = DelayedSamples(stop)
        self.db = db
        self.last = self.pruned = 0
        self.span = ""
        self.data = []

    def record(self, s, requested):
        portable = requested == "6 min"
        seconds = 360 if portable else WINDOWS[requested]
        t = s["ts"]
        prune = not self.pruned or t - self.pruned >= 300 or t < self.pruned
        point = aggregate(s)
        delayed = self.delayed if not portable else None
        inserted = []
        with self.db as db:
            # Reserve the writer before looking for a simultaneous update sample.
            if not db.in_transaction:
                db.execute("BEGIN IMMEDIATE")
            if delayed:
                for stamp, data in delayed.ready(t):
                    result = db.execute("INSERT OR IGNORE INTO sample VALUES (?,?)",
                                        (stamp, json.dumps(data, separators=(",", ":"), allow_nan=False)))
                    if result.rowcount:
                        inserted.append([stamp, data])
            if not portable:
                point = merge_worker(db, t, point)
            db.execute("INSERT OR REPLACE INTO sample VALUES (?,?)",
                       (t, json.dumps(point, separators=(",", ":"), allow_nan=False)))
            if prune:
                _compact(db, t)
        if delayed:
            delayed.committed(t, point)
            if inserted:
                s["recent116"] = inserted
        if "band" in point:
            s["band"] = point["band"]
        if prune:
            self.pruned = t
        if portable:
            rows = self.db.execute(
                "SELECT t,substr(CAST(v AS BLOB),1,8193) FROM sample "
                "WHERE t BETWEEN ? AND ? ORDER BY t DESC LIMIT 180", (t - seconds, t)
            )
            return [[stamp, p] for stamp, raw in rows if (p := _point(raw)) is not None][::-1]
        if requested != self.span or not 0 <= t - self.last < 10:
            rows = self.db.execute(
                "SELECT t,substr(CAST(v AS BLOB),1,8193) FROM sample WHERE t IN (SELECT MAX(t) FROM sample "
                "WHERE t BETWEEN ? AND ? GROUP BY t/?) ORDER BY t",
                (t - seconds, t, seconds // 160),
            )
            data = [[stamp, p] for stamp, raw in rows if (p := _point(raw)) is not None]
            self.data, self.span, self.last = data, requested, t
        return self.data
