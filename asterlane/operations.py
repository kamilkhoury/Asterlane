"""Explicit local providers for download, instrument and inference observations."""

import hashlib
import http.client
import json
import math
import os
import sqlite3
import stat
import time
from itertools import islice
from pathlib import Path

from .integrity import ledger, record


def text(value):
    return "".join(c for c in value[:96] if c.isprintable()) if isinstance(value, str) else ""


def number(value):
    return type(value) in (int, float) and -1e18 < value < 1e18 and math.isfinite(value)


def read_report(path, lifetime=90, *, private=False):
    if not hasattr(os, "O_NOFOLLOW"):
        raise ValueError("No safe report reader on this platform")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as source:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > 262144:
            raise ValueError("Expected a small regular file")
        if private and (
            os.name != "posix"
            or before.st_uid != os.getuid()
            or before.st_nlink != 1
            or before.st_mode & 0o077
        ):
            raise ValueError("Use a private report")
        raw = source.read(262145)
        after = os.fstat(fd)
        if (
            before.st_size != len(raw)
            or after.st_ctime_ns != before.st_ctime_ns
            or after.st_mtime_ns != before.st_mtime_ns
            or not os.path.samestat(before, path.lstat())
        ):
            raise ValueError("Report changed during read")
    if len(raw) > 262144:
        raise ValueError("Oversize report")
    try:
        report = json.loads(raw)
    except RecursionError as exc:
        raise ValueError("Nested report") from exc
    if (
        not isinstance(report, dict)
        or not number(report.get("ts"))
        or not 0 <= time.time() - report["ts"] <= lifetime
    ):
        raise ValueError("Expired report")
    return report


def instruments(path):
    report = read_report(path)
    result = {"ts": report["ts"]}
    for category in ("sensors", "radio"):
        rows = report.get(category, [])
        if not isinstance(rows, list) or len(rows) > 256:
            raise ValueError("Invalid device count")
        result[category] = []
        for item in rows:
            if not isinstance(item, dict) or not number(item.get("value")):
                raise ValueError("Missing measurement")
            result[category].append(
                {
                    "name": text(item.get("name")),
                    "source": text(item.get("source")),
                    "value": item["value"],
                    "unit": text(item.get("unit")),
                }
            )
    return result


def local_model(port, key=None):
    def query(path):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            conn.request("GET", path, headers=authorization(key))
            response = conn.getresponse()
            if path == "/v1/models" and response.status in (401, 403):
                return None
            if response.status != 200:
                raise ValueError("Service unavailable")
            raw = response.read(65537)
            if len(raw) > 65536:
                raise ValueError("Oversize response")
            obj = json.loads(raw)
            if not isinstance(obj, dict):
                raise TypeError("Unrecognized service")
            return obj
        finally:
            conn.close()

    start = time.monotonic()
    health = query("/health")
    if health.get("status") != "ok":
        raise ValueError("Model unavailable")
    inventory = query("/v1/models")
    data = [] if inventory is None else inventory.get("data")
    if not isinstance(data, list):
        raise TypeError("Invalid model inventory")
    return {
        "ts": int(time.time()),
        "restricted": inventory is None,
        "names": [
            text(r["id"].replace(chr(92), "/").split("/")[-1])
            for r in data[:32]
            if isinstance(r, dict) and isinstance(r.get("id"), str)
        ],
        "ms": round((time.monotonic() - start) * 1000, 1),
    }


