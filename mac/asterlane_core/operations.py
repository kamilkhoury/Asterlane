"""Opt-in operation outcomes. Never store argv, resource paths or request details."""

import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


KINDS = {
    "Git": ("git",),
    "Package": ("brew", "npm", "pnpm", "yarn", "pip", "pip3", "pipx", "uv", "cargo"),
    "Sync": ("rsync", "rclone"),
    "CLI": ("curl", "wget", "scp", "sftp"),
    "Publisher": ("File publisher",),
}
TOOLS = {name: group for group, names in KINDS.items() for name in names}
VERBS = {
    "Git": ("clone", "fetch", "pull", "push", "submodule", "ls-remote"),
    "Package": ("install", "add", "update", "upgrade", "sync", "download", "fetch", "ci", "pack"),
    "Sync": ("copy", "sync", "move", "copyto", "check"),
}
STATES = ("Exit 0", "Failed", "Held", "Published", "Canceled", "Publisher ended")
FILENAME = "operation-receipts.json"
LIMIT = 256
LIFETIME = 7 * 86400


def labels(row):
    """The persisted labels form a closed vocabulary, including after replay."""
    tool, verb = row.get("tool"), row.get("verb")
    source = TOOLS.get(tool) if isinstance(tool, str) else None
    if source and source == row.get("source"):
        if source == "Publisher":
            return (tool, verb) if verb == "progress" else (None, None)
        if verb == "command" or verb in VERBS.get(source, ()):
            return tool, verb
    return None, None


def require_history(root):
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError()
    fd = os.open(root / "record-connections", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid()
                or st.st_mode & 0o077 or f.read(4) != b"on\n"):
            raise PermissionError()
        return st.st_ino, st.st_ctime_ns // 1000000


def permission(root):
    try:
        return require_history(root)
    except OSError:
        return None


def valid(row):
    if not isinstance(row, list) or len(row) != 6:
        return False
    uid, start, end, tool, verb, code = row
    if not (isinstance(uid, str) and re.fullmatch("[a-f0-9]{32}", uid)
            and type(start) is int and type(end) is int and 0 < start <= end < 2**53
            and isinstance(tool, str) and isinstance(verb, str)):
        return False
    if tool == "File publisher":
        return verb == "progress" and code in ("Published", "Canceled", "Publisher ended")
    return (tool in TOOLS and (verb == "command" or verb in VERBS.get(TOOLS[tool], ()))
            and (code == "Held" or type(code) is int and -255 <= code <= 255))


def load(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return []
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size > 65536):
            raise PermissionError()
        rows = json.loads(f.read(65537))
    if not isinstance(rows, list) or len(rows) > LIMIT or not all(valid(r) for r in rows):
        raise ValueError("Invalid operation receipts")
    return rows


def save(root, rows, report=None):
    """Serialize short concurrent completions without locking active commands."""
    consent = permission(root)
    if consent is None or not all(valid(r) for r in rows):
        return False
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    tmp = None
    try:
        for attempt in range(6):
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if attempt == 5:
                    return False
                time.sleep(.005)
        path = root / FILENAME
        now = time.time()
        history = load(path)
        # Reject future evidence without deleting prior outcomes after a clock change.
        indexed = {r[0]: r for r in history if now - r[2] / 1000 < LIFETIME}
        for row in rows:
            if consent[1] <= row[1] and 0 <= now - row[2] / 1000 < LIFETIME:
                indexed.setdefault(row[0], row)
        latest = sorted(indexed.values(), key=lambda r: -r[2])[:LIMIT]
        if latest == history:
            return True
        with tempfile.NamedTemporaryFile(mode="w", dir=root, delete=False) as out:
            tmp = Path(out.name)
            json.dump(latest, out, separators=(",", ":"))
        if permission(root) != consent:
            return False
        os.replace(tmp, path)
        tmp = None
        try:
            from asterlane_core import curl_report
            curl_report.save(root, consent, latest, report)
        except (OSError, ValueError, TypeError, RecursionError, ImportError):
            print("Peer report unavailable. Operation receipt retained.", file=sys.stderr)
        return True
    finally:
        os.close(fd)
        if tmp:
            tmp.unlink(missing_ok=True)


def _foreground(command):
    if not os.isatty(0) or not os.isatty(2) or os.tcgetpgrp(0) != os.getpgrp():
        return None
    path = shutil.which(command)
    if not path or os.ttyname(0) != os.ttyname(2):
        return None
    info = os.stat(path)
    return os.ttyname(0), path, info.st_dev, info.st_ino, info.st_ctime_ns


