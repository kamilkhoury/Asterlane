import time
import os
import sys
import subprocess as sp
import re
import collections
import json
import sqlite3
import threading
import plistlib
import signal
import uuid
import shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from governor import Controller
from asterlane_core import electrical, macos
from asterlane_core.macos import io as io, signed as signed, project as project
from asterlane_core.macos import cmd, sysval, gpu, ticks, memory, network, usage
from asterlane_core.scheduling import ResourcePolicy, pick, preview
from insight import network_summary, Diagnosis, Radios, Speeds
from hardware import core_load
import network90
import topology80
import performance80
import intelligence
import universal
import coordinated
from wave_monitor import WaveMonitor
from asterlane_core.episodes import Episodes
from asterlane_core.workload_trails import Trails
import origin
import observatory
import devices
import protection
import digest_worker
import completion
import recovery
import continuity
import broker
import lifecycle
from diagnostics import GuardedLock, GPUTracker, WaitStudy

gpu_jobs = GPUTracker()
wait_study = WaitStudy()
journal = False
ioError = None
cont = None
gateway = None
radios = Radios()
os.umask(0o077)
from setup122 import installation
from inference121 import default_config

HOME = Path.home()
model_root, service_label = installation(HOME)
W = Path(os.environ.get("ASTERLANE_ROOT", model_root))
P = W / "AI/Private"
D = HOME / "Library/Application Support/Asterlane"
wave_monitor = WaveMonitor(D / "Waves")
N = os.cpu_count()
M = 1 << 20
G = 1 << 30


def read(p):
    try:
        return json.loads(p.read_bytes())
    except Exception:
        return {}


from powerguard import ChargePlan
from inventory46 import Inventory

inventory = Inventory()
condition = {}
power_health = {}
low_power = (None, None)


def power():
    return macos.power(condition, monitor=True)


def process_rows(last, dt, observations=None, priorities=None):
    return macos.process_rows(W, last, dt, observations, priorities)


def healthWorker():
    global condition, power_health
    while not stop.is_set():
        try:
            info = json.loads(
                cmd("/usr/sbin/system_profiler", "SPPowerDataType", "-json", timeout=8)
            )["SPPowerDataType"]
            ups = next((i["sppower_ups_installed"] for i in info if "sppower_ups_installed" in i), None)
            at = int(time.time())
            power_health = dict(healthAt=at, upsInstalled={"TRUE": True, "FALSE": False}.get(ups))
            h = next(i["sppower_battery_health_info"] for i in info if "sppower_battery_health_info" in i)
            condition = dict(
                condition=h.get("sppower_battery_health"),
                maximum=h.get("sppower_battery_health_maximum_capacity"),
                healthAt=at,
            )
        except Exception:
            condition = {}
        stop.wait(300)


import disk124
import integrate124
import ports125
from asterlane_core.peer_inspection import Inspector
from asterlane_core import smb_sessions, smb_transport
import storage95
import iot96
import field10
import spectrum10

receiver10 = spectrum10.Reader()
hub96 = iot96.Manager()
mount95 = ({}, {}, 0)


def volumes():
    return storage95.shares(cmd, D)[0]


# Use the runtime alias for a verified local preset, keeping the external ID private.
try:
    local_profile = default_config()
except ValueError:
    local_profile = {}


def ai(speed, t):
    g = read(P / "guard/status.json")
    r = dict(
        guard=g.get("mode"),
        guardStamp=g.get("time"),
        checks=g.get("checks", {}),
        warnings=g.get("warnings", []),
    )
    r.update(speed.activity(t))
    try:
        cfg = (W / "Hermes-Agent/profile/config.yaml").read_text()
        r["context"] = int(re.search(r"context_length:\s*(\d+)", cfg)[1])
        r["model"] = re.search(r'default:\s*["\x27]?([\w.-]+)', cfg)[1]
        if local_profile.get("preset") == r["model"]:
            r["model"] = local_profile["model"]
        r["threshold"] = float(re.search(r"threshold:\s*([\d.]+)", cfg)[1])
    except Exception:
        pass
    return r


class Policy(ResourcePolicy):
    def update(self, s):
        return super().update(s, cont.config["disk"] * 1e9 if cont else None)


events = collections.deque(maxlen=100)
lock = GuardedLock("work queue")
queue = []
mode = "Adaptive"
preference = "Balanced"
thermal = "Unknown"
focus = ""
visible = True
nas = {}
nasStamp = 0
lastSample = {}
history = []
requested = "1h"
actions = []
stop = threading.Event()
sensors14 = None


def event(msg):
    with lock:
        events.appendleft([int(time.time()), msg])


storageCheck = {}


def checkStorage():
    device = cmd("/bin/df", "-k", str(HOME)).splitlines()[-1].split()[0]
    if not device.startswith("/dev/"):
        raise ValueError()
    info = plistlib.loads(
        sp.check_output(["/usr/sbin/diskutil", "info", "-plist", device], timeout=5)
    )
    live = shutil.disk_usage(HOME)
    total, free, used = [
        info[k] for k in ("APFSContainerSize", "APFSContainerFree", "CapacityInUse")
    ]
    if not 0 <= used <= total - free <= total:
        raise ValueError()
    return dict(
        at=int(time.time()),
        device=device,
        total=total,
        free=free,
        used=used,
        observed=live.free,
        health=observatory.disk_health(info),
        match=total == live.total and abs(live.free - free) <= 64 * 1024**2,
    )


def storageWorker():
    global storageCheck
    while not stop.is_set():
        try:
            storageCheck = checkStorage()
        except Exception:
            storageCheck = {}
        stop.wait(30)


def mountWorker():
    global nas, nasStamp, mount95
    while not stop.is_set():
        try:
            mount95 = storage95.shares(cmd, D)
            nas, _, nasStamp = mount95
        except Exception:
            pass
        stop.wait(10)


def persist():
    global ioError
    if journal:
        try:
            recovery.ledger(D, queue)
            ioError = None
        except Exception:
            ioError = "Queue journal unavailable"


def add(path, kind=None, dest=None):
    if not kind:
        kind = "Inventory" if Path(path).is_dir() else "SHA-256"
    q = recovery.job(kind, path, dest)
    with lock:
        if len([x for x in queue if x["state"] not in recovery.terminal]) >= 12:
            return event("Queue full")
        if q.get("dest") and any(
            x["state"] not in recovery.terminal and x.get("dest") == q["dest"] for x in queue
        ):
            return event("Destination already queued")
        queue.append(q)
        persist()
        if ioError:
            queue.pop()
            return event(ioError)
        event("Added " + kind + " job")


