"""Host-side checkpoints for registered, independent, side-effect-free tasks."""

from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import stat
import sys
import tempfile
import time
from dataclasses import dataclass

BLOCK = 8 << 20
MAX_BATCH = 65536
MAX_ATTEMPTS = 3
LIVE = ("running", "pausing", "stopping")
FIELDS = """job,task,source,state,total,done,batch,waves,bytes,reason,updated,
            revision,worker_fraction,guest_fraction,archived"""
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    job TEXT PRIMARY KEY, task TEXT, source TEXT, config TEXT, state TEXT,
    total INTEGER, done INTEGER DEFAULT 0, batch INTEGER, waves INTEGER DEFAULT 0,
    bytes INTEGER DEFAULT 0, reason TEXT DEFAULT '', updated REAL, revision TEXT,
    worker_fraction REAL, guest_fraction REAL, archived INTEGER DEFAULT 0,
    generation INTEGER DEFAULT 0, token TEXT, expiry REAL, tries INTEGER DEFAULT 0,
    streak INTEGER DEFAULT 0, offset INTEGER DEFAULT 0, input_bytes INTEGER,
    input_hashes BLOB, end_offset INTEGER, count INTEGER
);
CREATE INDEX IF NOT EXISTS next_job ON jobs(state,updated);
CREATE TABLE IF NOT EXISTS receipts (
    job TEXT, seq INTEGER, start INTEGER, count INTEGER, bytes INTEGER, sha TEXT,
    PRIMARY KEY(job,seq)
);
"""


@dataclass(frozen=True)
class Lease:
    job: str
    task: str
    start: int
    count: int
    seq: int
    generation: int
    token: str
    config: dict
    input_path: Path


def _private(path, folder=False):
    s = path.lstat()
    check = stat.S_ISDIR(s.st_mode) if folder else stat.S_ISREG(s.st_mode) and s.st_nlink == 1
    if not check or s.st_mode & 0o077 or (hasattr(os, "getuid") and s.st_uid != os.getuid()):
        raise PermissionError("Expected a private owner-only ledger")


def _database(root):
    _private(root, True)
    path = root / "ledger.sqlite"
    for name in (path, root / "ledger.sqlite-journal", root / "ledger.sqlite-shm",
                 root / "ledger.sqlite-wal"):
        with contextlib.suppress(FileNotFoundError):
            _private(name)
    return path


@contextlib.contextmanager
def _db(root, write=False, timeout=3):
    path = _database(root)
    mode = "rw" if write else "ro"
    with contextlib.closing(sqlite3.connect(path.as_uri() + "?mode=" + mode,
                                          uri=True, timeout=timeout)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        if write:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
        with db:
            yield db


def _public(row):
    if row is None:
        raise KeyError("No such job")
    return {**dict(row), "archived": bool(row["archived"])}


def snapshot(root, limit=40):
    """Return bounded display data without creating a queue, files or leases."""
    root = Path(root).absolute()
    if not root.exists() or not _database(root).exists():
        return []
    with _db(root, timeout=0.02) as db:
        return [_public(r) for r in db.execute(
            f"SELECT {FIELDS} FROM jobs ORDER BY state IN ('completed','stopped'),updated DESC LIMIT ?",
            (max(0, min(int(limit), 200)),))]


def _read(path):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("Expected a regular file")
    return os.fdopen(fd, "rb")


@contextlib.contextmanager
def _stage(folder, prefix=".pending-"):
    with tempfile.NamedTemporaryFile(dir=folder, prefix=prefix, delete=False) as f:
        path = Path(f.name)
        try:
            yield f
        finally:
            path.unlink(missing_ok=True)


def _sync_dir(path):
    if os.name == "posix":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _publish(src, dst):
    """Publish within one directory, with no check-then-replace fallback."""
    if sys.platform == "darwin":
        import ctypes

        rename = ctypes.CDLL(None, use_errno=True).renamex_np
        rename.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
        rename.restype = ctypes.c_int
        if rename(os.fsencode(src), os.fsencode(dst), 0x00000004) == 0:  # RENAME_EXCL
            return
        code = ctypes.get_errno()
        if code not in (errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP):
            raise OSError(code, os.strerror(code))
    os.link(src, dst)


def _check_file(path, digest, size, dest=None, combined=None):
    sha = hashlib.sha256()
    with _read(path) as f:
        if os.fstat(f.fileno()).st_size != size:
            raise ValueError("Size mismatch")
        for block in iter(lambda: f.read(BLOCK), b""):
            sha.update(block)
            if combined is not None:
                combined.update(block)
            if dest is not None:
                dest.write(block)
    if sha.hexdigest() != digest:
        raise ValueError("Digest mismatch")


def _flush(f):
    f.flush()
    os.fsync(f.fileno())


def _label(value, length):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_. -]+", value) or len(value) > length:
        raise ValueError("Use a short non-sensitive label")
    return value


def _revision():
    return secrets.token_hex(12)


def _fraction(value):
    if type(value) in (int, float) and 0 <= value <= 1 and math.isfinite(value):
        return float(value)
    return None


def _size(batch, streak, worker, guest, pressure):
    if pressure or max(worker or 0, guest or 0) >= 0.85:
        return max(1, batch // 2), 0
    if worker is None or guest is None or worker >= 0.7 or guest >= 0.75:
        return batch, 0
    if streak >= 2:
        return min(MAX_BATCH, batch * 2), 0
    return batch, streak + 1


class Ledger:
    def __init__(self, root, *, ttl=120, quota=8 << 30, reserve=2 << 30):
        if not (1 <= ttl <= 3600 and 0 < quota <= 1024 << 30 and reserve >= 0):
            raise ValueError("Invalid ledger limits")
        self.ttl, self.quota, self.reserve = ttl, quota, reserve
        self.root = Path(root).absolute()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = _database(self.root)
        try:
            os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        except FileExistsError:
            pass
        with _db(self.root, True) as db:
            db.executescript(SCHEMA)

    def list(self, limit=40):
        return snapshot(self.root, limit)

    def status(self, job):
        with _db(self.root) as db:
            return _public(db.execute(f"SELECT {FIELDS} FROM jobs WHERE job=?", (job,)).fetchone())

    def _space(self, extra, db=None, pending=0):
        if shutil.disk_usage(self.root).free < self.reserve + extra:
            raise OSError("Insufficient scratch space")
        # Cost is per job, independent of the number of historical wave files.
        with (_db(self.root) if db is None else contextlib.nullcontext(db)) as conn:
            used = conn.execute("SELECT coalesce(sum(input_bytes+bytes),0) FROM jobs").fetchone()[0]
        if used + pending + extra > self.quota:
            raise OSError("Ledger quota exceeded")

    def submit(self, path, task="digest", source="local", batch=1, config=None):
        _label(source, 64)
        _label(task, 64)
        if type(batch) is not int or not 1 <= batch <= MAX_BATCH:
            raise ValueError("Invalid batch size")
        if config is not None and not isinstance(config, dict):
            raise ValueError("Invalid task configuration")
        cfg = json.dumps(config or {}, sort_keys=True, separators=(",", ":"), allow_nan=False)
        if len(cfg) > 16384:
            raise ValueError("Configuration too large")
        key = hashlib.sha256(json.dumps([task, source, cfg]).encode())
        hashes = bytearray()
        with _read(path) as src, _stage(self.root) as f:
            expected = os.fstat(src.fileno())
            self._space(expected.st_size)
            count = tail = 0
            for data in iter(lambda: src.read(BLOCK), b""):
                key.update(data)
                hashes.extend(hashlib.sha256(data).digest())
                first = data.find(b"\n")
                if tail + (len(data) if first < 0 else first + 1) > BLOCK:
                    raise ValueError("Record exceeds 8 MiB")
                count += data.count(b"\n")
                tail = tail + len(data) if first < 0 else len(data) - data.rfind(b"\n") - 1
                if f.tell() + len(data) > expected.st_size:
                    raise ValueError("Input changed during submit")
                f.write(data)
            if f.tell() != expected.st_size or os.fstat(src.fileno()).st_mtime_ns != expected.st_mtime_ns:
                raise ValueError("Input changed during submit")
            count += int(tail > 0)
            if not count:
                raise ValueError("Empty input")
            _flush(f)
            job = key.hexdigest()
            with _db(self.root, True) as db:
                if db.execute("SELECT 1 FROM jobs WHERE job=?", (job,)).fetchone():
                    return job
                self._space(0, db, pending=f.tell())
                dst = self.root / (job + ".input")
                os.fchmod(f.fileno(), 0o400)
                os.replace(f.name, dst)
                _sync_dir(self.root)
                db.execute("""INSERT INTO jobs
                    (job,task,source,config,state,total,batch,updated,revision,input_bytes,input_hashes)
                    VALUES (?,?,?,?,'queued',?,?,?,?,?,?)""",
                    (job, task, source, cfg, count, batch, time.time(), _revision(), f.tell(), hashes))
        return job

    def _batch_path(self, job, generation):
        if not re.fullmatch("[a-f0-9]{64}", job) or type(generation) is not int:
            raise ValueError("Invalid batch identity")
        return self.root / f"{job}.{generation}.batch"

    def _prepare(self, r, db):
        """Extract a range only after checking the underlying immutable blocks."""
        path = self.root / (r["job"] + ".input")
        _private(path)
        off = r["offset"]
        count = 0
        with _read(path) as src, _stage(self.root) as f:
            if os.fstat(src.fileno()).st_size != r["input_bytes"]:
                raise ValueError("Changed input size")
            # Two adjacent blocks suffice to locate a complete boundary within 8 MiB.
            index, skip = divmod(off, BLOCK)
            src.seek(index * BLOCK)
            buf = bytearray()
            for k in (index, index + 1):
                part = src.read(BLOCK)
                if not part:
                    break
                if hashlib.sha256(part).digest() != r["input_hashes"][k * 32:k * 32 + 32]:
                    raise ValueError("Changed input digest")
                buf.extend(memoryview(part)[skip:skip + BLOCK - len(buf)])
                skip = 0
                if len(buf) == BLOCK:
                    break
            end = 0
            while count < r["batch"] and end < len(buf):
                n = buf.find(b"\n", end)
                if n == -1 and off + len(buf) != r["input_bytes"]:
                    break
                end = n + 1 if n != -1 else len(buf)
                count += 1
            if not count or count + r["done"] > r["total"]:
                raise ValueError("Incomplete input range")
            self._space(end, db)
            f.write(memoryview(buf)[:end])
            _flush(f)
            os.fchmod(f.fileno(), 0o400)
            dst = self._batch_path(r["job"], r["generation"] + 1)
            os.replace(f.name, dst)
        return dst, count, off + end

    @staticmethod
    def _transition(db, r, state, reason="", tries=None):
        db.execute("""UPDATE jobs SET state=?, reason=?, tries=?, updated=?, revision=?,
                      token=NULL,expiry=NULL WHERE job=?""",
                   (state, reason, r["tries"] if tries is None else tries,
                    time.time(), _revision(), r["job"]))

    def _retire(self, db, r, reason, retry, defer=False):
        state = {"pausing": "paused", "stopping": "stopped"}.get(r["state"])
        if state is None:
            state = "queued" if defer or (retry and r["tries"] < MAX_ATTEMPTS) else "failed"
        self._transition(db, r, state, reason, r["tries"]-int(defer))
        self._batch_path(r["job"], r["generation"]).unlink(missing_ok=True)
        prefix = f'.pending-{r["job"]}-{r["generation"]}-'
        for orphan in self.root.glob(prefix + "*"):
            orphan.unlink(missing_ok=True)

    def claim(self, tasks=None):
        """Grant one exclusive lease. Pure tasks can be retried after runner loss."""
        with _db(self.root, True) as db:
            old = db.execute("SELECT * FROM jobs WHERE token IS NOT NULL").fetchone()
            if old:
                if old["expiry"] > time.time():
                    return None
                self._retire(db, old, "Lease expired", True)
            allowed = () if tasks is None else tuple(_label(t, 64) for t in tasks)
            if tasks is not None and not allowed:
                return None
            if isinstance(tasks, str) or len(allowed) > 64:
                raise ValueError("Expected a sequence of task names")
            sql = "SELECT * FROM jobs WHERE state='queued'"
            if allowed:
                sql += " AND task IN (" + ",".join("?" for _ in allowed) + ")"
            r = db.execute(sql + " ORDER BY updated,rowid LIMIT 1", allowed).fetchone()
            if r is None:
                return None
            try:
                path, count, end = self._prepare(r, db)
            except (ValueError, OSError) as e:
                state = "paused" if isinstance(e, OSError) else "failed"
                self._transition(db, r, state, "Check storage" if state == "paused" else "Input integrity")
                return None
            token = secrets.token_hex(24)
            now = time.time()
            db.execute("""UPDATE jobs SET generation=generation+1, token=?, expiry=?, count=?,
                          end_offset=?, tries=tries+1, state='running', reason='', updated=?, revision=?
                          WHERE job=?""",
                       (token, now+self.ttl, count, end, now, _revision(), r["job"]))
            return Lease(r["job"], r["task"], r["done"], count, r["waves"]+1,
                         r["generation"]+1, token, json.loads(r["config"]), path)

    @staticmethod
    def _leased(db, lease):
        r = db.execute("""SELECT * FROM jobs WHERE job=? AND generation=? AND token=? AND
                          expiry>? AND done=? AND count=? AND waves=?""",
                       (lease.job, lease.generation, lease.token, time.time(), lease.start,
                        lease.count, lease.seq-1)).fetchone()
        if r is None or r["state"] not in LIVE:
            raise RuntimeError("Stale or expired lease")
        return r

    def renew(self, lease):
        with _db(self.root, True) as db:
            self._leased(db, lease)
            db.execute("UPDATE jobs SET expiry=? WHERE job=?", (time.time()+self.ttl, lease.job))

    def fail(self, lease, reason="worker failed", retry=True):
        _label(reason, 100)
        with _db(self.root, True) as db:
            self._retire(db, self._leased(db, lease), reason, retry)
        return self.status(lease.job)

    def defer(self, lease, reason="Capacity hold"):
        """Return an unstarted wave without spending its worker retry budget."""
        _label(reason, 100)
        with _db(self.root, True) as db:
            self._retire(db, self._leased(db, lease), reason, True, defer=True)
        return self.status(lease.job)

    def control(self, job, action, revision=None):
        with _db(self.root, True) as db:
            r = db.execute("SELECT state,revision FROM jobs WHERE job=?", (job,)).fetchone()
            if r is None:
                raise KeyError("No such job")
            if revision is not None and revision != r["revision"]:
                raise RuntimeError("Job changed. Refresh first")
            choices = {
                "pause": {"running": "pausing", "queued": "paused"},
                "stop": {"running": "stopping", "pausing": "stopping", "queued": "stopped",
                         "paused": "stopped", "failed": "stopped"},
                "resume": {"paused": "queued", "pausing": "running", "failed": "queued"},
            }
            state = choices.get(action, {}).get(r["state"])
            if state is None:
                raise ValueError("Action unavailable in this state")
            db.execute("""UPDATE jobs SET state=?,reason='',updated=?,revision=?,
                          tries=CASE WHEN ?='queued' THEN 0 ELSE tries END WHERE job=?""",
                       (state, time.time(), _revision(), state, job))
        return self.status(job)

    def commit(self, lease, output, worker_fraction=None, guest_fraction=None, pressure=False):
        """Persist exactly one ordered JSON object per input, then advance once."""
        with _db(self.root) as db:
            self._leased(db, lease)
        worker, guest = _fraction(worker_fraction), _fraction(guest_fraction)
        stream = _read(output) if isinstance(output, (str, os.PathLike)) else contextlib.nullcontext(output)
        prefix = f".pending-{lease.job}-{lease.generation}-"
        with _stage(self.root, prefix) as f, stream as src:
            sha = hashlib.sha256()
            check_at = 0
            for i in range(lease.count):
                line = src.readline(BLOCK+1)
                if not line or not isinstance(line, bytes) or len(line) > BLOCK:
                    raise ValueError("Output incomplete or record too large")
                obj = json.loads(line.decode("utf-8"))
                if not isinstance(obj, dict) or type(obj.get("id")) is not int or obj["id"] != lease.start+i:
                    raise ValueError("Missing, duplicate or unordered ID")
                if not line.endswith(b"\n"):
                    line += b"\n"
                if f.tell()+len(line) > check_at:
                    self._space(len(line), pending=f.tell())
                    check_at = f.tell()+BLOCK
                f.write(line)
                sha.update(line)
            if src.read(1):
                raise ValueError("Extra output")
            _flush(f)
            size, digest = f.tell(), sha.hexdigest()
            _check_file(Path(f.name), digest, size)
            os.fchmod(f.fileno(), 0o400)
            with _db(self.root, True) as db:
                r = self._leased(db, lease)
                self._space(0, db, pending=size)
                # No committed row can share the next sequence. On interruption a
                # retried, verified pure wave can replace an unreferenced file.
                os.replace(f.name, self.root / f"{lease.job}.{lease.seq}.result")
                _sync_dir(self.root)
                db.execute("INSERT INTO receipts VALUES (?,?,?,?,?,?)",
                           (lease.job, lease.seq, lease.start, lease.count, size, digest))
                state = {"pausing": "paused", "stopping": "stopped"}.get(r["state"], "queued")
                if lease.start+lease.count == r["total"]:
                    state = "completed"
                batch, streak = _size(r["batch"], r["streak"], worker, guest, pressure)
                self._transition(db, r, state, tries=0)
                db.execute("""UPDATE jobs SET done=done+count, offset=end_offset,
                              waves=waves+1, bytes=bytes+?, batch=?, streak=?,
                              worker_fraction=?, guest_fraction=? WHERE job=?""",
                           (size, batch, streak, worker, guest, lease.job))
        with contextlib.suppress(OSError):
            self._batch_path(lease.job, lease.generation).unlink(missing_ok=True)
        return self.status(lease.job)

    def _replay(self, job, out=None):
        status = self.status(job)
        if status["state"] != "completed":
            raise ValueError("Results are incomplete")
        n = total = 0
        combined = hashlib.sha256()
        with _db(self.root) as db:
            for seq in range(1, status["waves"]+1):
                r = db.execute("SELECT * FROM receipts WHERE job=? AND seq=?", (job, seq)).fetchone()
                if r is None or r["start"] != n or r["count"] < 1:
                    raise ValueError("Invalid checkpoint")
                path = self.root / f"{job}.{seq}.result"
                _private(path)
                _check_file(path, r["sha"], r["bytes"], out, combined)
                n += r["count"]
                total += r["bytes"]
        if (n, total) != (status["total"], status["bytes"]):
            raise ValueError("Unverified output count")
        return combined.hexdigest(), total

    def verify(self, job):
        try:
            self._replay(job)
        except (OSError, ValueError):
            return False
        return True

    def merge(self, job, destination):
        """Stream committed chunks with readback and atomic no-overwrite publication."""
        dst = Path(destination)
        if os.path.lexists(dst):
            raise FileExistsError("Destination exists")
        with _stage(dst.parent) as f:
            digest, size = self._replay(job, f)
            _flush(f)
            f.close()
            _check_file(Path(f.name), digest, size)
            _publish(f.name, dst)
            _sync_dir(dst.parent)
            _check_file(dst, digest, size)
        return dst

    def _archived(self, job):
        with _db(self.root, True) as db:
            db.execute("UPDATE jobs SET archived=1,updated=?,revision=? WHERE job=?",
                       (time.time(), _revision(), job))

    def archive(self, job, destination):
        dst = self.merge(job, destination)
        self._archived(job)
        return dst

    @staticmethod
    def _receipt(job, digest, size):
        return json.dumps({"job": job, "sha256": digest, "bytes": size},
                          sort_keys=True).encode() + b"\n"

    def archive_bundle(self, job, directory):
        """Publish to a new directory on storage without exclusive rename.

        Readers require COMPLETE and must verify receipt and payload. A missing
        acknowledgment or interruption never authorizes overwriting the bundle.
        """
        if self.status(job)["state"] != "completed":
            raise ValueError("Results are incomplete")
        dst = Path(directory)
        dst.mkdir(mode=0o700)
        data, receipt = dst / "results.jsonl", dst / "receipt.json"
        with data.open("xb") as f:
            digest, size = self._replay(job, f)
            _flush(f)
        metadata = self._receipt(job, digest, size)
        with receipt.open("xb") as f:
            f.write(metadata)
            _flush(f)
        _sync_dir(dst)
        _check_file(data, digest, size)
        _check_file(receipt, hashlib.sha256(metadata).hexdigest(), len(metadata))
        marker = dst / "COMPLETE"
        with marker.open("xb") as f:
            _flush(f)
        _sync_dir(dst)
        _sync_dir(dst.parent)
        _check_file(marker, hashlib.sha256(b"").hexdigest(), 0)
        self._archived(job)
        return dst

    def verify_bundle(self, job, directory):
        """Check a previously published bundle against the original local ledger."""
        dst = Path(directory)
        try:
            if dst.is_symlink():
                return False
            _check_file(dst / "COMPLETE", hashlib.sha256(b"").hexdigest(), 0)
            digest, size = self._replay(job)
            metadata = self._receipt(job, digest, size)
            _check_file(dst / "receipt.json", hashlib.sha256(metadata).hexdigest(), len(metadata))
            _check_file(dst / "results.jsonl", digest, size)
        except (OSError, ValueError):
            return False
        return True
