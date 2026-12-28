"""Bounded, single-writer passive baselines. Caller owns the SQLite connection."""

import collections
import json
import math
import re
import sqlite3
import statistics

from asterlane_core.measurements import numeric


class Baseline:
    def __init__(self, db):
        self.db = db
        self.bucket = None
        self.last = None
        self.since = {}
        self.cached = {}
        self.seen = {}
        self.history = collections.defaultdict(collections.deque)
        self.persisted = False
        if db is not None:
            try:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS calibration124(bucket INTEGER PRIMARY KEY,data TEXT NOT NULL)"
                )
                self.persisted = True
            except sqlite3.Error:
                pass

    def begin(self, t):
        bucket = t // 10
        if self.last is None or not 0 < t - self.last <= 15:
            self.since.clear()
        if self.last is not None and t < self.last:
            self.history.clear()
            self.seen.clear()
            self.cached.clear()
            self.bucket = None
        # Reopening inside an existing bucket must not count that interval twice.
        if self.bucket is None and self.persisted:
            try:
                for b, raw in self.db.execute(
                    "SELECT bucket,substr(data,1,65537) FROM calibration124 WHERE bucket BETWEEN ? AND ? ORDER BY bucket",
                    (bucket - 360, bucket),
                ):
                    if not isinstance(raw, str) or len(raw) > 65536:
                        continue
                    try:
                        data = json.loads(raw)
                    except (ValueError, TypeError, RecursionError):
                        continue
                    if not isinstance(data, dict) or len(data) > 512:
                        continue
                    if b == bucket:
                        self.bucket = b
                    for k, v in data.items():
                        if not re.fullmatch("[0-9a-f]{24}", k):
                            continue
                        if (
                            isinstance(v, list)
                            and len(v) == 2
                            and numeric(v[0])
                            and v[0] <= t
                            and numeric(v[1])
                        ):
                            self.history[k].append((b, v[1]))
                            self.seen[k] = v[0]
            except sqlite3.Error:
                self.persisted = False
        self.write = bucket != self.bucket
        if self.write:
            self.cached.clear()
            for k, q in list(self.history.items()):
                while q and q[0][0] < bucket - 360:
                    q.popleft()
                if not q:
                    del self.history[k]
                    self.seen.pop(k, None)
        self.pending = {}
        self.active = set()
        self.bucket = bucket
        self.last = t

    def stats(self, k, value, stamp):
        if (
            self.write
            and numeric(value)
            and numeric(stamp)
            and stamp > self.seen.get(k, -1)
            and len(self.pending) < 512
        ):
            self.pending[k] = (stamp, value)
        if k not in self.cached:
            a = sorted(x for b, x in self.history.get(k, ()) if b < self.bucket)
            self.cached[k] = (
                (len(a), statistics.median(a), a[math.ceil(0.95 * len(a)) - 1], a[-1])
                if a
                else (0, None, None, None)
            )
        return self.cached[k]

    def save(self):
        self.since = {k: v for k, v in self.since.items() if k in self.active}
        if not self.write:
            return
        for k, (at, x) in self.pending.items():
            self.history[k].append((self.bucket, x))
            self.seen[k] = at
        if not self.persisted:
            return
        try:
            self.db.execute("SAVEPOINT calibration124_frame")
            try:
                self.db.execute(
                    "DELETE FROM calibration124 WHERE bucket<=? OR bucket>?",
                    (self.bucket - 360, self.bucket),
                )
                self.db.execute(
                    "INSERT OR IGNORE INTO calibration124 VALUES(?,?)",
                    (self.bucket, json.dumps(self.pending, separators=(",", ":"))),
                )
            except sqlite3.Error:
                self.db.execute("ROLLBACK TO calibration124_frame")
                raise
            finally:
                self.db.execute("RELEASE calibration124_frame")
        except sqlite3.Error:
            self.persisted = False

    def duration(self, k, condition):
        if not condition:
            return 0
        self.active.add(k)
        return self.last - self.since.setdefault(k, self.last)

    def discard(self, key):
        self.pending.pop(key, None)
