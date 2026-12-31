"""Local aggregate history. Each sampler owns its cache and connection."""

import json
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

import downloads85
from . import energy_history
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


def _thermal(sample):
    """Validate the compact temperature record, including older or damaged rows."""
    if not isinstance(sample, dict):
        return {}
    data = {}
    stamp = sample.get("ts")
    if type(stamp) is int and 0 < stamp < 2**53:
        data["ts"] = stamp
        for field in ("cpu", "gpu", "board", "other", "thermistor"):
            v = sample.get(field)
            if type(v) in (int, float) and -30 <= v <= 135:
                data[field] = v
        fans = sample.get("fans")
        if isinstance(fans, list) and 1 <= len(fans) <= 4:
            data["fans"] = [v if type(v) is int and 0 <= v <= 30000 else None for v in fans]
    battery, at = sample.get("battery"), sample.get("batteryTs")
    if (type(battery) in (int, float) and -30 <= battery <= 135
            and type(at) is int and 0 < at < 2**53):
        data.update(battery=battery, batteryTs=at)
    return data


def _point(raw, stamp=None):
    row = _decode(raw)
    if not isinstance(row, dict):
        return None
    point = {k: _value(k, v) for k, v in row.items() if k in MEASUREMENTS}
    point.update(_stored_memory(row))
    if stamp is not None and energy_history.valid(row.get("energy148"), stamp):
        point["energy148"] = row["energy148"]
    if thermal := _thermal(row.get("thermal142")):
        point["thermal142"] = thermal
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
    if thermal := _thermal(s.get("thermal142")):
        data["thermal142"] = thermal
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


# Buckets are a view over the original records, never a replacement for them.
# A gap is an explicit missing measurement or a break longer than the live
# trace's 8 second tolerance. Never connect across an unobserved interval.
GAP = 8
CHARTS = tuple(sorted((MEASUREMENTS - {"ac"}) | {"ramUsed"}))


def _range(db, lower, upper):
    # Use one SQLite read snapshot while compaction moves rows. The hot
    # version wins if an update overlaps an already archived second.
    query = """
        SELECT t, substr(CAST(v AS BLOB),1,8193), 0 AS hot
          FROM sample_cold116 WHERE t BETWEEN ? AND ?
        UNION ALL
        SELECT t, substr(CAST(v AS BLOB),1,8193), 1
          FROM sample WHERE t BETWEEN ? AND ?
        ORDER BY t,hot"""
    rows = {t: raw for t, raw, _ in db.execute(query, (lower, upper) * 2) if type(t) is int}
    return [(ts, _point(rows[ts], ts) or {}) for ts in sorted(rows)]


def _bucket(rows):
    if not rows:
        return None
    points, stats = {}, {}
    for key in CHARTS:
        values = [(i, at, p[key]) for i, (at, p) in enumerate(rows) if p.get(key) is not None]
        if not values:
            continue
        low = min(values, key=lambda x: x[2])
        high = max(values, key=lambda x: x[2])
        first, last = values[0], values[-1]
        seconds = gaps = 0
        cuts = []
        for (i, a, _), (j, b, _) in zip(values, values[1:]):
            if j != i + 1 or b - a > GAP:
                gaps += 1
                cuts.append(b)
            else:
                seconds += b - a
        stats[key] = dict(min=low[2], minAt=low[1], max=high[2], maxAt=high[1],
                          count=len(values), total=sum(v for _, _, v in values),
                          first=first[1], last=last[1], gaps=gaps, seconds=seconds)
        before = None
        for idx, at, value in sorted({first, low, high, last}):
            # Preserve the calibration that accompanied each observed extremum.
            point = points.setdefault(at, {})
            point[key] = value
            source = rows[idx][1]
            for field in ("band", "passive", "handoff", "overlap"):
                if field in source:
                    point[field] = source[field]
            if key == "ramUsed":
                for field in ("ram", "ramGuard", "pressure"):
                    point[field] = source.get(field)
            if before is not None and any(before < gap <= at for gap in cuts):
                point.setdefault("cuts", []).append(key)
            before = at
    return rows[0][0], rows[-1], len(rows), stats, sorted(points.items()), energy_history.groups(rows)


