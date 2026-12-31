"""Private passive network observations. No socket row establishes a file transfer."""

import ipaddress
import json
import queue
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path

from .behavior import Behavior
from .monitoring import Monitor
from .network_coverage import compare
from .history_read import Inspector, Intake, unavailable
from .operations import require_history as _permission
from .private_files import prepare_database
from .receipt_delivery import ReceiptDelivery
from .transport_delivery import TransportDelivery
from .sample_service import Gap
from .transfer_origin import KINDS, TOOLS, classify_name

DAYS = 7
LIMIT = 100_000
PAGE = 50
TTL = 15
# A direction selects evidence within a single record. A socket total is
# neither a sample delta nor an extra amount to add to the sample.
DIRECTIONS = {
    "received": ("deltaRx>0", "rx>0"),
    "sent": ("deltaTx>0", "tx>0"),
    "both": ("deltaRx>0 AND deltaTx>0", "rx>0 AND tx>0"),
}
FILTERS = {"attempt", "close", "failed", "operation", "flow", "all", "trace", "activity", "baseline", "reset", "gap", "receipt", "connect", "residual", "review", "git", *DIRECTIONS}
APPS = {"Safari", "Firefox", "firefox", "Google Chrome", "Chrome", "softwareupdated",
        "nsurlsessiond", "App Store", "storeassetd", "Mail", "Finder", "kernel_task",
        "ChatGPT", "Asterlane", "Python", "python3", "node", "launchd", "mDNSResponder"}
BIRTH = re.compile(r"[1-9][0-9]{0,20}|kernel|ps-[A-Z][a-z]{2} [A-Z][a-z]{2} +[0-9]{1,2} [0-9]{2}:[0-9]{2}:[0-9]{2} [0-9]{4}")
COLUMNS = "ts first kind app pid birth proto local port peer remote rx tx deltaRx deltaTx seconds source tool parent reason bytes total receipt flow_id delivery".split()
INSERT = "INSERT INTO events(" + ",".join(COLUMNS) + ") VALUES(" + ",".join(":"+k for k in COLUMNS) + ")"


def _number(value):
    return type(value) is int and 0 <= value < 2**53