class Transfers:
    """Observe one selected folder. Never infer completion from an idle size."""

    def __init__(self, root, ledger_path=None):
        if root.is_symlink() or not root.is_dir():
            raise ValueError("Select a directory")
        self.root = root.resolve()
        self.identity = self.root.stat()
        self.ledger_path = None
        if ledger_path is not None:
            state = Path(ledger_path).absolute()
            if state.resolve().is_relative_to(self.root) or self.root.is_relative_to(
                state.resolve()
            ):
                raise ValueError("Keep the ledger separate from observed files")
            with ledger(state):
                self.ledger_path = state
        self.entries = {}
        self.history = {}
        self.previous = None
        self.cursor = {"pending": "", "audit": ""}
        self.partial = {}
        self.failed = set()
        self.turn = 0

    def sample(self):
        if not os.path.samestat(self.identity, self.root.lstat()):
            raise ValueError("Directory changed")
        stamp = time.monotonic()
        delta = stamp - self.previous if self.previous is not None else 0
        self.previous = stamp
        rows = []
        current = {}
        unavailable = set()
        with os.scandir(self.root) as directory:
            items = list(islice(directory, 513))
        for item in items[:512]:
            try:
                info = item.stat(follow_symlinks=False)
            except OSError:
                unavailable.add(item.name)
                rows.append(
                    {
                        "name": text(item.name),
                        "state": "Verification unavailable",
                        "size": None,
                        "updated": None,
                        "rate": None,
                    }
                )
                continue
            if not stat.S_ISREG(info.st_mode):
                continue
            if info.st_nlink != 1 or not hasattr(os, "O_NOFOLLOW"):
                unavailable.add(item.name)
            current[item.name] = (
                info.st_dev,
                info.st_ino,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            )

        stable = {
            key
            for key, identity in current.items()
            if self.entries.get(key) == identity and key not in unavailable
        }
        self.partial = {key: part for key, part in self.partial.items() if key in stable}
        self.failed.intersection_update(stable)
        if stable:
            self._advance(stable, current)

        for name, identity in current.items():
            old = self.entries.get(name)
            rate = None
            if old and old[:2] == identity[:2] and old[2] <= identity[2] and 0 < delta < 10:
                rate = round((identity[2] - old[2]) / delta)
            entry = self.history.get(name)
            same = entry and entry[0] == identity
            state = entry[2] if same else ("Changed" if entry else "Awaiting baseline")
            if rate:
                state = "Growing"
            if name in unavailable or name in self.failed:
                state = "Verification unavailable"
            rows.append(
                {
                    "name": text(name),
                    "size": identity[2],
                    "rate": rate,
                    "state": state,
                    "updated": identity[3] / 1e9,
                    "event": entry[3] if same else None,
                    "decision": entry[4] if same else None,
                    "checked": self.partial[name][1] if name in self.partial else None,
                }
            )
        self.entries = current
        while len(self.history) > 1024:
            self.history.pop(next(iter(self.history)))
        missing = (
            []
            if len(items) > 512
            else [text(k) for k in self.history if k not in current and k not in unavailable]
        )
        return {"ts": time.time(), "rows": rows, "missing": missing, "limited": len(items) > 512}

    def _advance(self, stable, current):
        # New observations take priority. Keep a background turn for earlier baselines.
        audit = {k for k in stable if k in self.history and self.history[k][0] == current[k]}
        pending = stable - audit
        self.turn += 1
        lane = "audit" if audit and (not pending or self.turn % 4 == 0) else "pending"
        names = sorted(audit if lane == "audit" else pending)
        name = next((key for key in names if key > self.cursor[lane]), names[0])
        self.cursor[lane] = name
        try:
            self._verify(name, current[name])
            self.failed.discard(name)
        except (OSError, ValueError, sqlite3.Error):
            self.partial.pop(name, None)
            self.failed.add(name)

    def _verify(self, name, identity):
        digest, offset = self.partial.pop(name, None) or (hashlib.sha256(), 0)
        fd = os.open(self.root / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as source:
            st = os.fstat(fd)
            if (
                not stat.S_ISREG(st.st_mode)
                or st.st_nlink != 1
                or (st.st_dev, st.st_ino) != identity[:2]
            ):
                raise OSError("Unsupported file identity")
            source.seek(offset)
            part = source.read(4194304)
            digest.update(part)
            offset += len(part)
            if offset < identity[2] and part:
                self.partial[name] = digest, offset
                return
            after = os.fstat(fd)
            if (
                after.st_dev,
                after.st_ino,
                after.st_size,
                after.st_mtime_ns,
                after.st_ctime_ns,
            ) == identity and offset == identity[2]:
                baseline = self.history.get(name)
                expected = baseline[1] if baseline else digest.digest()
                status = "Baseline matches" if expected == digest.digest() else "Digest mismatch"
                event = decision = None
                if self.ledger_path:
                    path = self.root / name
                    if not os.path.samestat(
                        self.identity, self.root.lstat()
                    ) or not os.path.samestat(after, path.lstat()):
                        raise ValueError("Observation changed")
                    with ledger(self.ledger_path) as db:
                        event, decision = record(db, path, digest.hexdigest(), stable=True)
                    status = "Digest mismatch" if decision == "review" else "Baseline matches"
                self.history[name] = (identity, expected, status, event, decision)
            else:
                raise ValueError("File changed during verification")


def authorization(path):
    if path is None:
        return {}
    if os.name != "posix":
        raise ValueError("Private key file requires POSIX")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
            or info.st_mode & 0o077
        ):
            raise ValueError("Select an owner-only key file")
        raw = source.read(1025)
        key = raw.strip()
        if len(raw) > 1024 or not key or any(c < 33 or c > 126 for c in key):
            raise ValueError("Expected one key")
        return {"Authorization": "Bearer " + key.decode("ascii")}


