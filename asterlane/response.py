"""One local incident publisher, bounded admission holds and audited receipts."""

import argparse
import json
import os
import sqlite3
import stat
import time
from contextlib import closing
from pathlib import Path

import psutil

LIMIT = 60
FRESH = 8
METRICS = {"cpu", "memory", "storage", "battery", "gpu"}
ERRORS = (OSError, sqlite3.Error, ValueError, psutil.Error, NotImplementedError, TypeError)


def _file(directory, create=False):
    directory = Path(directory).absolute()
    if os.name != "posix" or directory.resolve(strict=True) != directory:
        raise ValueError("Select a private local directory")
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Owner-only directory required")
    path = directory / "response.sqlite"
    if create:
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        except FileExistsError:
            pass
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise ValueError("Unsafe response record")
    return path


def _db(path):
    db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=0.05)
    db.execute("pragma trusted_schema=off")
    return db


def _event(db, metric, outcome):
    db.execute(
        "insert into events(ts,metric,outcome) values(?,?,?)", (time.time(), metric, outcome)
    )
    db.execute("delete from events where seq <= (select max(seq)-2048 from events)")


def _history(db, count):
    return [
        {"seq": n, "ts": t, "metric": k, "outcome": v}
        for n, t, k, v in db.execute(
            "select seq,ts,metric,outcome from events order by seq desc limit ?", (count,)
        )
    ]


class Publisher:
    name = "response"

    def __init__(self, directory, monitor):
        import fcntl

        self.monitor = monitor
        self.path = _file(directory, True)
        self.lock = os.open(
            self.path.with_suffix(".lock"),
            os.O_RDWR | os.O_NOFOLLOW | os.O_CREAT | os.O_NONBLOCK,
            0o600,
        )
        self.view = None
        self.live = {}
        self.seen = {}
        try:
            info = os.fstat(self.lock)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_nlink != 1
                or info.st_mode & 0o077
            ):
                raise ValueError("Unsafe guard lock")
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with closing(_db(self.path)) as db, db:
                db.execute(
                    "create table if not exists events(seq integer primary key autoincrement, ts real, metric text, outcome text)"
                )
                db.execute(
                    "create table if not exists holds(metric text primary key, started real, checked real, wall real, receipt integer)"
                )
                db.execute("delete from holds")
                _event(db, "monitor", "started")
        except Exception:
            os.close(self.lock)
            raise

    def current(self):
        return self.view

    def publish(self, frame):
        now, wall = time.monotonic(), time.time()
        fresh = frame and 0 <= frame["age"] <= FRESH and 0 <= wall - frame["ts"] <= FRESH
        events = frame["host"]["events"] if fresh else []
        active = {
            e["metric"]: e["id"]
            for e in events
            if e["state"] == "active" and e["metric"] in METRICS
        }
        previous = self.live
        live = dict(previous)
        seen = dict(self.seen)
        with closing(_db(self.path)) as db, db:
            db.execute("begin immediate")
            for metric, (identity, start) in previous.items():
                if active.get(metric) != identity:
                    state = next((e["state"] for e in events if e["id"] == identity), "unknown")
                    _event(db, metric, "cleared" if state == "cleared" else "evidence lost")
                    del live[metric]
                    db.execute("delete from holds where metric=?", (metric,))
                elif start is not None and (now - start >= LIMIT or now < start):
                    _event(db, metric, "expired under pressure")
                    db.execute("delete from holds where metric=?", (metric,))
                    live[metric] = (identity, None)
            for metric, identity in active.items():
                if metric not in live and seen.get(metric) != identity:
                    seen[metric] = identity
                    live[metric] = (identity, now)
                    db.execute("insert into holds values(?,?,?,?,0)", (metric, now, now, wall))
                    _event(db, metric, "hold requested")
            db.execute("update holds set checked=?, wall=?", (now, wall))
            holds = [
                {"metric": m, "seconds": round(max(0, LIMIT - now + t)), "received": bool(r)}
                for m, t, r in db.execute("select metric,started,receipt from holds")
            ]
            history = _history(db, 12)
        self.seen = seen
        self.live = live
        self.view = {"ts": wall, "fresh": bool(fresh), "holds": holds, "history": history}

    def run(self, stop):
        try:
            while not stop.is_set():
                try:
                    raw = self.monitor.snapshot()
                    self.publish(json.loads(raw) if raw else None)
                except ERRORS:
                    self.view = None
                stop.wait(2)
        finally:
            self.close()

    def close(self):
        if self.lock is None:
            return
        try:
            with closing(_db(self.path)) as db, db:
                db.execute("delete from holds")
                _event(db, "monitor", "stopped")
        except ERRORS:
            pass
        finally:
            os.close(self.lock)
            self.lock = None


