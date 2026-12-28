"""Local, bounded resource observations. No process names or command lines.

Use the first observed snapshot per five-second UTC bucket. Windows contain
actual observations, with no interpolation. Pearson r compares simultaneous
levels, not causal influence or process placement on a logical processor.
"""

import json
import math
import operator
from collections import defaultdict
from asterlane_core.measurements import storage_pair, current

FIELDS = {
    "cpu": ("Total CPU", "%"),
    "gpu": ("GPU device", "%"),
    "renderer": ("GPU renderer", "%"),
    "tiler": ("GPU tiler", "%"),
    "gpuMem": ("GPU memory", "B"),
    "wired": ("Wired memory", "B"),
    "compressed": ("Compressed memory", "B"),
    "swap": ("Swap used", "B"),
    "swapOut": ("Swap out", "B/s"),
    "ssd": ("Local free space", "B"),
    "read": ("Disk read", "B/s"),
    "write": ("Disk write", "B/s"),
    "physicalRx": ("Network received", "B/s"),
    "physicalTx": ("Network sent", "B/s"),
    "liveRate": ("Generation rate", "tokens/s"),
    "wait": ("Inference wait", "s"),
    "load": ("System demand", "W"),
    "input": ("Adapter input", "W"),
    "net": ("Battery flow", "W"),
    "level": ("Battery charge", "%"),
    "temp": ("Battery temperature", "°C"),
}
BASE = tuple(FIELDS)
for i in range(1, 257):
    FIELDS["core" + str(i)] = ("Logical CPU " + str(i), "%")


def valid(k, x):
    if k not in FIELDS or type(x) not in (int, float) or not -(10**20) < x < 10**20:
        return False
    if FIELDS[k][1] == "%":
        return 0 <= x <= 100
    return k in ("net", "temp") or x >= 0


def extract(s):
    t = s["ts"]
    d = {k: s.get(k) for k in BASE if k not in ("ssd", "load", "input", "net", "level", "temp")}
    _, d["ssd"] = storage_pair(s.get("local"))
    for i, x in enumerate((s.get("coresLive") or [])[:256], 1):
        d["core" + str(i)] = x
    b = s.get("power") or {}
    if current(t, b.get("stamp"), 100):
        for k in ("load", "input", "net", "level", "temp"):
            d[k] = b.get(k)
    return {k: x for k, x in d.items() if valid(k, x)}


def centered(values):
    mean = math.fsum(values) / len(values)
    delta = [x - mean for x in values]
    return delta, math.sqrt(math.fsum(map(operator.mul, delta, delta)))


def summarize(rows, cutoff):
    streams = defaultdict(dict)
    for t, data in rows:
        if t > cutoff:
            for k, x in data.items():
                streams[k][t] = x
    out = {}
    vectors = {}
    for k, m in streams.items():
        a = sorted(m.values())
        n = len(a)
        out[k] = dict(
            n=n,
            avg=math.fsum(a) / n,
            min=a[0],
            max=a[-1],
            p95=a[math.ceil(0.95 * n) - 1],
            peakAt=max(m, key=m.get),
            correlations=[],
        )
        if n >= 12 and a[-1] != a[0]:
            vectors[k] = (tuple(m), centered(m.values()))
    # Cap quadratic work on large hosts. Every core retains host comparisons.
    keys = list(vectors)
    for i, k in enumerate(keys):
        ts, (x, sx) = vectors[k]
        for other in keys[i + 1 :]:
            if len(keys) > 64 and k.startswith("core") and other.startswith("core"):
                continue
            dates, (y, sy) = vectors[other]
            if dates == ts:
                a, b, den, n = x, y, sx * sy, len(ts)
            else:
                left, right = streams[k], streams[other]
                common = left.keys() & right.keys()
                n = len(common)
                if n < 12:
                    continue
                a, ax = centered([left[t] for t in common])
                b, bx = centered([right[t] for t in common])
                den = ax * bx
            if not den:
                continue
            r = round(max(-1, min(1, math.fsum(map(operator.mul, a, b)) / den)), 4)
            out[k]["correlations"].append([other, r, n])
            out[other]["correlations"].append([k, r, n])
    for stats in out.values():
        stats["correlations"] = sorted(
            stats["correlations"], key=lambda item: (-abs(item[1]), item[0])
        )[:4]
    return out


class Statistics:
    def __init__(self, db):
        self.db = db
        self.asof = None
        self.bucket = None
        self.windows = {}
        db.execute(
            "CREATE TABLE IF NOT EXISTS stats121(bucket INTEGER PRIMARY KEY,t INTEGER NOT NULL,v TEXT NOT NULL)"
        )

    def sample(self, s):
        t = int(s["ts"])
        bucket = t // 5
        metrics = extract(s)
        if self.bucket != bucket or self.asof is not None and t < self.asof:
            # The connection also owns collector history. Do not commit or roll back
            # unrelated pending observations when a statistics write fails.
            self.db.execute("SAVEPOINT stats121_sample")
            try:
                self.db.execute(
                    "DELETE FROM stats121 WHERE bucket<? OR bucket>?", (bucket - 720, bucket)
                )
                self.db.execute("DELETE FROM stats121 WHERE bucket=? AND t>?", (bucket, t))
                self.db.execute(
                    "INSERT OR IGNORE INTO stats121 VALUES(?,?,?)",
                    (bucket, t, json.dumps(metrics, separators=(",", ":"))),
                )
            except Exception:
                self.db.execute("ROLLBACK TO stats121_sample")
                raise
            finally:
                self.db.execute("RELEASE stats121_sample")
            self.bucket = bucket
        if self.asof is None or not 0 <= t - self.asof < 10:
            rows = []
            for stamp, raw in self.db.execute(
                "SELECT t,v FROM stats121 WHERE bucket BETWEEN ? AND ? ORDER BY bucket",
                (bucket - 720, bucket),
            ):
                try:
                    data = json.loads(raw)
                except (ValueError, TypeError, RecursionError):
                    continue
                if type(stamp) == int and stamp <= t and isinstance(data, dict):
                    rows.append((stamp, {k: x for k, x in data.items() if valid(k, x)}))
            self.windows = {str(n): summarize(rows, t - n) for n in (300, 3600)}
            self.asof = t
        ids = metrics.keys() | self.windows["3600"].keys()
        return dict(
            metrics=metrics,
            windows=self.windows,
            asOf=self.asof,
            labels={k: FIELDS[k][0] for k in ids},
            units={k: FIELDS[k][1] for k in ids},
        )
