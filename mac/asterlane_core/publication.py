"""Local dashboard output. Socket rows exist only in the transient UI message."""

import json
import os
import secrets
import threading
import time
from collections import Counter


class HistoryTransport:
    """Only immutable plot rows use deltas. Never defer live events or commands."""

    def __init__(self):
        self.epoch = secrets.token_hex(8)
        self.revision = 0
        self.base = {}
        self.sent = None
        self.window = None
        self.reset = threading.Event()

    def encode(self, frame):
        rows, meta = frame.get("history"), frame.get("history130")
        if not isinstance(meta, dict) or meta.get("status") != "ready" or not rows:
            self.reset.set()
            return
        key = frame["range"]
        full = self.reset.is_set() or key != self.window or meta["asOf"] < (self.sent or 0)
        changed = full or meta["asOf"] != self.sent
        patch = dict(epoch=self.epoch, base=self.revision, size=len(rows))
        if changed:
            if full:
                self.reset.clear()
                self.base = {}
                patch["full"] = True
            current = {t: (p, meta["points"][t]) for t, p in rows}
            patch["remove"] = sorted(self.base.keys() - current.keys())
            patch["rows"] = [[t, *v] for t, v in current.items() if self.base.get(t) != v]
            self.base, self.sent, self.window = current, meta["asOf"], key
            self.revision += 1
            # Column names appear once, never once per metric per snapshot.
            summary = {k: v for k, v in meta.items() if k not in ("metrics", "points")}
            columns = ("min", "minAt", "max", "maxAt", "count", "mean", "gaps", "seconds", "first", "last")
            summary["columns"] = columns
            summary["metrics"] = {k: [stats[c] for c in columns] for k, stats in meta["metrics"].items()}
            frame["history130"] = summary
        else:
            del frame["history130"]
        del frame["history"]
        patch["seq"] = self.revision
        frame["historyWire"] = patch


class Publisher:
    def __init__(self, write_health, clock=time.monotonic):
        self.write_health = write_health
        self.clock = clock
        self.next_report = 0
        self.wire = HistoryTransport() if os.getenv("ASTERLANE_HISTORY_WIRE") == "1" else None

    def reset_history(self):
        if self.wire:
            self.wire.reset.set()

    def report(self, snapshot, errors):
        now = self.clock()
        if now < self.next_report:
            return
        self.next_report = now + 15
        try:
            c = snapshot["calibration124"]
            if c["ts"] != snapshot["ts"]:
                raise ValueError("stale calibration")
            self.write_health(
                {
                    "ts": snapshot["ts"],
                    "profile": c["profile"],
                    "costMs": c["costMs"],
                    "persisted": c.get("persisted"),
                    "devices": Counter(r["group"] for r in c.get("devices", [])),
                    "resources": {
                        k: [x["state"], x["count"], x["confidence"]]
                        for k, x in c["resources"].items()
                    },
                }
            )
        except (AttributeError, KeyError, OSError, TypeError, ValueError, OverflowError):
            errors.append("Calibration readback")

    def frame(self, snapshot, sockets, start):
        snapshot["cost"] = round((self.clock() - start) * 1000)
        if snapshot.get("review"):
            snapshot["review"]["cost"]["ms"] = snapshot["cost"]
        frame = dict(snapshot, sockets125=sockets)
        if self.wire:
            try:
                self.wire.encode(frame)
            except (AttributeError, KeyError, TypeError, ValueError, IndexError):
                self.reset_history()
                frame = dict(snapshot, sockets125=sockets)
        return json.dumps(frame, separators=(",", ":"))
