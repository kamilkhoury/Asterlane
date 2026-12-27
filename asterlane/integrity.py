"""Local revision ledger for explicitly selected files. Decisions never change files."""

import argparse
import hashlib
import os
import sqlite3
import stat
import time
from contextlib import closing, contextmanager
from pathlib import Path


def _stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def fingerprint(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except FileNotFoundError:
        return "missing"
    with os.fdopen(fd, "rb") as source:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("Regular files only")
        digest = hashlib.sha256()
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
        if _stamp(before) != _stamp(os.fstat(fd)) or _stamp(before) != _stamp(path.lstat()):
            raise ValueError("File changed while reading")
        return digest.hexdigest()


@contextmanager
def ledger(directory):
    if os.name != "posix":
        raise ValueError("Private records require POSIX")
    directory = directory.absolute()
    for parent in reversed(directory.parents):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, os.getuid()):
            raise ValueError("Untrusted parent")
        if info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX:
            raise ValueError("Writable parent")
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Use a private ledger directory")
    file = directory / "ledger.sqlite"
    for suffix in ("", "-journal", "-shm", "-wal"):
        try:
            fd = os.open(
                str(file) + suffix,
                os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDWR | (0 if suffix else os.O_CREAT),
                0o600,
            )
        except FileNotFoundError:
            continue
        try:
            st = os.fstat(fd)
            if (
                not stat.S_ISREG(st.st_mode)
                or st.st_uid != os.getuid()
                or st.st_nlink != 1
                or st.st_mode & 0o077
            ):
                raise ValueError("Unsafe ledger file")
        finally:
            os.close(fd)
    with closing(sqlite3.connect(file, timeout=1)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute(
            "CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,path TEXT,stamp INTEGER,action TEXT,baseline TEXT,observed TEXT)"
        )
        db.execute("CREATE INDEX IF NOT EXISTS by_path ON events(path,id)")
        yield db


def _latest(db, path):
    return db.execute(
        "SELECT id,action,baseline,observed FROM events WHERE path=? ORDER BY id DESC LIMIT 1",
        (str(path),),
    ).fetchone()


def _append(db, path, action, baseline, observed):
    return db.execute(
        "INSERT INTO events(path,stamp,action,baseline,observed) VALUES(?,?,?,?,?)",
        (str(path), int(time.time()), action, baseline, observed),
    ).lastrowid


def observe(db, directory, path):
    path = path.absolute()
    if path.resolve().is_relative_to(directory.resolve()):
        raise ValueError("Cannot monitor the ledger")
    return record(db, path, fingerprint(path))


def record(db, path, value, *, stable=False):
    """Append a stable observation without superseding unchanged operator decisions."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        previous = _latest(db, path)
        if previous is None and value == "missing":
            raise ValueError("Initial baseline requires a present file")
        if stable and previous and previous[3] == value:
            return previous[:2]
        baseline = previous[2] if previous else value
        action = "baseline" if not previous else "match" if baseline == value else "review"
        return _append(db, path, action, baseline, value), action


def decide(db, ids, reopen=False):
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("Specify distinct event numbers")
    revisions = []
    with db:
        db.execute("BEGIN IMMEDIATE")
        for event_id in ids:
            result = db.execute("SELECT path FROM events WHERE id=?", (event_id,)).fetchone()
            if not result:
                raise ValueError("Unknown event")
            path = Path(result[0])
            current, action, baseline, value = _latest(db, path)
            if current != event_id or action != ("accepted" if reopen else "review"):
                raise ValueError("Stale or ineligible decision")
            if fingerprint(path) != value:
                raise ValueError("Observe again before deciding")
            if reopen:
                baseline = db.execute(
                    "SELECT baseline FROM events WHERE path=? AND id<? ORDER BY id DESC LIMIT 1",
                    (str(path), current),
                ).fetchone()[0]
            else:
                baseline = value
            revisions.append(_append(db, path, "review" if reopen else "accepted", baseline, value))
    return revisions


def _label(path):
    path = Path(path).absolute()
    return ascii(path.name) + "@" + hashlib.sha256(os.fsencode(path)).hexdigest()[:12]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("observe").add_argument("files", nargs="+", type=Path)
    commands.add_parser("history")
    for action in ("accept", "reopen"):
        commands.add_parser(action).add_argument("ids", type=int, nargs="+")
    args = parser.parse_args()
    try:
        with ledger(args.state) as db:
            if args.action == "observe":
                for file in args.files:
                    print(*observe(db, args.state, file), _label(file))
            elif args.action == "history":
                for row in db.execute(
                    "SELECT id,stamp,action,observed,path FROM events ORDER BY id"
                ):
                    print(*row[:4], _label(row[4]))
            else:
                print("Recorded", *decide(db, args.ids, args.action == "reopen"))
    except (ValueError, OSError, sqlite3.Error, OverflowError):
        parser.exit(1, "Check the private state, file stability and current event numbers.\n")


if __name__ == "__main__":
    main()