# Queue revisions live only for this worker and are consumed under the queue lock.
# A byte counter advancing must not invalidate a user's intent to pause the job.
queue_revisions = {}
queue_receipts = []


def queue_signature(job, now):
    return (
        job["kind"], job["name"], job["since"], job["state"],
        job.get("attempt"), job["pin"], job["pin"] > now,
    )


def queue_snapshot(now):
    rows = []
    live = {}
    for index, job in enumerate(queue):
        if job["state"] in recovery.terminal and index < len(queue) - 25:
            continue
        row = {k: v for k, v in job.copy().items()
               if k not in ("path", "dest", "identity", "_blocked")}
        if job["state"] not in recovery.terminal:
            key = job["id"]
            sig = queue_signature(job, now)
            previous = queue_revisions.get(key)
            if not previous or previous[0] != sig:
                previous = (sig, uuid.uuid4().hex)
            live[key] = previous
            row["revision126"] = previous[1]
        rows.append(row)
    queue_revisions.clear()
    queue_revisions.update(live)
    return rows


def queue_command(command, now):
    # Caller owns lock through validation, mutation and durable commit.
    key = command.get("value")
    revision = command.get("revision126")
    op = command.get("op")
    if not (isinstance(key, str) and re.fullmatch("[0-9a-f]{16}", key)
            and isinstance(revision, str) and re.fullmatch("[0-9a-f]{32}", revision)):
        return False

    def reply(message, accepted=False):
        queue_receipts.append(dict(revision126=revision, message=message, at=now))
        del queue_receipts[:-12]
        event(message + " · " + key)
        return accepted

    try:
        age = now - float(command.get("observed"))
    except (TypeError, ValueError, OverflowError):
        return reply("Invalid queue sample")
    if not 0 <= age <= 15:
        return reply("Queue command expired · refresh and try again")
    matches = [j for j in queue if j["id"] == key]
    if len(matches) != 1 or queue_revisions.get(key) != (queue_signature(matches[0], now), revision):
        return reply("Job changed · review the latest state")
    job = matches[0]
    state, pin = job["state"], job["pin"]
    if state not in ("Running", "Paused", "Queued", "Waiting", "Retry"):
        return reply("Job unavailable")
    allowed = {"cancel": "Canceled", "pin": "Unpinned" if pin > now else "Pinned"}
    if state == "Paused":
        allowed["continue"] = "Queued"
    else:
        allowed["pause"] = "Paused"
    if op not in allowed or allowed[op] != command.get("desired"):
        return reply("Queue command no longer applies")
    del queue_revisions[key]
    if op == "pin":
        job["pin"] = now + 900 if allowed[op] == "Pinned" else 0
    else:
        job["state"] = allowed[op]
    persist()
    if ioError:
        job["state"], job["pin"] = state, pin
        return reply("Queue change refused · journal unavailable")
    return reply("Queue accepted · " + allowed[op], True)


def recheck85(key):
    # Caller owns the queue lock. Reuse the saved source, never accept a UI path.
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{16}", key):
        return False
    q = next((x for x in queue if x.get("id") == key), None)
    if (
        not q
        or q["state"] != "Error"
        or q["kind"] not in ("SHA-256", "Inventory", "Duplicates")
        or "dest" in q
    ):
        return False
    if ioError or sum(x["state"] not in recovery.terminal for x in queue) >= 12:
        return False
    if q["kind"] == "SHA-256" and not q.get("identity"):
        return False
    old = q.copy()
    for k in (
        "error",
        "phase",
        "digest",
        "retryAt",
        "largest",
        "matches",
        "potential",
        "checked",
        "served",
    ):
        q.pop(k, None)
    q.update(state="Queued", size=0, count=0, skip=0, pin=0, attempt=0, since=time.time())
    persist()
    if ioError:
        q.clear()
        q.update(old)
        return False
    event("Retry requested · " + key)
    return True


def chunks(q):
    p = Path(q["path"])
    recovery.mounted(p)
    if p.is_symlink():
        raise ValueError("Source is now a link")
    if q.get("identity") and recovery.fingerprint(p) != q["identity"]:
        raise ValueError("Source changed")
    if "dest" in q:
        expected = (
            monitor86.gate(p.resolve())
            if monitor86 and q["kind"] in ("Verified copy", "Snapshot")
            else None
        )
        yield from recovery.copy(q, (cont.config["disk"] if cont else 1) * 10**9, expected)
        return
    if q["kind"] == "Duplicates":
        yield from recovery.duplicates(q)
        return
    if q["kind"] == "SHA-256":
        yield from digest_worker.chunks(
            p, q, lambda pid: event("Digest received · worker #" + str(pid) + " retired cleanly")
        )
    else:
        import stat

        stack = [p]
        dev = p.stat().st_dev
        top = collections.Counter()
        seen = set()
        i = 0
        while stack:
            d = stack.pop()
            try:
                if d.is_symlink():
                    continue
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            s = e.stat(follow_symlinks=False)
                            if s.st_dev != dev or stat.S_ISLNK(s.st_mode):
                                q["skip"] += 1
                                continue
                            if stat.S_ISDIR(s.st_mode):
                                stack.append(Path(e.path))
                            if stat.S_ISREG(s.st_mode):
                                if s.st_nlink > 1:
                                    if s.st_ino in seen:
                                        continue
                                    seen.add(s.st_ino)
                                q["size"] += s.st_blocks * 512
                                q["count"] += 1
                                top[Path(e.path).relative_to(p).parts[0]] += s.st_blocks * 512
                        except OSError:
                            q["skip"] += 1
                        i += 1
                        if i % 64 == 0:
                            yield
            except OSError:
                q["skip"] += 1
            if i % 64:
                yield
        q["largest"] = top.most_common(8)


feedback70 = {}
drawing70 = {}