def _join(buckets, start, end):
    totals, points, data = {}, {}, []
    count = 0
    energy = energy_history.Totals(start, start)
    for first, row, n, stats, extrema, groups in buckets:
        for group in groups:
            energy.merge(group)
        # Only boundary cut markers are mutable, never mutate a cached bucket.
        count += n
        data.append(list(row))
        cuts = set()
        for key, cur in stats.items():
            prev = totals.get(key)
            if prev is None:
                totals[key] = dict(cur)
                continue
            distance = cur["first"] - prev["last"]
            if prev["last"] != data[-2][0] or cur["first"] != first or distance > GAP:
                cuts.add(key)
                prev["gaps"] += 1
            else:
                prev["seconds"] += distance
            for m in ("count", "total", "gaps", "seconds"):
                prev[m] += cur[m]
            for m, compare in (("min", min), ("max", max)):
                if compare(prev[m], cur[m]) != prev[m]:
                    prev[m], prev[m+"At"] = cur[m], cur[m+"At"]
            prev["last"] = cur["last"]
        if cuts:
            updated = []
            for at, point in extrema:
                boundary = sorted(k for k in cuts if stats[k]["first"] == at)
                if boundary:
                    point = dict(point, cuts=point.get("cuts", []) + boundary)
                updated.append([at, point])
            extrema = updated
        points[row[0]] = extrema
    for summary in totals.values():
        summary["mean"] = summary.pop("total") / summary["count"]
    return data, dict(asOf=end, start=start, status="ready", count=count, metrics=totals, points=points,
                      energy=energy.summary(end))


class Window:
    """Read complete buckets once. Recheck both boundaries and late overlap rows."""

    def __init__(self):
        self.cache = {}
        self.last = 0

    def read(self, db, span, end, cancelled=lambda: False):
        seconds = WINDOWS[span]
        start, width = end - seconds, seconds // 160
        buckets, fresh = [], {}
        if self.last > end:
            self.cache.clear()
        for i in range(start // width, end // width + 1):
            if cancelled():
                return None
            key = max(start, i * width), min(end, (i + 1) * width - 1)
            if key in self.cache and key[1] < self.last - 30:
                bucket = self.cache[key]
            else:
                bucket = _bucket(_range(db, *key))
            fresh[key] = bucket
            if bucket:
                buckets.append(bucket)
        self.cache, self.last = fresh, end
        return _join(buckets, start, end)


class HistoryReader:
    """Bounded background read of local SQLite history. No writes or commands."""

    def __init__(self, path, stop):
        self.path = Path(path).as_uri() + "?mode=ro"
        self.stop = stop
        self.span = ""
        self.pending = False
        self.completed = None
        self.window = Window()

    def request(self, span, t):
        self.span = span
        if self.pending:
            return
        self.pending = True

        def read():
            try:
                with closing(sqlite3.connect(self.path, uri=True, timeout=0.1)) as conn:
                    conn.execute("PRAGMA query_only=ON")
                    result = self.window.read(conn, span, t, lambda: self.stop.is_set() or self.span != span)
                    if result:
                        self.completed = (span, t, *result)
            except (OSError, sqlite3.Error, ValueError, TypeError, OverflowError):
                self.completed = (span, t, [], dict(status="unavailable", asOf=t))
            finally:
                self.pending = False

        try:
            threading.Thread(target=read, name="History reader", daemon=True).start()
        except RuntimeError:
            self.pending = False
            self.completed = (span, t, [], dict(status="unavailable", asOf=t))


class History:
    def __init__(self, db, *, stop=None):
        self.delayed = None
        if stop is not None:
            from .gap_sampler import DelayedSamples
            self.delayed = DelayedSamples(stop)
        self.db = db
        self.last = self.pruned = 0
        self.energy_at = self.energy_row = 0
        self.span = ""
        self.data = []
        self.summary = {}
        self.window = Window()
        path = db.execute("PRAGMA database_list").fetchone()[2]
        self.reader = HistoryReader(path, stop) if path and stop else None

    def record(self, s, requested):
        portable = requested == "6 min"
        seconds = 360 if portable else WINDOWS[requested]
        t = s["ts"]
        prune = not self.pruned or t - self.pruned >= 300 or t < self.pruned
        point = aggregate(s)
        interval = None if portable else energy_history.reading(s["power"], t)
        # Repeated dashboard frames often carry the same controller update.
        if interval and (interval[0] > self.energy_at or t <= self.energy_row):
            point["energy148"] = interval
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
        if "energy148" in point:
            self.energy_at, self.energy_row = point["energy148"][0], t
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
        if self.reader:
            result = self.reader.completed
            if result and result[0] == requested and result[1] <= t:
                self.span, self.last, self.data, self.summary = result
            elif self.span != requested or t < self.last:
                self.span, self.last, self.data, self.summary = requested, 0, [], dict(status="loading")
            if not self.last or t - self.last >= 10:
                self.reader.request(requested, t)
        elif requested != self.span or not 0 <= t - self.last < 10:
            self.data, self.summary = self.window.read(db, requested, t)
            self.span, self.last = requested, t
        s["history130"] = self.summary
        return self.data
