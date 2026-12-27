"""Run trusted noninteractive tools under an unprivileged, terminal-only supervisor."""

import argparse
import os
import select
import signal
import socket
import stat
import subprocess
import sys
import time
from dataclasses import dataclass

import psutil

MAX_JOBS = 128
HELP = (
    "status | limit N | hold | admit | drain | release | pause N | resume N | lower N | stop N | "
    "force N confirm | cancel N (pending only)"
)


_LINK = "_ASTERLANE_CHECKPOINT"
_channel = None


def checkpoint():
    """Call from one worker thread between committed units with all locks released."""
    global _channel
    if _channel is None:
        value = os.environ.pop(_LINK, None)
        if not value:
            return
        if len(value) > 24:
            return
        link = None
        try:
            pid, fd = map(int, value.split(":"))
            if os.getppid() != pid or fd < 3 or not os.get_inheritable(fd):
                return
            if not stat.S_ISSOCK(os.fstat(fd).st_mode):
                return
            link = socket.socket(fileno=fd)
            if link.family != socket.AF_UNIX or link.getsockname() or link.getpeername():
                link.detach()
                return
            link.set_inheritable(False)
            link.settimeout(5)
        except (ValueError, OverflowError, OSError):
            if link is not None:
                link.detach()
            return
        _channel = pid, link
    pid, link = _channel
    if os.getppid() != pid:
        return
    try:
        while True:
            link.sendall(b"?")
            answer = link.recv(1)
            if answer == b"G":
                link.sendall(b"+")
                return
            if answer != b"H":
                break
            link.sendall(b"-")
            time.sleep(1)
    except OSError:
        pass
    # On disconnect or a missed lease the child continues independently.
    link.close()
    _channel = None


class _ChargeReserve:
    """Latch on unplugged low charge, even when AC returns before charge recovers."""

    def __init__(self, floor, resume):
        if not 15 <= floor < resume <= 100:
            raise ValueError("Require 15 <= floor < resume <= 100")
        self.floor, self.resume = floor, resume
        self.hold = False

    def update(self, battery):
        if (
            battery is None
            or type(battery.power_plugged) is not bool
            or not 0 <= battery.percent <= 100
        ):
            raise ValueError("Charge reserve requires a current battery reading")
        if battery.percent >= self.resume:
            self.hold = False
        elif battery.percent <= self.floor and not battery.power_plugged:
            self.hold = True
        return self.hold


def _sample(charge=None):
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(".")
    battery = getattr(psutil, "sensors_battery", lambda: None)()
    reasons = []
    for label, free, total, reserve in (
        ("RAM", memory.available, memory.total, 8 * 2**30),
        ("disk", disk.free, disk.total, 25 * 10**9),
    ):
        if not 0 <= free <= total or total <= 0:
            raise ValueError("Invalid capacity")
        if free <= min(reserve, total * 0.35):
            reasons.append(label)
    if charge is not None:
        if charge.update(battery):
            reasons.append("battery")
    elif battery:
        if battery.power_plugged is None or not 0 <= battery.percent <= 100:
            raise ValueError("Invalid battery")
        if not battery.power_plugged and battery.percent <= 15:
            reasons.append("battery")
    cpu = psutil.cpu_percent()
    if not 0 <= cpu <= 100:
        raise ValueError("Invalid processor load")
    return reasons, cpu


class _Policy:
    """Throttle admission first. A missing measurement cannot pause running work."""

    def __init__(self, charge=None):
        self.charge = charge
        self.last = self.hot = self.clear = None
        self.state = "starting"
        self.wait = False

    def update(self):
        now = time.monotonic()
        if self.last is not None and 0 <= now - self.last < 2:
            return False
        gap = self.last is None or not 0 <= now - self.last <= 6
        self.last = now
        if gap:
            self.hot = self.clear = None
        try:
            reasons, cpu = _sample(self.charge)
            if time.monotonic() - now > 2:
                raise ValueError("Expired observation")
        except (OSError, psutil.Error, ValueError, TypeError, NotImplementedError):
            self.wait = False
            self.hot = self.clear = None
            self.state = "unavailable"
            return False
        if not gap and cpu >= 95:
            if self.hot is None:
                self.hot = now
        else:
            self.hot = None
        if reasons:
            self.wait = True
        if self.hot is not None and now - self.hot >= 8:
            reasons.append("CPU")
        if reasons:
            self.clear = None
            self.state = "reserve " + ", ".join(reasons)
            return False
        if self.state not in ("starting", "ready"):
            if self.clear is None:
                self.clear = now
            if now - self.clear < 60:
                self.state = "recovering"
                return False
        self.wait = False
        self.state = "ready"
        return True


