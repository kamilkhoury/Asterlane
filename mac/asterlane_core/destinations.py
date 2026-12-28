"""Local, opt-in file locations. Transfer and shared history stay redacted."""

from contextlib import contextmanager
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import stat
import time

LIMIT = 256
AGE = 7 * 86400
FOLDER = "DownloadLocations136"
MARKER = "remember-destinations136"
_NAME = re.compile(r"[0-9a-f]{32}\.json")
_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
_FIELDS = {"id", "path", "host", "ts", "dev", "ino", "size", "mtime", "directory"}


def _private(st, directory=False):
    return (st.st_uid == os.getuid() and
            stat.S_IMODE(st.st_mode) == (0o700 if directory else 0o600) and
            (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode) and st.st_nlink == 1))


def _permission(root):
    try:
        if root is None or not _private(root.lstat(), True):
            return None
        with os.fdopen(os.open(root / MARKER, _FLAGS), "rb") as stream:
            st = os.fstat(stream.fileno())
            if _private(st) and stream.read(4) == b"on\n":
                return st.st_dev, st.st_ino, st.st_ctime_ns
    except (OSError, ValueError):
        pass
    return None


def enabled(root):
    return _permission(root) is not None


@contextmanager
def _locked(root, create=False):
    path = root / FOLDER
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(path, _FLAGS | os.O_DIRECTORY)
    try:
        if not _private(os.fstat(fd), True):
            raise PermissionError
        for i in range(5):
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if i == 4:
                    raise
                time.sleep(0.005)
        yield fd
    finally:
        os.close(fd)


def _host(value):
    if not isinstance(value, str) or len(value) > 253:
        return False
    if ":" in value:
        return "%" not in value and ipaddress.ip_address(value).version == 6
    return not value or all(re.fullmatch(r"[a-zA-Z0-9_-]{1,63}", label)
                            for label in value.rstrip(".").split("."))


def _valid(row, uid):
    if not isinstance(row, dict) or row.get("id") != uid:
        return False
    if row.get("source") == "File observation":
        if set(row) != _FIELDS | {"source"}:
            return False
    elif set(row) != _FIELDS:
        return False
    p = row["path"]
    return (isinstance(p, str) and p.startswith("/") and len(os.fsencode(p)) <= 4096
            and p.isprintable() and not any(c in p for c in ("?", "\\", "://", "\x00"))
            and all(v not in ("", ".", "..") for v in p[1:].split("/"))
            and _host(row["host"]) and type(row["directory"]) is bool
            and all(type(row[k]) is int and 0 <= row[k] < 2**64
                    for k in ("ts", "dev", "ino", "size", "mtime")))


def _read(fd, name):
    with os.fdopen(os.open(name, _FLAGS, dir_fd=fd), "rb") as stream:
        st = os.fstat(stream.fileno())
        if not _private(st) or st.st_size > 16384:
            return None
        row = json.loads(stream.read(16385))
        return row if _valid(row, name[:-5]) else None


def _inventory(fd, now):
    rows = {}
    with os.scandir(fd) as entries:
        for i, entry in enumerate(entries):
            if i > LIMIT * 2:
                raise ValueError("Unexpected location store size")
            if not _NAME.fullmatch(entry.name):
                continue
            try:
                row = _read(fd, entry.name)
                if row and 0 <= now - row["ts"] < AGE:
                    rows[row["id"]] = row
                elif row and now - row["ts"] >= AGE:
                    os.unlink(entry.name, dir_fd=fd)
            except (OSError, ValueError, TypeError, RecursionError):
                continue
    return rows


def _trim(fd, rows):
    surplus = len(rows) - LIMIT
    if surplus > 0:
        for key in sorted(rows, key=lambda k: (rows[k]["ts"], k))[:surplus]:
            os.unlink(key + ".json", dir_fd=fd)
            del rows[key]


def records(root, now):
    grant = _permission(root)
    if grant:
        try:
            with _locked(root) as fd:
                rows = _inventory(fd, now)
                _trim(fd, rows)
                if _permission(root) == grant:
                    return rows
        except (OSError, ValueError, TypeError):
            pass
    return {}


def _write(fd, row):
    name = row["id"] + ".json"
    tmp = "." + secrets.token_hex(16)
    stream = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
    try:
        with os.fdopen(stream, "wb") as out:
            out.write(json.dumps(row, ensure_ascii=False).encode())
        os.replace(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)
    finally:
        try:
            os.unlink(tmp, dir_fd=fd)
        except FileNotFoundError:
            pass


def _row(uid, path, ts, host, expected):
    path = Path(path)
    if not re.fullmatch("[0-9a-f]{32}", uid) or not path.is_absolute():
        return None
    info = path.lstat()
    directory = stat.S_ISDIR(info.st_mode)
    if not directory and not (stat.S_ISREG(info.st_mode) and info.st_nlink == 1):
        return None
    if expected and (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != expected:
        return None
    if path.resolve(strict=True) != path:
        return None
    row = dict(id=uid, path=str(path), host=host, ts=int(ts), dev=info.st_dev,
               ino=info.st_ino, size=info.st_size, mtime=int(info.st_mtime), directory=directory)
    return row if _valid(row, uid) else None


def _commit(root, grant, additions):
    if not additions:
        return
    now = time.time()
    with _locked(root, create=True) as fd:
        if _permission(root) != grant:
            return
        rows = _inventory(fd, now)
        for row in additions:
            key = row["id"]
            old = rows.get(key)
            if not 0 <= now - row["ts"] < AGE or old == row:
                continue
            if old:
                if (old.get("source") != "File observation" or old.get("source") != row.get("source")
                        or old["dev"] != row["dev"] or old["ino"] != row["ino"]
                        or old["ts"] > row["ts"]):
                    continue
            else:
                # A malformed or linked sidecar is not ours to overwrite.
                try:
                    os.stat(key + ".json", dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    continue
            if _permission(root) != grant:
                return
            _write(fd, row)
            rows[key] = row
        _trim(fd, rows)


def record(root, uid, path, ts, host="", *, expected=None):
    """Failure to record a location must never alter the transfer outcome."""
    try:
        grant = _permission(root)
        if grant:
            row = _row(uid, path, ts, host, expected)
            if row:
                _commit(root, grant, [row])
    except (OSError, TypeError, ValueError, OverflowError, RuntimeError):
        pass


def observed(root, events):
    """Write a bounded batch once per folder pass. No claim about download completion."""
    grant = _permission(root)
    if not grant:
        return
    additions = []
    for uid, path, ts, expected in events:
        try:
            row = _row(uid, path, ts, "", expected)
            if row and not row["directory"]:
                additions.append(dict(row, source="File observation"))
        except (OSError, ValueError, TypeError, OverflowError, RuntimeError):
            continue
    try:
        _commit(root, grant, additions)
    except (OSError, ValueError, TypeError, RuntimeError):
        pass
