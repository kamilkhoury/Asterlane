"""Bounded host demand episodes. Values here never control a running workload."""
import sqlite3

from .history import memory_fields
from .measurements import admission, current, numeric

WINDOW = 86400
GAP = 12
DWELL = 10
LIMIT = 8
REASONS = ("CPU", "Memory", "Thermal")
PEAKS = ("peakCpu", "peakRam", "peakVMs", "peakWorkers", "peakVmCores", "peakSshCores")
KEYS = ("start", "last", "state", "reason", "samples", *PEAKS)


def largest(rows, key, scale=1):
    return max((r[key] / scale for r in rows if numeric(r.get(key))), default=None)


def reading(s):
    limits = admission(s)
    cpu = None if limits["conflict"] else s.get("cpu")
    ram = memory_fields(s)
    pressure, thermal = ram["pressure"], s.get("thermal")
    vm, workers = s.get("vm121") or {}, s.get("trails122") or {}
    if vm.get("ts") != s["ts"]:
        vm = {}
    if workers.get("ts") != s["ts"]:
        workers = {}
    counts = (vm.get("count"), workers.get("observed"))
    peaks = (cpu, ram["ramUsed"], *counts,
             largest(vm.get("rows", ()), "cpu", 100), largest(workers.get("rows", ()), "cores"))
    flags = (cpu is not None and cpu >= limits["hard"],
             pressure in ("Elevated", "Critical"), thermal in ("Serious", "Critical"))
    reasons = {name for name, active in zip(REASONS, flags) if active}
    known = cpu is not None and pressure is not None and thermal in ("Nominal", "Fair", "Serious", "Critical")
    return reasons, pressure == "Critical" or thermal == "Critical", known, peaks


class Episodes:
    """One sampler owns this table. A restart can never prove recovery."""
    def __init__(self, db):
        self.db = db
        self.pending = self.clear = self.previous = None
        self.rows = []
        self.saved = 0
        self.available = False
        if db is None:
            return
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS workload122(
                seq INTEGER PRIMARY KEY, start INTEGER, last INTEGER, state TEXT, reason TEXT,
                samples INTEGER, peakCpu REAL, peakRam INTEGER, peakVMs INTEGER,
                peakWorkers INTEGER, peakVmCores REAL, peakSshCores REAL)""")
            db.execute("UPDATE workload122 SET state='Interrupted' WHERE state='Active'")
        for values in db.execute("SELECT * FROM workload122 ORDER BY seq DESC LIMIT 8"):
            row = dict(zip(KEYS, values[1:]))
            if (all(numeric(row[k]) for k in ("start", "last", "samples"))
                    and row["state"] in ("Recovered", "Interrupted")
                    and isinstance(row["reason"], str) and len(row["reason"]) <= 32
                    and set(row["reason"].split(" · ")).issubset(REASONS)
                    and all(row[k] is None or numeric(row[k]) for k in PEAKS)):
                self.rows.append(row)
        self.available = True

    def save(self, t):
        if self.db is None:
            return
        try:
            with self.db:
                self.db.execute("DELETE FROM workload122")
                self.db.executemany("INSERT INTO workload122 VALUES(NULL,?,?,?,?,?,?,?,?,?,?,?)",
                                    [tuple(r[k] for k in KEYS) for r in reversed(self.rows)])
            self.available = True
            self.saved = t
        except sqlite3.Error:
            self.available = False
            self.saved = t

    def update(self, s, now):
        t = s["ts"]
        active = self.rows[0] if self.rows and self.rows[0]["state"] == "Active" else None
        valid = current(now, t, GAP)
        broken = self.previous is not None and not 0 < t - self.previous <= GAP
        reasons, urgent, known, peaks = reading(s)
        dirty = False
        if broken or not valid or (not reasons and not known):
            self.pending = self.clear = None
            if active:
                active["state"] = "Interrupted"
                active = None
                dirty = True
        self.previous = t
        if valid and reasons:
            self.clear = None
            if active is None:
                if self.pending is None:
                    self.pending = dict(start=t, state="Active", samples=0, reason="")
                active = self.pending
                if urgent or t - active["start"] >= DWELL:
                    self.pending = None
                    self.rows.insert(0, active)
                    del self.rows[LIMIT:]
                    dirty = True
            previous = active["reason"]
            reasons.update(previous.split(" · "))
            active["reason"] = " · ".join(k for k in REASONS if k in reasons)
            dirty |= self.pending is None and previous != active["reason"]
        elif active:
            self.clear = t if self.clear is None else self.clear
            if t - self.clear >= DWELL:
                active["state"] = "Recovered"
                dirty = True
        else:
            self.pending = None
        if active:
            active["last"] = t
            active["samples"] += 1
            for key, value in zip(PEAKS, peaks):
                if numeric(value) and (active.get(key) is None or value > active[key]):
                    active[key] = value
                active.setdefault(key, None)
        kept = [r for r in self.rows if 0 <= t - r["last"] <= WINDOW]
        dirty |= len(kept) != len(self.rows)
        self.rows = kept
        if dirty or ((active and self.pending is None or not self.available) and t - self.saved >= 15):
            self.save(t)
        return dict(available=self.available, rows=[r.copy() for r in self.rows])