@dataclass
class _Job:
    argv: tuple
    child: subprocess.Popen | None = None
    process: psutil.Process | None = None
    link: socket.socket | None = None
    receipt: str | None = None
    paused: bool = False
    result: int | None = None

    def refresh(self):
        if self.child is not None:
            self.result = self.child.poll()
            if self.result is not None:
                self.paused = False
                self.disconnect()

    def owned(self):
        self.refresh()
        if (
            self.result is not None
            or self.process is None
            or self.child is None
            or self.process.pid != self.child.pid
            or not self.process.is_running()
            or self.process.ppid() != os.getpid()
        ):
            raise ValueError("No live owned child")
        return self.process

    def disconnect(self):
        if self.link is not None:
            self.link.close()
            self.link = None
            self.receipt = None

    def service(self, wait):
        if self.link is None:
            return
        try:
            data = self.link.recv(2)
            if not data:
                self.disconnect()
                return
            for code in data:
                if code == ord("?"):
                    self.link.sendall(b"H" if wait else b"G")
                elif code in (ord("+"), ord("-")):
                    self.receipt = "waiting" if code == ord("-") else "released"
                else:
                    self.disconnect()
                    return
        except BlockingIOError:
            return
        except OSError:
            self.disconnect()

    def start(self, low, cooperative=False):
        worker = None
        options = {}
        try:
            if cooperative:
                self.link, worker = socket.socketpair(socket.AF_UNIX)
                self.link.setblocking(False)
                fd = worker.fileno()
                options["pass_fds"] = (fd,)
                options["env"] = {**os.environ, _LINK: f"{os.getpid()}:{fd}"}
            self.child = subprocess.Popen(
                self.argv, stdin=subprocess.DEVNULL, start_new_session=True, **options
            )
        except (OSError, ValueError):
            self.disconnect()
            self.result = 127
            return
        finally:
            if worker is not None:
                worker.close()
        try:
            self.process = psutil.Process(self.child.pid)
            if low:
                self.lower()
        except (OSError, psutil.Error, ValueError):
            self.refresh()
            if self.result is None:
                print("Child started. Priority or identity could not be verified.", file=sys.stderr)

    def lower(self):
        process = self.owned()
        # Never request a more favorable CPU priority.
        expected = max(10, process.nice())
        process.nice(expected)
        if process.nice() != expected:
            raise ValueError("Priority change unconfirmed")

    def change(self, action):
        process = self.owned()
        if action == "lower":
            self.lower()
        elif action == "pause":
            if self.paused or process.status() == psutil.STATUS_STOPPED:
                raise ValueError("Child already stopped")
            process.suspend()
            self.paused = True
        elif action == "resume":
            if not self.paused:
                raise ValueError("Child was not paused by this supervisor")
            process.resume()
            self.paused = False
        elif action == "stop":
            if self.paused:
                self.change("resume")
            process.terminate()
        elif action == "force":
            process.kill()
        else:
            raise ValueError("Unknown control")

    def describe(self):
        self.refresh()
        if self.result is not None:
            return f"ended ({self.result})"
        if self.child is None:
            return "queued"
        try:
            process = self.owned()
            return f"pid {process.pid} · {process.status()} · nice {process.nice()}"
        except (OSError, psutil.Error, ValueError):
            return "unconfirmed"


def _commands(argv):
    if argv[:1] == ["--"]:
        argv = argv[1:]
    groups = [[]]
    for part in argv:
        if part == ":::":
            groups.append([])
        else:
            groups[-1].append(part)
    if len(groups) > MAX_JOBS or any(not group or not group[0] for group in groups):
        raise ValueError("Provide 1 to 128 nonempty commands separated by :::")
    return list(dict.fromkeys(tuple(group) for group in groups))


