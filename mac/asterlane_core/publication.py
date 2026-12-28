"""Local dashboard output. Socket rows exist only in the transient UI message."""

import json
import time
from collections import Counter


class Publisher:
    def __init__(self, write_health, clock=time.monotonic):
        self.write_health = write_health
        self.clock = clock
        self.next_report = 0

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
        return json.dumps(dict(snapshot, sockets125=sockets), separators=(",", ":"))
