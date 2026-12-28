"""Private callback outbox. Only the history writer performs filesystem I/O."""

import ipaddress
import json
import os
import re
import secrets
import stat
import tempfile
import threading
import time

from .operations import LIFETIME, labels, require_history
from .transfer_origin import KINDS, TOOLS

DIRECT_SOURCES = ("Managed HTTPS", "Local inference", "Paired device", "Home Assistant")
LIMIT = 2048
MAX_BYTES = 2 * 1024 * 1024
TOKEN = re.compile("[0-9a-f]{32}")
KEY = re.compile(r"[0-9a-f]{32}:[1-9][0-9]{0,18}|(?:operation|curl):[0-9a-f]{32}")
REASONS = {
    "attempt": ("Client attempt",),
    "connect": ("Client connected", "Broker accepted TCP"),
    "close": ("Client closed", "Broker closed"),
    "failed": ("Connection failed",),
    "residual": ("Process counters advanced without a visible socket",
                 "Process counters advanced while visible sockets were idle"),
}


def _number(n):
    return type(n) is int and 0 <= n < 2**53


def _clean(item, now):
    """Revalidate the same closed vocabulary on admission and after restart."""
    row = {k: v for k, v in item.items() if v is not None}
    kind, ts = row["kind"], row["ts"]
    if not _number(ts) or not now - LIFETIME <= ts <= now + 2:
        raise ValueError()
    first = row.get("first", ts)
    if not _number(first) or first > ts:
        raise ValueError()
    allowed = {"kind", "ts", "first", "reason"}
    if kind == "gap":
        if not re.fullmatch(r"\d{1,19} transport events lost · sequence \d{1,19} to \d{1,19}", row["reason"]):
            raise ValueError()
    elif kind == "connect" and row.get("source") == "CLI":
        fields = {"kind", "ts", "first", "app", "source", "reason", "parent", "flow_id",
                  "proto", "local", "port", "peer", "remote"}
        if (row.keys() != fields or first != ts or row["proto"] != "TCP" or row["app"] != "curl"
                or row["reason"] != "curl reported peer" or not TOKEN.fullmatch(row["flow_id"])
                or row["parent"] != row["flow_id"]):
            raise ValueError()
        for field in ("port", "remote"):
            if not _number(row[field]) or not 0 < row[field] <= 65535:
                raise ValueError()
        local, peer = row["local"], row["peer"]
        a, b = ipaddress.ip_address(local), ipaddress.ip_address(peer)
        if (a.version != b.version or a.is_unspecified or b.is_unspecified or str(a) != local
                or str(b) != peer or "%" in local or "%" in peer):
            raise ValueError()
        return row
    elif kind == "operation":
        allowed.update(("source", "parent", "tool", "flow_id"))
        if (not TOKEN.fullmatch(row["flow_id"]) or "reason" in row
                or not labels(dict(row, verb=row["parent"]))[0]):
            raise ValueError()
    else:
        allowed.update(("source", "app", "pid", "birth"))
        if row.get("reason") is not None and row["reason"] not in REASONS[kind]:
            raise ValueError()
        if "pid" in row and not _number(row["pid"]):
            raise ValueError()
        if "birth" in row and not re.fullmatch("[1-9][0-9]{0,20}", row["birth"]):
            raise ValueError()
        if kind == "residual":
            allowed.update(("deltaRx", "deltaTx", "tool"))
            if (row.get("source", "App") not in KINDS or row.get("tool", "Other") not in TOOLS
                    or row["app"] not in TOOLS or not all(_number(row[k]) for k in ("deltaRx", "deltaTx"))):
                raise ValueError()
        else:
            allowed.update(("parent", "flow_id", "proto", "local", "peer", "port", "remote"))
            if (kind not in REASONS or row.get("app", "Asterlane") != "Asterlane"
                    or row.get("source") not in (None, *DIRECT_SOURCES)
                    or row.get("proto", "TCP") != "TCP"):
                raise ValueError()
            if "parent" in row and (row["source"] != "Managed HTTPS" or not TOKEN.fullmatch(row["parent"])):
                raise ValueError()
            if "flow_id" in row and not TOKEN.fullmatch(row["flow_id"]):
                raise ValueError()
            for key in ("local", "peer"):
                if key in row and ("%" in row[key] or str(ipaddress.ip_address(row[key])) != row[key]):
                    raise ValueError()
            for key in ("port", "remote"):
                if key in row and (not _number(row[key]) or not 0 < row[key] <= 65535):
                    raise ValueError()
            if kind in ("close", "failed"):
                allowed.update(("rx", "tx"))
                if not all(_number(row.get(k, 0)) for k in ("rx", "tx")):
                    raise ValueError()
    if row.keys() - allowed:
        raise ValueError()
    return row


def _stable(row):
    if row["kind"] == "operation":
        return "operation:" + row["flow_id"]
    if row["kind"] == "connect" and row.get("source") == "CLI":
        return "curl:" + row["flow_id"]


