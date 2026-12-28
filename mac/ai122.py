"""Bounded local inference diagnostics. Only the sampling thread accesses SQLite.

The health worker inspects the listener without opening a model connection.
Request workers submit fixed categories and numeric outcomes only. No response
text, prompts, endpoint details, credentials or process identifiers are stored.
"""

import json
import queue
import sqlite3
import threading
import time

import inference121
from asterlane_core.advisory import blocked

REASONS = {
    "expired": "Test expired while waiting for safe capacity",
    "resident": "Model residency unconfirmed and insufficient headroom to load it",
    "memory": "Waiting for memory headroom",
    "power": "Waiting for fresh external power evidence",
    "clients": "Waiting for client activity to clear",
    "telemetry": "Waiting for current resource measurements",
    "load": "Waiting for lower CPU and GPU activity",
    "protection": "Waiting for resource protections to clear",
    "cooldown": "Waiting for the request interval",
    "busy": "A local request is pending",
    "disabled": "Automatic advice is off",
    "unavailable": "Local server unavailable",
}
RESULTS = {
    "ready": "Response received",
    "invalid": "Check the incident and local model configuration",
    "disabled": "Advice disabled or configuration changed",
    "unavailable": "No usable response from the local server",
}
FIELDS = ("promptTokens", "completionTokens", "totalTokens", "tps")


def event(state, kind, ms=None, reason=""):
    if kind not in inference121.KINDS and kind != "test":
        kind = "system"
    return dict(
        at=int(time.time()),
        state=state,
        kind=kind,
        ms=ms,
        source="test" if kind == "test" else "automatic",
        reason=REASONS.get(reason, RESULTS.get(state, "Request deferred")),
        **dict.fromkeys(FIELDS),
    )


