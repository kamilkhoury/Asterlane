"""Shared execution-host queue. No listener, remote shell, saved commands or signals."""

import os
import sys
import time
import json
import hashlib
import contextlib
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from asterlane_core.demand import RAM_FLOOR, RAM_SOFT, ceiling
from asterlane_core.measurements import current, numeric

if os.name == "nt":
    import msvcrt
else:
    import fcntl
if sys.platform == "darwin" and os.getenv("ASTERLANE_PORTABLE") != "1":
    import pwd
    from governor import identity

    ROOT = Path(pwd.getpwuid(os.getuid()).pw_dir) / "Library/Application Support/Asterlane"
else:
    import psutil

    ROOT = Path.home() / ".asterlane"

    def identity(pid):
        try:
            return [psutil.Process(pid).create_time()]
        except psutil.Error:
            return None


KINDS = ("types", "tests", "compute", "media", "transfer", "build")


def digest(items):
    return hashlib.sha256(json.dumps(items, ensure_ascii=True).encode()).hexdigest()


def save(p, data):
    with tempfile.NamedTemporaryFile(dir=p.parent, delete=False, mode="w") as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, p)


def alive(pid, birth):
    t = identity(pid)
    if t:
        return t[0] == birth
    if os.name == "nt":
        return psutil.pid_exists(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


@contextlib.contextmanager
def transaction(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    p = root / "dispatch.json"
    from asterlane_core.private_files import private_file

    with private_file(root / "dispatch.lock") as lock:
        if os.name == "nt":
            if not lock.tell():
                lock.write(b"0")
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            fcntl.flock(lock, fcntl.LOCK_EX)
        q = json.loads(p.read_text()) if p.exists() else dict(jobs=[], duplicates=0)
        q["jobs"] = [
            j
            for j in q["jobs"]
            if alive(j["pid"], j["birth"]) and (j["running"] or alive(j["watch"], j["stamp"]))
        ]
        yield q
        if not p.exists() or json.loads(p.read_text()) != q:
            save(p, q)


def census(jobs, origin):
    parents = {r[1]: r[2] for r in jobs}
    tasks = {}
    for pid, row in origin.get("rows", {}).items():
        if row[1] in ("Type check", "TypeScript", "Vitest run"):
            tasks[pid] = "tests" if row[1] == "Vitest run" else "types"
    found = []
    for pid, kind in tasks.items():
        chain = []
        p = pid
        while p > 1 and p not in chain and len(chain) < 48:
            chain.append(p)
            p = parents.get(p, 0)
        if not any(x in tasks for x in chain[1:]):
            found.append([kind, chain])
    return found


def limit(a, now):
    if not isinstance(a, dict) or not current(now, a.get("ts"), 15):
        return 0, "Waiting for fresh telemetry"
    if a.get("block") is not False or a.get("backgroundHold") is not False:
        return 0, a.get("hold") or "Continuity hold"
    if not numeric(a.get("budget")) or a["budget"] < RAM_FLOOR:
        return 0, "RAM reserve"
    h = a.get("headroom124", {})
    if not isinstance(h, dict):
        return 0, "Unverified processor capacity"
    soft, hard = h.get("soft", 78), h.get("hard", 95)
    if h.get("conflict") or not numeric(soft) or not numeric(hard, 100) or not 0 < soft < hard:
        return 0, "Unverified processor capacity"
    if not numeric(a.get("cpu"), 100) or a["cpu"] >= hard:
        return 0, "CPU saturation or unavailable"
    cap = ceiling(a, now)
    if cap == 0:
        return 0, "Demand forecast hold"
    if a.get("busy", True) or a["cpu"] >= soft or a["budget"] < RAM_SOFT:
        return 1, "Reduced capacity"
    if cap == 1:
        return 1, "Demand forecast limit"
    return 2, "Normal capacity"


def usage(a, jobs):
    active = {j["pid"]: j["kind"] for j in jobs if j["running"]}
    external = [k for k, chain in a.get("external", []) if not active.keys() & set(chain)]
    return list(active.values()) + external


def decide(q, a, j, now):
    cap, reason = limit(a, now)
    if not cap:
        return reason
    used = usage(a, q["jobs"])
    if len(used) >= cap:
        return "Shared limit"
    if j["kind"] in used:
        return "Category occupied"
    for item in q["jobs"]:
        if item == j:
            break
        if not item["running"] and item["kind"] not in used:
            return "Earlier request"
    return ""


def status(root, a):
    p = root / "dispatch.json"
    q = json.loads(p.read_text()) if p.exists() else dict(jobs=[], duplicates=0)
    jobs = [
        j
        for j in q["jobs"]
        if alive(j["pid"], j["birth"]) and (j["running"] or alive(j["watch"], j["stamp"]))
    ]
    now = time.time()
    cap, reason = limit(a, now)
    used = usage(a, jobs)
    return dict(
        cap=cap,
        reason=reason,
        counts=[used.count(k) for k in KINDS],
        kinds=KINDS,
        used=len(used),
        free=max(0, cap - len(used)),
        duplicates=q["duplicates"],
        rows=[
            [
                j["pid"],
                j["source"],
                j["kind"],
                int(now - j["ts"]),
                "Running" if j["running"] else j["reason"],
            ]
            for j in jobs
        ],
    )


def wait(root, kind, key, pid, source, interval=2):
    token = identity(pid)
    own = identity(os.getpid())
    if not token or not own:
        raise RuntimeError("Cannot identify launcher")
    j = dict(
        pid=pid,
        birth=token[0],
        kind=kind,
        key=key,
        watch=os.getpid(),
        stamp=own[0],
        source=source,
        ts=time.time(),
        running=False,
        reason="Waiting",
    )
    first = True
    while True:
        if not alive(pid, j["birth"]):
            return 75
        with transaction(root) as q:
            if first:
                if any(x["key"] == key for x in q["jobs"]):
                    q["duplicates"] += 1
                    print(
                        "Asterlane: matching request already queued or running. Retry after completion.",
                        file=sys.stderr,
                    )
                    return 75
                q["jobs"].append(j)
                first = False
            else:
                j = next(
                    x
                    for x in q["jobs"]
                    if x["key"] == key and x["birth"] == j["birth"] and x["pid"] == pid
                )
            try:
                a = json.loads((root / "dispatch-health.json").read_text())
            except (OSError, ValueError):
                a = {}
            j["reason"] = decide(q, a, j, time.time())
            if not j["reason"]:
                j["running"] = True
                return 0
        time.sleep(interval)


def main(args):
    if args[:1] == ["gpu"]:
        import placement80

        return placement80.launch(ROOT, args[1:])
    if args == ["status"]:
        print(
            json.dumps(
                status(ROOT, json.loads((ROOT / "dispatch-health.json").read_text())), indent=2
            )
        )
        return 0
    if len(args) < 3 or args[0] not in ("run", "shell") or args[1] not in KINDS:
        print(
            "Usage: coordinated.py run types|tests|build|media|transfer|compute COMMAND ...  or  status",
            file=sys.stderr,
        )
        return 64
    mode, kind, *cmd = args
    pid = os.getppid() if mode == "shell" else os.getpid()
    script = Path(cmd[0]).resolve()

    def inputs():
        if mode == "shell":
            sha = script.parent / (Path(cmd[1]).name + ".sha") if len(cmd) > 1 else None
            return [
                hashlib.sha256(script.read_bytes()).hexdigest(),
                hashlib.sha256(sha.read_bytes()).hexdigest() if sha and sha.is_file() else None,
            ]
        return []

    snapshot = inputs()
    # Different log destinations do not make the same test selection different work.
    request = cmd
    if mode == "shell":
        request = cmd[1:]
        if script.name == "vt.sh" and len(request) >= 2:
            request = request[:1] + request[2:]
    key = digest([kind, str(script) if mode == "shell" else os.getcwd(), request, snapshot])
    rc = wait(ROOT, kind, key, pid, "SSH" if os.getenv("SSH_CONNECTION") else "Local / unknown")
    if rc:
        return rc
    if snapshot != inputs():
        print("Asterlane: launcher or revision changed while queued. Resubmit.", file=sys.stderr)
        return 75
    if mode == "run" and os.name == "nt":
        import subprocess

        return subprocess.call(cmd)
    if mode == "run":
        if sys.platform == "darwin" and os.getenv("ASTERLANE_PORTABLE") != "1":
            import acceleration

            cmd = acceleration.route(cmd, ROOT, "SSH" if os.getenv("SSH_CONNECTION") else "Local")
        import protection

        protection.launch(ROOT, cmd, replace=True)
    return 0


if __name__ == "__main__":
    os.umask(0o077) if sys.argv[1:2] == ["shell"] else None
    sys.exit(main(sys.argv[1:]))
