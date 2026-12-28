"""Bounded diagnostic transitions, independent of the signed content journal."""
from __future__ import annotations

import json
import math
import os
import stat
import tempfile
from threading import Lock

LIMIT = 128
MAX_AGE = 7 * 86400
NUMERIC = ("stage", "target", "applied", "age", "gain", "capacity")


def _valid(row):
    return (isinstance(row, dict) and set(row) == {*NUMERIC, "at", "reason", "probe"}
            and type(row["at"]) is int and type(row["probe"]) is bool
            and type(row["reason"]) is str and row["reason"].isprintable() and len(row["reason"]) <= 80
            and all(value is None or type(value) in (float, int) and math.isfinite(value)
                    and 0 <= value <= 1e9 for value in (row[k] for k in NUMERIC)))


class PacingHistory:
    def __init__(self, path, now):
        self.path = path
        self.lock = Lock()
        self.events = ()
        self.dirty = self.error = False
        self.last_key = None
        self.retry = 0
        try:
            with open(path, "rb", opener=lambda p, flags: os.open(p, flags | os.O_NOFOLLOW | os.O_NONBLOCK)) as f:
                meta = os.fstat(f.fileno())
                if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
                    raise ValueError
                raw = json.loads(f.read(65537))
            if not isinstance(raw, list) or len(raw) > LIMIT or not all(map(_valid, raw)):
                raise ValueError
            self.events = tuple(e for e in raw if 0 <= now - e["at"] < MAX_AGE)
            self.dirty = len(raw) != len(self.events)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, OverflowError, RecursionError):
            self.error = True

    def observe(self, now, policy, applied):
        row = {k: policy.get(k) for k in NUMERIC}
        row.update(at=int(now), reason=policy["reason"], probe=policy["probe"], applied=applied)
        key = (row["stage"], row["target"], applied, row["reason"], row["probe"])
        with self.lock:
            if self.events and (now - self.events[0]["at"] >= MAX_AGE or now < self.events[-1]["at"]):
                self.events = tuple(e for e in self.events if 0 <= now - e["at"] < MAX_AGE)
                self.dirty = True
                self.last_key = None
            # Preserve trial entry/withdrawal. Coalesce other short-lived oscillations.
            if (key != self.last_key and _valid(row) and (not self.events or self.last_key is None
                    or now - self.events[-1]["at"] >= 5 or self.last_key[-1] != row["probe"]
                    or self.last_key[2] is None and applied is not None)):
                self.last_key = key
                self.events = (*self.events[1-LIMIT:], row)
                self.dirty = True
            return dict(events=self.events[-3:], error=self.error)

    def flush(self, clock):
        """Called by the existing background worker. No disk writes on the sample path."""
        with self.lock:
            if not self.dirty or clock < self.retry:
                return
            events = self.events
            self.retry = clock + 5
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as f:
                tmp = f.name
                f.write(json.dumps(events, separators=(",", ":"), ensure_ascii=False).encode())
            os.replace(tmp, self.path)
            with self.lock:
                self.dirty = events is not self.events
                self.error = False
        except OSError:
            self.retry, self.error = clock + 60, True
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