def work():
    iters = {}
    prev = None
    while not stop.is_set():
        with lock:
            for j in queue:
                if j["state"] == "Canceled":
                    iters.pop(j["id"], None)
            q, delay = (
                pick(queue, lastSample, mode == "Adaptive", preference, time.time())
                if not journal or (not ioError and time.time() - lastSample.get("ts", 0) < 15)
                else (None, 0)
            )
            if q:
                q["state"] = "Running"
                key = q["id"]
                q["served"] = time.time()
                trial = (lastSample.get("intelligence") or {}).get("active")
                if (
                    trial
                    and trial["action"] == "Pace scan"
                    and trial["job"] == key
                    and intelligence.eligible(q, time.time())
                    and 0 <= time.time() - trial["start"] < 21
                    and mode == "Adaptive"
                    and controller.enabled
                ):
                    delay += 0.025
                    feedback70["ack"] = trial["start"]
                if key not in iters:
                    iters[key] = chunks(q)
                if key != prev:
                    event("Running " + q["kind"] + " · " + key)
                prev = key
        if not q:
            stop.wait(0.35)
            continue
        tick = time.monotonic()
        try:
            next(iters[key])
        except (Exception, StopIteration) as e:
            with lock:
                if q["state"] != "Canceled" and (
                    q["state"] != "Paused" or isinstance(e, StopIteration)
                ):
                    q["state"] = "Done" if isinstance(e, StopIteration) else "Error"
                if q["state"] == "Error":
                    q["error"] = (
                        type(e).__name__
                        + " · "
                        + (
                            str(e)
                            if isinstance(e, ValueError)
                            else getattr(e, "strerror", None) or "Check file and access"
                        )
                    )
                    if ar.transient(e) and q.get("attempt", 0) < 6 and q["kind"] != "SQLite backup":
                        q["attempt"] = q.get("attempt", 0) + 1
                        q["state"] = "Retry"
                        q["retryAt"] = time.time() + ar.backoff(
                            q["attempt"] - 1, q.get("latency112", 0), ar.protected(recovery.copy107)
                        )
                        q.update(phase="Waiting to recheck partial", skip=0, count=0)
                        if q["kind"] not in ("Snapshot", "Verified copy"):
                            q.update(size=0, checked=0)
                elif q["state"] == "Done":
                    q["end"] = int(time.time())
                    q.pop("error", None)
                    q["phase"] = "Verified" if q.get("digest") else "Complete"
                event(q["kind"] + " · " + q["state"] + " · " + key)
                iters.pop(key, None)
                persist()
            if q["state"] == "Done" and q["kind"] in ("Verified copy", "Snapshot") and q.get("dest"):
                uid = downloads85.identity("File queue", (q["id"], q["since"]))
                destinations.record(D, uid, q["dest"], q["end"])
        budget = lastSample.get("chargePlan", {}).get("percent", 100)
        if 0 < budget < 100:
            delay = max(delay, min(2, (time.monotonic() - tick) * (100 / budget - 1)))
        stop.wait(delay)


def qwenProcesses():
    path = str(W / "AI/Weights/Qwen4-GGUF/llama-server")
    rows = []
    for l in cmd("/bin/ps", "-A", "-o", "pid=,ppid=,state=,comm=").splitlines():
        a = l.split(None, 3)
        if len(a) == 4 and a[3] == path:
            pid = int(a[0])
            u = usage(pid)
            if not u:
                raise ValueError()
            rows.append([pid, int(a[1]), u[0], a[2]])
    return rows


def qcontrol(action):
    # Only the dedicated launch agent and its direct worker. Never signal a group.
    note = D / "held.json"
    guard = P / "guard/paused"
    rows = qwenProcesses()
    if action == "hold":
        if note.exists() or guard.exists() or not rows or any("T" in a[3] for a in rows):
            raise ValueError()
        root = int(
            next(
                l.split()[0]
                for l in cmd("/bin/launchctl", "list").splitlines()
                if l.endswith("\t" + service_label)
            )
        )
        if not any(a[0] == root and a[1] == 1 for a in rows) or any(
            a[0] != root and a[1] != root for a in rows
        ):
            raise ValueError()
        rows.sort(key=lambda a: a[0] != root)
        token = uuid.uuid4().hex
        with note.open("x") as f:
            json.dump(dict(token=token, rows=rows), f)
        try:
            with guard.open("x") as f:
                f.write(token)
            for pid, _, start, _ in rows:
                if not any(a[0] == pid and a[2] == start for a in qwenProcesses()):
                    raise ValueError()
                os.kill(pid, signal.SIGSTOP)
            time.sleep(0.2)
            if not all(any(j[0] == a[0] and "T" in j[3] for j in qwenProcesses()) for a in rows):
                raise ValueError()
        except Exception:
            if guard.is_file() and guard.read_text() == token:
                qcontrol("resume")
            else:
                note.unlink(missing_ok=True)
            raise
        event("Local inference suspended by operator. Outstanding requests can time out.")
    elif action == "resume":
        b = read(note)
        if not b or not guard.exists() or guard.read_text() != b["token"]:
            raise ValueError()
        for pid, _, start, _ in reversed(b["rows"]):
            if any(a[0] == pid and a[2] == start and "T" in a[3] for a in qwenProcesses()):
                os.kill(pid, signal.SIGCONT)
        time.sleep(0.2)
        if any("T" in a[3] for a in qwenProcesses()):
            raise ValueError()
        guard.unlink()
        note.unlink()
        event("Inference hold removed. Recovery enabled.")


def rule_action(op, v):
    try:
        protection.change(D, op, v)
        event("Supervised launch policy updated")
    except Exception as exc:
        event("Rule unchanged · " + type(exc).__name__)


peer119 = Inspector()
sockets125 = None
connections = None
board121 = None


