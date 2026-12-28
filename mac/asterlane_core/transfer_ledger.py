"""Observer only. Keep producer tasks, file observations and process samples distinct."""

import hashlib
import json
import math
import os
import re
import stat
import tempfile
from pathlib import Path

from . import operations


def number(n):
    return type(n) in (int, float) and 0 <= n < 2**53 and math.isfinite(n)


def label(value):
    text = str(value)
    if "://" in text or "?" in text or "\\" in text:
        return "Private item"
    return "".join(c for c in text.rsplit("/", 1)[-1] if c.isprintable())[:200]


def identity(source, token):
    key = json.dumps([source, token], separators=(",", ":"))
    return hashlib.sha256(key.encode()).hexdigest()[:32]


# Only these categories and outcomes can cross the persistence boundary.
LEGACY = ("Apple", "Managed HTTPS", "File queue", "Model worker", "Managed CLI")
SOURCES = LEGACY + tuple(operations.KINDS)
RESULTS = ("Prepared", "Saved", "Done", "Complete", "Failed", "Canceled", "Cancelled", "Verified", "Error") + operations.STATES


def item(source, token, name, app, state, at, reason, *, group="active",
         confidence="observed", amount=None, total=None, domain="File bytes", ttl=15,
         start=None, fraction=None, pid=None, rate=None):
    if not number(at) or token is None:
        raise ValueError("Missing identity or timestamp")
    if not number(amount):
        amount = None
    if amount is None or not number(total) or not total or total < amount:
        total = None
    return dict(
        id=identity(source, token), group=group, name=label(name), app=label(app),
        source=source, state=label(state), confidence=confidence, reason=reason, ts=at,
        start=start if number(start) and start <= at else None, bytes=amount, total=total,
        domain=domain, rate=rate if number(rate) else None, pid=pid, fraction=fraction,
        ttl=ttl, moving=False,
    )


def managed(s, d, now):
    for row in s.get("handoff110", []):
        state = row["state"]
        if row.get("end") and state != "Saved":
            state = "Failed"
        yield item("Managed HTTPS", row["id113"], "Public link", "Asterlane", state,
                   row.get("end", now), "Local SHA-256 recorded" if row.get("sha") else "Managed request",
                   confidence="confirmed", amount=row["size"], total=row.get("total"),
                   start=row.get("start"))
    for row in s.get("queue", []):
        if row.get("kind") in ("Verified copy", "Snapshot"):
            yield item("File queue", (row["id"], row.get("since")), row["kind"], "Asterlane",
                       row["state"], row.get("end", row.get("served", row.get("since", now))) if row["state"] in RESULTS else now,
                       "Local file operation · no network claim",
                       confidence="confirmed", amount=row.get("size"), total=row.get("total"),
                       start=row.get("since"), group="background")
    for row in s.get("cli14", []):
        state = row["state"].capitalize()
        yield item("Managed CLI", (row["id"], row["start"]), row["name"], row["app"],
                   state, row["ts"], "Local task receipt", start=row["start"],
                   amount=row.get("bytes"), total=row.get("total"), rate=row.get("rate"))
    for row in (d.get("registered") or {}).get("rows", []):
        key = (row["revision"], row["destination"], row["title"])
        if row.get("parallelWorker"):
            key += (row["workerId"],)
        yield item("Model worker", key, row["title"], row["app"], row["phase"].capitalize(),
                   row["ts"], "Worker report · checked bytes shown separately", ttl=120,
                   start=row.get("started"), amount=row["received"], total=row["total"]) | {"verified": row["verified"]}
    for key, name in (("deep95", "DeepSeek"), ("mirror", "GLM")):
        row = d.get(key)
        if row:
            revisions = [r.get("revision") for r in row["repos"]]
            yield item("Model worker", (key, revisions), name, "Model transfer", row["phase"],
                       row.get("asOf", row["ts"]), "Model manifest and worker counters",
                       ttl=120, amount=row.get("received"), total=row.get("total"),
                       domain="Retained and received bytes") | {"verified": row["verified"]}