class Supervisor:
    def __init__(self, argv, limit=1, low=False, *, adaptive=False, cooperative=False, charge=None):
        if os.name != "posix" or os.geteuid() == 0 or os.geteuid() != os.getuid():
            raise ValueError("Requires an unprivileged POSIX account")
        if type(limit) is not int or not 1 <= limit <= 32:
            raise ValueError("Concurrency must be between 1 and 32")
        self.jobs = [_Job(command) for command in _commands(argv)]
        self.ceiling = self.limit = limit
        self.low = low
        self.hold = self.drain = False
        self.guard = None
        self.cooperative = cooperative
        self.policy = _Policy(charge) if adaptive or cooperative or charge else None

    def step(self):
        permit = True
        if self.policy:
            previous = self.policy.state
            permit = self.policy.update()
            if previous != self.policy.state:
                print(f"Admission · {self.policy.state}", file=sys.stderr, flush=True)
        for number, job in enumerate(self.jobs, 1):
            job.refresh()
            if job.link is not None:
                previous = job.receipt
                job.service(self.drain or self.policy.wait)
                if job.receipt and job.receipt != previous:
                    print(f"Checkpoint {number} · {job.receipt}", file=sys.stderr, flush=True)
        running = sum(j.child is not None and j.result is None for j in self.jobs)
        for job in self.jobs:
            if self.hold or self.drain or running >= self.limit or not permit:
                break
            if job.child is None and job.result is None:
                if self.guard and self.guard.blocked():
                    break
                job.start(self.low, self.cooperative)
                running += int(job.result is None)
                if self.policy:
                    break
        return any(j.result is None for j in self.jobs)

    def control(self, line):
        parts = line.split()
        if parts in (["drain"], ["release"]) and self.cooperative:
            self.drain = parts[0] == "drain"
            return
        if len(parts) == 2 and parts[0] == "limit":
            if not parts[1].isdecimal() or not 1 <= int(parts[1]) <= self.ceiling:
                raise ValueError("Limit exceeds the launch budget")
            self.limit = int(parts[1])
            return
        if parts == ["status"]:
            print(f"Concurrency {self.limit} of {self.ceiling}")
            if self.policy:
                print(f"Policy {self.policy.state} · hold {self.hold} · drain {self.drain}")
            for number, job in enumerate(self.jobs, 1):
                receipt = f" · last checkpoint {job.receipt}" if job.receipt else ""
                print(f"{number} · {job.describe()}{receipt}", flush=True)
            return
        if parts in (["hold"], ["admit"]):
            self.hold = parts[0] == "hold"
            return
        if not parts or len(parts) != (3 if parts[0] == "force" else 2):
            raise ValueError(HELP)
        if parts[0] == "force" and parts[2] != "confirm":
            raise ValueError("Force termination requires force N confirm")
        if not parts[1].isdecimal() or not 1 <= int(parts[1]) <= len(self.jobs):
            raise ValueError("Choose an existing job number")
        job = self.jobs[int(parts[1]) - 1]
        if parts[0] == "cancel" and job.child is None and job.result is None:
            job.result = 125
        else:
            job.change(parts[0])

    def release(self, closing=True):
        self.hold = self.drain = False
        for job in self.jobs:
            if closing:
                job.disconnect()
            if job.paused:
                try:
                    job.change("resume")
                except (OSError, psutil.Error, ValueError):
                    job.refresh()
                    if job.result is None:
                        print(f"Could not resume child {job.child.pid}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=HELP)
    parser.add_argument("--guard", help="honor verified holds from a private response channel")
    parser.add_argument(
        "--charge-reserve",
        type=int,
        nargs=2,
        metavar=("FLOOR", "RESUME"),
        help="hold new starts at low unplugged charge until recovery (percent)",
    )
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--low", action="store_true", help="request nice 10 after launch")
    parser.add_argument("--adaptive", action="store_true", help="gate admission on host reserves")
    parser.add_argument(
        "--cooperative",
        action="store_true",
        help="enable adaptive admission and safe checkpoint waits for participating workers",
    )
    parser.add_argument("commands", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        charge = _ChargeReserve(*args.charge_reserve) if args.charge_reserve else None
        if charge:
            charge.update(getattr(psutil, "sensors_battery", lambda: None)())
        supervisor = Supervisor(
            args.commands,
            args.limit,
            args.low,
            adaptive=args.adaptive,
            cooperative=args.cooperative,
            charge=charge,
        )
    except ValueError as exc:
        parser.error(str(exc))
    except (OSError, psutil.Error, TypeError, NotImplementedError):
        parser.error("Battery reading unavailable.")
    if args.guard:
        from .response import ERRORS, Admission

        try:
            supervisor.guard = Admission(args.guard)
        except ERRORS:
            parser.error("Initialize the private channel with asterlane --guard first.")
    interactive = sys.stdin.isatty()
    if interactive:
        print(HELP)
    ending = False

    def finish(*_):
        nonlocal ending
        ending = True

    for name in ("SIGINT", "SIGHUP", "SIGTERM"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), finish)
    try:
        while not ending and supervisor.step():
            if not interactive:
                time.sleep(0.2)
                continue
            if not select.select([sys.stdin], [], [], 0.2)[0]:
                continue
            line = sys.stdin.readline()
            if not line:
                supervisor.release(closing=False)
                interactive = False
                continue
            try:
                supervisor.control(line)
            except (OSError, psutil.Error, ValueError):
                print("Control rejected or unavailable. " + HELP, file=sys.stderr)
    finally:
        supervisor.release()
    if ending:
        print("Queue closed. Active children were left running.", file=sys.stderr)
        return 130
    supervisor.control("status")
    return int(any(job.result != 0 for job in supervisor.jobs))


if __name__ == "__main__":
    sys.exit(main())
