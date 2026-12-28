"""Private advisory receipts for the explicit command-line downloader."""

import fcntl
import hashlib
import json
import os
import re
import stat
import tempfile
import time
import uuid

STATES = {"receiving", "verifying", "failed", "complete"}


def directory(root):
    folder = root / "cli14"
    folder.mkdir(mode=0o700, exist_ok=True)
    st = folder.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise PermissionError("Unsafe receipt directory")
    return folder


LIFETIME = 7 * 86400


def _key(path):
    return hashlib.sha256(os.fsencode(os.path.abspath(path))).hexdigest()


def _meta(st):
    return [st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_mode, st.st_uid, st.st_gid, st.st_ino]


def published(root, path, stream, before, after, digest):
    """Bind a finished hash to its exclusively published file. Rename can change ctime."""
    tmp = None
    try:
        final = os.fstat(stream.fileno())
        current = path.lstat()
        if (not stat.S_ISREG(final.st_mode) or final.st_nlink != 1
                or _meta(before) != _meta(after)
                or not before.st_dev == final.st_dev == current.st_dev
                or _meta(final) != _meta(current)
                or any(_meta(before)[i] != _meta(final)[i] for i in (0, 1, 3, 4, 5, 6))):
            return
        folder = directory(root)
        key = _key(path)
        lock = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            # Parallel completions can contend briefly. Never wait indefinitely.
            for attempt in range(6):
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if attempt == 5:
                        return
                    time.sleep(0.005)
            now = int(time.time())
            others = [(p.lstat().st_mtime_ns, p) for p in folder.iterdir()
                      if p.name != key and re.fullmatch("[0-9a-f]{64}", p.name)]
            for index, (ns, p) in enumerate(sorted(others, reverse=True)):
                if index >= 255 or ns // 10**9 <= now - LIFETIME:
                    p.unlink(missing_ok=True)
            with tempfile.NamedTemporaryFile(dir=folder, mode="w", delete=False) as f:
                tmp = f.name
                json.dump([now, _meta(final), digest], f)
            os.replace(tmp, folder / key)
            tmp = None
        finally:
            os.close(lock)
    except (OSError, ValueError):
        pass  # A lost receipt must not invalidate a completed transfer.
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def expected(root, path, meta):
    """Advisory comparison only. Never promote this record to a signed baseline."""
    try:
        if not (root / "cli14").is_dir():
            return None
        target = directory(root) / _key(path)
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            st = os.fstat(fd)
            if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1
                    or st.st_mode & 0o077 or st.st_size > 512):
                return None
            ts, saved, digest = json.loads(stream.read(513))
        if (type(ts) is int and 0 <= time.time() - ts < LIFETIME
                and isinstance(saved, list) and len(saved) == 7 and saved == list(meta)
                and all(type(n) is int for n in saved) and all(type(n) is int for n in meta)
                and saved[0] >= 0
                and stat.S_ISREG(saved[3]) and re.fullmatch("[0-9a-f]{64}", digest)):
            return saved[0], digest
    except (OSError, ValueError, TypeError, OverflowError):
        pass
    return None


class Receipt:
    def __init__(self, root):
        self.root = root
        self.key = uuid.uuid4().hex
        self.started = int(time.time())
        self.last = None
        self.size = 0
        self.total = None

    def __call__(self, **event):
        self.size = event.get("size", self.size)
        self.total = event.get("total", self.total)
        state = event.get("state")
        if state not in STATES:
            state = "verifying" if state == "Checking" else "receiving"
        if not event.get("state"):
            return
        now = int(time.time())
        if self.last == (state, now):
            return
        self.last = (state, now)
        try:
            folder = directory(self.root)
            with tempfile.NamedTemporaryFile(dir=folder, mode="w", delete=False) as f:
                json.dump([self.started, now, state, self.size, self.total], f)
            os.replace(f.name, folder / self.key)
        except OSError:
            pass  # Observability cannot block a transfer.


def read(root, now):
    if not (root / "cli14").exists():
        return []
    folder = directory(root)
    rows = []
    for path in folder.iterdir():
        if re.fullmatch("[0-9a-f]{64}", path.name):
            try:
                if now - path.lstat().st_mtime >= LIFETIME:
                    path.unlink(missing_ok=True)
            except OSError:
                pass
            continue
        if not re.fullmatch("[0-9a-f]{32}", path.name):
            continue
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                st = os.fstat(fd)
                if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_size > 512:
                    continue
                if now - st.st_mtime > 86400:
                    path.unlink(missing_ok=True)
                    continue
                start, ts, state, size, total = json.loads(stream.read(513))
            if (state not in STATES or not all(type(v) is int and 0 <= v < 2**53
                    for v in (start, ts, size)) or not start <= ts <= now
                    or (total is not None and (type(total) is not int or not size <= total < 2**53))
                    or (state not in ("failed", "complete") and now - ts > 30)):
                continue
            rows.append(dict(id=path.name, name="HTTPS job " + path.name[:8], app="Asterlane CLI",
                             start=start, ts=ts, state=state, bytes=size, total=total, rate=None))
        except (OSError, ValueError, TypeError):
            continue
    return rows