def _open(root):
    _permission(root)
    file = root / "connections131.sqlite"
    for suffix in ("", "-wal", "-shm", "-journal"):
        try:
            if file.with_name(file.name + suffix).lstat().st_mode & 0o077:
                raise PermissionError()
        except FileNotFoundError:
            pass
    prepare_database(file, create=True)
    db = sqlite3.connect(file, timeout=.15)
    db.row_factory = sqlite3.Row
    try:
        db.executescript("""
            PRAGMA trusted_schema=OFF;
            PRAGMA temp_store=MEMORY;
            PRAGMA secure_delete=ON;
            PRAGMA max_page_count=24576;
            CREATE TABLE IF NOT EXISTS events(
              id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, first INTEGER, kind TEXT NOT NULL,
              app TEXT, pid INTEGER, birth TEXT, proto TEXT, local TEXT, port INTEGER, peer TEXT, remote INTEGER,
              rx INTEGER, tx INTEGER, deltaRx INTEGER, deltaTx INTEGER, seconds REAL,
              source TEXT, tool TEXT, parent TEXT, reason TEXT, bytes INTEGER, total INTEGER,
              receipt TEXT UNIQUE
            );
            CREATE TABLE IF NOT EXISTS coverage_latest(
              slot INTEGER PRIMARY KEY CHECK(slot=1), ts INTEGER NOT NULL, state TEXT NOT NULL,
              rx INTEGER, tx INTEGER);
            CREATE TABLE IF NOT EXISTS sample_cursor(
              slot INTEGER PRIMARY KEY CHECK(slot=1), epoch TEXT NOT NULL, seq INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS review_cases(
              case_id TEXT PRIMARY KEY, review_id INTEGER UNIQUE NOT NULL, flow_id INTEGER NOT NULL);
            CREATE TRIGGER IF NOT EXISTS purge_review AFTER DELETE ON events WHEN OLD.kind='review'
              BEGIN DELETE FROM review_cases WHERE review_id=OLD.id; END;
            CREATE TABLE IF NOT EXISTS stream_epoch(
              slot INTEGER PRIMARY KEY CHECK(slot=1), token TEXT NOT NULL);
            INSERT OR IGNORE INTO stream_epoch VALUES(1,lower(hex(randomblob(16))));
            CREATE TABLE IF NOT EXISTS stream_floor(
              slot INTEGER PRIMARY KEY CHECK(slot=1), last INTEGER NOT NULL);
            INSERT OR IGNORE INTO stream_floor VALUES(1,0);
            CREATE TRIGGER IF NOT EXISTS advance_floor AFTER DELETE ON events
              WHEN OLD.kind IN ('receipt','review','gap','connect','residual')
              BEGIN UPDATE stream_floor SET last=max(last,OLD.id) WHERE slot=1; END;
            CREATE TRIGGER IF NOT EXISTS advance_transport_floor AFTER DELETE ON events
              WHEN OLD.kind IN ('attempt','close','failed','operation')
              BEGIN UPDATE stream_floor SET last=max(last,OLD.id) WHERE slot=1; END;
            CREATE INDEX IF NOT EXISTS events_time ON events(ts);
            CREATE INDEX IF NOT EXISTS events_kind ON events(kind);
            CREATE INDEX IF NOT EXISTS events_source ON events(source);
        """)
        names = {field["name"] for field in db.execute("PRAGMA table_info(events)")}
        if "flow_id" not in names:
            db.execute("ALTER TABLE events ADD COLUMN flow_id TEXT")
        if "delivery" not in names:
            db.execute("ALTER TABLE events ADD COLUMN delivery TEXT")
        db.execute("CREATE INDEX IF NOT EXISTS event_flows ON events(flow_id) WHERE flow_id IS NOT NULL")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS event_delivery ON events(delivery) WHERE delivery IS NOT NULL")
        return db
    except BaseException:
        db.close()
        raise


def _side(text, version):
    host, _, number = text.strip().rpartition("." if version == 6 and "]:" not in text else ":")
    if not number.isdecimal() or len(number) > 5 or not 0 < int(number) <= 65535:
        raise ValueError()
    addr = ipaddress.ip_address(host.strip("[]").split("%")[0])
    if addr.version != version or addr.is_unspecified:
        raise ValueError()
    return str(addr), int(number)