def admission(root, command, tool, wait):
    from asterlane_core.behavior import advice, UNAVAILABLE
    reason, ticket = advice(root, tool)
    if not wait or not reason or reason == UNAVAILABLE:
        return reason
    try:
        token = _foreground(command)
        if token is None:
            return reason
        print(reason, "One fresh check in 8 seconds. Press Control-C to cancel.", file=sys.stderr)
        start, tick = time.time(), time.monotonic()
        time.sleep(8)
        reason, _ = advice(root, tool, retry=(ticket, start, tick))
        if (not reason and 8 <= time.monotonic() - tick <= 10 and 8 <= time.time() - start <= 10
                and token == _foreground(command)):
            print("New observation clears the hold. Starting once.", file=sys.stderr)
            return None
    except (OSError, KeyboardInterrupt):
        return "Wait canceled. Command did not start."
    return reason or UNAVAILABLE


def run(root, command, guard=False, wait=False, label="", report=False):
    if not command:
        return 64
    peer = None
    if report:
        from asterlane_core import curl_report
        try:
            curl_report.validate(command)
        except ValueError:
            print("Use /usr/bin/curl --output NEW_FILE HTTPS_URL with --curl-report.", file=sys.stderr)
            return 64
    tool = Path(command[0]).name
    kind = TOOLS.get(tool)
    if kind in (None, "Publisher"):
        print("Choose a supported transfer tool.", file=sys.stderr)
        return 64
    verb = command[1] if len(command) > 1 and command[1] in VERBS.get(kind, ()) else "command"
    recording = permission(root)
    uid = secrets.token_hex(16)
    start = time.time_ns() // 1000000
    reason = None
    if recording:
        try:
            from asterlane_core.command_activity import record

            record(root, recording, uid, start, tool, verb, label)
        except (OSError, ValueError, TypeError, RecursionError, ImportError):
            print("Command start unavailable. Checking final receipt separately.", file=sys.stderr)
    if guard:
        reason = admission(root, command[0], tool, wait) if recording else "Private history unavailable"
    if reason:
        print(reason, file=sys.stderr)
        code = "Held"
    else:
        try:
            if report:
                code, peer = curl_report.download(command, bool(recording))
                if code:
                    print(f"curl exited with {code}. New output may be incomplete.", file=sys.stderr)
                if recording and peer is None:
                    print("curl supplied no usable peer report.", file=sys.stderr)
            else:
                proc = subprocess.Popen(command)
                while True:
                    try:
                        code = proc.wait()
                        break
                    except KeyboardInterrupt:
                        # The terminal signals the foreground group, including the child.
                        continue
        except OSError as exc:
            print(f"Could not start {tool} (error {exc.errno}).", file=sys.stderr)
            code = 127 if isinstance(exc, FileNotFoundError) else 126
    row = [uid, start, time.time_ns() // 1000000, tool, verb, code]
    try:
        endpoint = (uid, peer) if peer else None
        recorded = recording and permission(root) == recording and save(root, [row], endpoint)
    except (OSError, ValueError, RecursionError):
        recorded = False
    if not recorded:
        print("Asterlane could not record this operation.", file=sys.stderr)
    if reason:
        return 75
    return code if code >= 0 else 128 - code


class OperationLog:
    """Read the private spool on the existing file scan, off the sampling thread."""

    def __init__(self, root):
        self.root = root
        self.identity = None
        self.rows = []
        self.last_batch = None

    def scan(self, native, now):
        if not permission(self.root):
            self.__init__(self.root)
            return [], "Disabled"
        path = self.root / FILENAME
        try:
            ended = native.get("endedOperations", [])
            if not isinstance(ended, list) or len(ended) > 64:
                raise ValueError()
            if ended and ended != self.last_batch:
                if not all(valid(r) and r[3] == "File publisher" for r in ended):
                    raise ValueError()
                if not save(self.root, ended):
                    raise ValueError()
                self.last_batch = ended
            info = path.lstat()
            key = (info.st_dev, info.st_ino, info.st_size, info.st_ctime_ns)
            if key != self.identity:
                self.rows = load(path)
                self.identity = key
            if self.rows and now - self.rows[-1][2] / 1000 >= LIFETIME:
                if not save(self.root, []):
                    raise ValueError()
                self.identity = None
            return [row for row in self.rows if 0 <= now - row[2] / 1000 < LIFETIME], "Observing"
        except FileNotFoundError:
            self.identity, self.rows = None, []
            return [], "Observing"
        except (OSError, ValueError, RecursionError):
            return [], "Unavailable"


if __name__ == "__main__":
    args = sys.argv[1:]
    label = ""
    if args[:1] == ["--label"]:
        from asterlane_core.command_activity import LABEL

        if len(args)<2 or not LABEL.fullmatch(args[1]):
            sys.exit("Use a short display name without paths or URLs.")
        label = args[1]
        del args[:2]
    report = args[:1] == ["--curl-report"]
    if report:
        args.pop(0)
    guard = args[:1] == ["--guard"]
    if guard:
        args.pop(0)
    wait = guard and args[:1] == ["--wait"]
    if wait:
        args.pop(0)
    if len(args) < 2 or args[0] != "--":
        sys.exit("Usage: operations.py [--label NAME] [--curl-report] [--guard [--wait]] -- TOOL ARGUMENTS")
    sys.exit(run(Path.home() / "Library/Application Support/Asterlane", args[1:], guard, wait, label, report))
