"""Redacted transfer outcomes pending a commit in the private connection history."""

import json
import os
import re
import stat
import tempfile
import threading
import time

from .operations import LIFETIME, labels, require_history
from .transfer_ledger import RESULTS, SOURCES, number

LIMIT = 1024
MAX_BYTES = LIMIT * 256


def _record(row, now):
    """Use the same closed vocabulary for producer input and disk replay."""
    if not isinstance(row, dict):
        return None
    key, source, reason, ts = (row.get(k) for k in ("id", "source", "state", "ts"))
    if (not isinstance(key, str) or not re.fullmatch("[a-f0-9]{32}", key) or
            source not in SOURCES or reason not in RESULTS or not number(ts) or ts > now):
        return None
    start, size, total = (row.get(k) for k in ("start", "bytes", "total"))
    tool, verb = labels(row)
    return dict(id=key, source=source, state=reason, ts=int(ts), tool=tool, verb=verb,
                start=int(start) if number(start) and 0 < start <= ts else None,
                bytes=size if type(size) is int and number(size) else None,
                total=total if type(total) is int and number(total) else None)


def _load(path, now):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1 or
                st.st_mode & 0o077 or st.st_size > MAX_BYTES):
            raise PermissionError()
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Oversized receipt spool")
    try:
        rows = json.loads(data)
    except RecursionError as exc:
        raise ValueError("Malformed receipt spool") from exc
    if not isinstance(rows, list) or len(rows) > LIMIT:
        raise ValueError("Invalid receipt count")
    result = {}
    for row in rows:
        clean = _record(row, now)
        if not clean or clean != row or clean["id"] in result:
            raise ValueError("Invalid pending receipt")
        if now - clean["ts"] <= LIFETIME:
            result[clean["id"]] = clean
    return result


class ReceiptDelivery:
    """At most one writer token. Only the history worker touches disk."""

    def __init__(self, root):
        self.path = root / "pending-receipts.json"
        self.lock = threading.Lock()
        self.pending = {}
        self.acknowledged = {}
        self.replay = os.path.lexists(self.path)
        self.retry_ids = set()
        self.claimed = False
        self.retry_at = self.attempts = 0
        self.recovered = self.overflows = self.errors = 0
        self.saved = {}

    def view(self):
        with self.lock:
            return dict(pending=len(self.pending), recovered=self.recovered,
                        errors=self.errors, overflows=self.overflows)

    def offer(self, rows, now):
        with self.lock:
            for row in rows[:512]:
                key = row.get("id") if isinstance(row, dict) else None
                if not isinstance(key, str) or key in self.acknowledged or key in self.pending:
                    continue
                clean = _record(row, now)
                if clean and now - clean["ts"] <= LIFETIME:
                    if len(self.pending) >= LIMIT:
                        self.overflows += 1
                    else:
                        self.pending[key] = clean

    def claim(self):
        with self.lock:
            if self.claimed or not (self.pending or self.replay) or time.monotonic() < self.retry_at:
                return False
            self.claimed = True
            return True

    def defer(self, *, failed=False):
        with self.lock:
            if not self.claimed:
                return
            self.claimed = False
            self.retry_ids.update(self.pending)
            self.attempts += 1
            if failed:
                self.errors += 1
                self.retry_at = time.monotonic() + min(30, .5 * 2**min(6, self.attempts - 1))

    def prepare(self, consent):
        """Persist the snapshot before opening SQLite. New arrivals stay pending."""
        now = int(time.time())
        if self.replay:
            saved = _load(self.path, now)
            with self.lock:
                merged = saved | self.pending
                self.overflows += max(0, len(merged) - LIMIT)
                self.pending = dict(list(merged.items())[:LIMIT])
                self.retry_ids.update(saved)
                self.replay = False
        with self.lock:
            self.pending = {key: row for key, row in self.pending.items() if now - row["ts"] <= LIFETIME}
            self.retry_ids.intersection_update(self.pending)
            batch = self.pending.copy()
        if batch != self.saved:
            temp = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", dir=self.path.parent, delete=False) as stream:
                    temp = stream.name
                    json.dump(list(batch.values()), stream, separators=(",", ":"))
                    stream.flush()
                    os.fsync(stream.fileno())
                if require_history(self.path.parent) != consent:
                    raise PermissionError()
                os.replace(temp, self.path)
                temp = None
                self.saved = batch
            finally:
                if temp:
                    os.unlink(temp)
        return batch

    def finish(self):
        # A new arrival during database backoff must survive a clean restart.
        if self.pending and self.pending != self.saved:
            try:
                self.prepare(require_history(self.path.parent))
            except (ValueError, OSError):
                with self.lock:
                    self.errors += 1

    def committed(self, batch):
        """An interrupted unlink is safe. The database has a unique receipt key."""
        with self.lock:
            for key in batch:
                self.pending.pop(key, None)
                self.acknowledged[key] = None
            while len(self.acknowledged) > LIMIT:
                self.acknowledged.pop(next(iter(self.acknowledged)))
            self.recovered += len(self.retry_ids.intersection(batch))
            self.retry_ids.clear()
            self.claimed = False
            self.retry_at = self.attempts = 0
            self.saved = {}
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            with self.lock:
                self.errors += 1