def parse(raw, births, *, reasons=None, unmeasured=None, closed=None):
    """Filter before enqueue. Neither nettop text nor arbitrary process names leave this call."""
    rows, duplicates, malformed = {}, set(), set()
    owner = None
    missing = {} if unmeasured is None else unmeasured
    omitted = 0

    def reject(reason, count=1):
        nonlocal omitted
        omitted += count
        if reasons is not None:
            reasons[reason] = reasons.get(reason, 0) + count

    for line in raw.splitlines():
        label, *fields = line.rsplit(",", 3)
        if "<->" not in label:
            owner = None
            name, _, token = label.rpartition(".")
            if token.isdecimal() and len(token) <= 10:
                pid = int(token)
                birth = births.get(pid)
                if not isinstance(birth, str) or not BIRTH.fullmatch(birth):
                    birth = None
                tag = classify_name(name)
                owner = pid, birth, name if name in APPS else tag["tool"], tag["kind"], tag["tool"]
            continue
        mode, _, pair = label.partition(" ")
        if mode not in ("tcp4", "tcp6", "udp4", "udp6"):
            continue
        # nettop also lists unconnected UDP sockets and passive listeners.
        # A wildcard peer is not a remote connection.
        destination = pair.rpartition("<->")[2].strip()
        if "*" in destination or destination.endswith((":0", ".0")):
            continue
        if not owner or len(fields) != 3:
            reject("owner" if not owner else "columns")
            continue
        try:
            local, peer = pair.split("<->")
            src, port = _side(local, int(mode[-1]))
            dst, remote = _side(peer, int(mode[-1]))
        except ValueError:
            reject("endpoints")
            continue
        pid, birth, app, source, tool = owner
        key = pid, birth, mode[:3].upper(), port, dst, remote, src
        # An extra row can invalidate a retained identity even at capacity.
        if key in duplicates:
            reject("duplicate")
            continue
        if key in malformed:
            malformed.remove(key)
            duplicates.add(key)
            reject("duplicate", 2)
            continue
        if key in rows or key in missing:
            duplicates.add(key)
            rows.pop(key, None)
            missing.pop(key, None)
            if closed is not None:
                closed.discard(key)
            reject("duplicate", 2)
            continue
        if len(rows) + len(missing) + len(duplicates) + len(malformed) >= 2048:
            reject("limit")
            continue
        if not fields[0].strip() and not fields[1].strip():
            # A short-lived socket may exist without totals. Retain its identity
            # only for private history and never use it to calculate byte deltas.
            missing[key] = (None, None, app, source, tool)
            if closed is not None and mode.startswith("tcp") and fields[2] == "Closed":
                closed.add(key)
            continue
        try:
            rx, tx = int(fields[0]), int(fields[1])
            if not _number(rx) or not _number(tx):
                raise ValueError()
        except ValueError:
            malformed.add(key)
            continue
        rows[key] = (rx, tx, app, source, tool)
    if malformed:
        reject("invalid counters", len(malformed))
    terminals = len(closed) if closed is not None else 0
    # Closed rows are still omitted from byte comparisons and process hints.
    omitted += terminals
    if len(missing) > terminals:
        reject("no counters", len(missing) - terminals)
    return rows, omitted


def event(ts, kind, **kwargs):
    return dict.fromkeys(COLUMNS) | dict(ts=ts, kind=kind, **kwargs)


def observations(now, old, current, dt):
    for key, (rx, tx, app, source, tool) in current.items():
        pid, birth, proto, port, peer, remote, local = key
        if proto == "TCP" and 445 in (port, remote):
            source = "SMB"
        prior = old.get(key)
        kind, reason = "baseline", "First observation"
        dr = dw = seconds = None
        if not birth:
            reason = "Missing process identity"
        elif prior and 0 < dt <= 18:
            if rx < prior[0] or tx < prior[1]:
                kind, reason = "reset", "Counter reset"
            elif rx == prior[0] and tx == prior[1]:
                continue
            else:
                kind, reason = "activity", "Sampled network bytes"
                dr, dw, seconds = rx - prior[0], tx - prior[1], round(dt, 3)
        if birth and birth.startswith("ps-"):
            reason += " · coarse start time"
        yield key, event(now, kind, first=now, pid=pid, birth=birth, proto=proto, local=local, port=port, peer=peer,
                    remote=remote, app=app, source=source, tool=tool, rx=rx, tx=tx,
                    deltaRx=dr, deltaTx=dw, seconds=seconds, reason=reason)