class Tracker:
    def __init__(self, db):
        self.db = db
        self.queue = queue.SimpleQueue()
        self.response = None
        self.health = dict(health="unknown", status="Checking local server", checked=None)
        self.lock = threading.Lock()
        self.working = False
        self.next = 0
        self.generation = 0
        self.check_disabled = False
        self.deferred = ""
        db.execute(
            "CREATE TABLE IF NOT EXISTS ai122(id INTEGER PRIMARY KEY CHECK(id=1),data TEXT NOT NULL)"
        )
        row = db.execute("SELECT data FROM ai122 WHERE id=1").fetchone()
        self.data = dict(
            attempts=0,
            successes=0,
            failures=0,
            deferred=0,
            totalMs=0,
            promptSamples=0,
            completionSamples=0,
            totalSamples=0,
            tpsSamples=0,
            promptTokens=None,
            completionTokens=None,
            totalTokens=None,
            maxCompletionTokens=None,
            sumTps=0,
            maxTps=None,
            lastTps=None,
            lastMs=None,
            lastAttempt=None,
            recent=[],
        )
        self.storage = True
        if row:
            try:
                saved = json.loads(row[0])
                if (
                    not isinstance(saved, dict)
                    or saved.keys() != self.data.keys()
                    or not isinstance(saved["recent"], list)
                ):
                    raise ValueError
                if len(saved["recent"]) > 12:
                    raise ValueError

                def number(value):
                    return type(value) in (int, float) and 0 <= value < 10**20

                for key, initial in self.data.items():
                    if (
                        key != "recent"
                        and not (initial is None and saved[key] is None)
                        and not number(saved[key])
                    ):
                        raise ValueError
                if saved["attempts"] != saved["successes"] + saved["failures"]:
                    raise ValueError
                allowed = set(REASONS.values()) | set(RESULTS.values()) | {"Request deferred"}
                keys = event("ready", "system").keys()
                for item in saved["recent"]:
                    if (
                        not isinstance(item, dict)
                        or item.keys() != keys
                        or item["reason"] not in allowed
                        or item["source"] not in ("test", "automatic")
                        or item["kind"] not in inference121.KINDS | {"test"}
                        or item["state"] not in set(RESULTS) | {"deferred"}
                        or not number(item["at"])
                        or any(
                            item[x] is not None and not number(item[x]) for x in FIELDS + ("ms",)
                        )
                    ):
                        raise ValueError
                self.data = saved
            except (TypeError, ValueError, RecursionError):
                self.storage = False

    def refresh(self):
        with self.lock:
            self.generation += 1
            self.next = 0
            self.check_disabled = True
            self.health = dict(health="unknown", status="Checking local server", checked=None)

    def _check(self, generation, explicit):
        try:
            state, status = inference121.health(check_disabled=explicit)
        except Exception:
            state, status = "unknown", "Local server check unavailable"
        with self.lock:
            if generation == self.generation:
                self.health = dict(health=state, status=status, checked=int(time.time()))
                self.next = time.monotonic() + 60
            self.working = False

    def _snapshot(self, direct):
        with self.lock:
            if not self.working and time.monotonic() >= self.next:
                if direct or self.check_disabled:
                    self.working = True
                    worker = threading.Thread(
                        target=self._check, args=(self.generation, self.check_disabled), daemon=True
                    )
                    self.check_disabled = False
                    try:
                        worker.start()
                    except RuntimeError:
                        self.working = False
                        self.next = time.monotonic() + 60
                        self.health = dict(
                            health="unknown", status="Local server check unavailable", checked=None
                        )
                else:
                    self.health = dict(health="disabled", status="Local advice off", checked=None)
            return dict(self.health, checking=self.working)

    def record(self, result, start, kind="system"):
        state = result.get("state")
        if state not in RESULTS:
            state = "unavailable"
        row = event(state, kind, max(0, round((time.monotonic() - start) * 1000)))
        if state == "ready":
            for key in FIELDS:
                x = result.get(key)
                if key == "tps":
                    if type(x) in (int, float) and 0 < x <= 10**7:
                        row[key] = x
                elif type(x) is int and 0 <= x <= 2 * 10**9:
                    row[key] = x
            # Session only. Persisted lifetime counters stay backward compatible.
            phases = result.get("phases")
            row["phases"] = {
                k: v for k, v in (phases.items() if isinstance(phases, dict) else ())
                if k in ("queueMs", "prefillMs", "decodeMs", "firstTokenMs")
                and type(v) in (int, float) and 0 <= v <= 10**9
            }
        self.queue.put(("", row))

    def defer(self, reason, kind="system"):
        code = reason if reason in REASONS else "telemetry"
        self.queue.put((code, event("deferred", kind, reason=code)))

    def _add(self, row):
        if row["state"] == "ready":
            self.response = dict(at=row["at"], source=row["source"], ms=row["ms"],
                                 phases=row.pop("phases", {}))
        d = self.data
        d["recent"] = [row] + d["recent"][:11]
        if row["state"] == "deferred":
            d["deferred"] += 1
            return
        d["attempts"] += 1
        d["successes" if row["state"] == "ready" else "failures"] += 1
        d["lastAttempt"] = row["at"]
        d["lastMs"] = row["ms"]
        d["lastTps"] = row["tps"]
        d["totalMs"] += row["ms"]
        for key in FIELDS:
            x = row[key]
            if x is None:
                continue
            count = key.removesuffix("Tokens") + "Samples"
            d[count] += 1
            total = "sumTps" if key == "tps" else key
            d[total] = (d[total] or 0) + x
            if key in ("tps", "completionTokens"):
                peak = "maxTps" if key == "tps" else "maxCompletionTokens"
                d[peak] = max(d[peak] or 0, x)

    def sample(self, s, direct, pending, busy=False, cooldown=0, testing=False):
        snapshot = self._snapshot(direct)
        reason = blocked(s, cooldown) if direct and pending and not busy else ""
        if reason == "cooldown" and self.deferred == "resident":
            reason = "resident"
        changed = False
        while True:
            try:
                code, row = self.queue.get_nowait()
            except queue.Empty:
                break
            if code:
                reason = code
            self._add(row)
            changed = True
        if reason and reason != self.deferred and not changed:
            self._add(event("deferred", "test" if testing else "system", reason=reason))
            changed = True
        self.deferred = reason
        d = self.data
        if changed and self.storage:
            try:
                self.db.execute(
                    "INSERT OR REPLACE INTO ai122 VALUES(1,?)",
                    (json.dumps(d, separators=(",", ":")),),
                )
            except sqlite3.Error:
                self.storage = False
        if not self.storage:
            snapshot["status"] += " · Statistics storage unavailable"

        def avg(key, n):
            return round(d[key] / d[n], 2) if d[n] else None

        return dict(
            d,
            **snapshot,
            response=self.response,
            busy=bool(busy),
            storage=self.storage,
            deferredReason=REASONS.get(reason, ""),
            avgMs=avg("totalMs", "attempts"),
            avgTps=avg("sumTps", "tpsSamples"),
            avgCompletionTokens=avg("completionTokens", "completionSamples"),
        )
