"""Local background calibration and paired intervention evidence."""

import sqlite3
import time
import statistics
import json
import collections


def efficiency(s):
    t = s["ts"]
    b = s.get("power") or {}
    w = b.get("load")
    rate = s.get("liveRate")
    fresh = isinstance(b.get("stamp"), (int, float)) and 0 <= t - b["stamp"] <= 90
    if not fresh or not w or w < 0:
        w = None
    minutes = None
    if (
        fresh
        and b.get("ac") == False
        and b.get("current") != None
        and b["current"] < -150
        and b.get("actual")
    ):
        minutes = round(60 * b["actual"] / -b["current"])
    if minutes and minutes > 2880:
        minutes = None
    return dict(
        watts=w,
        tokenJ=round(rate / w, 4) if w and rate and rate > 0 else None,
        minutes=minutes,
        stamp=b.get("stamp"),
    )


def calibration():
    with sqlite3.connect(":memory:") as con:
        con.execute("create table test(k integer primary key,v integer)")
        con.executemany("insert into test values(?,?)", ((k, (k * 37) % 1009) for k in range(2048)))
        q = "select v%17,sum(v) from test group by 1 order by 1"
        times = []
        for i in range(5):
            start = time.perf_counter_ns()
            rows = con.execute(q).fetchall()
            times.append((time.perf_counter_ns() - start) / 1e6)
            if len(rows) != 17 or sum(v for _, v in rows) != sum(
                (k * 37) % 1009 for k in range(2048)
            ):
                raise ValueError("Probe result")
        return round(statistics.median(times), 4)


class Review:
    def __init__(self, db):
        self.db = db
        self.last = 0
        self.panel = {}
        self.prev = None
        self.active = None
        self.changes = collections.deque(maxlen=12)
        self.paths = {}
        db.execute(
            "create table if not exists perf80(t integer primary key,band text,ms real,w real,tok real)"
        )
        db.execute("create table if not exists policy80(t integer primary key,entry text)")
        for (entry,) in db.execute("select entry from policy80 order by t desc limit 12"):
            self.changes.append(json.loads(entry))

    def decisions(self, s):
        t = s["ts"]
        c = s.get("control") or {}
        ids = c.get("ids") or {}
        active = tuple(
            sorted((int(x), str(ids.get(int(x), ids.get(x)))) for x in c.get("active", []))
        )
        cpu = s.get("cpu")
        prev = self.prev
        self.prev = (t, cpu)
        if self.active and (self.active["ids"] != active or not prev or not 0 < t - prev[0] < 13):
            a = self.active
            self.active = None
            stable = prev and 0 < t - prev[0] < 13 and a["context"] == s.get("profile")
            after = (
                round(statistics.median(a["values"]), 1)
                if stable and len(a["values"]) >= 2
                else None
            )
            result = (
                "Insufficient evidence"
                if after == None or a["before"] == None
                else "Lower CPU"
                if after <= a["before"] - 3
                else "No clear CPU reduction"
            )
            row = [t, a["why"], len(a["ids"]), t - a["start"], a["before"], after, result]
            self.changes.appendleft(row)
            self.db.execute("insert or replace into policy80 values(?,?)", (t, json.dumps(row)))
            self.db.execute("delete from policy80 where t<?", (t - 30 * 86400,))
            self.db.commit()
        if active and not self.active:
            self.active = dict(
                ids=active,
                why=c.get("reason"),
                start=t,
                context=s.get("profile"),
                before=prev[1] if prev and 0 < t - prev[0] < 13 else None,
                values=[],
            )
        elif self.active and cpu != None:
            self.active["values"].append(cpu)

    def step(self, s):
        self.decisions(s)
        t = s["ts"]
        eff = efficiency(s)
        cpu = s.get("cpu")
        safe = (
            s.get("processScanValid", True)
            and cpu != None
            and cpu < 95
            and s.get("pressure") == "Normal"
            and s.get("thermal") not in ("Serious", "Critical")
            and not s.get("held")
            and not (s.get("chargePlan") or {}).get("stage")
            and not s.get("flags")
            and s.get("admission")
            and not s.get("wait")
        )
        band = " / ".join(
            [
                str(s.get("profile", "Default")),
                ("low" if (cpu or 0) < 40 else "medium" if (cpu or 0) < 75 else "high"),
                str((s.get("power") or {}).get("ac")),
                "auto" if (s.get("control") or {}).get("enabled") else "observe",
            ]
        )
        gap = t - getattr(self, "observed", t - 1)
        self.observed = t
        if not safe or not 0 < gap <= 90 or self.panel.get("band") != band:
            self.streak = 0
            if self.panel:
                self.historical = self.panel
                self.panel = {}
        if safe and (not self.last or not 0 <= t - self.last < 60):
            ms = calibration()
            prior = [
                v
                for (v,) in self.db.execute(
                    "select ms from perf80 where band=? and t between ? and ? order by t desc limit 60",
                    (band, t - 30 * 86400, t - 1),
                )
            ]
            ref = statistics.median(prior) if len(prior) >= 5 else None
            self.streak = getattr(self, "streak", 0) + 1
            slow = bool(
                self.streak >= 3
                and ref
                and len(prior) >= 7
                and min([ms, *prior[:2]]) > 1.3 * statistics.median(prior[2:])
            )
            self.panel = dict(ms=ms, reference=ref, n=len(prior), band=band, slow=slow, ts=t)
            self.db.execute(
                "insert or replace into perf80 values(?,?,?,?,?)",
                (t, band, ms, eff["watts"], eff["tokenJ"]),
            )
            self.db.execute("delete from perf80 where t<?", (t - 30 * 86400,))
            self.db.commit()
            self.last = t
        return dict(
            probe=self.panel,
            historicalProbe=getattr(self, "historical", None),
            safe=bool(safe),
            efficiency=eff,
            events=list(self.changes),
        )