def _store(db, ts, clock, rows, old, active, dt):
    # One record per observed interval. Never carry deltas across a lost
    # sample, socket disappearance, new process birth or counter rollback.
    live = {k: info for k, info in active.items() if k in rows}
    for key, row in observations(ts, old, rows, dt):
        if not row["birth"] and key in active and old[key][2] == row["app"]:
            # Same observed tuple, no verified owner. Keep the latest counters
            # without treating the difference as attributable traffic.
            if old[key][:2] == rows[key][:2]:
                continue
            changed = db.execute("UPDATE events SET ts=?, rx=?, tx=? WHERE id=?",
                                 (ts, row["rx"], row["tx"], active[key][0]))
            if changed.rowcount:
                continue
        if row["kind"] == "activity" and key in active:
            ident, started = active[key]
            result = db.execute("""
                UPDATE events SET ts=?,kind='activity',rx=?,tx=?,seconds=?,
                deltaRx=coalesce(deltaRx,0)+?,deltaTx=coalesce(deltaTx,0)+?,reason=?
                WHERE id=?""", (ts, row["rx"], row["tx"], round(clock - started, 3),
                                 row["deltaRx"], row["deltaTx"], row["reason"], ident))
            if result.rowcount:
                continue
            row.update(kind="baseline", deltaRx=None, deltaTx=None, seconds=None,
                       reason="Prior baseline expired")
        if row["kind"] == "reset":
            db.execute(INSERT, row)
            row = dict(row, kind="baseline", reason="New baseline after reset")
        # A reattached collector starts a new row with an already observed interval.
        started = clock
        if row["kind"] == "activity":
            row["first"] = ts - round(dt)
            started -= dt
        ident = db.execute(INSERT, row).lastrowid
        live[key] = (ident, started)
    return live


def _page(db, spec):
    kind, query, before, request = spec
    terms, values = [], []
    if before:
        terms.append("id < ?")
        values.append(before)
    if kind == "trace":
        case = None
        if re.fullmatch("[0-9a-f]{32}", query) and not before:
            case = db.execute("SELECT review_id,flow_id FROM review_cases WHERE case_id=?", (query,)).fetchone()
        if not case:
            return unavailable(spec)
        terms.append("id IN (?,?)")
        values.extend(case)
    elif kind == "flow":
        if not re.fullmatch("[0-9a-f]{32}", query):
            return unavailable(spec)
        terms.append("(flow_id=? OR (kind='receipt' AND receipt=?))")
        values.extend((query, query))
    elif kind == "git":
        terms.append("source='Git'")
    elif kind in DIRECTIONS:
        delta, total = DIRECTIONS[kind]
        terms.append(f"((kind IN ('activity','residual') AND {delta}) OR "
                     f"(kind IN ('close','failed') AND {total}))")
    elif kind != "all":
        terms.append("kind=?")
        values.append(kind)
    if query and kind not in ("trace", "flow"):
        fields = ("app", "pid", "local", "peer", "port", "remote", "birth", "proto", "source", "tool", "parent")
        terms.append("(" + " OR ".join("instr(lower(" + f + "),?)" for f in fields) + ")")
        values.extend([query.lower()] * len(fields))
    where = " WHERE " + " AND ".join(terms) if terms else ""
    size = 8 if kind == "review" else PAGE
    rows = []
    for record in db.execute("SELECT * FROM events" + where + " ORDER BY id DESC LIMIT ?", [*values, size+1]):
        row = dict(record)
        row.pop("delivery", None)
        if kind == "trace":
            row["caseId"] = query
        elif row["kind"] == "review":
            case = db.execute("SELECT case_id FROM review_cases WHERE review_id=?", (row["id"],)).fetchone()
            if case:
                row["caseId"] = case[0]
        if row["kind"] == "connect" and row["parent"]:
            match = db.execute("SELECT reason FROM events WHERE kind='receipt' AND source=? AND receipt=?",
                               (row["source"], row["parent"])).fetchone()
            row["outcome"] = match[0] if match else None
            row["parent"] = None
        row["git"] = row["source"] == "Git"
        rows.append(row)
    if (kind == "trace" and len(rows) != 2) or (kind == "flow" and not rows):
        return unavailable(spec)
    return dict(kind=kind, query=query, before=before, request=request,
                next=rows[size-1]["id"] if len(rows) > size else 0, rows=rows[:size])


def _trim(db, now):
    db.execute("DELETE FROM events WHERE ts < ?", (now - DAYS * 86400,))
    extra = db.execute("SELECT COUNT(*) FROM events").fetchone()[0] - LIMIT
    if extra > 0:
        db.execute("DELETE FROM events WHERE id IN (SELECT id FROM events ORDER BY id LIMIT ?)", (extra,))


