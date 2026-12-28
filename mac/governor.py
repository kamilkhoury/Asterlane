"""macOS user-session scheduling. Run as a separate watchdog, without privileges."""

import ctypes as C
import os
import sys
import time
import select
import json
import fcntl
import re
from pathlib import Path

L = C.CDLL(None)


def identity(pid):
    a = (C.c_uint64 * 64)()
    info = (C.c_int32 * 24)()
    path = C.create_string_buffer(4096)
    if (
        pid <= 1
        or L.proc_pid_rusage(pid, 4, C.byref(a))
        or L.proc_pidinfo(pid, 4, 0, info, 96) != 96
        or L.proc_pidpath(pid, path, 4096) <= 0
    ):
        return
    return [a[10], os.fsdecode(path.value), info[23]]


def priority(pid, token, lower):
    now = identity(pid)
    if not now or now[:2] != token[:2] or now[2] != (31 if lower else 4):
        return False
    if L.setpriority(4, pid, 4096 if lower else 0):
        return False
    now = identity(pid)
    return bool(now and now[:2] == token[:2] and now[2] == (4 if lower else 31))


class Ledger:
    def __init__(self, d):
        self.file = d / "leases.json"
        self.lock = (d / "governor.lock").open("a")
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.rows = json.loads(self.file.read_text()) if self.file.exists() else {}
        self.sync({})

    def save(self):
        tmp = self.file.with_suffix(".new")
        tmp.write_text(json.dumps(self.rows))
        tmp.replace(self.file)

    def sync(self, want):
        errors = []
        for k, token in list(self.rows.items()):
            pid = int(k)
            now = identity(pid)
            if want.get(k) == token and now == token[:2] + [4]:
                continue
            if now and now[:2] == token[:2] and now[2] == 4 and not priority(pid, token, False):
                errors.append(k)
                continue
            if now is None:
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    pass
                else:
                    errors.append(k)
                    continue
            del self.rows[k]
            self.save()
        for k, token in want.items():
            if k in self.rows:
                continue
            pid = int(k)
            if identity(pid) != token or token[2] != 31:
                continue
            self.rows[k] = token
            self.save()
            if not priority(pid, token, True):
                errors.append(k)
                if identity(pid) != token[:2] + [4]:
                    del self.rows[k]
                    self.save()
        return errors


def serve(d):
    os.umask(0o077)
    ledger = Ledger(d)
    try:
        while True:
            if not select.select([sys.stdin], [], [], 12)[0]:
                ledger.sync({})
                continue
            line = sys.stdin.readline()
            if not line:
                break
            ts, want = json.loads(line)
            if abs(time.monotonic() - ts) > 6:
                want = {}
            err = ledger.sync(want)
            print(json.dumps([list(ledger.rows), err]), flush=True)
    finally:
        ledger.sync({})


protected = re.compile(
    r"hermes|llama|ollama|asterlane|pulse|codex|chatgpt|wispr|audio|capture|camera|webcam|zoom|facetime|meeting|teams|discord|obs\.app|virtualiz|docker|vmware|parallels|vpn|tailscale|backup|sync|transfer|download|password|security|firewall|postgres|mysql|redis|database|mongodb|ssh|rsync|dropbox|icloud|onedrive|music\.app|spotify|vlc\.app|quicktime|safari|firefox|chrome|brave|arc\.app|edge\.app|webkit|signal\.app|terminal\.app|iterm|finder\.app|remote desktop",
    re.I,
)
batch = re.compile(
    r"^(clang(\+\+)?(-\d+)?|rustc|swift-frontend|gcc(-\d+)?|cc1plus|esbuild|javac|tsc|go|compile|ld|ninja|zstd|xz|bzip2|gzip|zip|unzip|7zz|tar|sha256sum|shasum|blender)$"
)
compiler = re.compile(r"clang(?:\+\+)?(?:-\d+)?|rustc|swift-frontend|gcc(?:-\d+)?|cc1plus|javac")
archive81 = re.compile(r"^(?:g?zip|gunzip|pigz|zstd|xz|bzip2|unzip|7z[z]?|tar|ditto|bsdtar)$", re.I)
render81 = re.compile(
    r"^(?:blender(?:-launcher)?|cycles|ffmpeg|aerender|redshiftCmdLine|HandBrakeCLI|Compressor|Resolve|Final Cut Pro)$",
    re.I,
)


