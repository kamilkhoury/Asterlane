"""Local observations and bounded, command-free completion receipts."""

import os
import re
import time
import sqlite3
import subprocess
import collections
import sys
from pathlib import Path


def profile(name):
    n = name.lower()
    for label, pattern in (
        ("Inference", "llama-server|ollama|mlx_lm.server"),
        ("Virtual machine", ".*virtualization.*|limactl|qemu.*|colima|docker.*"),
        ("Database", "postgres.*|mysqld|mongod|redis-server|sqlite3"),
        ("Transfer", "rsync|rclone|curl|scp|sftp|wget|ditto|cp|mv|fileproviderd|bird|cloudd"),
        ("Media", "ffmpeg|handbrakecli|avconvert|compressor|final cut pro|blender|davinci resolve"),
        (
            "Build",
            "xcodebuild|swiftc|swift-frontend|clang.*|cargo|rustc|ninja|make|tsc|esbuild|webpack|gradle",
        ),
        ("Runtime", "node|nodejs|npm|npx|python.*|bun|deno|java|ruby"),
        ("Backup", "backupd.*|tmutil"),
        ("Printing", "cupsd|lp|lpr"),
        ("Archive", "tar|zip|unzip|gzip|7z.*|xz"),
        ("Version control", "git.*"),
        (
            "Interactive",
            ".*chrome.*|safari.*|firefox.*|code.*|hermes.*|.*webkit.*|.*electron.*|terminal|iterm.*",
        ),
    ):
        if re.fullmatch(pattern, n):
            return label
    return "Other"


def audit(d):
    from asterlane_core.private_files import prepare_database

    prepare_database(d / "results.sqlite", create=True)
    db = sqlite3.connect(d / "results.sqlite", timeout=1)
    db.execute(
        "CREATE TABLE IF NOT EXISTS runs(t INTEGER, pid INTEGER, family TEXT, result INTEGER)"
    )
    return db


def supervise(d, cmd):
    # Do not take ownership of existing workers or persist command arguments.
    d.mkdir(exist_ok=True, parents=True, mode=0o700)
    if __name__ == "__main__":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
    import protection

    child = protection.start(d, cmd)
    while True:
        try:
            code = child.wait()
            break
        except KeyboardInterrupt:
            continue
    try:
        db = audit(d)
        with db:
            db.execute(
                "INSERT INTO runs VALUES(?,?,?,?)",
                (int(time.time()), child.pid, profile(Path(cmd[0]).name), code),
            )
            db.execute("DELETE FROM runs WHERE rowid<=(SELECT max(rowid)-200 FROM runs)")
        db.close()
    except Exception:
        print("Asterlane could not record the exit status.", file=sys.stderr)
    return code if code >= 0 else 128 - code


def receipts(d):
    from asterlane_core.private_files import prepare_database

    if not (d / "results.sqlite").is_file():
        return []
    prepare_database(d / "results.sqlite")
    db = sqlite3.connect((d / "results.sqlite").as_uri() + "?mode=ro", uri=True, timeout=0.05)
    try:
        return db.execute("select * from runs order by rowid desc limit 12").fetchall()
    finally:
        db.close()


def outcome(j):
    if j["state"] != "Done":
        return j["state"]
    if j.get("skip"):
        return "Partial · skipped entries"
    if j["kind"] == "SQLite backup":
        return "Database checked" if j.get("digest") else "Incomplete proof"
    if j["kind"] in ("Verified copy", "Snapshot"):
        return "Digest matched" if j.get("digest") else "Incomplete proof"
    if j["kind"] == "SHA-256":
        return "Digest computed" if j.get("digest") else "Incomplete proof"
    if j["kind"] == "Duplicates":
        return "Comparison finished"
    return "Scan finished"


def read_system():
    from asterlane_core.electrical import sleep_holds

    def run(*a):
        try:
            return subprocess.check_output(
                a, text=True, errors="replace", stderr=subprocess.DEVNULL, timeout=3
            )
        except Exception:
            return None

    raw = run("/usr/bin/tmutil", "status") or ""
    match = re.search(r"\bRunning\s*=\s*([01]);", raw)
    printing = run("/usr/bin/lpstat", "-W", "not-completed", "-o")
    assertions = run("/usr/bin/pmset", "-g", "assertions")
    return dict(
        at=int(time.time()),
        backup=("Running" if match[1] == "1" else "No active session") if match else "Unknown",
        printing=len(printing.splitlines()) if printing != None else None,
        sleepHolds=sleep_holds(assertions),
        holders=sorted(
            set(
                int(n)
                for n in re.findall(
                    r"pid (\d+)\(.*?\).*?(?:PreventUserIdleSystemSleep|PreventSystemSleep|PreventUserIdleDisplaySleep)",
                    assertions or "",
                )
            )
        ),
    )