def _load(path, consent, now):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1
                or st.st_mode & 0o077 or st.st_size > MAX_BYTES):
            raise PermissionError()
        data = stream.read(MAX_BYTES + 1)
    try:
        document = json.loads(data)
        rows = document["rows"]
        if (len(data)>MAX_BYTES or document["grant"] != list(consent)
                or not isinstance(rows, list) or len(rows) > LIMIT + 2):
            raise ValueError()
        saved = {}
        for key, item in rows:
            if not KEY.fullmatch(key) or key in saved:
                raise ValueError()
            if _number(item["ts"]) and now - item["ts"] > LIFETIME:
                continue
            row = _clean(item, now)
            stable = _stable(row)
            if (stable or key.startswith(("operation:", "curl:"))) and key != stable:
                raise ValueError()
            saved[key] = row
        return saved
    except (KeyError, AttributeError, RecursionError, TypeError) as exc:
        raise ValueError("Invalid callback outbox") from exc


def _save(path, consent, batch):
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
            tmp = stream.name
            json.dump(dict(grant=consent, rows=list(batch.items())), stream, separators=(",", ":"))
            stream.flush()
            if os.fstat(stream.fileno()).st_size > MAX_BYTES or require_history(path.parent) != consent:
                raise PermissionError()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp:
            os.unlink(tmp)


class TransportDelivery:
    def __init__(self, root):
        self.path = root / "pending-transport.json"
        self.lock = threading.Lock()
        self.epoch = secrets.token_hex(16)
        self.serial = self.seen_drops = self.errors = self.overflows = 0
        self.committed = self.recovered = self.attempts = self.retry_at = 0
        self.last_commit = None
        try:
            self.grant = require_history(root)
        except OSError:
            self.grant = None
        self.replay = os.path.lexists(self.path)
        self.claimed = self.sealed = False
        self.pending, self.saved, self.retry = {}, {}, set()
        self.acknowledged = {}
        self.loss = None

    def view(self):
        with self.lock:
            oldest = min((r["ts"] for r in self.pending.values()), default=None)
            return dict(pending=len(self.pending) + int(self.loss is not None), durable=len(self.saved),
                        recovered=self.recovered, errors=self.errors, overflows=self.overflows,
                        committed=self.committed, lastCommit=self.last_commit, oldestPending=oldest)

    def _lose(self, now, count):
        if not self.loss:
            self.loss = [self.serial + 1, now, 0]
        self.loss[2] += count
        self.overflows += count
        self.serial += count

    def offer(self, batch, dropped):
        now = int(time.time())
        with self.lock:
            if self.sealed:
                return False
            for item in batch:
                try:
                    row = _clean(item, now)
                except (ValueError, TypeError, AttributeError, KeyError):
                    self._lose(now, 1)
                    continue
                # The command ledger is re-read on refresh. Only write each exact
                # start or endpoint once per writer, including under backpressure.
                stable = _stable(row)
                if stable and (stable in self.pending or stable in self.acknowledged):
                    if self.pending.get(stable, self.acknowledged.get(stable)) != row:
                        self.errors += 1
                    continue
                if len(self.pending) >= LIMIT:
                    self._lose(now, 1)
                    continue
                self.serial += 1
                self.pending[stable or f"{self.epoch}:{self.serial}"] = row
            if _number(dropped) and dropped > self.seen_drops:
                self._lose(now, dropped - self.seen_drops)
                self.seen_drops = dropped
        return True

    def claim(self):
        with self.lock:
            if (self.claimed or not (self.pending or self.loss or self.replay)
                    or time.monotonic() < self.retry_at):
                return False
            self.claimed = True
            return True

    def defer(self, failed=False):
        with self.lock:
            self.claimed = False
            self.retry.update(self.pending)
            if failed:
                self.errors += 1
                self.attempts += 1
                self.retry_at = time.monotonic() + min(30, .5*2**min(6, self.attempts - 1))

    def prepare(self, consent):
        now = int(time.time())
        if self.grant != consent:
            raise PermissionError()
        if self.replay:
            saved = _load(self.path, consent, now)
            with self.lock:
                incoming = self.pending
                self.pending = saved.copy()
                self.retry.update(saved)
                for key, row in incoming.items():
                    if key in saved:
                        if saved[key] != row:
                            self.errors += 1
                    elif len(self.pending) < LIMIT:
                        self.pending[key] = row
                    else:
                        self._lose(now, 1)
                self.saved = saved
                self.replay = False
        with self.lock:
            if self.loss and len(self.pending) < LIMIT + 2:
                start, first, n = self.loss
                self.pending[f"{self.epoch}:{start}"] = dict(kind="gap", ts=now, first=first,
                    reason=f"{n} transport events lost · sequence {start} to {self.serial}")
                self.loss = None
            batch = self.pending.copy()
        if batch and batch != self.saved:
            _save(self.path, consent, batch)
            with self.lock:
                self.saved = batch
        return batch

    def ack(self, batch, added, conflicts):
        with self.lock:
            for key, row in batch.items():
                self.pending.pop(key, None)
                if not conflicts and _stable(row):
                    self.acknowledged[key] = row
            while len(self.acknowledged) > LIMIT:
                self.acknowledged.pop(next(iter(self.acknowledged)))
            self.recovered += len(self.retry.intersection(batch))
            self.retry.difference_update(batch)
            self.errors += conflicts
            self.committed += added
            if added:
                self.last_commit = int(time.time())
            self.claimed = False
            self.saved = {}
            self.attempts = self.retry_at = 0
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            with self.lock:
                self.errors += 1

    def seal(self):
        with self.lock:
            self.sealed = True

    def finish(self):
        if self.pending or self.loss or self.replay:
            try:
                self.prepare(require_history(self.path.parent))
            except (ValueError, OSError):
                with self.lock:
                    self.errors += 1
