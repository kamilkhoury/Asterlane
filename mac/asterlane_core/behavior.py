"""Private outbound observations and a short-lived pre-launch advisory."""

from collections import defaultdict
from contextlib import closing
from functools import lru_cache
import ipaddress
import json
import math
import os
import secrets
import sqlite3
import stat
import time

from .operations import TOOLS, permission, require_history
from .transfer_origin import GIT, classify_name

UNAVAILABLE = "Guard unavailable. Check private connection history before retrying."
TTL = 18
MIN_SAMPLES = 16
MIN_RATE = 128 * 1024
GUARDED = frozenset(tool for tool, group in TOOLS.items() if group != "Publisher")


@lru_cache(maxsize=1)
def _boot():
    """A persisted monotonic timestamp alone can match a different boot."""
    import ctypes
    import uuid

    buf = ctypes.create_string_buffer(64)
    size = ctypes.c_size_t(len(buf))
    try:
        read = ctypes.CDLL(None).sysctlbyname
        if read(b"kern.bootsessionuuid", buf, ctypes.byref(size), None, 0) == 0:
            return uuid.UUID(buf.value.decode("ascii")).hex
    except (AttributeError, OSError, ValueError):
        pass
    return None


def _eligible(key, tool):
    pid, birth, _, port, peer, remote, _ = key
    if (not isinstance(birth, str) or not birth.isdecimal() or not isinstance(pid, int)
            or pid <= 1 or 445 in (port, remote)):
        return None
    if classify_name(tool)["kind"] not in {"Git", "CLI", "Package", "Sync", "Browser"}:
        return None
    try:
        ip = ipaddress.ip_address(peer)
    except ValueError:
        return None
    if ip.is_global and not ip.is_reserved and not ip.is_multicast and not getattr(ip, "ipv4_mapped", None):
        return "git" if tool in GIT else tool


def _baseline(db, now, current):
    """Bound work even if all stored activity belongs to a single application."""
    rates, peers = defaultdict(list), defaultdict(set)
    history = db.execute("""SELECT pid,birth,proto,port,peer,remote,local,tool,ts,deltaTx,seconds
        FROM events WHERE kind='activity' ORDER BY id DESC LIMIT 2048""")
    for *identity, name, ts, sent, seconds in history:
        key = tuple(identity)
        if key in current or not now - 7 * 86400 <= ts < now:
            continue
        tool = _eligible(key, name)
        if not tool:
            continue
        peers[tool].add(key[4])
        if (len(rates[tool]) < 128 and type(sent) is int and 0 < sent < 2**53
                and type(seconds) in (int, float) and 1 <= seconds <= 7 * 86400):
            rates[tool].append(sent / seconds)
    return {tool: (len(values), sorted(values)[math.ceil(.95 * len(values)) - 1])
            for tool, values in rates.items() if len(values) >= MIN_SAMPLES}, peers


