"""Incident event contract shared by local writers and opt-in agent readers.

Only fixed categories, lifecycle state, a random episode identifier and time
cross this boundary. Sequence numbers belong to SQLite, never to the producer.
"""

import json
import re

ALLOWED = frozenset(
    [
        "memory",
        "cpu",
        "gpu",
        "power",
        "thermal",
        "battery",
        "disk",
        "scheduler",
        "continuity",
        "network",
        "security",
        "integrity",
        "downloads",
        "wait",
        "runtime",
        "sensor",
        "wifi",
        "route",
        "mismatch",
        "overlap",
        "slow",
    ]
)
STATES = frozenset(("open", "changed", "closed", "unknown", "ack", "held", "recovering"))
FIELDS = ("id", "kind", "level", "state", "at")
MAX_ROWS = 1000


def event(row, sequenced=True):
    """Project an event onto the existing wire format, even during replay."""
    if not (
        isinstance(row, dict)
        and isinstance(row.get("id"), str)
        and re.fullmatch("[0-9a-f]{1,128}", row["id"])
        and isinstance(row.get("kind"), str)
        and (row["kind"] in ALLOWED or row["kind"] == "system")
        and row.get("level") in ("red", "amber", "violet")
        and isinstance(row.get("state"), str)
        and row["state"] in STATES
        and type(row.get("at")) in (int, float)
        and 0 <= row["at"] < 1e20
    ):
        raise ValueError("Invalid local event data")
    result = {k: row[k] for k in FIELDS}
    if sequenced:
        if type(row.get("seq")) is not int or not 0 < row["seq"] < 2**63:
            raise ValueError("Invalid local event sequence")
        result["seq"] = row["seq"]
    return result


class EventLog:
    """The caller owns transaction boundaries and episode persistence."""

    def __init__(self, db):
        self.db = db
        db.execute(
            "CREATE TABLE IF NOT EXISTS events121(seq INTEGER PRIMARY KEY AUTOINCREMENT,data TEXT)"
        )

    def latest(self):
        return self.db.execute("SELECT coalesce(max(seq),0) FROM events121").fetchone()[0]

    def append(self, row, state, stamp):
        try:
            item = event(dict(row, state=state, at=stamp), False)
        except (ValueError, TypeError):
            return self.latest()
        seq = self.db.execute(
            "INSERT INTO events121(data) VALUES(?)", (json.dumps(item),)
        ).lastrowid
        self.db.execute("DELETE FROM events121 WHERE seq<=?", (seq - MAX_ROWS,))
        return seq

    def recent(self, limit, floor=0):
        if type(limit) is not int or limit <= 0 or type(floor) is not int or not 0 <= floor < 2**63:
            return []
        rows = self.db.execute(
            "SELECT seq,substr(data,1,4097) FROM events121 WHERE seq>? ORDER BY seq DESC LIMIT ?",
            (floor, min(limit, MAX_ROWS)),
        )
        out = []
        for seq, raw in rows:
            try:
                if not isinstance(raw, str) or len(raw) > 4096:
                    continue
                data = json.loads(raw)
                if isinstance(data, dict):
                    data["seq"] = seq
                    out.append(event(data))
            except (ValueError, TypeError, RecursionError):
                # Leave the original row intact. The reader can see a sequence gap.
                continue
        out.reverse()
        return out
