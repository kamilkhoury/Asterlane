"""Local incident ledger. Outbound agent messages contain fixed categories only."""

import json
import os
import queue
import time
import uuid
import threading
import ai122
import math
import subprocess
from bandwidth107 import atomic
from intelligence import resource124, contention124
from asterlane_core.events import ALLOWED, event, EventLog
from asterlane_core import advisory, permissions, model_readiness
from asterlane_core.measurements import (
    battery_level,
    storage_pair,
    sensor_stamp,
    runtime_recovery,
    wifi_observation,
)


class Board:
    def __init__(self, db, home):
        self.db = db
        self.home = home
        self.commands = queue.SimpleQueue()
        self.prepared = None
        self.guard_request = None
        db.execute("create table if not exists episodes121(k text primary key, data text)")
        self.events = EventLog(db)
        self.active = {}
        for k, v in db.execute("select k,data from episodes121"):
            try:
                r = json.loads(v)
                event(r, False)
                if type(r.get("ack")) is bool and type(r.get("start")) in (float, int):
                    self.active[k] = r
            except (ValueError, TypeError, RecursionError):
                continue
        self.seq = self.events.latest()
        self.epoch = uuid.uuid4().hex
        self.mode = "off"
        self.hold = 0
        self.changed = True
        self.last = 0
        self.advice = {}
        self.busy = False
        self.status = "Checking local server"
        self.checked = 0
        self.direct = False
        self.nextAsk = 0
        self.floor = self.seq
        self.ai = ai122.Tracker(db)
        self.preflight = model_readiness.Latest()
        self.testUntil = 0
        self.auto = False
        self.autoUntil = 0
        db.execute(
            "create table if not exists response122(id integer primary key, n integer, stamp integer)"
        )
        self.autoCount, self.autoLast = db.execute(
            "select n,stamp from response122 where id=1"
        ).fetchone() or (0, None)
        self.file = home / "settings121.json"
        self.mode, self.direct, self.auto, self.floor = permissions.preferences(self.file, self.seq)
        self.adviceGeneration = 0
        self.replies = queue.SimpleQueue()
        if (
            self.auto
            and self.autoLast
            and 0 <= time.time() - self.autoLast < permissions.HOLD_SECONDS
        ):
            self.autoUntil = (
                time.monotonic() + permissions.HOLD_SECONDS + self.autoLast - time.time()
            )
        self.login = os.getenv("ASTERLANE_LOGIN122")
        if self.direct and os.getenv("ASTERLANE_TEST122") == "1":
            self.modeChange("test")

    def emit(self, r, state, t):
        self.seq = self.events.append(r, state, t)
        self.changed = True

    def recent(self, limit, floor=0):
        return self.events.recent(limit, floor)

    def modeChange(self, v):
        if v in ("read", "guard", "off"):
            if self.mode == "off" or v == "off":
                self.floor = self.seq
                self.epoch = uuid.uuid4().hex
            self.mode = v
            self.hold = 0
        elif v in ("auto", "observe"):
            self.auto = v == "auto"
            if not self.auto:
                self.autoUntil = 0
                self.db.execute("update response122 set stamp=null where id=1")
        elif v in ("direct", "manual", "check", "test"):
            import inference121

            if v in ("direct", "manual"):
                self.adviceGeneration += 1
            if v == "direct":
                self.direct = inference121.enable_default()["state"] == "enabled"
            elif v == "manual":
                self.direct = False
                self.testUntil = 0
                self.advice.clear()
                inference121.disable()
            elif v == "test":
                if self.direct and not self.busy:
                    self.testUntil = time.monotonic() + 150
                return
            self.ai.refresh()
        else:
            return
        atomic(
            self.file, dict(mode=self.mode, direct=self.direct, auto=self.auto, floor=self.floor)
        )
        self.changed = True

    def eligible(self, s, k):
        return permissions.eligible(s, k, time.time())

    def preview(self, s):
        # Apply permissions before deriving this frame's dispatch policy.
        t = s["ts"]
        while not self.commands.empty():
            op, v = self.commands.get()
            if op == "policy121":
                self.modeChange(v)
            if op == "ack121":
                for k, r in self.active.items():
                    if r["id"] == v and not r["ack"]:
                        r["ack"] = True
                        self.emit(r, "ack", t)
                        self.save(k, r)
        self.guard_request = permissions.take_request(
            self.home / "request121.json", self.mode, t, time.time()
        )
        self.prepared = s
        for finding in (s.get("diagnosis") or {}).get("findings", []):
            k = finding.get("key")
            r = self.active.get(k, {})
            requested = (
                self.guard_request and self.guard_request == r.get("id")
                and k == r.get("kind") and r.get("state") == "open" and r.get("level") == "red"
            )
            if (
                (self.auto or requested) and finding.get("level") == "red"
                and self.eligible(s, k) and not r.get("used")
            ):
                return True
        return self.holding()

    def policy_confirmed(self, stamp):
        """Require both admission channels to reflect this sample before recording held."""
        for name in ("dispatch-health.json", "admission.json"):
            try:
                data = json.loads(permissions.private_bytes(self.home / name, 65536))
                if data.get("ts") != stamp or data.get("backgroundHold") is not True:
                    return False
            except (OSError, ValueError, AttributeError, RecursionError):
                return False
        return True

    def run(self, s):
        if self.prepared is not s:
            self.preview(s)
        self.prepared = None
        t = s["ts"]
        diag = s["diagnosis"]
        b = s.get("power") or {}
        valid = battery_level(t, b) is not None
        unknown = set()
        if not valid:
            unknown.update(["power", "battery", "mismatch"])
        if b.get("net") is None:
            unknown.add("power")
        if s.get("thermal") in ("Unknown", None):
            unknown.add("thermal")
        if s.get("pressure") in ("Unknown", None):
            unknown.add("memory")
        for resource in ("cpu", "gpu"):
            if not resource124(s, resource):
                unknown.add(resource)
        if storage_pair(s.get("local"))[1] is None:
            unknown.add("disk")
        if s.get("processScanValid") is False:
            unknown.add("runtime")
        wifi = wifi_observation(s)
        if not wifi:
            unknown.add("wifi")
        if s.get("clients") is None:
            unknown.update(["wait", "overlap", "runtime"])
        h = s.get("sentinel86") or {}
        if h.get("error") or (h.get("issues") and not h.get("initialReview")):
            diag["findings"].append(
                dict(
                    key="integrity",
                    title="Integrity requires review",
                    why="Evidence incomplete or a baseline changed. Intent unknown.",
                    action="Compare the record with a trusted copy before use.",
                    page="downloads",
                    level="red",
                )
            )
        for key, m in [("deep10", "deep95"), ("mirror", "mirror")]:
            x = s.get("downloads85", {}).get(m)
            if not x or not x.get("complete") and t - (x.get("ts") or 0) > 120:
                unknown.add(key)
            elif not x.get("complete") and (x.get("stopped") or x.get("mismatch")):
                diag["findings"].append(
                    dict(
                        key=key,
                        title=("DeepSeek" if m == "deep95" else "GLM") + " · Review transfer",
                        why="Worker stopped or manifest conflict.",
                        action="Verify destination and retained bytes before restarting.",
                        page="downloads",
                        level="red" if x.get("mismatch") else "amber",
                    )
                )

        # Keep external observations scoped to their own source. No raw device
        # names, job names or paths are retained in the ledger or agent feed.
        def record(key, kind, title, why, action, page, level="amber"):
            diag["findings"].append(
                dict(key=key, title=title, why=why, action=action, page=page, level=level)
            )

        sensors = {}
        for d in (s.get("field10") or {}).get("devices", []):
            if not d.get("uid"):
                continue
            key = "device" + str(d["uid"])
            if key in sensors:
                unknown.add(key)
            sensors[key] = sensor_stamp(t, d)
            if sensors[key] is None:
                record(
                    key,
                    "sensor",
                    "External sensor requires review",
                    "Check device identity, freshness and limits.",
                    "Inspect the sensor before issuing a command.",
                    "iot",
                )
        for job in s.get("queue", []):
            if job.get("state") == "Error":
                record(
                    "queue-" + str(job["id"]),
                    "downloads",
                    "Queue job failed",
                    "A managed task reported an error.",
                    "Inspect the retained data and destination.",
                    "queue",
                )
        if (s.get("security") or {}).get("error"):
            record(
                "security",
                "security",
                "Policy status unavailable",
                "Supervision could not be verified.",
                "Review the local launch policy.",
                "priorities",
            )
        if any(row[3] for row in (s.get("security") or {}).get("rules", []) if len(row) > 3):
            record(
                "policy",
                "security",
                "Running process matches a supervised path",
                "A path matched a rule. Identity and intent require review.",
                "Inspect its identity and active work before intervening.",
                "priorities",
            )
        for key in self.active:
            if key.startswith("device") and key not in sensors:
                unknown.add(key)
            if key.startswith("queue-") and not any(
                key == "queue-" + str(j["id"]) for j in s.get("queue", [])
            ):
                unknown.add(key)
        fs = {f["key"]: f for f in diag["findings"] if f["level"] in ("red", "amber", "violet")}
        for key in ("cpu", "gpu"):
            f = fs.get(key)
            if f and not contention124(s, key, f["level"] == "red"):
                fs.pop(key)
        for k in set(self.active) | set(fs):
            f = fs.get(k)
            r = self.active.get(k)
            if not r and not f:
                continue
            source = None
            stamp = t
            if k in ("power", "battery", "mismatch"):
                stamp = b.get("stamp")
                source = str(b.get("ac"))
            elif k == "wifi" and wifi:
                source, stamp, _ = wifi
            elif k == "integrity" and not f:
                check = h.get("recheck86") or {}
                stamp = check.get("at")
                source = h.get("pin")
                if (
                    h.get("off") or h.get("initialReview") or h.get("issues") != 0
                    or h.get("state") == "Deferred" or not source
                    or not permissions.number(stamp) or not 0 <= t - stamp <= 300
                    or not (check.get("clean") or check.get("noticeClean"))
                ):
                    unknown.add(k)
            elif k in sensors:
                stamp = sensors[k]
            elif k == "runtime" and not f:
                source = runtime_recovery(s)
                if not source:
                    unknown.add(k)
            if k in unknown:
                if not r:
                    continue
                state = "unknown"
                r.pop("clear", None)
            elif f:
                state = "open"
                if not r:
                    r = self.active[k] = dict(
                        id=uuid.uuid4().hex,
                        kind=k
                        if k in ALLOWED
                        else "downloads"
                        if k in ("mirror", "deep10") or k.startswith("queue-")
                        else "sensor"
                        if k.startswith("device")
                        else "security"
                        if k == "policy"
                        else "system",
                        start=t,
                        level=f["level"],
                        ack=False,
                    )
                r.pop("clear", None)
                r["last"] = t
            else:
                # Recovery must be witnessed by the same source twice. A cached poll
                # cannot count as a second observation, even after a process restart.
                first = r.get("clear")
                window = 15 if k == "runtime" else 120
                if (
                    first is None
                    or r.get("source") != source
                    or stamp < first
                    or stamp - first > window
                ):
                    r["clear"] = stamp
                    r["source"] = source
                state = "closed" if stamp > r["clear"] else "recovering"
            transition = state != r.get("state") or bool(f and f["level"] != r["level"])
            if transition:
                self.advice.pop(r["id"], None)
                if f and state == "open":
                    if r["level"] != f["level"]:
                        r["ack"] = False
                    r["level"] = f["level"]
                r.update(state=state, at=t)
                self.emit(r, "changed" if state == "open" and r.get("seen") else state, t)
                r["seen"] = True
                if state == "closed":
                    self.active.pop(k)
                    self.advice.pop(r["id"], None)
                    self.db.execute("delete from episodes121 where k=?", (k,))
                    continue
            if transition or t - self.last >= 10:
                self.save(k, r)
        confirmed = "responseHold122" not in s or (
            s["responseHold122"] is True and s.get("holdApplied122") is True
        )
        if self.auto and confirmed:
            for k, r in self.active.items():
                if (
                    r["state"] == "open"
                    and r["level"] == "red"
                    and not r.get("used")
                    and self.eligible(s, k)
                ):
                    self.autoUntil = time.monotonic() + permissions.HOLD_SECONDS
                    self.autoCount += 1
                    self.autoLast = t
                    self.db.execute(
                        "insert or replace into response122 values(1,?,?)", (self.autoCount, t)
                    )
                    r["used"] = True
                    self.emit(r, "held", t)
                    self.save(k, r)
        requested, self.guard_request = self.guard_request, None
        if requested and confirmed:
            for k, r in self.active.items():
                if (
                    requested == r["id"]
                    and k == r["kind"]
                    and k in permissions.HOLD_KINDS
                    and r["state"] == "open"
                    and r["level"] == "red"
                    and not r.get("used")
                    and self.eligible(s, k)
                ):
                    self.hold = time.monotonic() + permissions.HOLD_SECONDS
                    r["used"] = True
                    self.emit(r, "held", t)
                    self.save(k, r)
        while not self.replies.empty():
            generation, sent, result = self.replies.get()
            if (
                self.direct
                and generation == self.adviceGeneration
                and any(advisory.same_incident(sent, c) for c in self.active.values())
            ):
                self.advice[sent["id"]] = result
        now = time.monotonic()
        target = next(
            (
                r
                for r in self.active.values()
                if r["state"] == "open" and r["level"] == "red" and r["id"] not in self.advice
            ),
            None,
        )
        if self.testUntil and now >= self.testUntil:
            self.ai.defer("expired", "test")
            self.testUntil = 0
        if self.testUntil:
            target = dict(id="test", kind="system", level="amber", state="open", at=t)
        if (
            self.direct
            and target
            and not self.busy
            and 0 <= time.time() - t < permissions.FRESH_SECONDS
            and not ai122.blocked(s, self.nextAsk - now)
        ):
            self.busy = True
            self.nextAsk = now + advisory.REQUEST_INTERVAL
            try:
                threading.Thread(
                    target=self.ask,
                    args=(
                        target.copy(),
                        s["continuity"]["budget"] <= advisory.RESIDENT_BUDGET,
                        self.adviceGeneration,
                    ),
                    daemon=True,
                ).start()
            except RuntimeError:
                self.busy = False
                self.ai.defer("unavailable")
        a = self.ai.sample(
            s,
            self.direct,
            bool(target),
            busy=self.busy,
            cooldown=max(0, self.nextAsk - now),
            testing=bool(self.testUntil),
        )
        self.status = a["status"]
        a["pendingTest"] = bool(self.testUntil)
        if self.mode == "off":
            if self.changed:
                for n in ("snapshot121.json", "events121.json"):
                    (self.home / n).unlink(missing_ok=True)
        elif self.changed or t - self.last >= 10:
            live = [event(r, False) for r in self.active.values()]
            atomic(
                self.home / "snapshot121.json",
                dict(
                    at=t,
                    seq=self.seq,
                    epoch=self.epoch,
                    mode=self.mode,
                    active=live,
                    metrics={
                        k: v
                        for k, v in (s.get("stats121") or {}).get("metrics", {}).items()
                        if __import__("stats121").valid(k, v)
                    },
                ),
            )
            if self.changed:
                atomic(
                    self.home / "events121.json",
                    dict(seq=self.seq, epoch=self.epoch, events=self.recent(128, self.floor)),
                )
        if self.changed or t - self.last >= 10:
            self.last = t
            if self.login is not None:
                try:
                    atomic(
                        self.home / "assistance122.json",
                        dict(
                            ts=t,
                            login=self.login,
                            direct=self.direct,
                            auto=self.auto,
                            mode=self.mode,
                            health=a["health"],
                            busy=self.busy,
                            storage=a["storage"],
                            attempts=a["attempts"],
                        ),
                    )
                except OSError:
                    pass
        self.changed = False
        self.db.commit()
        return dict(
            ai=a,
            preflight=self.preflight.get(self.home),
            auto=self.auto,
            autoCount=self.autoCount,
            autoLast=self.autoLast,
            status=self.status,
            mode=self.mode,
            direct=self.direct,
            active=self.active,
            events=self.recent(24),
            hold=max(0, math.ceil(max(self.hold, self.autoUntil) - time.monotonic())),
            guardHold=max(0, math.ceil(self.hold - time.monotonic())),
            autoHold=max(0, math.ceil(self.autoUntil - time.monotonic())),
            policyPending=bool(s.get("responseHold122") and not confirmed),
            advice=self.advice.copy(),
        )

    def holding(self):
        return max(self.autoUntil, self.hold) > time.monotonic()

    def save(self, k, r):
        self.db.execute("insert or replace into episodes121 values(?,?)", (k, json.dumps(r)))

    def ask(self, r, resident, generation):
        def current():
            return (
                self.direct
                and generation == self.adviceGeneration
                and (
                    r["id"] == "test"
                    and time.monotonic() < self.testUntil
                    or any(advisory.same_incident(r, c) for c in self.active.copy().values())
                )
            )

        kind = "test" if r["id"] == "test" else r["kind"]
        start = time.monotonic()
        try:
            import inference121

            if not current():
                return
            if resident and not inference121._peer(
                inference121.default_config()["port"], resident=True
            ):
                self.ai.defer("resident", kind)
                if kind == "test":
                    self.nextAsk = time.monotonic() + 30
                return
            if self.login == "1" and not resident and self.direct and not inference121._peer(11439):
                import startup122

                if not startup122.ensure():
                    self.ai.defer("unavailable", kind)
                    return
            if not current():
                return
            if kind == "test":
                self.testUntil = 0
            result = inference121.advise(
                {k: r[k] for k in ("id", "kind", "level", "state", "at")}, resident=resident
            )
            self.ai.record(result, start, kind)
            if current():
                self.replies.put((generation, r, result))
        except (ValueError, OSError, subprocess.SubprocessError):
            self.ai.defer("unavailable", kind)
        finally:
            self.busy = False