def _stats(db):
    return dict(db.execute("""SELECT (SELECT COUNT(*) FROM events) AS count,
        (SELECT MIN(ts) FROM events) AS oldest,
        (SELECT COUNT(*) FROM events WHERE kind='gap') AS gaps,
        (SELECT COUNT(*) FROM events WHERE kind='gap' AND
            (reason GLOB 'Partial socket sample · *' OR reason GLOB '[0-9]* ambiguous or incomplete rows')) AS partials,
        (SELECT COUNT(*) FROM events WHERE kind='gap' AND
            (reason IN ('Sampling interrupted','Source unavailable') OR
             reason GLOB 'Source unavailable · *')) AS interruptions""").fetchone())


def _clear_guard(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='outbound_review'").fetchone():
        db.execute("DELETE FROM outbound_review")


def _close_guarded(db):
    try:
        with db:
            _clear_guard(db)
    except sqlite3.Error:
        pass  # Independent clocks still expire abandoned decisions.
    finally:
        db.close()


def _cases(db, ts, findings, previous, active):
    reviews = {}
    for alert in findings:
        flow = tuple(alert[k] for k in ("pid", "birth", "protocol", "localPort", "peer", "port", "local"))
        key = (alert["tool"], flow, alert["first"])
        case = previous.get(key)
        if not case:
            case = secrets.token_hex(16)
            record = event(ts, "review", tool=alert["tool"], pid=alert["pid"], birth=alert["birth"],
                           local=alert["local"], port=alert["localPort"], peer=alert["peer"],
                           remote=alert["port"], proto=alert["protocol"], first=alert["first"],
                           source="Outbound review", bytes=alert["bytes"], seconds=alert["seconds"],
                           reason=f"Sustained sending above prior range · {alert['samples']} observations")
            ident = db.execute(INSERT, record).lastrowid
            db.execute("INSERT INTO review_cases VALUES(?,?,?)", (case, ident, active[flow][0]))
        reviews[key] = alert["caseId"] = case
    return reviews


def _store_transport(db, batch):
    """Only exact replay is idempotent. Never overwrite an earlier observation."""
    added = conflicts = 0
    for key, item in batch.items():
        row = dict.fromkeys(COLUMNS) | item | {"delivery": key}
        existing = db.execute("SELECT * FROM events WHERE delivery=?", (key,)).fetchone()
        if existing is None:
            db.execute(INSERT, row)
            added += 1
        elif any(existing[k] != row[k] for k in COLUMNS):
            conflicts += 1
    if conflicts:
        db.execute(INSERT, event(int(time.time()), "gap",
                                 reason=f"Rejected conflicting transport identities · {conflicts}"))
    return added, conflicts


class ConnectionHistory:
    """A bounded single-writer spool. Only an open inspector can request rows."""

    def __init__(self, root, stop):
        self.root = Path(root)
        self.work = queue.Queue(maxsize=16)
        self.closed = threading.Event()
        self.status = dict(state="waiting", ts=None, count=0, oldest=None, gaps=0)
        self.dropped = 0
        self.monitor = Monitor(self.root)
        self.outbox = TransportDelivery(self.root)
        self.query = None
        self.until = 0
        self.reader = Inspector(self.root, _page)
        self.delivery = ReceiptDelivery(self.root)
        self.attributed = None
        self.worker = threading.Thread(target=self._run, daemon=True, name="Connection history")
        self.worker.start()

    def _put(self, job):
        if not self.closed.is_set():
            try:
                self.work.put_nowait(job)
            except queue.Full:
                self.dropped += 1

    def observe(self, raw, births, ts, now, *, cursor=None, seed=None, links=None):
        try:
            reasons, unmeasured, closed = {}, {}, set()
            rows, omitted = parse(raw, births, reasons=reasons, unmeasured=unmeasured, closed=closed)
            prior = None
            if seed is not None and cursor:
                buffered, _ = parse(seed[0], seed[1])
                # parse() removes ambiguous tuples. Unrelated malformed rows
                # must not invalidate a matched pair of unambiguous counters.
                prior = (buffered, seed[2], seed[3])
            self._put(("sample", ts, now, rows, omitted, cursor, prior, links, reasons, unmeasured, closed))
            return rows, omitted
        except (ValueError, TypeError, AttributeError, OverflowError):
            self._put(("gap", ts, Gap.PROCESSING))
            return {}, 1

    def link_sample(self, clock):
        return self.monitor.sample(clock, self.closed.is_set() or self.work.qsize() >= 8)

    def unavailable(self, cause=Gap.PROCESSING):
        self.monitor.stop("gap")
        self._put(("gap", int(time.time()), cause if isinstance(cause, Gap) else Gap.PROCESSING))

    def attribute(self, ts, births, origins):
        if not _number(ts) or self.attributed == ts or not births or not origins:
            return
        records = []
        for pid, info in origins.items():
            token = births.get(pid)
            if not _number(pid) or not isinstance(token, str) or not token.isdecimal():
                continue
            source, tool, parent = (info.get(k) for k in ("kind", "tool", "parent"))
            if source in KINDS and tool in TOOLS and (parent is None or parent in TOOLS):
                records.append((source, tool, parent, ts, pid, token))
        if records:
            self._put(("labels", records[:2048]))
            self.attributed = ts

    def transport(self, batch, dropped=0):
        # A full worker queue loses only its wake-up, never the callback batch.
        if not self.outbox.offer(batch, dropped):
            return False
        if self.outbox.claim():
            try:
                self.work.put_nowait(("transport",))
            except queue.Full:
                self.outbox.defer()
        return True

    def receipts(self, ledger, now):
        if isinstance(ledger, dict):
            ledger = ledger.get("history")
        if self.closed.is_set() or not isinstance(ledger, (list, tuple)):
            return
        self.delivery.offer(ledger, now)
        if self.delivery.claim():
            try:
                self.work.put_nowait(("receipts",))
            except queue.Full:
                # The writer checks pending work itself before each dequeue.
                self.delivery.defer()

    def request(self, value):
        if value == "local-start":
            if not self.closed.is_set():
                self.monitor.start()
            return
        if value == "local-stop":
            self.monitor.stop()
            return
        self.query = None
        if value == "close":
            self.reader.result = None
            return
        if not isinstance(value, str) or len(value) > 512:
            return
        try:
            fields = json.loads(value)
            kind, text = fields.get("kind", "all"), fields.get("query", "")
            before, token = fields.get("before", 0), fields.get("request", 0)
            if (kind not in FILTERS or not _number(before) or not _number(token) or
                    not isinstance(text, str) or len(text) > 64 or not all(c.isprintable() for c in text)):
                return
        except (ValueError, TypeError, AttributeError, RecursionError):
            return
        self.until = time.monotonic() + TTL
        self.query = (kind, text, before, token)
        try:
            self.work.put_nowait(("query", self.query))
        except queue.Full:
            self.reader.result = self.query, unavailable(self.query)

    def view(self, now):
        out = dict(self.status, retentionDays=DAYS, maxRows=LIMIT, dropped=self.dropped)
        out["monitor"] = self.monitor.view()
        out["transportDelivery"] = self.outbox.view()
        out["receiptDelivery"] = self.delivery.view()
        if out["ts"] and not 0 <= now - out["ts"] <= 18:
            out["state"] = "unavailable"
        if out["state"] == "unavailable" or not 0 <= now - (out["ts"] or 0) < 18:
            out["coverage"] = None
        result = self.reader.result
        if self.query and time.monotonic() < self.until and result and result[0] is self.query:
            out["page"] = result[1]
        return out

    def close(self):
        self.monitor.stop()
        self.outbox.seal()
        self.closed.set()
        self.worker.join(timeout=1.2)
        return not self.worker.is_alive() and self.reader.finish()

    def _run(self):
        db, old, previous, stamp, missed = None, {}, 0, 0, 0
        active = {}
        last_links, last_skipped = None, True
        behavior = Behavior(self.root)
        previous_reviews = {}
        try:
            while True:
                if self.work.empty() and self.outbox.claim():
                    task = ("transport",)
                elif self.delivery.claim():
                    task = ("receipts",)
                elif self.closed.is_set() and self.work.empty():
                    break
                else:
                    try:
                        task = self.work.get(timeout=.5)
                    except queue.Empty:
                        # stop may precede final producer events. Only close seals delivery.
                        continue
                op = task[0]
                try:
                    consent = _permission(self.root)
                    if op == "transport":
                        if not self.closed.is_set():
                            self.closed.wait(.01)
                        try:
                            batch = self.outbox.prepare(consent)
                        except (OSError, ValueError):
                            self.outbox.defer(failed=True)
                            continue
                    if op == "receipts":
                        try:
                            batch = self.delivery.prepare(consent)
                        except (OSError, ValueError):
                            # An invalid spool must not interrupt passive sampling.
                            self.delivery.defer(failed=True)
                            continue
                    if db is None:
                        db = _open(self.root)
                        with db:
                            _trim(db, int(time.time()))
                            _clear_guard(db)
                        intake = Intake(db)
                        self.status.update(_stats(db))
                    changed = False
                    with db:
                        if op == "sample":
                            _, ts, clock, rows, skipped, cursor, seed, links, reasons, unmeasured, closed = task
                            if cursor:
                                epoch, seq = cursor
                                last = db.execute("SELECT epoch,seq FROM sample_cursor WHERE slot=1").fetchone()
                                if last and last[0] == epoch and seq <= last[1]:
                                    continue
                                adjacent = last and last[0] == epoch and last[1]+1 == seq
                                if not adjacent:
                                    previous = 0
                                elif not previous and seed:
                                    old, stamp, previous = seed
                                db.execute("INSERT OR REPLACE INTO sample_cursor VALUES(1,?,?)", cursor)
                            else:
                                db.execute("DELETE FROM sample_cursor")
                            dt = clock - previous
                            missing = self.dropped - missed
                            continuity = bool(previous and 0 < dt <= 18 and 0 < ts - stamp <= 18 and not missing)
                            incomplete = bool(skipped or (continuity and last_skipped))
                            coverage = compare(ts, dt if continuity and abs(dt - (ts - stamp)) <= 2 else 0,
                                               "independent" if cursor else "local",
                                               last_links, links, old, rows, incomplete)
                            db.execute("INSERT OR REPLACE INTO coverage_latest VALUES(1,?,?,?,?)",
                                       (ts, coverage["state"], coverage["unmatchedRx"], coverage["unmatchedTx"]))
                            if previous and not continuity:
                                db.execute(INSERT, event(ts, "gap", reason="Sampling interrupted"))
                            elif not previous and self.status["count"]:
                                db.execute(INSERT, event(ts, "gap", reason="Collector resumed"))
                            coverage.update(measured=len(rows), closed=len(closed), issues=reasons,
                                            recovering=bool(continuity and last_skipped and not skipped))
                            if reasons:
                                detail = ", ".join(f"{n} {k}" for k, n in sorted(reasons.items()))
                                db.execute(INSERT, event(ts, "gap", reason="Partial socket sample · " + detail))
                            for key, row in observations(ts, {}, unmeasured, 0):
                                row["reason"] = ("TCP closed without byte counters" if key in closed else
                                                 "Socket observed without byte counters")
                                db.execute(INSERT, row)
                            # Only proven link-local closures are outside the external
                            # detector's scope. All other unknowns retain its safety reset.
                            uncertain = skipped and (bool(reasons) or not closed or any(
                                not (k[1] and k[1].isdecimal() and ipaddress.ip_address(k[4]).is_link_local)
                                for k in closed))
                            # The detector reads only earlier rows. Never train on
                            # the observation currently being evaluated.
                            try:
                                analysis = behavior.observe(db, ts, {} if uncertain else rows,
                                                            continuity and not uncertain)
                            except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, ArithmeticError):
                                behavior = Behavior(self.root)
                                analysis = dict(state="unavailable", ts=ts, reviews=[])
                                _clear_guard(db)
                            active = _store(db, ts, clock, rows, old if continuity else {},
                                            active if continuity else {}, dt)
                            reviews = _cases(db, ts, behavior.findings, previous_reviews, active)
                            _trim(db, ts)
                            changed = True
                        elif op == "gap":
                            db.execute("DELETE FROM coverage_latest")
                            db.execute("DELETE FROM sample_cursor")
                            if self.status["state"] != "unavailable":
                                db.execute(INSERT, event(task[1], "gap", reason=task[2].value))
                            _trim(db, task[1])
                            behavior.observe(db, task[1], {}, False)
                            old, previous = {}, 0
                            changed = True
                        elif op == "labels":
                            db.executemany("""UPDATE events SET source=?,tool=?,parent=? WHERE ts=?
                                AND pid=? AND birth=? AND source != 'SMB' AND kind IN ('activity','baseline','reset')""", task[1])
                            changed = True
                        elif op == "transport":
                            added, conflicts = _store_transport(db, batch)
                            _trim(db, int(time.time()))
                            changed = True
                        elif op == "receipts":
                            db.executemany(INSERT + " ON CONFLICT(receipt) DO NOTHING", (
                                event(r["ts"], "receipt", first=r["start"], tool=r["tool"], parent=r["verb"],
                                      source=r["source"], reason=r["state"], receipt=r["id"],
                                      bytes=r["bytes"], total=r["total"]) for r in batch.values()))
                            _trim(db, int(time.time()))
                            changed = True
                        if changed and _permission(self.root) != consent:
                            raise PermissionError()
                    if op == "transport":
                        self.outbox.ack(batch, added, conflicts)
                    if op == "receipts":
                        self.delivery.committed(batch)
                    if op == "sample":
                        last_links, last_skipped = links, skipped
                        if missing or (previous and not continuity):
                            self.monitor.stop("gap")
                        self.status["coverage"] = coverage
                        self.status["analysis"] = None if incomplete or missing else analysis
                        previous_reviews = reviews
                        old, previous, stamp, missed = rows, clock, ts, self.dropped
                        partial = incomplete or missing or any(not k[1] or k[1].startswith("ps-") for k in rows)
                        self.status.update(state="partial" if partial else "observing", ts=ts)
                    elif op == "gap":
                        previous_reviews = {}
                        last_links, last_skipped = None, True
                        self.status.update(state="unavailable", coverage=None, analysis=None)
                    if changed:
                        self.status.update(_stats(db))
                        self.status["projectedSeconds"] = intake.measure(db, LIMIT, DAYS * 86400)
                    if op == "query" and task[1] is self.query and time.monotonic() < self.until:
                        self.reader.submit(self.query)
                except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError):
                    if op == "transport":
                        self.outbox.defer(failed=True)
                    elif op == "receipts":
                        self.delivery.defer(failed=True)
                    else:
                        self.dropped += 1
                    previous_reviews = {}
                    behavior = Behavior(self.root)
                    self.status.update(state="unavailable", analysis=None)
                    self.reader.result = None
                    if db:
                        _close_guarded(db)
                    db, old, previous = None, {}, 0
        finally:
            self.outbox.finish()
            self.delivery.finish()
            if db:
                _close_guarded(db)