def listen():
    global mode, preference, thermal, focus, visible, requested, low_power
    for line in sys.stdin:
        try:
            a = json.loads(line)
            op = a.get("op")
            v = a.get("value", "")
            if op == "waveControl":
                event(wave_monitor.control(a))
                continue
            if op == "connections131":
                if connections and isinstance(v, str) and len(v) <= 1024:
                    connections.request(v)
                continue
            if op == "history130" and v == "reset":
                publisher.reset_history()
                continue
            if op in ("policy121", "ack121") and board121:
                board121.commands.put((op, v))
                continue
            if op in ("govern", "protect"):
                controller.control(op, v)
                continue
            if op in ("lookup119", "decline119"):
                peer119.request(v, op == "lookup119" and visible)
                continue
            if op == "sockets125":
                if sockets125:
                    sockets125.request(v == "on")
                continue
            if op == "spectrum10":
                receiver10.choose(v)
                continue
            if op in ("import10", "field10"):
                field.submit(a)
                line = ""
                a = None
                v = ""
                continue
            if op in ("connect96", "forget96", "light96"):
                if not hub96.submit(a):
                    event("Device request busy. Try again after refresh.")
                a = None
                line = ""
                continue
            if op == "sensors14" and v in ("on", "off"):
                sensors14.toggle(v == "on")
                continue
            if op == "browser90":
                downloads85.live90 = (time.time(), a["rows"], a)
                continue
            if op == "rescanFolders14":
                downloads85.refresh106.set()
                continue
            if op == "network90":
                atlas.target = max(0, min(int(time.time()), int(v)))
                continue
            if op == "web110":
                try:
                    transfer110.submit(v, a["dest"], a.get("restart113") is True, D)
                except Exception:
                    event("Cannot queue link · check destination or queue capacity")
                continue
            if op == "band110" and v in ("Auto", "Conserve", "Observe"):
                bandwidth.userMode = v
                event("Bandwidth · " + v)
                continue
            if op == "refresh106":
                downloads85.refresh106.set()
                continue
            if op == "timeline88":
                restore88.set()
                continue
            if op == "desk105" and monitor86:
                monitor86.until105 = time.monotonic() + 120 if v == "open" else 0
                continue
            if op == "resolve105" and monitor86:
                if len(v) < 40000:
                    monitor86.submit105(v)
                continue
            if op == "verifyNotice86" and monitor86:
                monitor86.verifyNotice86()
                continue
            if op == "audit86" and monitor86:
                monitor86.request()
                continue
            if op == "gateway53" and v in ("on", "off"):
                sampler.toggle(v == "on")
                continue
            if op == "mark53" and review:
                review.mark = True
                continue
            if op == "replay53" and review:
                review.request = int(v)
                continue
            if op == "assetsQuery":
                fleet.query(v)
                continue
            if op == "assetsLoad":
                threading.Thread(target=fleet.replace, args=(v,), daemon=True).start()
                continue
            if op in ("allow", "deny"):
                threading.Thread(target=rule_action, args=(op, v), daemon=True).start()
                continue
            if op == "study":
                pid, born = map(int, v.split("/"))
                if lastSample.get("control", {}).get("ids", {}).get(pid) == str(born):
                    wait_study.begin(v)
                continue
            if op == "signature":
                inventory.inspect(v, controller.meta)
                continue
            if op == "target" and v in ("90", "100"):
                continuity.write_json(D / "charge-target.json", dict(target=int(v)))
                continue
            if op == "profile":
                cont.configure(v)
                event("Continuity settings saved")
                continue
            if op == "advice":
                advisor.ask(v, lastSample)
                continue
            if op == "finishQueue":
                gateway.finish_mode(v == "on")
                continue
            if op == "router":
                gateway.run(v == "on")
                event("Local router · " + gateway.message)
                continue
            if op == "enqueue":
                if a.get("kind") in ("Verified copy", "Snapshot", "SQLite backup", "Duplicates"):
                    add(v, a["kind"], a.get("dest"))
                continue
            if op == "thresholds":
                result = diag.apply_preferences(v)
                event("Alert thresholds · " + result)
                continue
            if op == "env":
                drawing70.update(a.get("drawing", {}))
                radios.wifi = dict(a.get("wifi") or {}, stamp=int(time.time()))
                controller.env = (a.get("front", 0), set(a.get("apps", [])), time.monotonic())
                thermal = a["thermal"]
                low_power = (a.get("lowPowerAt"), a.get("lowPower"))
                focus = a["focus"]
                visible = a["visible"]
                continue
            if op == "add":
                add(v)
                continue
            if op in ("hold", "resume"):
                qcontrol(op)
                continue
            with lock:
                if op == "recheck85":
                    if not recheck85(v):
                        event("Retry unavailable · check job status and capacity")
                    continue
                if op == "mode" and v in ("Observe", "Adaptive"):
                    mode = v
                    event("Asterlane queue · " + v)
                if op == "prefer" and v in ("Balanced", "Inventory", "SHA-256"):
                    preference = v
                    event("Queue preference · " + v)
                if op == "range" and v in ("1h", "24h", "7d"):
                    requested = v
                if op in ("pause", "continue", "pin", "cancel"):
                    queue_command(a, time.time())
        except Exception as exc:
            event(
                "Action blocked · "
                + type(exc).__name__
                + " · check the selection and current state."
            )
    stop.set()


from asterlane_core.history import archive88, History
from asterlane_core.publication import Publisher

restore88 = threading.Event()
restore88.set()
import hardware120
import registry113
from asterlane_core import attribution, sensors
from Transfer107 import receipts14
import downloads85
from asterlane_core import destinations
import sentinel86
import bandwidth107
import transfer110
import adaptive112 as ar

monitor86 = None