class InferenceMetrics:
    """Server-wide counters. Compare intervals only within an uninterrupted epoch."""

    def __init__(self, port, key=None):
        self.port, self.key = port, key
        self.previous = None
        self.peak = None

    def __call__(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        try:
            conn.request("GET", "/metrics", headers=authorization(self.key))
            response = conn.getresponse()
            raw = response.read(65537)
            if response.status != 200 or len(raw) > 65536:
                raise ValueError("No server counters")
            return self.observe(raw.decode("utf8"), time.monotonic())
        finally:
            conn.close()

    def observe(self, body, now):
        fields = {
            "llamacpp:tokens_predicted_total": "output",
            "llamacpp:prompt_tokens_total": "input",
            "llamacpp:tokens_predicted_seconds_total": "seconds",
            "llamacpp:requests_processing": "running",
        }
        values = {}
        for line in body.splitlines():
            parts = line.split()
            if not parts or parts[0] not in fields:
                continue
            key = fields[parts[0]]
            if len(parts) != 2 or key in values:
                raise ValueError("Ambiguous counter")
            value = float(parts[1])
            if not 0 <= value < 2**53 or (key != "seconds" and not value.is_integer()):
                raise ValueError("Invalid counter")
            values[key] = value if key == "seconds" else int(value)
        if "output" not in values:
            raise ValueError("No token count")
        out = values["output"]
        seconds = values.get("seconds")
        rate = None
        if self.previous:
            ts, last = self.previous
            continuous = all(
                values[k] >= last[k]
                for k in ("output", "input", "seconds")
                if k in last and k in values
            )
            if 0 < now - ts <= 25 and continuous:
                rate = (out - last["output"]) / (now - ts)
                self.peak = max(self.peak or 0, rate)
            else:
                self.peak = None
        self.previous = now, values
        average = out / seconds if seconds else None
        return dict(
            values,
            ts=int(time.time()),
            rate=rate,
            peak=self.peak,
            average=average if average is not None and math.isfinite(average) else None,
        )


def model_reports(folder):
    """Read up to 32 local status reports without following paths supplied by workers."""
    if os.name != "posix":
        raise ValueError("Private reports require POSIX")
    rows = []
    errors = 0
    try:
        root = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return {"rows": [], "errors": 0}
    try:
        info = os.fstat(root)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Private transfer directory required")
        with os.scandir(root) as entries:
            for i, entry in enumerate(entries):
                if i >= 64 or len(rows) >= 32:
                    errors += 1
                    break
                if not entry.name.endswith(".json"):
                    continue
                try:
                    fd = os.open(
                        entry.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=root
                    )
                    with os.fdopen(fd, "rb") as f:
                        st = os.fstat(fd)
                        if (
                            not stat.S_ISREG(st.st_mode)
                            or st.st_uid != os.getuid()
                            or st.st_nlink != 1
                            or st.st_mode & 0o077
                            or st.st_size > 4096
                        ):
                            raise ValueError
                        raw = f.read(4097)
                        if len(raw) != st.st_size or os.fstat(fd).st_ctime_ns != st.st_ctime_ns:
                            raise ValueError
                    data = json.loads(raw)
                    row = {}
                    for key in ("title", "destination", "app", "revision", "phase"):
                        v = data[key]
                        if not isinstance(v, str) or not v.isprintable() or not 1 <= len(v) <= 80:
                            raise ValueError
                        row[key] = v
                    if len(row["revision"]) not in (40, 64) or any(
                        c not in "0123456789abcdef" for c in row["revision"]
                    ):
                        raise ValueError
                    for key in ("total", "received", "verified", "files", "checked", "ts"):
                        v = data[key]
                        if type(v) != int or not 0 <= v < 2**53:
                            raise ValueError
                        row[key] = v
                    if not (
                        row["verified"] <= row["received"] <= row["total"]
                        and row["total"]
                        and row["checked"] <= row["files"]
                        and row["files"]
                        and 0 < row["ts"] <= time.time() + 5
                    ):
                        raise ValueError
                    if row["phase"] not in (
                        "receiving",
                        "readback",
                        "complete",
                        "paused",
                        "failed",
                    ):
                        raise ValueError
                    complete = row["phase"] == "complete"
                    row["complete"] = complete
                    if data["complete"] is not complete or (
                        complete
                        and (row["verified"] != row["total"] or row["checked"] != row["files"])
                    ):
                        raise ValueError
                    rows.append(row)
                except (OSError, ValueError, KeyError, TypeError, RecursionError):
                    errors += 1
    finally:
        os.close(root)
    return {"rows": sorted(rows, key=lambda row: -row["ts"]), "errors": errors}
