"""Explicit local copies. The dashboard can read status but cannot enqueue work."""

import argparse
import errno
import hashlib
import json
import os
import stat
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

CHUNK = 1024 * 1024
STAGING = ".asterlane-parts"
REPORT = "copy-status.json"
PHASES = {"copying", "resuming", "verifying", "verified", "failed", "paused", "retrying"}
TRANSIENT = {
    errno.ETIMEDOUT,
    errno.ESTALE,
    errno.ENETDOWN,
    errno.ENETUNREACH,
    errno.ECONNRESET,
    errno.ECONNABORTED,
    errno.EHOSTUNREACH,
    errno.ENOTCONN,
}


def _directory(path, create=False):
    if os.name != "posix":
        raise ValueError("Secure queue storage requires POSIX file semantics")
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Expected a private directory owned by the current account")


@contextmanager
def _regular(path, writable=False, private=False):
    flags = os.O_RDWR | os.O_CREAT if writable else os.O_RDONLY
    fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "r+b" if writable else "rb", buffering=0) as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Expected a regular file")
        if (writable or private) and (
            info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_nlink != 1
        ):
            raise ValueError("Unsafe queue file")
        if writable:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield stream


def status(directory):
    """Read only a bounded progress record. An absent record means no evidence."""
    root = Path(directory)
    try:
        _directory(root)
        with _regular(root / REPORT, private=True) as stream:
            raw = stream.read(4097)
            if len(raw) > 4096:
                return None
            row = json.loads(raw)
        if not isinstance(row, dict) or row["phase"] not in PHASES:
            return None
        numbers = ("index", "count", "done", "total", "ts", "rate")
        if not all(type(row[k]) is int and 0 <= row[k] < 2**63 for k in numbers):
            return None
        if not 1 <= row["index"] <= row["count"] or row["done"] > row["total"]:
            return None
        if row["ts"] > time.time() + 2:
            return None
        digest = row.get("sha256")
        if row["phase"] == "verified":
            if (
                row["done"] != row["total"]
                or not isinstance(digest, str)
                or len(digest) != 64
                or any(c not in "0123456789abcdef" for c in digest)
            ):
                return None
        elif digest is not None:
            return None
        result = {key: row.get(key) for key in (*numbers, "phase", "sha256")}
        for key in ("retries", "delay"):
            value = row.get(key, 0)
            if type(value) is not int or not 0 <= value <= 60:
                return None
            result[key] = value
        events = row.get("transitions", [])
        if not isinstance(events, list) or len(events) > 12:
            return None
        result["transitions"] = []
        for event in events:
            if (
                not isinstance(event, dict)
                or event.get("phase") not in PHASES
                or type(event.get("ts")) is not int
                or not 0 <= event["ts"] < 2**63
                or type(event.get("done")) is not int
                or not 0 <= event["done"] <= row["total"]
            ):
                return None
            result["transitions"].append({k: event[k] for k in ("phase", "ts", "done")})
        return result
    except (OSError, KeyError, ValueError, TypeError, RecursionError):
        return None