def filesystem(d):
    seen = set()
    for row in d.get("browser", []):
        seen.add(row["id113"])
        native = row.get("received") is not None
        quiet = row["quiet112"] >= row["threshold112"]
        evidence = ("Multiple publishers" if row.get("ambiguous") else
                    "Native progress" if native else "Partial suffix · owner unconfirmed")
        yield item("File observation", row["id113"], row["name"], row["app"],
                   "Quiet" if quiet else "Growing" if row.get("speed") else "Partial file",
                   d["ts"], label(row.get("location", "Downloads")) + " · " + evidence,
                   group="unattributed" if row.get("ambiguous") else "active",
                   confidence="unresolved" if row.get("ambiguous") else "observed",
                   amount=row["received"] if native else row["size"], total=row.get("total"),
                   rate=row.get("speed"), domain="Published bytes" if native else "Stored bytes",
                   ttl=12)
    for row in (d.get("discovery") or {}).get("rows", []):
        if row["id"] not in seen:
            yield item("File observation", row["id"], row["name"], row["location"],
                       row["phase"].capitalize(), row["ts"],
                       "File event · origin and completion unconfirmed", group="unattributed",
                       confidence="unresolved", amount=row.get("size"), domain="Stored bytes", ttl=120)


def processes(d):
    report = d.get("inbound") or {}
    for record in report.get("rows", []):
        name, pid, amount, at, seconds = record[:5]
        if not number(seconds) or not 0 < seconds <= 18 or not number(amount) or not amount:
            continue
        birth = record[5] if len(record) > 5 else None
        kind = "Process"
        if re.fullmatch(r"brew|pip[\d.]*|npm|yarn|pnpm|uv|cargo|installer", name, re.I):
            kind = "Package manager"
        elif re.fullmatch(r"curl|wget|scp|sftp|git.*|ssh|aria2c?|rsync|rclone", name, re.I):
            kind = "Command line"
        elif re.search("nsurlsession|softwareupdate|mobileasset|storedownload", name, re.I):
            kind = "System service"
        current = 0 <= report["ts"] - at <= 1
        yield item("Process", (name, pid, birth or at), kind, name,
                   "Receiving" if current else "Recent", at,
                   "Includes local traffic · file and initiator unknown", group="unattributed",
                   confidence="unresolved", pid=pid, amount=amount, domain="Interval bytes",
                   rate=round(amount / seconds) if current else None, ttl=18)


def operation(row):
    uid, start, end, tool, verb, code = row
    source = operations.TOOLS[tool]
    if source == "Publisher":
        state = code
        name = "File progress"
        reason = {"Canceled": "Publisher reported cancellation",
                  "Published": "Publisher reached its total",
                  "Publisher ended": "Publisher departed without an outcome"}[state]
        reason += " · saved file and network source unknown"
    else:
        state = "Held" if code == "Held" else "Failed" if code else "Exit 0"
        name = tool + " " + verb
        reason = ("Guard withheld launch" if state == "Held" else
                  f"Exit status {code}" if code >= 0 else f"Signal {-code}")
        reason += " · no file or network claim"
    return item(source, uid, name, tool, state, end / 1000, reason,
                group="history", start=start / 1000, domain="Operation") | dict(tool=tool, verb=verb)


