"""Session-local application evidence from the signed companion. No public endpoint."""

from collections import deque
from . import topology
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import threading
import time
import tempfile


LIMIT = 512 * 1024
FRESH = 10


def executable(resources):
    contents = resources.parent
    helper = contents / "Helpers/Asterlane Sensors.app"
    binary = helper / "Contents/MacOS/Asterlane Sensors"
    pin = resources / "sensors.sha256"
    if not binary.is_file() or binary.resolve() != binary or pin.is_symlink():
        raise ValueError("Missing companion")
    for app in (contents.parent, helper):
        subprocess.run(
            ["/usr/bin/codesign", "--verify", "--strict", str(app)], check=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8,
        )
    if hashlib.sha256(binary.read_bytes()).hexdigest() != pin.read_text().strip():
        raise ValueError("Unexpected companion")
    return binary


def check(ok):
    if not ok:
        raise ValueError("Invalid sensor message")


def stamp(value):
    return type(value) in (float, int) and 0 < value < 2**53


def application(row, now):
    check(type(row) is dict and type(row["pid"]) is int and 0 < row["pid"] < 2**31)
    check(type(row["active"]) is bool)
    for field, limit in (("name", 96), ("bundle", 160)):
        check(type(row[field]) is str and len(row[field]) <= limit and row[field].isprintable())
    start = row.get("start")
    check(start is None or (stamp(start) and start <= now + 1))
    return dict(pid=row["pid"], name=row["name"], bundle=row["bundle"], start=start,
                active=row["active"])


def decode(data, seq, now):
    check(len(data) <= LIMIT)
    row = json.loads(data)
    check(type(row) is dict and type(row["version"]) is int and row["version"] == 1 and type(row["seq"]) is int)
    check(row["seq"] == seq + 1 and stamp(row["ts"]) and -1 <= now - row["ts"] < FRESH)
    for key in ("omitted", "dropped"):
        check(type(row[key]) is int and 0 <= row[key] < 2**53)
    check(isinstance(row["apps"], list) and len(row["apps"]) <= 256)
    check(isinstance(row["events"], list) and len(row["events"]) <= 64)
    apps = [application(x, now) for x in row["apps"]]
    check(len({x["pid"] for x in apps}) == len(apps))
    events = []
    for event in row["events"]:
        check(event["kind"] in ("launch", "exit") and stamp(event["ts"]))
        check(-1 <= now - event["ts"] <= 120)
        events.append(dict(kind=event["kind"], ts=event["ts"], app=application(event["app"], now)))
    return dict(ts=row["ts"], topology=topology.validate(row.get("topology"), now), apps=apps, events=events, omitted=row["omitted"], dropped=row["dropped"])


def correlate(apps, flows, now):
    # A shared helper's traffic is never assigned to a requesting application.
    rows = [dict(a, rx=None, at=None) for a in apps]
    if not flows or not 0 <= now - flows["ts"] < 18:
        return rows
    by_pid = {a["pid"]: a for a in rows}
    for entry in flows.get("receivers", []):
        if len(entry) != 6:
            continue
        _, pid, amount, at, dt, token = entry
        app = by_pid.get(pid)
        if (not app or type(amount) is not int or amount < 0 or not app["start"] or app["start"] > at - dt or not token
                or not 0 < dt <= 18 or not 0 <= now - at < 18
                or flows["ts"] - at not in (0, 1) or flows.get("births", {}).get(pid) != token):
            continue
        app.update(rx=round(amount / dt), at=at)
    return rows


class Companion:
    def __init__(self, root, stop):
        self.flag = root / "sensors-disabled"
        self.stop = stop
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.enabled = not os.path.lexists(self.flag)
        self.generation = 0
        self.events = deque(maxlen=64)
        self.evicted = 0
        self.sample = None
        self.status = "Starting"
        self.thread = threading.Thread(target=self.run, name="Sensors", daemon=True)
        self.thread.start()

    def toggle(self, enabled):
        with self.lock:
            if enabled == self.enabled:
                return
            if enabled:
                self.flag.unlink(missing_ok=True)
            else:
                with tempfile.NamedTemporaryFile(dir=self.flag.parent, delete=False) as f:
                    f.write(b"off\n")
                os.replace(f.name, self.flag)
            topology.replace(None)
            self.enabled = enabled
            self.generation += 1
            self.events.clear()
            self.evicted = 0
            self.sample = None
            self.status = "Starting"
            self.wake.set()

    def view(self, flows):
        now = time.time()
        with self.lock:
            state = self.status if self.enabled else "Disabled"
            row = self.sample or {}
            if state == "Live" and not -1 <= now - row["ts"] < FRESH:
                state = "Stale"
            live = state == "Live"
            detail = {
                "Live": "Signed companion · app sessions only",
                "Stale": "Waiting for a current heartbeat",
                "Disabled": "Local session observation is off",
                "Starting": "Checking companion identity",
                "Unavailable": "No verified feed. Check the signed installation.",
            }[state]
            authorized = live and topology.authorized()
            if authorized:
                detail = "Signed companion · app sessions and topology capability"
            return dict(state=state, enabled=self.enabled, detail=detail, ts=row.get("ts"),
                        topologyAuthorized=authorized,
                        apps=correlate(row["apps"], flows, now) if live else [],
                        events=[e for e in reversed(self.events) if 0 <= now-e["ts"] <= 120] if live else [],
                        omitted=row.get("omitted", 0), dropped=row.get("dropped", 0) + self.evicted)

    def run(self):
        failures = 0
        while not self.stop.is_set():
            with self.lock:
                self.wake.clear()
                generation = self.generation
                active = self.enabled
            if not active:
                failures = 0
                self.wake.wait(1)
                continue
            try:
                path = executable(Path(__file__).resolve().parents[1])
                if self.stop.is_set() or self.wake.is_set():
                    continue
                with subprocess.Popen(
                    [str(path), "--observe"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, cwd="/", env={"HOME": str(Path.home()), "PATH": "/usr/bin:/bin"},
                ) as child:
                    try:
                        self.collect(child, generation)
                    finally:
                        if child.poll() is None:
                            child.terminate()
                            try:
                                child.wait(2)
                            except subprocess.TimeoutExpired:
                                child.kill()
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, RecursionError):
                with self.lock:
                    if generation != self.generation:
                        continue
                    topology.replace(None)
                    self.status = "Unavailable"
                    self.events.clear()
                    self.evicted = 0
                    self.sample = None
                failures += 1
                self.wake.wait(min(120, 2 ** min(failures, 7)))

    def collect(self, child, generation):
        seq = 0
        buffer = b""
        deadline = time.monotonic() + 15
        while not self.stop.is_set() and not self.wake.is_set():
            check(time.monotonic() < deadline)
            if not select.select([child.stdout], [], [], 0.5)[0]:
                continue
            chunk = os.read(child.stdout.fileno(), 65536)
            check(chunk)
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                row = decode(line, seq, time.time())
                seq += 1
                with self.lock:
                    if self.generation != generation:
                        return
                    while self.events and row["ts"] - self.events[0]["ts"] > 120:
                        self.events.popleft()
                    self.evicted += max(0, len(self.events) + len(row["events"]) - 64)
                    self.events.extend(row["events"])
                    topology.replace(row.pop("topology"))
                    self.sample = row
                    self.status = "Live"
                deadline = time.monotonic() + 15
            check(len(buffer) <= LIMIT)