class _Pacer:
    """Explicit ceiling. Back off on a retry and gain one eighth per clean interval."""

    def __init__(self, limit):
        if limit is not None and (type(limit) is not int or not 1 <= limit <= 65536):
            raise ValueError("Select a limit between 1 and 65536 MiB/s")
        self.ceiling = self.rate = (limit or 0) * CHUNK
        self.clean = self.next = time.monotonic()

    def retry(self):
        self.rate = max(self.ceiling // 8, self.rate // 2)
        self.clean = self.next = time.monotonic()

    def pace(self, count):
        if not self.rate:
            return
        now = time.monotonic()
        if now - self.clean >= 10:
            self.rate = min(self.ceiling, self.rate + self.ceiling // 8)
            self.clean = now
        self.next = max(now, self.next) + count / self.rate
        time.sleep(self.next - now)


class _Progress:
    def __init__(self, root, index, count, limit=None):
        self.pacer = _Pacer(limit)
        self.expected = None
        self.root = root
        self.index = index
        self.count = count
        self.total = self.done = 0
        self.phase = ""
        self.last = self.retries = self.delay = 0
        self.transitions = []

    def retry(self, done, delay):
        self.pacer.retry()
        self.retries += 1
        self.delay = delay
        self.report("retrying", done)

    def report(self, phase, done, digest=None):
        if self.root is None:
            return
        now = time.monotonic()
        same = self.phase == phase and phase != "retrying"
        if same and now - self.last < 1:
            return
        rate = int((done - self.done) / (now - self.last)) if same else 0
        self.last, self.phase, self.done = now, phase, done
        stamp = int(time.time())
        if not same:
            self.transitions.append({"phase": phase, "done": done, "ts": stamp})
            self.transitions = self.transitions[-12:]
        row = {
            "phase": phase,
            "retries": self.retries,
            "delay": self.delay if phase == "retrying" else 0,
            "transitions": self.transitions,
            "index": self.index,
            "count": self.count,
            "ts": stamp,
            "total": self.total,
            "done": done,
            "rate": rate,
            "sha256": digest,
        }
        with tempfile.NamedTemporaryFile("w", dir=self.root, delete=False) as tmp:
            json.dump(row, tmp)
        try:
            os.replace(tmp.name, self.root / REPORT)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def _stamp(stream):
    info = os.fstat(stream.fileno())
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _digest(stream, callback):
    h = hashlib.sha256()
    stream.seek(0)
    callback(0)
    for block in iter(lambda: stream.read(CHUNK), b""):
        h.update(block)
        callback(stream.tell())
    return h.hexdigest()


def _copy(source, target, part, report):
    with _regular(source) as src:
        original = _stamp(src)
        if report.expected is not None:
            revision, volume = report.expected
            parent = target.parent.lstat()
            if list(original) != revision or [parent.st_dev, parent.st_ino] != volume:
                raise ValueError("Endpoint changed before this job")
        report.total = original[2]
        if target.is_symlink():
            raise ValueError("Destination is a link")
        if target.exists():
            with _regular(target) as existing:
                first = _stamp(existing)
                if first[2] != original[2] or first[:2] == original[:2]:
                    raise FileExistsError(target)
                digest = _digest(src, lambda n: report.report("resuming", n))
                if digest != _digest(existing, lambda n: report.report("verifying", n)):
                    raise FileExistsError(target)
                if first != _stamp(existing) or original != _stamp(src):
                    raise ValueError("A file changed during verification")
                if not os.path.samestat(target.lstat(), os.fstat(existing.fileno())):
                    raise ValueError("Destination changed during verification")
                if not os.path.samestat(source.lstat(), os.fstat(src.fileno())):
                    raise ValueError("Source replaced during verification")
                return digest

        with _regular(part, writable=True) as staged:
            retained = _stamp(staged)[2]
            if retained > report.total:
                raise ValueError("Partial file is larger than its source")
            digest = hashlib.sha256()
            while src.tell() < retained:
                block = src.read(min(CHUNK, retained - src.tell()))
                if not block or staged.read(len(block)) != block:
                    raise ValueError("Retained prefix differs from source. Both files preserved.")
                digest.update(block)
                report.report("resuming", src.tell())
            report.report("copying", retained)
            while src.tell() < report.total:
                block = src.read(min(CHUNK, report.total - src.tell()))
                if not block or staged.write(block) != len(block):
                    raise OSError("Short file transfer")
                digest.update(block)
                report.pacer.pace(len(block))
                report.report("copying", src.tell())
            os.fsync(staged.fileno())
            before = _stamp(staged)
            measured = _digest(staged, lambda n: report.report("verifying", n))
            if measured != digest.hexdigest() or before != _stamp(staged):
                raise ValueError("Copy verification failed")
            if original != _stamp(src) or not os.path.samestat(
                source.lstat(), os.fstat(src.fileno())
            ):
                raise ValueError("Source changed during copy")
            if not os.path.samestat(part.lstat(), os.fstat(staged.fileno())):
                raise ValueError("Partial file was replaced")
            # Atomic publication must never replace a file created by another writer.
            os.link(part, target, follow_symlinks=False)
            part.unlink()
            return measured


def run(sources, into, state=None, *, limit=None, plan=None):
    sources = [Path(s) for s in sources]
    into = Path(into)
    if not sources or len({p.name for p in sources}) != len(sources):
        raise ValueError("Provide at least one file and distinct destination names")
    if not stat.S_ISDIR(into.lstat().st_mode) or any(s.name == STAGING for s in sources):
        raise ValueError("Invalid destination or reserved staging name")
    partials = into / STAGING
    _directory(partials, create=True)
    if state is not None:
        state = Path(state)
        _directory(state, create=True)
        if any(
            (state / REPORT).resolve() in (s.resolve(), (into / s.name).resolve()) for s in sources
        ):
            raise ValueError("The status record overlaps the transfer")
        with _regular(state / ".asterlane-copy.lock", writable=True):
            if os.path.lexists(state / REPORT) and status(state) is None:
                raise ValueError("Refusing to replace an unrecognized status record")
            return _run(sources, into, state, partials, limit, plan)
    return _run(sources, into, None, partials, limit)


def _recover_copy(source, into, part, report):
    identity = source.lstat()
    destination = into.lstat()
    stage = part.parent.lstat()
    for attempt in range(7):
        try:
            current = source.lstat()
            if (
                not os.path.samestat(current, identity)
                or current.st_size != identity.st_size
                or current.st_mtime_ns != identity.st_mtime_ns
                or current.st_ctime_ns != identity.st_ctime_ns
                or not os.path.samestat(destination, into.lstat())
                or not os.path.samestat(stage, part.parent.lstat())
            ):
                raise ValueError("Transfer endpoints changed")
            _directory(part.parent)
            return _copy(source, into / source.name, part, report)
        except OSError as error:
            if attempt == 6 or error.errno not in TRANSIENT:
                raise
            delay = 2**attempt
            report.retry(report.done, delay)
            time.sleep(delay)


def _run(sources, into, state, partials, limit, plan=None):
    results = []
    for index, source in enumerate(sources, 1):
        report = _Progress(state, index, len(sources), limit)
        if plan is not None:
            report.expected = plan["sources"][index - 1][1], plan["volume"]
        key = hashlib.sha256(os.fsencode(source.name)).hexdigest()
        try:
            digest = _recover_copy(source, into, partials / key, report)
        except KeyboardInterrupt:
            try:
                retained = min(report.total, (partials / key).lstat().st_size)
            except OSError:
                retained = report.done
            report.report("paused", retained)
            raise
        except (OSError, ValueError):
            report.report("failed", report.done)
            raise
        report.report("verified", report.total, digest)
        results.append(digest)
    return results


def _manifest(sources, into, limit):
    if not 1 <= len(sources) <= 256 or len({s.name for s in sources}) != len(sources):
        raise ValueError("Select 1 to 256 distinct names")
    _Pacer(limit)
    destination = into.lstat()
    if not stat.S_ISDIR(destination.st_mode) or into.resolve() != into:
        raise ValueError("Use a direct destination path")
    revisions = []
    for path in sources:
        if path.resolve() != path or path.name == STAGING:
            raise ValueError("Use direct source paths")
        with _regular(path) as source:
            revisions.append([str(path), list(_stamp(source))])
    return {
        "kind": "copy-v1",
        "sources": revisions,
        "limit": limit,
        "into": str(into),
        "volume": [destination.st_dev, destination.st_ino],
    }


def batch(state, sources=(), into=None, limit=None, *, recover=False):
    """Retain an explicit plan until every destination passes readback."""
    if state is None or (recover and (sources or into is not None or limit is not None)):
        raise ValueError("Recovery requires only the original private state")
    state = Path(state).absolute()
    if state.resolve() != state:
        raise ValueError("Use a direct state path")
    _directory(state, create=not recover)
    note = state / "batch.json"
    with _regular(state / ".batch.lock", writable=True):
        if recover:
            with _regular(note, private=True) as f:
                if _stamp(f)[2] > 1048576:
                    raise ValueError("Oversized plan")
                data = json.loads(f.read(1048577))
            if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
                raise ValueError("Invalid plan")
            sources = [Path(item[0]) for item in data["sources"]]
            into, limit = Path(data["into"]), data["limit"]
        else:
            sources = [Path(path).absolute() for path in sources]
            into = Path(into).absolute()
        if (
            into.is_relative_to(state)
            or state.is_relative_to(into)
            or any(path.is_relative_to(state) for path in sources)
        ):
            raise ValueError("Use dedicated state outside the source and destination")
        plan = _manifest(sources, into, limit)
        if recover:
            if data != plan:
                raise ValueError("Endpoint or revision changed")
        else:
            encoded = json.dumps(plan).encode()
            if len(encoded) > 1048576:
                raise ValueError("Plan too large")
            with tempfile.NamedTemporaryFile(dir=state) as f:
                f.write(encoded)
                f.flush()
                os.fsync(f.fileno())
                os.link(f.name, note)
        result = run(sources, into, state, limit=limit, plan=plan)
        note.unlink()
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, help="private directory for optional progress")
    parser.add_argument("--limit-mib", type=int, help="adaptive MiB/s ceiling")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--remember", action="store_true")
    mode.add_argument("--recover", action="store_true")
    parser.add_argument("--into", type=Path, help="existing destination directory")
    parser.add_argument("sources", type=Path, nargs="*")
    args = parser.parse_args()
    if not args.recover and not (args.into and args.sources):
        parser.error("Provide --into and sources")
    try:
        if args.remember or args.recover:
            results = batch(
                args.state, args.sources, args.into, args.limit_mib, recover=args.recover
            )
        else:
            results = run(args.sources, args.into, args.state, limit=args.limit_mib)
    except (ValueError, OSError, TypeError, KeyError, IndexError, RecursionError) as exc:
        parser.exit(1, f"Queue stopped. Original files preserved. {exc}\n")
    except KeyboardInterrupt:
        parser.exit(
            130,
            "Queue interrupted. Use --recover with saved plans, otherwise repeat the original command.\n",
        )
    for index, digest in enumerate(results, 1):
        print(f"Verified {index}/{len(results)}  SHA-256 {digest}")


if __name__ == "__main__":
    main()