class Ledger:
    """Bounded observation history. Only redacted terminal receipts survive a restart."""

    def __init__(self, root):
        self.path = Path(root) / "transfer-history14.json"
        self.previous = {}
        self.apple_start = None
        self.history = {}
        self.receipt_rows = ()
        self.starts = []
        self.saved = []
        self.persistent = False
        self.enabled = os.getenv("ASTERLANE_LEDGER14", "1") != "0"
        if not self.enabled:
            return
        try:
            parent = self.path.parent.lstat()
            if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid() or parent.st_mode & 0o022:
                return
            try:
                fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except FileNotFoundError:
                self.persistent = True
                return
            with os.fdopen(fd, "rb") as f:
                st = os.fstat(fd)
                if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1
                        or st.st_mode & 0o077 or st.st_size > 65536):
                    return
                data = json.loads(f.read(65537))
            if not isinstance(data, list) or len(data) > 256:
                return
            restored = {}
            for key, src, state, ts, amount, total in data:
                if not re.fullmatch("[a-f0-9]{32}", key) or src not in LEGACY or state not in RESULTS:
                    return
                row = item(src, key, src, src, state, ts, "Local receipt · names omitted",
                           group="history", amount=amount, total=total)
                restored[key] = dict(row, id=key)
            self.history = restored
            self.saved = data
            self.persistent = True
        except (OSError, TypeError, ValueError, RecursionError, AttributeError):
            pass

    def save(self):
        data = [[r[k] for k in ("id", "source", "state", "ts", "bytes", "total")]
                for r in self.history.values() if r["source"] in LEGACY and r["state"] in RESULTS]
        if not self.persistent or data == self.saved:
            return
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False, mode="w") as f:
                temp = Path(f.name)
                json.dump(data, f, allow_nan=False)
            os.replace(f.name, self.path)
            self.saved = data
        except OSError:
            self.persistent = False
            if temp:
                temp.unlink(missing_ok=True)

    def snapshot(self, s, d, flows, prepared):
        now = s["ts"]
        coverage = []
        rows = {}
        omitted = 0

        def health(name, state, detail, at=None):
            coverage.append(dict(name=name, state=state, detail=detail, ts=at))

        def add(row):
            key, at = row["id"], row["ts"]
            if at > now:
                health(row["source"], "Partial", "Future sample rejected", now)
                return
            old = self.previous.get(key)
            terminal = self.history.get(key)
            if row["start"] is None:
                row["start"] = old.get("start", at) if old else at
            if terminal and terminal["state"] in RESULTS and at <= terminal["ts"]:
                return
            if old and at < old["ts"]:
                rows[key] = dict(old, state="Out of order", moving=False, rate=None)
                return
            if row["state"] in RESULTS and row["source"] in SOURCES:
                if not terminal or terminal["state"] != row["state"]:
                    self.history[key] = dict(row, group="history", rate=None)
                return
            if terminal:
                self.history.pop(key)
            elapsed = now - at
            if elapsed > row["ttl"] and row["source"] != "Process":
                row.update(state="Stale", rate=None, group="unattributed")
            elif old and 0 < at - old["ts"] <= 15 and old["domain"] == row["domain"]:
                field = "fraction" if row.get("fraction") is not None else "bytes"
                if number(old[field]) and number(row[field]) and row["total"] == old["total"]:
                    delta = row[field] - old[field]
                    if delta < 0 and row["source"] != "Process":
                        row["rate"] = None
                    if delta > 0 and elapsed < 10 and row["state"] in (
                            "Growing", "Receiving", "Downloading", "Running", "Installing",
                            "Preparing", "Receiving and verifying") and row["source"] != "Process":
                        row["moving"] = True
                        if field == "bytes" and row["rate"] is None:
                            row["rate"] = round(delta / (at - old["ts"]))
            elif old and at == old["ts"] and elapsed < 10 and old["state"] == row["state"]:
                row["moving"] = old["moving"] and row["bytes"] == old["bytes"]
            if elapsed >= 10:
                row.update(moving=False, rate=None)
            rows[key] = row

        if self.enabled:
            for name, source in (("Tasks", managed(s, d, now)), ("Files", filesystem(d)),
                                 ("Receivers", processes(d))):
                try:
                    for row in source:
                        add(row)
                except (TypeError, IndexError, KeyError, ValueError, AttributeError, OverflowError):
                    health(name, "Partial", "Invalid source report", now)
            update = d.get("systemUpdate")
            if update:
                op, phase = update.get("operation"), update.get("phaseKey")
                if self.apple_start is None:
                    self.apple_start = update["ts"]
                stage = identity("Apple", [op, phase]) if op and phase else None
                row = item("Apple", op or self.apple_start, "macOS", "Software Update",
                           "Stalled" if update["stalled"] else update["phase"], update["ts"],
                           "Operation progress · no byte count", group="background", ttl=25,
                           domain="Operation", fraction=update["fraction"])
                old = self.previous.get(row["id"])
                row["stage"] = stage
                add(row)
                # A stage transition, missing evidence or a stalled baseline breaks continuity.
                if not (stage and old and old.get("stage") == stage
                        and old["state"] == row["state"] and not update["stalled"]
                        and 0 <= update["fraction"] < 1
                        and (update["ts"] > old["ts"] or update["fraction"] == old["fraction"])):
                    row["moving"] = False
            else:
                self.apple_start = None
            if prepared:
                add(item("Apple", prepared["ts"], "macOS", "Software Update", "Prepared",
                         prepared["ts"], "Earlier download and preparation · installation not verified",
                         domain="Operation"))
            info = d.get("discovery") or {}
            offline = info.get("offline") or info.get("truncated") or d.get("flags")
            files_fresh = number(d.get("ts")) and 0 <= now - d["ts"] < 12
            health("Files", "Partial" if offline else "Observing" if files_fresh else "Waiting",
                   f"{info.get('roots', 0)} roots · {info.get('offline', 0)} offline · "
                   f"{info.get('skipped', 0)} skipped · {info.get('ambiguous', 0)} ambiguous", d.get("ts"))
            apple = d.get("updateSample")
            watching = d.get("updateAccess") and number(apple) and 0 <= now - apple <= 25
            health("Software Update", "Observing" if watching else "Unavailable",
                   "Apple progress events only · absence does not prove idle", d.get("updateSample"))
            health("Managed transfers", "Observing", "Public links, file queue and worker reports", now)
            health("Command line", "Observing" if "cli14" in s else "Waiting",
                   "Managed receipts · check connection history for observed terminal traffic", now)
            receiver = ((flows or {}).get("receiverHealth") or {}) if d.get("inbound") else {}
            health("Processes", receiver.get("state", "Observed" if d.get("inbound") else "Waiting"),
                   receiver.get("detail", "Between-sample transfers may be missed"), receiver.get("ts"))
            coverage.extend(s.get("extensions14") or [])
            for key, old in self.previous.items():
                if old["source"] == "Apple" and prepared and prepared["ts"] >= old["ts"]:
                    continue
                if key not in rows and key not in self.history and old["source"] != "Process":
                    self.history[key] = dict(old, group="history", state="Signal ended",
                                             reason="No completion receipt", moving=False, rate=None)
            self.history = {r["id"]: r for r in sorted(self.history.values(), key=lambda r: -r["ts"])
                            if 0 <= now - r["ts"] <= 7 * 86400}
            omitted = max(0, len(self.history) - 256)
            self.history = dict(list(self.history.items())[:256])
            self.save()
        else:
            health("Ledger", "Disabled", "Existing controls remain available")
        # Keep the previous on-disk transfer ledger readable after rollback.
        history = list(self.history.values())
        if self.enabled and "operationStatus" in d:
            state = d["operationStatus"]
            count = d.get("operationOverflow", 0)
            detail = "Opt-in commands and native file publishers · no proof of transferred content"
            if count:
                detail += f" · {count} publisher records displaced from the short buffer"
            health("Operations", "Partial" if count and state == "Observing" else state, detail, d.get("ts"))
            if state == "Observing":
                history.extend(operation(r) for r in d.get("operationReceipts", ())[:operations.LIMIT]
                               if operations.valid(r) and 0 <= now - r[2] // 1000 < operations.LIFETIME)
                history.sort(key=lambda r: -r["ts"])
                omitted += max(0, len(history) - 256)
        # Both receipt sources feed the local writer before the UI limit.
        self.receipt_rows = tuple(history)
        commands, self.starts = [], []
        if self.enabled:
            from .command_activity import summary
            try:
                commands, self.starts = summary(self.path.parent, history, now)
            except (OSError, ValueError, TypeError, RecursionError, ImportError):
                health("Terminal", "Unavailable", "Local command metadata unavailable")
        history = history[:256]
        self.previous = rows
        return dict(ts=now, rows=list(rows.values()), history=history, commands=commands,
                    coverage=coverage, truncated=omitted, persistent=self.persistent)