class Planner:
    def __init__(self):
        self.hot = {}
        self.until = 0
        self.start = {}
        self.rest = {}
        self.last = 0
        self.lastFocus = {}
        self.tokens = {}
        self.pressureAt = None
        self.cap = 0
        self.reason80 = ""

    def plan(self, s, front, apps, meta, enabled, pins, t):
        # meta maps same-user PID to [path,start time,nice]. Never use process titles for identity.
        self.guards = []
        notes = {}
        self.decisions = dict(reasons=notes, candidates=None, qualified=None, requested=0,
                              confirmed=None, summary="Waiting for reliable readings.")
        protected81 = set()
        for row in s["jobs"]:
            pid = row[1]
            if pid not in meta:
                continue
            name = os.path.basename(meta[pid][0])
            if render81.fullmatch(name):
                protected81.add(pid)
        urgent = (
            s.get("pressure") in ("Elevated", "Critical")
            or s.get("thermal") in ("Serious", "Critical")
            or s.get("chargePlan", {}).get("stage", 0) >= 3
        )
        parents = {r[1]: r[2] for r in s["jobs"]}
        children = set(parents.values())
        if t - self.last > 10:
            self.hot.clear()
            self.until = 0
        self.last = t
        if front:
            self.lastFocus[front] = t
        self.lastFocus = {k: v for k, v in self.lastFocus.items() if t - v < 15}
        self.rest = {k: v for k, v in self.rest.items() if v > t}
        reasons = []
        from intelligence import contention124

        cpu_hold = contention124(s, "cpu")
        disk_hold = contention124(s, "disk")
        if cpu_hold:
            reasons.append("CPU contention")
        if s.get("thermal") in ("Serious", "Critical"):
            reasons.append("thermal pressure")
        if s.get("pressure") in ("Elevated", "Critical"):
            reasons.append("memory pressure")
        if "Battery" in s["flags"] or s.get("chargePlan", {}).get("stage", 0) >= 1:
            reasons.append("battery conservation")
        if disk_hold:
            reasons.append("disk contention")
        gpu = s.get("gpuJobs") or {}
        gpu_hold = gpu.get("limited", False) and contention124(s, "gpu")
        if gpu_hold:
            reasons.append("shared GPU contention")
        # Expand in steps only during sustained saturation. Release at the first clean reading.
        if t - getattr(self, "pressureTick", t) > 10:
            self.pressureAt = None
        self.pressureTick = t
        if reasons and self.pressureAt is None:
            self.pressureAt = t
        if not reasons:
            self.pressureAt = None
        self.until = t + 1 if reasons else 0
        uncertain = any(
            r[0] in ("CPU", "RAM", "GPU") and r[2] == "Conflict" for r in s.get("checks", [])
        )
        if (
            s.get("schedulerDelayed")
            or not s.get("processScanValid", True)
            or uncertain
            or not enabled
            or not front
            or s.get("cpu") is None
            or s.get("pressure", "Unknown") == "Unknown"
            or s.get("thermal", "Unknown") == "Unknown"
        ):
            self.until = 0
            self.pressureAt = None
            self.cap = 0
            self.reason80 = "Observation"
            self.hot.clear()
            self.start.clear()
            self.tokens = {}
            if not enabled:
                self.decisions["summary"] = "Automatic scheduling is off."
            elif s.get("schedulerDelayed"):
                self.decisions["summary"] = "Process sample delayed. Waiting for a fresh scan."
            elif not s.get("processScanValid", True):
                self.decisions["summary"] = "Process scan incomplete. Changes withheld."
            elif uncertain:
                self.decisions["summary"] = "Conflicting resource readings. Changes withheld."
            elif not front:
                self.decisions["summary"] = "Foreground identity unavailable. Changes withheld."
            elif s.get("cpu") is None:
                self.decisions["summary"] = "Waiting for consecutive CPU readings."
            elif s.get("pressure", "Unknown") == "Unknown":
                self.decisions["summary"] = "Memory pressure unavailable."
            else:
                self.decisions["summary"] = "Thermal state unavailable."
            return {}, "Observe" if not enabled else "Waiting for fresh telemetry", []
        remote = s.get("origin", {}).get("allow", {})
        ssh = set(s.get("origin", {}).get("sshProtected", ()))
        ranks = []
        groups = {}
        visible = {r[1] for r in sorted(s["jobs"], key=lambda x: x[4] or 0, reverse=True)[:12]}
        hot = {}
        candidates = []

        def bundle(path):
            return path.split(".app/", 1)[0] if ".app/" in path else ""

        protectedBundles = {bundle(meta[p][0]) for p in self.lastFocus if p in meta}
        protectedBundles.discard("")
        for r in s["jobs"]:
            name, pid, parent, state, cpu = r[:5]
            k = str(pid)
            if pid not in meta:
                notes[k] = "Outside controllable process identities"
                continue
            if pid in s.get("origin", {}).get("preferred", ()):
                notes[k] = "Preferred peer · protected"
                continue
            if pid in ssh and pid not in remote:
                notes[k] = "SSH workload · protected"
                continue
            path, born, nice = meta[pid]
            session, path = remote.get(pid, (None, path))
            key = (pid, born)
            io = (r[7] or 0) + (r[8] or 0)
            if (
                pid <= 1
                or nice
                or "T" in state
                or "Z" in state
                or path.startswith(("/System/", "/usr/libexec/", "/sbin/", "/usr/sbin/"))
            ):
                notes[k] = "Manual priority" if nice else "System or inactive process"
                continue
            if protected.search(path) or bundle(path) in protectedBundles:
                notes[k] = "Recently foreground" if bundle(path) in protectedBundles else "Protected application"
                continue
            chain = set()
            x = pid
            while x > 1 and x not in chain:
                chain.add(x)
                x = parents.get(x, 0)
            if chain & protected81 or archive81.fullmatch(os.path.basename(path)) and not urgent:
                notes[k] = "Protected render tree" if chain & protected81 else "Protected compression"
                self.guards.append(
                    [
                        pid,
                        name,
                        "Render tree" if chain & protected81 else "Compression · normal priority",
                    ]
                )
                continue
            if (
                pid in children
                or chain.intersection(self.lastFocus)
                or any(pins.get(x) == meta[x][1] for x in chain if x in meta)
            ):
                notes[k] = ("Foreground tree" if chain.intersection(self.lastFocus)
                            else "Parent process" if pid in children else "User protection")
                continue
            ordinary = (
                chain.intersection(apps)
                and ".app/" in path
                and path.startswith(("/Applications/", str(Path.home()) + "/Applications/"))
            )
            worker = (
                parent > 1
                and parent in meta
                and path.startswith(("/opt/homebrew/", "/usr/local/", str(Path.home()) + "/"))
                and not re.search(
                    r"/Library/|/\.|agent|daemon|server|helper|guard|watch|proxy|gateway|remote|stream|render|ffmpeg|voice|video|qemu",
                    path,
                    re.I,
                )
            )
            if not (batch.fullmatch(os.path.basename(path)) or ordinary or worker or session):
                notes[k] = "No eligible workload policy"
                continue
            if any(
                protected.search(meta[x][0])
                and not re.search(r"/(Terminal|iTerm2?)\.app/", meta[x][0])
                for x in chain
                if x in meta and x != pid and x != session
            ):
                notes[k] = "Protected parent application"
                continue
            active = self.tokens.get(k, [None])[0] == born
            if active and t - self.start.get(k, t) >= 12:
                self.rest[key] = t + 18
            if key in self.rest:
                notes[k] = "Recovery · " + str(int(self.rest[key] - t) + 1) + "s"
                if session:
                    s["origin"]["rows"][pid][-1] = (
                        "Recovery · " + str(int(self.rest[key] - t) + 1) + "s"
                    )
                continue
            gpu_ms = gpu.get("scores", {}).get(k, [0])[0] if gpu_hold else 0
            notes[k] = "Below workload threshold"
            if gpu_hold and len(reasons) == 1 and gpu_ms < 30:
                continue
            if reasons == ["disk contention"] and io < 8e6:
                continue
            if active and reasons and cpu < 10 and io < 2e6 and gpu_ms < 30:
                notes[k] = "Low activity · releasing"
                self.rest[key] = t + (30 if session else 12)
                if session:
                    s["origin"]["rows"][pid][-1] = "Restoring · 30s recovery"
                continue
            if gpu_ms < 30 and cpu < (4 if active else 25) and io < (2e6 if active else 20e6):
                # Small, independent compiler leaves can saturate a core together.
                # Require complete local ancestry and a fresh per-interval reading.
                if (cpu_hold and not active and not session and parent in meta and x == 1
                        and not chain.intersection(ssh) and all(p in meta for p in chain)
                        and compiler.fullmatch(os.path.basename(path))
                        and len(r) > 12 and r[12] is not None and 4 <= r[12] < 25
                        and 4 <= cpu < 25 and not meta[parent][2]):
                    groups.setdefault((parent, meta[parent][1]), []).append((r[12], pid, name, born))
                if session:
                    if active:
                        # A low-priority runnable process may have been starved by the OS.
                        self.rest[key] = t + 30
                        s["origin"]["rows"][pid][-1] = "Restoring · 30s recovery"
                    else:
                        s["origin"]["rows"][pid][-1] = "Below sustained load threshold"
                continue
            hot[key] = self.hot.get(key, t)
            # Rank only contributions to the resource actually under pressure.
            contributions = []
            if cpu_hold or urgent or "battery conservation" in reasons:
                contributions.append(cpu)
            if disk_hold:
                contributions.append(
                    100 * io / max(1, (s.get("read") or 0) + (s.get("write") or 0))
                )
            if gpu_hold:
                contributions.append(gpu_ms / 10)
            score = round(max(contributions, default=0))
            candidates.append((score, pid, name, born, t - hot[key]))
        for family, workers in groups.items():
            if sum(w[0] for w in workers) < 100:
                continue
            for load, pid, name, born in workers:
                group_key = (pid, born, family)
                hot[group_key] = self.hot.get(group_key, t)
                candidates.append((round(load), pid, name, born, t - hot[group_key]))
                notes[str(pid)] = "Local build group · one core sustained" if t - hot[group_key] >= 8 else "Sampling local build group"
        self.hot = hot
        want = {}
        duration = t - self.pressureAt if self.pressureAt != None else 0
        severe = (
            s.get("pressure") == "Critical"
            or s.get("thermal") == "Critical"
            or s.get("chargePlan", {}).get("stage", 0) >= 3
        )
        cap = 0 if not reasons else 1
        if duration >= 14 and (contention124(s, "cpu", True) or severe):
            cap = 2
        if duration >= 26 and severe:
            cap = 3
        self.cap = min(cap, max(1, len(candidates) // 2)) if candidates else 0
        self.reason80 = (
            "No current contention"
            if not reasons
            else f"{duration:.0f}s sustained · limit {self.cap} · 12s leases"
        )
        if self.guards:
            self.reason80 += " · " + str(len(self.guards)) + " workload protections"
        # Do not rotate victims simply because a previous reduction altered their scores.
        for score, pid, name, born, age in sorted(
            candidates, key=lambda r: (str(r[1]) in self.tokens, r[0], r[1]), reverse=True
        ):
            k = str(pid)
            status = "Watching"
            notes[k] = ("No current contention" if not reasons else
                        "Measuring sustained work · 8s" if age < 8 else "Policy limit reached")
            if t < self.until and age >= 8 and len(want) < self.cap:
                token = identity(pid)
                if (
                    token
                    and token[0] == born
                    and token[1] == remote.get(pid, (None, meta[pid][0]))[1]
                    and (
                        token[2] == 31 or (token[2] == 4 and self.tokens.get(k) == token[:2] + [31])
                    )
                ):
                    want[k] = token[:2] + [31]
                    status = "Requested"
                else:
                    status = "OS policy protected"
            if status != "Watching":
                notes[k] = status
            ranks.append([name, pid, score, status])
        self.start = {
            k: self.start.get(k, t) if self.tokens.get(k) == v else t for k, v in want.items()
        }
        qualified = sum(age >= 8 and bool(reasons) for *_, age in candidates)
        summary = ("No current contention." if not reasons else
                   "No eligible workers above the workload threshold." if not candidates else
                   "Waiting for eight seconds of sustained work." if not qualified else
                   "No matching process passed OS identity and priority checks." if not want else
                   "Priority reductions requested. Checking OS readback.")
        visible.update(r[1] for r in ranks[:12])
        self.decisions.update(candidates=len(candidates), qualified=qualified, requested=len(want),
                              summary=summary, reasons={str(p): notes[str(p)] for p in visible})
        self.tokens = want
        return (
            want,
            ", ".join(reasons) or ("Recovery interval" if t < self.until else "Headroom available"),
            ranks[:12],
        )


if __name__ == "__main__":
    serve(Path(sys.argv[1]))


class Controller:
    def __init__(self, d, event):

        self.d = d
        self.event = event
        self.enabled = not (d / "observe").exists()
        self.pins = {}
        self.planner = Planner()
        self.previous = set()
        self.env = (0, set(), 0)
        self.meta = {}
        self.retry = 0
        self.launch()

    def launch(self):
        import subprocess

        d = self.d
        self.worker = subprocess.Popen(
            [sys.executable, "-IBu", __file__, str(d)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )

    def control(self, op, v):
        if op == "govern":
            if v == "off":
                (self.d / "observe").touch()
                self.enabled = False
            elif v == "on":
                (self.d / "observe").unlink(missing_ok=True)
                self.enabled = True
            self.event("System scheduling " + ("automatic" if self.enabled else "off"))
        elif op == "protect":
            pid, born = map(int, v.split("/"))
            if pid in self.meta and self.meta[pid][1] == born:
                if pid in self.pins:
                    del self.pins[pid]
                else:
                    self.pins[pid] = born
                self.event("PID " + str(pid) + (" protected" if pid in self.pins else " released"))

    def step(self, s, meta):
        t = time.monotonic()
        front, apps, when = self.env
        if t - when > 7:
            front = 0
        self.meta = meta
        if s.get("processScanValid", True):
            self.pins = {p: b for p, b in list(self.pins.items()) if p in meta and meta[p][1] == b}
        if "ts" in s:
            s["schedulerDelayed"] = not -1 <= time.time() - s["ts"] <= 7
        want, reason, ranks = self.planner.plan(s, front, apps, meta, self.enabled, self.pins, t)
        data = dict(
            protected81=self.planner.guards,
            enabled=self.enabled,
            decisions=self.planner.decisions,
            limit80=self.planner.cap,
            policy80=self.planner.reason80,
            reason=reason,
            ranks=ranks,
            active=[],
            pins=list(self.pins),
            ids={p: str(a[1]) for p, a in meta.items()},
            errors=[],
            eligible=len(meta),
        )
        try:
            if self.worker.poll() != None and t >= self.retry:
                self.retry = t + 20
                self.launch()
                want = {}
                data["decisions"].update(requested=0, summary="Watchdog restarted. Rechecking workers.")
                self.planner = Planner()
            self.worker.stdin.write(json.dumps([t, want]) + "\n")
            self.worker.stdin.flush()
            if not select.select([self.worker.stdout], [], [], 1)[0]:
                raise TimeoutError()
            active, errors = json.loads(self.worker.stdout.readline())
            # The watchdog also retains unresolved leases for rollback. Count only
            # requested identities with a matching, current background priority.
            pending = set(active) | set(want)
            active = [k for k in active if k in want and k not in errors
                      and identity(int(k)) == want[k][:2] + [4]]
            errors = sorted(set(errors) | (pending - set(active)))
            decisions = data["decisions"]
            if not errors:
                decisions["confirmed"] = len(active)
            if errors:
                decisions["summary"] = "Priority readback incomplete. Check the affected processes."
            elif active:
                decisions["summary"] = "Background priority confirmed by macOS."
            for k in active:
                decisions["reasons"][k] = "Reduced · confirmed by macOS"
            for k in errors:
                decisions["reasons"][k] = "Priority change unconfirmed"
            data.update(active=active, errors=errors)
            for k in set(active) - self.previous:
                self.event("Lowered PID " + k + " · " + reason)
            for k in self.previous - set(active) - set(errors):
                self.event("Released PID " + k + " · " + reason)
            if errors:
                self.event("Priority check failed · " + ", ".join(errors))
            self.previous = set(active) | (self.previous & set(errors))
        except Exception:
            data.update(reason="Watchdog unavailable", errors=["offline"])
            try:
                self.worker.stdin.close()
            except Exception:
                pass
        return data