class Behavior:
    """Compare the same observed socket over time. Tool labels are not authenticated."""

    def __init__(self, root):
        self.root = root
        self.previous = {}
        self.series = {}
        self.watch = {}
        self.findings = []
        self.grant = None
        self.stamp = self.refresh = None
        self.reference = self.seen = {}

    def observe(self, db, ts, rows, continuity):
        grant = permission(self.root)
        if grant != self.grant:
            self.refresh = None
            self.grant = grant
            continuity = False
        if self.refresh is None or not 0 <= ts - self.refresh < 60:
            self.reference, self.seen = _baseline(db, ts, rows)
            self.refresh = ts
        elapsed = ts - self.stamp if self.stamp is not None else 0
        continuous = continuity and 0 < elapsed < TTL
        if not continuous:
            self.previous = {}
            self.series = {}
        eligible, ongoing, findings = set(), {}, []
        active = defaultdict(set)
        matched, missing, quiet, rising = defaultdict(set), set(), set(), set()
        for key, (rx, tx, _, _, name) in rows.items():
            tool = _eligible(key, name)
            if not tool:
                continue
            eligible.add(tool)
            prior = self.previous.get(key)
            if not prior or name != prior[4] or rx < prior[0] or tx < prior[1]:
                missing.add(tool)
                continue
            matched[tool].add(key)
            increase = tx - prior[1]
            if increase < MIN_RATE * elapsed:
                quiet.add(key)
            if tool not in self.reference or key[4] in self.seen[tool]:
                continue
            samples, baseline = self.reference[tool]
            # Ordinary acknowledgements and large concurrent downloads should not trigger a hold.
            if increase <= 2 * (rx - prior[0]) or increase < max(MIN_RATE, baseline * 4) * elapsed:
                continue
            rising.add(tool)
            first, n, total = self.series.get(key, (self.stamp, 0, 0))
            ongoing[key] = first, n + 1, total + increase
            seconds = ts - first
            if n + 1 < 3 or seconds < 15:
                continue
            pid, birth, protocol, local_port, peer, port, local = key
            active[tool].add(key)
            findings.append(dict(tool=tool, pid=pid, birth=birth, protocol=protocol, localPort=local_port,
                                 peer=peer, local=local, port=port, first=first, seconds=seconds,
                                 bytes=total+increase, rate=(total+increase)/seconds, samples=samples,
                                 baseline=baseline, until=ts+TTL, guarded=tool in GUARDED))
        findings.sort(key=lambda r: -r["rate"])
        self.findings = findings
        # Commit the redacted decision atomically with the sample, never derive it from a UI row.
        db.execute("""CREATE TABLE IF NOT EXISTS outbound_review(
            slot INTEGER PRIMARY KEY CHECK(slot=1), ts INTEGER NOT NULL, tools TEXT NOT NULL,
            recovered TEXT NOT NULL)""")
        tools, tickets, watch = {}, {}, {}
        boot = _boot()
        for tool in sorted((eligible | self.seen.keys() | self.watch.keys()) & GUARDED):
            tools[tool] = "unavailable"
            if not grant or not boot:
                continue
            if tool not in self.reference:
                tools[tool] = "learning"
                continue
            if tool not in matched or tool in missing:
                continue
            # A decision covers the union of its flows, never just the last high
            # sibling. Any identity loss retires the ticket, even across a restart.
            stamp, keys, token = self.watch.get(tool, (None, set(), None))
            if token and (not keys <= matched[tool] or not 0 < ts - stamp < TTL):
                continue
            if active[tool]:
                if not token or not active[tool] <= keys:
                    token = secrets.token_hex(16)
                keys = keys | active[tool]
                stamp = ts
                tools[tool] = "review"
            elif token and (not keys <= quiet or tool in rising):
                continue
            else:
                tools[tool] = "ready"
            if token:
                tickets[tool] = token
                watch[tool] = stamp, keys, token
        meta = dict(boot=boot, grant=grant, clock=time.monotonic(), tickets=tickets)
        db.execute("INSERT OR REPLACE INTO outbound_review VALUES(1,?,?,?)",
                   (ts, json.dumps(tools), json.dumps(meta)))
        self.watch = watch
        available = any(state in ("ready", "review") for state in tools.values())
        self.previous, self.series, self.stamp = rows, ongoing, ts
        trained = len(self.reference)
        return dict(state="review" if findings else "watching" if trained else "learning", ts=ts,
                    eligible=len(eligible | self.seen.keys()), trained=trained, available=available,
                    guardTools=tools, reviews=findings[:8],
                    hidden=max(0, len(findings)-8))


def advice(root, tool, *, retry=None):
    """Read committed advice for an explicitly guarded launch. Never signal a running process."""
    if tool not in GUARDED:
        return None, None
    try:
        grant = require_history(root)
        path = root / "connections131.sqlite"
        for suffix in ("", "-wal", "-shm", "-journal"):
            try:
                info = path.with_name(path.name + suffix).lstat()
            except FileNotFoundError:
                if suffix:
                    continue
                raise
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
                raise PermissionError()
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=.1)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.set_progress_handler(lambda: 1, 5000)
            stamp, raw, recovered = db.execute("""SELECT ts,substr(tools,1,513),substr(recovered,1,2049)
                FROM outbound_review WHERE slot=1""").fetchone()
        if type(stamp) is not int or not isinstance(raw, str) or len(raw) > 512:
            raise ValueError()
        if not isinstance(recovered, str) or len(recovered) > 2048 or grant != require_history(root):
            raise ValueError()
        tools, meta = json.loads(raw), json.loads(recovered)
        if (not isinstance(tools, dict) or not isinstance(meta, dict) or not _boot()
                or meta.get("boot") != _boot() or meta.get("grant") != list(grant)
                or not isinstance(meta.get("tickets"), dict)):
            raise ValueError()
        clock = meta.get("clock")
        age = time.time() - stamp
        if (type(clock) not in (int, float) or not 0 <= time.monotonic() - clock < TTL
                or not 0 <= age < TTL or tools.get(tool) not in ("ready", "review")):
            raise ValueError()
        token = meta["tickets"].get(tool)
        if token is not None and (not isinstance(token, str) or len(token) != 32):
            raise ValueError()
        if retry is not None:
            expected, started, tick = retry
            if not token or token != expected or stamp <= started or clock <= tick:
                raise ValueError()
        if tools[tool] == "review":
            if not token:
                raise ValueError()
            return (f"Guarded {tool} launch deferred after unusual sending. "
                    f"Evidence expires in {math.ceil(TTL-age)} s unless renewed. Review Downloads."), token
        return None, None
    except (OSError, sqlite3.Error, TypeError, ValueError, RecursionError):
        return UNAVAILABLE, None


def hold(root, tool, *, fresh_after=None):
    # Older runners lack a decision ticket. A timestamp alone cannot clear a hold.
    if fresh_after is not None and tool in GUARDED:
        return UNAVAILABLE
    return advice(root, tool)[0]