def run():
    global publisher, sensors14, connections
    global fleet, review, sampler, monitor86, atlas, field, bandwidth
    fleet = devices.Fleet(D).start()
    global lastSample, controller, diag, cont, gateway, journal, advisor
    D.mkdir(exist_ok=True, parents=True, mode=0o700)
    if not (D / "history.sqlite").exists() and not (D / "scheduler.json").exists():
        (D / "observe").touch()
    if D == HOME / "Library/Application Support/Asterlane":
        from asterlane_core.verification_scope import integrity_roots

        roots, drive = integrity_roots(D, HOME, W)
        monitor86 = sentinel86.Live(D, roots, stop, drive).start()
    inventory120 = hardware120.Inventory(D, stop)
    atlas = network90.Map(D, stop, monitor86)
    bandwidth = bandwidth107.Manager(D)
    sensors14 = sensors.Companion(D, stop)
    downloads = downloads85.Monitor(D).start(stop)
    try:
        registry = registry113.Registry(D)
    except Exception:
        registry = None
    topology = topology80.Monitor(stop, D)
    from asterlane_core.permissions import private_bytes
    from asterlane_core.connection_history import ConnectionHistory
    from asterlane_core import curl_report, transport_events
    from asterlane_core.transfer_origin import classify
    connection_state = "off"
    try:
        if private_bytes(D / "record-connections", 8, secret=True) == b"on\n":
            connections = ConnectionHistory(D, threading.Event())
            transport_events.enable(D, sink=connections.transport)
    except FileNotFoundError:
        pass
    except (ValueError, OSError, sqlite3.Error, RuntimeError):
        connection_state = "unavailable"
    threading.Thread(target=transfer110.supervise, args=(D, stop), daemon=True).start()
    engine = universal.Engine(stop, connection_history=connections)
    last_flow = None
    last_starts = None
    endpoint_reader = curl_report.Reader()
    sampler = observatory.Network(D, stop)
    threading.Thread(target=sampler.loop, daemon=True).start()
    try:
        review = observatory.Review(sqlite3.connect(D / "review.sqlite", timeout=0.25))
    except Exception:
        review = None
    trails = Trails(D)
    try:
        episodes = Episodes(sqlite3.connect(D / "review.sqlite", timeout=0.02)) if review else Episodes(None)
    except sqlite3.Error:
        episodes = Episodes(None)
    controller = Controller(D, event)
    previousStage = read(D / "charge-stage.json").get("stage", 0)
    plan = ChargePlan(previousStage if previousStage in (1, 2, 3) else 0)
    db = sqlite3.connect(D / "history.sqlite")
    db.execute("create table if not exists sample(t integer primary key,v text)")
    try:
        loop70 = intelligence.Loop(db)
        battery70 = intelligence.Battery(db)
    except Exception:
        db.rollback()
        loop70 = battery70 = None
    try:
        benchmark = performance80.Review(db)
    except Exception:
        benchmark = None
    cont = continuity.Continuity(D, db)
    gateway = broker.Service(D, W)
    advisor = broker.Advisor(gateway)
    try:
        queue.extend(recovery.restore(D))
        journal = True
    except Exception:
        globals()["ioError"] = "Invalid queue journal · retained"
        event(ioError)
    tracker = completion.Tracker()
    threading.Thread(target=tracker.poll, args=(stop,), daemon=True).start()
    watcher = lifecycle.Watch()
    global board121, sockets125
    import incidents121
    import stats121

    try:
        board121 = incidents121.Board(db, D)
    except Exception:
        board121 = None
    try:
        statistics121 = stats121.Statistics(db)
    except Exception:
        statistics121 = None
    from asterlane_core.sampling_cost import SamplingCost
    budget = SamplingCost()
    metrics = History(db, stop=stop)
    publisher = Publisher(lambda row: continuity.write_json(D / "calibration-health124.json", row))
    calibration = integrate124.create(db)
    sockets125 = ports125.Monitor(stop, usage)
    diag = Diagnosis(db, D)
    speed = Speeds(Path(os.environ.get("ASTERLANE_LOG", P / "server.log")), db)
    receiver10.start(stop)
    field = field10.Field(D)
    field.start(stop)
    hub96.start(stop)
    radios.start()
    hardware = dict(
        model=cmd("/usr/sbin/sysctl", "-n", "hw.model").strip(),
        pcores=sysval("hw.perflevel0.logicalcpu"),
        ecores=sysval("hw.perflevel1.logicalcpu"),
        pcache=sysval("hw.perflevel0.l2cachesize"),
        ecache=sysval("hw.perflevel1.l2cachesize"),
    )
    try:
        hardware["model"] = cmd("/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string").strip()
    except Exception:
        pass
    for fun in (healthWorker, storageWorker, mountWorker, listen, work):
        threading.Thread(target=fun, daemon=True).start()
    last = {}
    old = {}
    clock = 0
    resync = time.monotonic() + 6
    pol = Policy()
    previous = None
    busyUntil = 0
    trail = collections.deque(maxlen=180)
    while not stop.is_set():
        start = time.monotonic()
        dt = start - clock
        clock = start
        # Sampling processes can take seconds. Later arrivals belong to the next frame.
        download_frame = downloads.frame()
        traffic_frame = engine.traffic.snapshot
        smb_frame = engine.traffic.mounts.sample, engine.traffic.mounts.result
        directional_frame = engine.traffic.live
        errors = []
        slow = {}
        timings = collections.Counter()

        def fetch(name, fn):
            before = time.monotonic()
            try:
                return fn()
            except Exception:
                errors.append(name)
            finally:
                elapsed = time.monotonic() - before
                timings[name] += elapsed
                if elapsed >= 0.25 and len(slow) < 8:
                    slow[name] = round(elapsed * 1000)

        integrity_frame = fetch("Integrity", monitor86.snapshot) if monitor86 else None
        t = int(time.time())
        s = dict(
            ts=t,
            thermal=thermal,
            focus=focus,
            cores=N,
            mode=mode,
            prefer=preference,
            nas=nas,
            nasStamp=nasStamp,
            held=(D / "held.json").exists(),
        )

        s["slowInputs"] = slow
        s["nas"], s["share95"], s["nasStamp"] = mount95
        s["iot95"] = storage95.hub(D)
        s["devices96"] = hub96.snapshot()
        local = shutil.disk_usage(HOME)
        s["used95"] = local.used
        s["local"] = [local.total, local.free]
        s["storageCheck"] = storageCheck
        device, clients, sampled_at = fetch("gpu", macos.gpu_frame) or ({}, None, None)
        s.update(device)
        s.update(fetch("memory", memory) or {})
        s["power"] = fetch("power", power) or {}
        # Never send local electrical detail to controls or shared reports.
        electrical_sample = s["power"].pop("electrical", {})
        s["ai"] = fetch("Hermes", lambda: ai(speed, t)) or {}
        s["visibility"] = {}
        scan = fetch(
            "processes",
            lambda: process_rows(last, dt, s["visibility"], s.setdefault("priorities", {})),
        )
        s["processScanValid"] = bool(scan and any(r[1] == os.getpid() for r in scan[0]))
        if scan and not s["processScanValid"]:
            errors.append("Incomplete process scan")
        s["processInterval148"] = dt if s["processScanValid"] and 0 < dt < 20 else None
        s["jobs"], last, meta = scan if s["processScanValid"] else ([], {}, {})
        from asterlane_core.vm_observation import observe
        s["vm121"] = fetch("VM observations", lambda: observe(s, meta, dt))
        values = dict(
            cpu=fetch("cpu", ticks),
            disk=fetch("disk", disk124.capture),
            network=fetch("net", connections.monitor.overview if connections else network),
            swapIn=s.get("swapIn"),
            swapOut=s.get("swapOut"),
        )
        values["measured95"] = time.monotonic()
        s["swapIn"] = s["swapOut"] = None
        if old and 0 < dt < 20:
            if old["cpu"] and values["cpu"]:
                dx = [(x - y) % 2**32 for x, y in zip(values["cpu"], old["cpu"])]
                if sum(dx):
                    s["cpu"] = round(100 * (1 - dx[2] / sum(dx)), 1)
            for k in ["swapIn", "swapOut"]:
                if values[k] != None and old[k] != None and values[k] >= old[k]:
                    s[k] = max(0, round((values[k] - old[k]) / dt))
            elapsed95 = values["measured95"] - old["measured95"]
            s["disk124"], total124 = disk124.compare(old["disk"], values["disk"])
            if total124 is not None:
                s["read"], s["write"] = total124
            if 0 < elapsed95 < 20 and old["network"] and values["network"]:
                links = {
                    k: [max(0, round((a - b) / elapsed95)) for a, b in zip(v, old["network"][k])]
                    for k, v in values["network"].items()
                    if k in old["network"] and all(a >= b for a, b in zip(v, old["network"][k]))
                }
                s["links"] = links
                if any(name.startswith("en") for name in links):
                    s["rx"], s["tx"] = [
                        sum(x[i] for name, x in links.items() if name.startswith("en"))
                        for i in (0, 1)
                    ]
        old = values
        if dt > 20:
            pol.reset_observations()
        s["limits124"] = dict(diag.limits)
        s["flags"] = pol.update(s)
        s["errors"] = errors
        if (
            (s.get("cpu") or 0) >= diag.limits.get("cpu", 90)
            or (s.get("gpu") or 0) >= 90
            or (s["power"].get("net") or 0) < -5
            or focus in ("Hermes Agent", "Xcode", "Code")
        ):
            busyUntil = t + 20
        s["yielding"] = t < busyUntil
        s["target"] = "Inventory" if s["yielding"] else "SHA-256"
        if trail and t - trail[-1][0] > 20:
            trail.clear()
        groups = collections.defaultdict(lambda: [0, 0, 0])
        for r in s["jobs"]:
            g = groups[r[0]]
            g[0] += r[4]
            g[1] = None if g[1] is None or r[6] is None else g[1] + r[6]
            g[2] += r[8] or 0
        trail.append((t, groups, local.free, None))
        while trail and t - trail[0][0] > 300:
            trail.popleft()
        if len(trail) > 2 and t - trail[0][0] >= 30 and groups:
            total = collections.Counter()
            writes = collections.Counter()
            for stamp, items, _, _ in trail:
                for k, v in items.items():
                    total[k] += v[0]
                    writes[k] += v[2]
            first = trail[0][1]
            growth = {
                k: v[1] - first[k][1]
                for k, v in groups.items()
                if k in first and first[k][1] and v[1]
            }

            def best(d, n):
                if not d:
                    return None
                k = max(d, key=d.get)
                return [k, round(d[k] / n, 1)] if d[k] > 0 else None

            s["trend"] = dict(
                span=t - trail[0][0],
                cpu=best(total, len(trail)),
                writes=best(writes, len(trail)),
                growth=best(growth, 1),
                space=local.free - trail[0][2],
            )
        state = (
            s.get("pressure"),
            tuple(s["flags"]),
            thermal,
            tuple(nas),
            s["held"],
            tuple(errors),
            mode,
            s["yielding"],
        )
        if state != previous:
            event(
                "Pressure "
                + str(state[0])
                + " · "
                + thermal
                + " · "
                + (", ".join(s["flags"]) or "No holds")
                + " · "
                + (", ".join(nas) or "No NAS readings")
                + " · "
                + mode
                + (" · Yield conditions" if s["yielding"] else " · Normal pace")
            )
            previous = state

        s["canHold"] = any(r[0] == "Qwen · Local" for r in s["jobs"])
        s["hw"] = dict(hardware, loads=os.getloadavg())
        s["coresLive"] = fetch("CPU cores", core_load) or []
        s["fleet"] = fleet.view
        s["radio"] = dict(radios.current, wifi=radios.wifi)
        net53 = sampler.view(t)
        if net53.get("route"):
            s["radio"]["route"] = net53["route"]
        network_summary(s)
        s["clients"] = fetch(
            "Client counters",
            lambda: radios.sockets(t, meta, int(os.environ.get("ASTERLANE_PORT", "11439"))),
        )
        s["speed"] = fetch("Model records", lambda: speed.update(t)) or {}
        s["control"] = {"errors": []}
        s["gpuJobs"] = (
            fetch("GPU accounting", lambda: gpu_jobs.sample(
                s.get("gpu"), meta, controller.enabled, rows=clients, t=sampled_at,
                device=s.get("gpuDevice"),
            ))
            or {}
        )
        s["waitStudy"] = wait_study.state
        s["lockHealth"] = GuardedLock.report()
        powerNow = s["power"]
        historic = db.execute(
            "select v from sample where t between ? and ? order by t limit 1", (t - 300, t - 285)
        ).fetchone()
        if historic and powerNow.get("level") != None:
            try:
                oldLevel = json.loads(historic[0]).get("level")
                if oldLevel != None:
                    powerNow["change5"] = powerNow["level"] - oldLevel
            except (ValueError, TypeError, AttributeError):
                pass
        s["life"] = fetch("Workload activity", lambda: watcher.sample(s, meta)) or {}
        if not s["processScanValid"] or s["clients"] is None:
            s["canHold"] = False
            s["ai"]["phase"] = "Unknown"
        elif s["life"].get("state") == "Stopped":
            s["ai"]["phase"] = "Stopped"
        s["checks"] = fetch("Integrity", lambda: observatory.checks(s)) or []
        integrate124.apply(calibration, s, diag, cont, topology)
        s["diagnosis"] = diag.assess(s)
        s["diagnosis"]["preferenceReceipt"] = diag.preference_receipt
        if net53.get("events") and 0 <= t - net53["events"][0][0] < 45:
            _, a, b, note = net53["events"][0]
            s["diagnosis"]["findings"].append(
                dict(
                    key="route",
                    level="amber",
                    title=note + " · " + a + " → " + b,
                    why="Default IPv4 route updated",
                    action="Check the active transfer path in Network.",
                    page="network",
                )
            )
        s["continuity"] = cont.evaluate(s)
        risks = [
            name + " reserve approaching"
            for k, name in [("mem", "RAM"), ("storage", "Disk")]
            if (s["continuity"][k] or {}).get("seconds", 999) < 180
        ]
        if risks and s["continuity"]["stage"] == "Protect":
            s["diagnosis"]["findings"] = [
                dict(
                    key="continuity",
                    level="red",
                    title=risks[0],
                    why="Forecast below three minutes.",
                    action="Save work and review Continuity. Managed work is on hold.",
                    page="continuity",
                )
            ] + [f for f in s["diagnosis"]["findings"] if f["key"] != "ok"]
        planInfo = s["chargePlan"] = plan.evaluate(
            t, s["power"], controller.enabled, read(D / "charge-target.json").get("target", 90)
        )
        stage = planInfo["stage"]
        if previousStage != stage:
            event(
                "Power · "
                + planInfo["why"]
                + " · "
                + str(planInfo["percent"])
                + "% background budget"
            )
            try:
                continuity.write_json(D / "charge-stage.json", dict(stage=stage))
                previousStage = stage
            except OSError:
                errors.append("Charge plan journal")
        observation = {}
        s["origin"] = fetch(
            "Launches", lambda: origin.sample(s["jobs"], meta, observation=observation)
        ) or {}
        s["journalFailure"] = ioError
        s["responseHold122"] = bool(
            board121 and fetch("Response policy", lambda: board121.preview(s))
        )
        fetch(
            "Universal workload review",
            lambda: engine.update(s, D, {pid: v[1] for pid, v in meta.items()},
                                  automatic=controller.enabled),
        )
        s["control"] = controller.step(s, meta)
        origin.finish(s["origin"], s["control"], meta)
        s["inventory"] = fetch("Inventory", lambda: inventory.update(s["jobs"], meta, t)) or {}
        for pid, seconds in s["life"].get("hot", {}).items():
            evidence = s["inventory"].get("rows", {}).get(pid)
            if evidence:
                evidence["flags"].append("Sustained load · " + str(seconds) + "s")
        s["apps"] = list(controller.env[1])
        cont.observe(s)
        s["journalFailure"] = ioError
        if ioError:
            errors.append(ioError)
        if s["control"]["errors"]:
            s["diagnosis"]["findings"].insert(
                0,
                dict(
                    key="scheduler",
                    level="red",
                    title="Scheduler error",
                    why="Priority change unverified.",
                    action="Review affected processes.",
                    page="priorities",
                ),
            )
        gateway.retire()
        s["broker"] = gateway.status()
        s["advice"] = advisor.reply
        busy = bool(
            s["yielding"] or s["continuity"]["stage"] != "Ready" or s["profile"] != "Performance"
        )
        try:
            continuity.write_json(
                D / "admission.json",
                dict(
                    ts=t,
                    backgroundPercent=planInfo["percent"],
                    target=planInfo["target"],
                    powerStage=stage,
                    block=stage >= 3 or not s["admission"] or s["held"] or bool(ioError),
                    busy=busy or stage >= 1,
                    budget=s["continuity"]["budget"],
                    planned=cont.config["planned"] * 2**30,
                    backgroundHold=bool(
                        s.get("responseHold122")
                        or stage >= 2
                        or s["gpuJobs"].get("limited")
                        or s.get("wait")
                        or "Battery" in s["flags"]
                    ),
                ),
            )
        except OSError:
            errors.append("Admission state unavailable")
        health = (
            s["control"]["enabled"],
            s["control"]["reason"],
            s["control"]["decisions"]["confirmed"],
            len(s["control"]["errors"]),
        )
        if health != getattr(run, "health", None):
            (D / "scheduler.json").write_text(
                json.dumps(
                    dict(
                        changed=t,
                        automatic=health[0],
                        reason=health[1],
                        lowered=health[2],
                        errors=health[3],
                    )
                )
            )
            run.health = health
        if s["control"]["errors"]:
            errors.append("Scheduler · check priorities")
        s["battery70"] = fetch("Battery history", lambda: battery70.update(s))
        with lock:
            work70 = [j.copy() for j in queue]
        s["intelligence"] = fetch(
            "Resource trials",
            lambda: loop70.step(s, work70, feedback70.get("ack"), drawing70.copy()),
        )
        s["waves"] = wave_monitor.sample()
        s["thermal142"] = fetch("Temperature sample", lambda: topology.reader.overview(s)) or {}
        s["history"] = fetch("history", lambda: metrics.record(s, requested)) or []
        s["range"] = metrics.span
        with lock:
            s["events"] = list(events)
            now = time.time()
            s["queue"] = queue_snapshot(now)
            s["queueReceipts126"] = queue_receipts.copy()
            for q in queue:
                q["_blocked"] = not s["admission"]
            if queue and (
                ioError
                or (
                    any(q["state"] not in recovery.terminal for q in queue)
                    and t - getattr(run, "saved", 0) >= 10
                )
            ):
                persist()
                run.saved = t
            s["floor120"] = cont.config["disk"] if cont else max(50, local.total * 0.05 / 1e9)
            s["reserve120"] = inventory120.reserve(s)
            s["journalFailure"] = ioError
            now = time.time()
            if not journal or (not ioError and 0 <= now - t < 15):
                s["dispatch130"] = fetch("Queue ranking", lambda: preview(
                    queue, s, mode == "Adaptive", preference, now))
            lastSample = s
        for item in s["queue"]:
            item["outcome"] = completion.outcome(item)
        s["security"] = fetch(
            "Supervision policy", lambda: protection.snapshot(D, meta, s["visibility"])
        ) or {"error": True}
        s["completion"] = fetch("Completion", lambda: tracker.observe(s, meta, D)) or {}
        try:
            evidence = completion.evidence(s, meta)
            if evidence.get("pids") or getattr(run, "serving", False):
                continuity.write_json(D / "model-activity.json", evidence)
            run.serving = bool(evidence["pids"])
        except Exception:
            errors.append("Model activity")
        s["continuity"]["journalOK"] = journal and not ioError
        s["continuity"]["saved"] = (
            int((D / "work.json").stat().st_mtime) if (D / "work.json").exists() else None
        )
        cost53 = observatory.audit_cost(s, dt, round((time.monotonic() - start) * 1000))
        s["review"] = (
            fetch("Review journal", lambda: review.update(s, net53, cost53)) if review else None
        )
        s["fabric"] = fetch("Hardware topology", lambda: topology.view(s))
        s["performance"] = fetch("Continuous benchmark", lambda: benchmark.step(s))
        if monitor86:
            monitor86.low = (
                s.get("power", {}).get("ac") is False
                or thermal in ("Serious", "Critical")
                or s.get("pressure") == "Critical"
            )
            if integrity_frame is not None:
                s["sentinel86"] = integrity_frame
        s["handoff110"] = transfer110.view()
        s["extensions14"] = attribution.providers(s["ts"])
        s["cli14"] = fetch("CLI receipts", lambda: receipts14.read(D, s["ts"])) or []
        s["downloads85"] = (
            fetch("Downloads", lambda: download_frame.view(s, traffic_frame, directional_frame)) or {}
        )
        s["costs94"] = radios.wifi.get("paths94", {})
        s["bandwidth107"] = (
            fetch(
                "Bandwidth",
                lambda: bandwidth.update(
                    s, smb_sessions.bandwidth_frame(
                        traffic_frame, smb_frame, download_frame.addr, download_frame.prev
                    ), controller.enabled and mode == "Adaptive"
                ),
            )
            or {}
        )
        if monitor86:
            paths = engine.traffic.mounts.paths(download_frame.addr, download_frame.prev)
            monitor86.read_budget.observe(s, stage, paths=paths)
            if integrity_frame is not None and not integrity_frame.get("error"):
                integrity_frame["pacing125"] = fetch(
                    "Verification pacing", lambda: monitor86.pacing(integrity_frame)
                )
        s["registry113"] = fetch("Recovery log", lambda: registry.sample(s)) if registry else None
        s["network90"] = (
            fetch("Network map", lambda: atlas.view(s, traffic_frame, download_frame.addr))
            or {}
        )
        s["quality90"] = fetch("Source checks", lambda: network90.quality(s))
        if t - getattr(atlas, "receipt", 0) >= 10:
            atlas.receipt = t
            fetch(
                "Source report",
                lambda: coordinated.save(
                    D / "sources90.json",
                    dict(
                        ts=t,
                        checks=s["quality90"],
                        browser=[
                            [x.get(k) for k in ("received", "total", "size", "fraction")]
                            for x in s["downloads85"].get("browser", [])
                        ],
                        errors=list(errors),
                    ),
                ),
            )
        restore = restore88.is_set()
        if restore:
            restore88.clear()
        fetch("Local timeline", lambda: archive88(db, s, restore))
        # A final same-second overlap may commit after the first restore.
        if resync is not None and start >= resync:
            from asterlane_core.history import overlap_points
            if not restore:
                points = fetch("Update measurements", lambda: overlap_points(db, t)) or []
                recent = dict(s.get("recent116") or [])
                recent.update(points)
                s["recent116"] = [[k, recent[k]] for k in sorted(recent)]
            resync = None
        if t - getattr(downloads, "published", 0) >= 10:
            downloads.published = t
            try:
                downloads85.publish(D, s["downloads85"])
            except (OSError, TypeError, KeyError, ValueError):
                pass
        s["field10"] = field.snap
        s["spectrum10"] = receiver10.view
        s["inventory120"] = fetch("Hardware inventory", lambda: inventory120.sample(s))
        s["stats121"] = fetch("Resource statistics", lambda: statistics121.sample(s)) or {}
        if s.get("responseHold122"):
            s["holdApplied122"] = board121.policy_confirmed(t)
            if not s["holdApplied122"]:
                errors.append("Background hold unconfirmed")
        s["board121"] = fetch("Incident ledger", lambda: board121.run(s)) or {}
        socketView125 = sockets125.view(t, meta)
        publisher.report(s, errors)
        # Workspace observations belong only in the local display frame.
        s["lineage112"] = fetch(
            "Workload origins", lambda: origin.lineage(s, meta, observation, socketView125, trail)
        ) or dict(rows={}, owners={}, limited=True, trendCPU=None)
        # Keep account-only links inside the volatile socket view, out of frozen jobs.
        if socketView125 is not None:
            peers = {}
            for entry in s["lineage112"]["rows"].values():
                if entry["peer"]:
                    peers[entry["session"]] = entry["peer"]
                entry["peer"] = None
            socketView125["sshPeers"] = peers
            from asterlane_core.loopback import forwards
            socketView125["sshForwards"] = fetch("Local forwarding", lambda: forwards(
                socketView125, meta, time.time(), s["lineage112"]["rows"])) or []
        # Keep account links downstream of scheduling and shared reports.
        s["trails122"] = fetch("Workload trail", lambda: trails.snapshot(
            s, meta, socketView125, time.time()))
        s["episodes122"] = fetch("Demand episodes", lambda: episodes.update(s, time.time()))
        s["sensors14"] = sensors14.view(traffic_frame)
        reply = peer119.observe(s, socketView125, time.time())
        display = dict(s, lookup119=reply) if reply else s
        # Never include local connection metadata in reports, policy inputs or agent events.
        if connections is not None:
            if traffic_frame and traffic_frame.get("ts") != last_flow:
                last_flow = traffic_frame.get("ts")
                fetch("Transport identity", lambda: connections.attribute(
                    last_flow, traffic_frame.get("births"), classify(s, traffic_frame, meta)))
            fetch("Transport events", lambda: connections.transport(*transport_events.drain()))
            starts = download_frame.ledger.starts
            if starts and last_starts != starts:
                connections.transport(starts)
                last_starts = starts
            fetch("Terminal endpoint reports", lambda: connections.transport(
                curl_report.events(D, download_frame.ledger.receipt_rows, endpoint_reader)))
            fetch("Transfer receipts", lambda: connections.receipts(download_frame.ledger.receipt_rows, t))
            history_page = fetch("Connection history", lambda: connections.view(t))
            display = dict(display, connections131=history_page or {"state": "unavailable"})
        else:
            display = dict(display, connections131={"state": connection_state})
        # Keep destination controls local, after publication of redacted snapshots.
        if download_frame.ledger.enabled:
            local = fetch("Download locations", lambda: download_frame.destinations136.enrich(
                s["downloads85"], t))
            if local:
                display = dict(display, downloads85=local)
        display["smb138"] = fetch("SMB transport", lambda: smb_transport.view(
            s, smb_frame, download_frame.addr, download_frame.prev))
        display["power"] = electrical.display(
            dict(s["power"], electrical=electrical_sample), tracker.power_profiles, low_power,
            power_health, int(time.time())
        )
        cadence = 2 if visible else 5
        display["cost130"] = budget.snapshot(timings, cadence)
        encoding = time.monotonic()
        line = publisher.frame(display, socketView125, start)
        encoded = time.monotonic()
        print(line, flush=True)
        delivered = time.monotonic()
        size = len(line) if line.isascii() else len(line.encode())
        budget.finish(cadence, start, encoding, encoded, delivered, size + 1)
        del line
        stop.wait(max(0.3, cadence - (time.monotonic() - start)))


if __name__ == "__main__":
    # AppKit closes stdin and sends SIGTERM. Either can arrive during publication.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        run()
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        if connections is not None:
            from asterlane_core import transport_events
            connections.transport(*transport_events.seal())
        if connections is not None and not connections.close():
            print("Connection history drain timed out", file=sys.stderr)
        if monitor86 is not None and not monitor86.finish_writes():
            print("Integrity publication timeout. Recheck the signed checkpoint.", file=sys.stderr)