def confirmed(metric):
    if metric == "memory":
        memory = psutil.virtual_memory()
        return memory.total > 0 and 0 <= memory.available <= memory.total * 0.05
    if metric == "storage":
        disk = psutil.disk_usage(os.path.abspath(os.sep))
        return disk.total > 0 and 0 <= disk.free <= disk.total * 0.05
    if metric == "battery":
        battery = getattr(psutil, "sensors_battery", lambda: None)()
        return battery and battery.power_plugged is False and 0 <= battery.percent <= 15
    if metric == "cpu":
        return psutil.cpu_percent(interval=0.1) >= 95
    if metric == "gpu":
        from .hardware import graphics

        return any((row.get("load") or 0) >= 95 for row in graphics()["devices"])
    return False


class Admission:
    def __init__(self, directory):
        self.directory = directory
        self.path = _file(directory)
        self.until = 0
        self.state = "ready"

    def blocked(self):
        if time.monotonic() < self.until:
            return True
        self.state = "ready"
        try:
            with closing(_db(_file(self.directory))) as db, db:
                for metric, start, checked, wall in db.execute(
                    "select metric,started,checked,wall from holds"
                ).fetchall():
                    now = time.monotonic()
                    if not (
                        0 <= now - checked <= FRESH
                        and 0 <= time.time() - wall <= FRESH
                        and 0 <= now - start < LIMIT
                    ):
                        continue
                    if not confirmed(metric):
                        continue
                    now = time.monotonic()
                    if now - checked > FRESH or now - start >= LIMIT:
                        continue
                    cursor = db.execute(
                        "update holds set receipt=1 where metric=? and started=? and receipt=0",
                        (metric, start),
                    )
                    if cursor.rowcount:
                        _event(db, metric, "admission deferred")
                    elif not db.execute(
                        "select 1 from holds where metric=? and started=?", (metric, start)
                    ).fetchone():
                        continue
                    self.until = min(start + LIMIT, checked + FRESH, now + 2)
                    self.state = metric
                    return True
        except ERRORS:
            self.state = "unavailable"
        return False


def active(directory, event):
    """Check freshness and identity before and after an optional suggestion."""
    with closing(_db(_file(directory))) as db:
        row = db.execute(
            "select started, checked, wall from holds where metric=?", (event["metric"],)
        ).fetchone()
        latest = db.execute(
            "select max(seq) from events where metric=? and outcome='hold requested'",
            (event["metric"],),
        ).fetchone()[0]
    return bool(
        row
        and latest == event["seq"]
        and event["outcome"] == "hold requested"
        and 0 <= time.time() - event["ts"] <= 45
        and 0 <= time.monotonic() - row[0] < LIMIT
        and 0 <= time.monotonic() - row[1] <= FRESH
        and 0 <= time.time() - row[2] <= FRESH
    )


def events(directory, since=0):
    with closing(_db(_file(directory))) as db:
        rows = _history(db, 2048)
    return [row for row in reversed(rows) if row["seq"] > since]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--since", type=int, default=0)
    args = parser.parse_args()
    cursor = args.since
    try:
        while True:
            with closing(_db(_file(args.directory))) as db:
                rows = _history(db, 2048)
            for event in reversed(rows):
                if event["seq"] > cursor:
                    print(json.dumps(event), flush=True)
                    cursor = event["seq"]
            if not args.watch:
                break
            time.sleep(2)
    except KeyboardInterrupt:
        pass
    except ERRORS:
        parser.error("Private response channel unavailable")


if __name__ == "__main__":
    main()
