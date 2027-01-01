"""Metadata-only integration with the optional local batch runner."""

import math
import time
from threading import Lock

import wave_ledger


class WaveMonitor:
    def __init__(self, root):
        self.root = root
        self.lock = Lock()
        self.read_at = 0
        self.visible = {}
        self.feedback = ""
        self.until = 0

    def sample(self):
        # Never open inputs or read result chunks on the telemetry path.
        try:
            rows = wave_ledger.snapshot(self.root, limit=40)
            visible = {row["job"]: row["revision"] for row in rows}
            available = len(visible) == len(rows)
        except Exception:
            rows, visible, available = [], {}, False
        with self.lock:
            self.read_at = time.monotonic()
            self.visible = visible if available else {}
            feedback = self.feedback if self.read_at < self.until else ""
        return dict(available=available, jobs=rows, feedback=feedback)

    def control(self, command):
        job, action = command.get("value"), command.get("action")
        revision = command.get("revision")
        try:
            age = time.time() - float(command["observed"])
            with self.lock:
                if not (math.isfinite(age) and 0 <= age <= 15
                        and time.monotonic() - self.read_at <= 15
                        and action in ("pause", "resume", "stop")
                        and revision and self.visible.get(job) == revision):
                    raise ValueError("stale")
                del self.visible[job]
            row = wave_ledger.Ledger(self.root).control(job, action, revision=revision)
            message = f"Batch {job[:10]} · {row['state']}"
        except Exception:
            message = "Batch unchanged · check the latest state and try again"
        with self.lock:
            self.feedback = message
            self.until = time.monotonic() + 12
        return message
