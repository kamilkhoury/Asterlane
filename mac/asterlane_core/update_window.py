"""Bounded, passive sampling across a signed macOS update."""

import json
import os
import sqlite3
import threading
import time

from .bands import CHANNELS, valid
from .private_files import prepare_database


def _existing(db, stamp):
    row = db.execute("SELECT substr(v,1,8193) FROM sample WHERE t=?", (stamp,)).fetchone()
    if not row:
        return None
    try:
        if isinstance(row[0], str) and len(row[0]) <= 8192:
            value = json.loads(row[0])
            if isinstance(value, dict):
                return value
    except (ValueError, RecursionError):
        pass
    return {}


def _combine(worker, extra):
    # Never mix different timestamps, replace zero, or calculate synthetic rates.
    missing = {k for k in ("cpu", "read", "write", "swapOut", "rx", "tx", *CHANNELS[8:])
               if worker.get(k) is None and type(extra.get(k)) in (int, float)
               and 0 <= extra[k] <= 1e20}
    if not missing:
        return worker
    result = dict(worker, overlap=True)
    result.update({k: extra[k] for k in missing})
    if {"read", "write"} <= missing:
        missing.add("disk")
    a, b = worker.get("band"), extra.get("band")
    if valid(b):
        codes = list(a[1] if valid(a) else "0" * len(CHANNELS))
        limits = list(a[2] if valid(a) else [None] * 12)
        for idx, name in enumerate(CHANNELS):
            if name in missing:
                codes[idx] = b[1][idx]
        for i, name in ((0, "cpu"), (4, "disk"), (6, "physicalRx")):
            if name in missing:
                limits[i:i+2] = b[2][i:i+2]
        result["band"] = [1, "".join(codes), limits]
    return result


def merge_worker(db, stamp, point):
    old = _existing(db, stamp)
    if old and old.get("handoff") is True:
        return _combine(point, old)
    return point


def store(db, stamp, point):
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = _existing(db, stamp)
        if row is None:
            db.execute("INSERT INTO sample VALUES (?,?)", (stamp, json.dumps(
                dict(point, handoff=True), separators=(",", ":"), allow_nan=False)))
        elif row and "handoff" not in row:
            merged = _combine(row, point)
            if merged is not row:
                db.execute("UPDATE sample SET v=? WHERE t=?", (
                    json.dumps(merged, separators=(",", ":"), allow_nan=False), stamp))


class UpdateWindow:
    """Lifecycle belongs to the updater, never to the worker being replaced."""

    def __init__(self, home):
        self.home = home
        self.path = home / "Library/Application Support/Asterlane/history.sqlite"
        self.stop = threading.Event()
        self.warm = threading.Event()
        self.error = None
        self.rows = 0
        self.thread = threading.Thread(target=self.run, daemon=True)

    def __enter__(self):
        if (self.path.parent.is_symlink() or self.path.parent.stat().st_uid != os.getuid()
                or not self.path.is_file()):
            raise PermissionError("A private existing history is required")
        prepare_database(self.path)
        self.thread.start()
        if not self.warm.wait(6) or self.error:
            self.close()
            raise RuntimeError("Update sampler did not warm up") from self.error
        return self

    def close(self):
        self.stop.set()
        self.thread.join(5)

    def __exit__(self, kind, value, trace):
        self.close()
        if kind is None and (self.error or self.thread.is_alive()):
            raise RuntimeError("Update history requires review") from self.error

    def run(self):
        try:
            db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=.3)
            try:
                db.execute("PRAGMA trusted_schema=OFF")
                self.sample(db)
            finally:
                db.close()
        except Exception as error:
            self.error = error
            self.warm.set()

    def sample(self, db):
        from calibration124 import Engine
        from .history import aggregate
        from .update_sensors import UpdateSensors

        sensors = UpdateSensors(self.home)
        engine = Engine(None)  # Never add observations to the worker's learned baseline.
        started = time.monotonic()
        previous = None
        anchor = db.execute("SELECT t FROM sample ORDER BY t DESC LIMIT 1").fetchone()
        if not anchor or not -2 <= time.time() - anchor[0] < 12:
            raise RuntimeError("No recent host observation")
        prior = _existing(db, anchor[0]) or {}
        band = prior.get("band")
        limits = band[2] if valid(band) else None
        while not self.stop.is_set():
            start = time.monotonic()
            if start - started > 600:
                raise TimeoutError("Update exceeded the sampling window")
            f = sensors.read()
            t = f["ts"]
            if previous is not None and t <= previous:
                raise RuntimeError("Clock moved backwards")
            previous = t
            if not self.warm.is_set():
                if f.get("cpu") is None:
                    self.stop.wait(max(.05, start + 1 - time.monotonic()))
                    continue
                required = ("cpu", "gpu", "ramUsed", "read", "write", "level", "physicalRx", "physicalTx")
                observed = aggregate(f)
                missing = [k for k in required if prior.get(k) is not None and observed.get(k) is None]
                if missing:
                    raise RuntimeError("Incomplete update sampler: " + ", ".join(missing))
            if not self.stop.is_set():
                # Preserve the host limits across a short same-power-source handoff.
                if limits and f["power"].get("ac") is prior.get("ac"):
                    f["limits124"] = dict(cpu=limits[1], low=limits[8], urgent=limits[9],
                                          diskGB=limits[11] / 1e9 if limits[11] else None)
                c = f["calibration124"] = engine.sample(f)
                if f.get("limits124"):
                    for i, key in ((0, "cpu"), (2, "gpu")):
                        low, high = limits[i:i+2]
                        if low and high and low < high <= 100:
                            c["resources"][key].update(watch=low, high=high)
                point = aggregate(f)
                for attempt in range(2):
                    try:
                        store(db, t, point)
                        break
                    except sqlite3.OperationalError as exc:
                        if attempt or exc.sqlite_errorcode not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                            raise
                self.rows += 1
                self.warm.set()
            self.stop.wait(max(.05, start + 1 - time.monotonic()))
