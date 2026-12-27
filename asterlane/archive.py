"""Opt-in private hourly history. Never store raw snapshots or identifiers."""

import os
import secrets
import sqlite3
import stat
from contextlib import closing

FIELDS = ("cpu", "memory", "storage", "battery", "read", "write", "rx", "tx")
FILL = ", ".join(f"{key}=COALESCE(samples.{key},excluded.{key})" for key in FIELDS)
COLUMNS = ", ".join(FIELDS)
AVERAGES = ", ".join(f"avg({key})" for key in FIELDS)


class Archive:
    def __init__(self, directory):
        if os.name != "posix":
            raise ValueError("History requires POSIX")
        self.file = directory / "measurements.sqlite"
        directory.mkdir(mode=0o700, exist_ok=True)
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("A real history directory is required")
        if os.name != "posix" or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("History requires a private POSIX directory")
        self.directory = info
        self.last = None
        self.rows = []
        self.measured = set()

        self.session = secrets.token_hex(16)
        self.incidents = []
        self.previous = ()

    def update(self, point, events=()):
        minute = int(point["ts"]) // 60 * 60
        transitions = tuple(
            (e["id"], e["metric"], e["start"], e.get("end"), e["state"]) for e in events
        )
        available = {key for key in (*FIELDS, "gpu") if point.get(key) is not None}
        sample = self.last != minute or not available.issubset(self.measured)
        if not sample and self.previous == transitions:
            return self.rows
        info = self.file.parent.lstat()
        if (
            not os.path.samestat(info, self.directory)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
        ):
            raise ValueError("History directory changed")
        fd = os.open(self.file, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        try:
            st = os.fstat(fd)
            if (
                not stat.S_ISREG(st.st_mode)
                or st.st_nlink != 1
                or st.st_uid != os.getuid()
                or st.st_mode & 0o077
            ):
                raise ValueError("Untrusted history file")
        finally:
            os.close(fd)
        with closing(sqlite3.connect(self.file, timeout=0.05)) as db, db:
            if not os.path.samestat(st, self.file.lstat()):
                raise ValueError("History database changed")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute(f"CREATE TABLE IF NOT EXISTS samples(t INTEGER PRIMARY KEY,{COLUMNS})")
            db.execute("CREATE TABLE IF NOT EXISTS graphics(t INTEGER PRIMARY KEY, load REAL)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS episodes(session TEXT, id INTEGER, metric TEXT, start REAL, end REAL, state TEXT, PRIMARY KEY(session,id))"
            )
            # Each counter keeps its first valid sample per minute, including zero.
            if sample:
                values = (minute, *(point.get(k) for k in FIELDS))
                db.execute(
                    f"INSERT INTO samples VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(t) DO UPDATE SET {FILL}",
                    values,
                )
                db.execute(
                    "INSERT INTO graphics VALUES (?,?) ON CONFLICT(t) DO UPDATE SET load=COALESCE(graphics.load,excluded.load)",
                    (minute, point.get("gpu")),
                )
            if self.previous != transitions:
                db.executemany(
                    "INSERT OR REPLACE INTO episodes VALUES (?,?,?,?,?,?)",
                    [(self.session, *row) for row in transitions],
                )
            cutoff = minute - 604800
            db.execute("DELETE FROM graphics WHERE t<=?", (cutoff,))
            db.execute(
                "DELETE FROM episodes WHERE COALESCE(end,start)<=? OR rowid NOT IN (SELECT rowid FROM episodes ORDER BY start DESC,rowid DESC LIMIT 2048)",
                (cutoff,),
            )
            records = db.execute(
                "SELECT metric,start,end,CASE WHEN state='active' AND session<>? THEN 'unconfirmed' ELSE state END FROM episodes WHERE start<=? ORDER BY start DESC LIMIT 100",
                (self.session, point["ts"]),
            )
            incidents = [dict(zip(("metric", "start", "end", "state"), row)) for row in records]
            db.execute("DELETE FROM samples WHERE t<=?", (minute - 604800,))
            result = db.execute(
                f"SELECT (t/3600)*3600 AS hour,{AVERAGES},avg(load) FROM samples LEFT JOIN graphics USING(t) WHERE t<=? GROUP BY hour ORDER BY hour DESC LIMIT 168",
                (minute,),
            )
            rows = [dict(zip(("ts", *FIELDS, "gpu"), r)) for r in result]
        self.incidents = incidents
        self.previous = transitions
        self.rows = rows[::-1]
        self.measured = available if self.last != minute else self.measured | available
        self.last = minute
        return self.rows
