"""Local, user-scoped policy for the Asterlane command supervisor."""

import hashlib
import os
import shutil
import sqlite3
import stat
import subprocess
import time
from pathlib import Path
from contextlib import contextmanager


@contextmanager
def store(root):
    root.mkdir(exist_ok=True, parents=True, mode=0o700)
    file = root / "protection.sqlite"
    if file.is_symlink():
        raise PermissionError("Invalid policy path")
    fd = os.open(file, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1:
            raise PermissionError("Unsafe policy store")
        os.fchmod(fd, 0o600)
    finally:
        os.close(fd)
    db = sqlite3.connect(file, timeout=0.4)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute(
            "CREATE TABLE IF NOT EXISTS rules(id INTEGER PRIMARY KEY AUTOINCREMENT,path TEXT UNIQUE,digest TEXT)"
        )
        db.execute("CREATE TABLE IF NOT EXISTS log(at INTEGER,action TEXT,name TEXT)")
        with db:
            yield db
    finally:
        db.close()


def record(db, action, name):
    db.execute("INSERT INTO log VALUES(?,?,?)", (int(time.time()), action, name))
    db.execute("DELETE FROM log WHERE rowid<=(SELECT MAX(rowid)-300 FROM log)")


def identify(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file() or not os.access(path, os.X_OK):
        raise PermissionError("Select an executable")

    def key(st):
        return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns

    with path.open("rb") as f:
        before = key(os.fstat(f.fileno()))
        digest = hashlib.sha256()
        for block in iter(lambda: f.read(1048576), b""):
            digest.update(block)
        if before != key(path.stat()) or before != key(os.fstat(f.fileno())):
            raise PermissionError("Executable changed")
    return str(path), digest.hexdigest(), before


def change(root, op, value):
    if op == "deny":
        path, digest, _ = identify(value)
    with store(root) as db:
        db.execute("BEGIN IMMEDIATE")
        if op == "deny":
            db.execute("INSERT OR IGNORE INTO rules(path,digest) VALUES(?,?)", (path, digest))
            record(db, "Rule active", Path(path).name)
        elif op == "allow":
            row = db.execute("SELECT path FROM rules WHERE id=?", (int(value),)).fetchone()
            if not row:
                raise ValueError("Rule no longer present")
            db.execute("DELETE FROM rules WHERE id=?", (int(value),))
            record(db, "Rule removed", Path(row[0]).name)
        else:
            raise ValueError("Invalid operation")


def launch(root, cmd, replace=False, **options):
    # Direct command only. Never pass the original PATH lookup to Popen.
    resolved = shutil.which(cmd[0])
    if not resolved:
        raise FileNotFoundError(cmd[0])
    path, digest, stamp = identify(resolved)
    with store(root) as db:
        db.execute("BEGIN IMMEDIATE")
        denied = db.execute(
            "SELECT 1 FROM rules WHERE path=? OR digest=?", (path, digest)
        ).fetchone()
        if denied:
            record(db, "Launch blocked", Path(path).name)
        else:
            st = os.stat(path)
            if stamp != (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns):
                raise PermissionError("Image changed before launch")
            if replace:
                os.execv(path, cmd)
            return subprocess.Popen([path, *cmd[1:]], **options)
    raise PermissionError("Asterlane blocked this supervised launch")


def start(root, cmd, **options):
    return launch(root, cmd, **options)


def snapshot(root, meta, visibility):
    with store(root) as db:
        rules = db.execute("SELECT id,path,digest FROM rules ORDER BY id DESC").fetchall()
        recent = db.execute("SELECT * FROM log ORDER BY rowid DESC LIMIT 8").fetchall()
    paths = {p: x[0] for p, x in meta.items()}
    paths.update({p: x[2] for p, x in visibility.items()})
    return dict(
        rules=[
            (i, path, digest, [pid for pid, x in paths.items() if x == path])
            for i, path, digest in rules
        ],
        recent=recent,
    )


def managed(root, cmd, grace=60):
    """Optional service contract on a dedicated socket. Only the child may drain itself."""
    import socket
    import selectors
    import secrets

    parent, child = socket.socketpair()
    with parent, child, selectors.DefaultSelector() as sel:
        p = start(
            root,
            cmd,
            pass_fds=(child.fileno(),),
            env=dict(os.environ, ASTERLANE_CONTROL_FD=str(child.fileno())),
        )
        child.close()
        sel.register(parent, selectors.EVENT_READ)
        deadline = None
        token = None
        requested = False
        buffer = b""
        while p.poll() is None:
            try:
                if sel.select(0.25):
                    data = parent.recv(512)
                    if not data:
                        break
                    buffer += data
                    if len(buffer) > 4096:
                        break
                    while b"\n" in buffer:
                        line, buffer = buffer.split(b"\n", 1)
                        if line == b"RELEASED" and not requested:
                            deadline = time.monotonic() + grace
                            token = None
                        elif (
                            token
                            and line == b"DRAINED " + token
                            and not buffer
                            and time.monotonic() < deadline
                            and not (root / "observe").exists()
                            and not requested
                        ):
                            parent.sendall(b"RETIRE " + token + b"\n")
                            requested = True
                            token = deadline = None
                        else:
                            token = deadline = None
                now = time.monotonic()
                if deadline is not None and now >= deadline:
                    if buffer or token or (root / "observe").exists():
                        deadline = token = None
                    else:
                        token = secrets.token_hex(16).encode()
                        parent.sendall(b"CHECK " + token + b"\n")
                        deadline = now + 3
            except (OSError, KeyboardInterrupt):
                break
        parent.close()
        while True:
            try:
                code = p.wait()
                break
            except KeyboardInterrupt:
                continue
        try:
            with store(root) as db:
                record(
                    db,
                    ("Retired cleanly" if requested and code == 0 else "Service exit " + str(code)),
                    Path(cmd[0]).name,
                )
        except (sqlite3.Error, OSError):
            pass
        return code if code >= 0 else 128 - code