class Tracker:
    def __init__(self):
        self.system = {}
        self.power_profiles = {}
        self.past = {}
        self.ended = collections.deque(maxlen=16)
        self.when = None

    def poll(self, stop):
        while not stop.is_set():
            self.system = read_system()
            from asterlane_core.electrical import profiles
            try:
                raw = subprocess.check_output(
                    ["/usr/bin/pmset", "-g", "custom"], timeout=1.5,
                    text=True, errors="replace", stderr=subprocess.DEVNULL,
                )
                self.power_profiles = profiles(raw, int(time.time()))
            except (OSError, subprocess.SubprocessError):
                pass  # The display expires the previous profile independently.
            stop.wait(60)

    def observe(self, s, meta, d):
        t = s["ts"]
        sysinfo = self.system
        if not 0 <= t - sysinfo.get("at", 0) < 90:
            sysinfo = {}
        parents = collections.Counter(r[2] for r in s["jobs"])
        scores = s.get("gpuJobs", {}).get("scores", {})
        front = set(s.get("apps", []))
        rows = {}
        live = {}
        counts = collections.Counter()
        if self.when == None or not 0 < t - self.when < 16:
            self.past = {}
        self.when = t
        for r in s["jobs"]:
            pid = r[1]
            key = (pid, meta[pid][1]) if pid in meta else None
            old = self.past.get(key)
            kind = old[0] if old else profile(r[10])
            if pid in front and kind == "Other":
                kind = "Desktop"
            hot = (
                (r[12] or 0) >= 2
                or (r[7] or 0) + (r[8] or 0) > 0
                or scores.get(str(pid), [0])[0] > 5
            )
            last = t if hot or not old else old[1]
            if key:
                live[key] = (kind, last, r[10])
            if not key:
                status = "Unknown"
                why = "No verified start identity"
            elif r[3].startswith("T"):
                status = "Paused"
                why = "Retains state"
            elif pid in s["control"]["pins"]:
                status = "Protected"
                why = "User protection"
            elif pid in sysinfo.get("holders", []):
                status = "Protected"
                why = "macOS power assertion"
            elif r[0] == "Qwen · Local":
                status = s["life"].get("state", "Unknown")
                why = s["life"].get("why", "Telemetry unavailable")
            elif kind in ("Virtual machine", "Database", "Backup", "Printing"):
                status = "Protected"
                why = "Persistent service or shared queue"
            elif parents[pid]:
                status = "Has children"
                why = f"{parents[pid]} observed children"
            elif hot:
                status = "Activity"
                why = "CPU, GPU or file activity"
            elif kind in ("Desktop", "Interactive") or pid in front:
                status = "Interactive"
                why = "Open session or unsaved work possible"
            elif r[12] == None:
                status = "Unknown"
                why = "Waiting for measurements"
            else:
                status = "Quiet"
                why = f"{t - last}s observed · no completion signal"
            counts[status] += 1
            rows[pid] = [kind, status, why]
        for (pid, birth), (kind, last, name) in self.past.items():
            if (pid, birth) in live:
                continue
            if pid not in meta:
                try:
                    os.kill(pid, 0)
                    continue
                except ProcessLookupError:
                    pass
                except OSError:
                    continue
            self.ended.appendleft(
                [t, pid, name, "PID reused" if pid in meta else "Exited · result unknown"]
            )
        self.past = live
        try:
            runs = receipts(d)
        except Exception:
            runs = None
        return dict(
            rows=rows, counts=dict(counts), ended=list(self.ended), runs=runs, system=sysinfo
        )


def evidence(s, meta):
    model = [r for r in s["jobs"] if r[0] == "Qwen · Local"]
    pids = {str(r[1]): str(meta[r[1]][1]) for r in model if r[1] in meta}
    b = s.get("broker", {})
    life = s.get("life", {})
    allowed = (
        bool(model)
        and len(pids) == len(model)
        and b.get("online") is False
        and s.get("clients") == []
        and life.get("state") == "Idle candidate"
        and life.get("quiet", 0) >= 120
        and life.get("ms") is not None
        and 0 <= life["ms"] <= 20
        and not s.get("held")
        and s.get("control", {}).get("enabled") is True
        and not any(r[1] in s["control"]["pins"] or r[3].startswith("T") for r in model)
        and not s.get("errors")
        and s["ai"].get("phase") == "Released"
        and s["ai"].get("stamp", 0) >= s["ts"] - life.get("elapsed", 0) - 15
    )
    return dict(
        at=s["ts"], pids=pids, quiet=life.get("quiet", 0), ready=allowed, log=s["ai"].get("stamp")
    )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import protection

    root = Path.home() / "Library/Application Support/Asterlane"
    if len(sys.argv) < 3 or sys.argv[1] not in ("--", "--service"):
        sys.exit("Usage: completion.py [-- | --service] executable [args...]")
    try:
        sys.exit(
            (protection.managed if sys.argv[1] == "--service" else supervise)(root, sys.argv[2:])
        )
    except (ValueError, OSError, sqlite3.Error) as e:
        print("Asterlane supervisor:", e, file=sys.stderr)
        sys.exit(126)
