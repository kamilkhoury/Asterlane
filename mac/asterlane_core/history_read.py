"""One replaceable inspection request, isolated from the sampling thread."""

from collections import deque
from contextlib import closing, contextmanager
import os
import sqlite3
import stat
import threading
import time

from .operations import require_history


def _identity(root):
    grant = require_history(root)
    path = root / "connections131.sqlite"
    for suffix in ("", "-wal", "-shm", "-journal"):
        try:
            st = path.with_name(path.name + suffix).lstat()
        except FileNotFoundError:
            if suffix:
                continue
            raise
        if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid()
                or st.st_mode & 0o077):
            raise PermissionError()
        if not suffix:
            ident = st.st_dev, st.st_ino
    return grant, path, ident


@contextmanager
def snapshot(root):
    identity = _identity(root)
    url = identity[1].absolute().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(url, timeout=.08, uri=True)) as db:
        db.row_factory = sqlite3.Row
        deadline = time.monotonic() + .30
        db.set_progress_handler(lambda: time.monotonic() > deadline, 2000)
        db.executescript("PRAGMA trusted_schema=OFF; PRAGMA query_only=ON; BEGIN;")
        yield db
    if _identity(root) != identity:
        raise PermissionError()


def unavailable(spec):
    kind, query, before, request = spec
    return dict(kind=kind, query=query, before=before, request=request, rows=[], next=0,
                error="Local history unavailable. Retry or narrow your search.")


class Inspector:
    def __init__(self, root, read):
        self.root, self.read = root, read
        self.lock = threading.Lock()
        self.pending = self.worker = self.result = None

    def submit(self, spec):
        with self.lock:
            self.pending = spec
            if self.worker is None:
                self.worker = threading.Thread(target=self._run, daemon=True, name="History inspection")
                self.worker.start()

    def _run(self):
        while True:
            with self.lock:
                spec, self.pending = self.pending, None
                if spec is None:
                    self.worker = None
                    return
            try:
                with snapshot(self.root) as db:
                    page = self.read(db, spec)
            except (sqlite3.Error, OSError, ValueError, TypeError, OverflowError):
                page = unavailable(spec)
            self.result = spec, page

    def finish(self):
        with self.lock:
            reader = self.worker
        if reader:
            reader.join(timeout=.8)
            return not reader.is_alive()
        return True


class Intake:
    """Rolling row demand. Coalesced updates and ignored duplicates cost no rows."""

    def __init__(self, db):
        self.last = db.execute("SELECT coalesce(max(id),0) FROM events").fetchone()[0]
        self.samples = deque([(time.monotonic(), 0)], maxlen=902)

    def measure(self, db, ceiling, maximum):
        now = time.monotonic()
        n, last = db.execute("SELECT count(*),max(id) FROM events WHERE id>?", (self.last,)).fetchone()
        if last:
            self.last = last
        stamp, count = self.samples[-1]
        if now - stamp < 1 and len(self.samples) > 1:
            self.samples.pop()
        self.samples.append((now, count + n))
        while len(self.samples) > 1 and self.samples[0][0] < now - 900:
            self.samples.popleft()
        start, initial = self.samples[0]
        elapsed, rows = now - start, count + n - initial
        if elapsed >= 60 and rows >= 10:
            return min(maximum, int(ceiling * elapsed / rows))
        return None


def changes(root, since, epoch):
    """Return immutable event summaries. Never export addresses, PIDs or command text."""
    import re
    from .network_coverage import summary

    if since and not epoch:
        raise ValueError("Resume requires the previous epoch")
    try:
        with snapshot(root) as db:
            token = db.execute("SELECT token FROM stream_epoch WHERE slot=1").fetchone()[0]
            if not isinstance(token, str) or not re.fullmatch("[0-9a-f]{32}", token):
                raise ValueError()
            floor = db.execute("SELECT last FROM stream_floor WHERE slot=1").fetchone()[0]
            high = db.execute("SELECT coalesce(max(id),0) FROM events").fetchone()[0]
            reset = epoch not in (None, token) or since > high
            start = 0 if reset else since
            rows = db.execute("""SELECT id,ts,kind,case_id,events.flow_id FROM events
                LEFT JOIN review_cases ON review_id=id WHERE id>?
                AND kind IN ('gap','review','receipt','connect','residual','attempt','failed','close','operation')
                ORDER BY id LIMIT 65""", (start,)).fetchall()
            events = []
            for i, ts, kind, case, flow in rows[:64]:
                if type(ts) is not int or ts < 0:
                    raise ValueError()
                item = dict(id=i, ts=ts, kind=kind)
                if kind == "review" and isinstance(case, str) and re.fullmatch("[0-9a-f]{32}", case):
                    item["caseId"] = case
                if isinstance(flow, str) and re.fullmatch("[0-9a-f]{32}", flow):
                    item["flowId"] = flow
                events.append(item)
            more = len(rows) > 64
            return dict(epoch=token, since=events[-1]["id"] if more else high,
                        gap=reset or start < floor or any(e["kind"] == "gap" for e in events),
                        more=more, events=events, coverage=summary(db, time.time()))
    except (sqlite3.Error, IndexError, TypeError) as exc:
        raise ValueError("History unavailable") from exc
