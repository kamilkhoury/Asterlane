"""Interactive controls for a single existing process, separate from the dashboard."""

import argparse
import os
import plistlib
import stat
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import psutil

ACTIONS = ("inspect", "watch", "pause", "resume", "stop", "force", "restart", "force-restart")
RESERVED = (
    "asterlane",
    "backup",
    "cloudd",
    "codex",
    "crowdstrike",
    "database",
    "defender",
    "docker",
    "download",
    "dropbox",
    "endpointsecurity",
    "fileprovider",
    "firewall",
    "hermes",
    "icloud",
    "keychain",
    "llama",
    "malwarebytes",
    "mullvad",
    "mongod",
    "mysql",
    "onedrive",
    "password",
    "postgres",
    "redis",
    "rsync",
    "securityagent",
    "screenisolation",
    "sentinelone",
    "ssh",
    "sync",
    "tailscale",
    "transfer",
    "virtualization",
    "vpn",
    "vmware",
    "webkit",
    "windowserver",
)
SYSTEM = (
    "/system/",
    "/usr/libexec/",
    "/usr/sbin/",
    "/sbin/",
    "/library/apple/",
    "/library/systemextensions/",
    "/library/privilegedhelpertools/",
    "/usr/lib/systemd/",
)
SERVICES = {
    "amfid",
    "bird",
    "coreaudiod",
    "dbus-daemon",
    "dock",
    "finder",
    "gnome-shell",
    "init",
    "kernel_task",
    "launchd",
    "loginwindow",
    "mdworker",
    "securityd",
    "sudo",
    "systemd",
    "systemuiserver",
    "syspolicyd",
    "tccd",
    "trustd",
    "wayland",
    "xorg",
}


def _file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022:
        raise ValueError("Executable or bundle metadata is writable by others or not regular")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@dataclass(frozen=True)
class Target:
    pid: int
    born: float
    parent: int
    path: Path
    stamp: tuple

    @classmethod
    def read(cls, pid):
        if (
            os.name != "posix"
            or not 1 < pid < 2**31
            or not os.getuid()
            or os.getuid() != os.geteuid()
        ):
            raise ValueError("Use an unprivileged POSIX account and a valid PID")
        if pid == os.getpid() or any(p.pid == pid for p in psutil.Process().parents()):
            raise ValueError("The controller and its ancestors are protected")
        process = psutil.Process(pid)
        if set(process.uids()) != {os.getuid()}:
            raise ValueError("Not exclusively owned by this account")
        parent = process.ppid()
        raw = process.exe()
        if not raw or not os.path.isabs(raw) or parent <= 0:
            raise ValueError("Incomplete process identity")
        path = Path(raw).resolve(strict=True)
        lower = str(path).casefold()
        if (
            lower.startswith(SYSTEM)
            or path.name.casefold() in SERVICES
            or any(part in lower for part in RESERVED)
        ):
            raise ValueError("Protected process")
        # Protect interpreter-hosted controllers without exposing arguments to the operator.
        if path.name.lower().startswith(("python", "node", "ruby", "perl")) and any(
            part in arg.casefold() for arg in process.cmdline()[:6] for part in RESERVED
        ):
            raise ValueError("Protected interpreter workload")
        if parent == 1 and not _application(path):
            raise ValueError("Managed service or orphan")
        if (
            process.status() in (psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD)
            or not process.is_running()
        ):
            raise ValueError("Process exited")
        return cls(pid, process.create_time(), parent, path, _file(path))

    def current(self):
        process = psutil.Process(self.pid)
        if Target.read(self.pid) != self or process.create_time() != self.born:
            raise ValueError("Process identity changed")
        return process


def _application(path):
    """Only a direct application bundle's main binary can be reopened."""
    bundle = path.parents[2] if len(path.parents) >= 3 else None
    if (
        sys.platform != "darwin"
        or bundle is None
        or bundle.suffix != ".app"
        or bundle.parent not in (Path("/Applications"), Path.home() / "Applications")
        or path.parent != bundle / "Contents/MacOS"
    ):
        return None
    info = bundle / "Contents/Info.plist"
    stamp = _file(info)
    if stamp[2] > 2**20 or info.resolve() != info:
        raise ValueError("Check the application bundle")
    with info.open("rb") as stream:
        data = plistlib.loads(stream.read(2**20))
    if stamp != _file(info):
        raise ValueError("Application metadata changed")
    if (
        not isinstance(data, dict)
        or data.get("CFBundleExecutable") != path.name
        or not data.get("CFBundleIdentifier")
        or data.get("CFBundlePackageType") != "APPL"
        or data.get("LSUIElement")
        or data.get("LSBackgroundOnly")
    ):
        raise ValueError("Not a regular application")
    return bundle, stamp


def _wait(check, seconds):
    deadline = time.monotonic() + seconds
    while True:
        result = check()
        if result:
            return result
        if time.monotonic() >= deadline:
            raise ValueError("Result unconfirmed. Check the process before trying again.")
        time.sleep(0.1)


def _stopped(target):
    return target.current().status() == psutil.STATUS_STOPPED


def _change(target, pause):
    process = target.current()
    if (process.status() == psutil.STATUS_STOPPED) == pause:
        raise ValueError("Unexpected stop state")
    if pause:
        process.suspend()
    else:
        process.resume()
        _wait(lambda: not _stopped(target), 2)


def _replacement(target):
    for process in psutil.process_iter():
        try:
            if process.exe() == str(target.path):
                other = Target.read(process.pid)
                if other != target:
                    return other.pid
        except (psutil.NoSuchProcess, psutil.AccessDenied, OSError, ValueError):
            continue
    return None


def _exit(target, force, app):
    process = target.current()
    if process.status() == psutil.STATUS_STOPPED:
        raise ValueError("Resume this process first")
    if force:
        process.kill()
    else:
        process.terminate()

    # A sibling cannot reap this PID. A zombie has exited even before parent cleanup.
    def exited():
        try:
            process.wait(timeout=0)
            return True
        except psutil.TimeoutExpired:
            return not process.is_running() or process.status() in (
                psutil.STATUS_ZOMBIE,
                psutil.STATUS_DEAD,
            )

    try:
        _wait(exited, 6 if force else 15)
    except ValueError as exc:
        raise ValueError("Exit unconfirmed. No escalation sent.") from exc
    if not app:
        return "Original process exited."
    if _file(target.path) != target.stamp or _application(target.path) != app:
        raise ValueError("Exited. Changed application will not be reopened.")
    existing = _replacement(target)
    if existing:
        return f"Original exited. Another instance is running at PID {existing}."
    if _file(target.path) != target.stamp or _application(target.path) != app:
        raise ValueError("Relaunch identity changed")
    subprocess.run(["/usr/bin/open", "-g", str(app[0])], check=True, timeout=5)
    replacement = _wait(lambda: _replacement(target), 10)
    return f"Original exited. Observed replacement PID {replacement}."


def _watch(target, seconds):
    process = target.current()
    deadline = time.monotonic() + seconds
    while True:
        try:
            if not process.is_running() or process.status() in (
                psutil.STATUS_ZOMBIE,
                psutil.STATUS_DEAD,
            ):
                break
        except psutil.NoSuchProcess:
            break
        if time.monotonic() >= deadline:
            raise ValueError("Observation ended. Exit unconfirmed. No action taken.")
        time.sleep(0.25)
    return "Original process exited. Output and task success remain unverified."


def request(target, action, seconds=10, *, born=None):
    if born is not None and target.born != born:
        raise ValueError("Process start time changed. Select a fresh observation.")
    if action not in ACTIONS or not 1 <= seconds <= 60:
        raise ValueError("Invalid request")
    start = time.monotonic()
    stopped = _stopped(target)
    print(
        f"PID {target.pid} · parent {target.parent} · started {target.born} · "
        f"{'stopped' if stopped else 'active'} · {str(target.path)!a}"
    )
    if action == "inspect":
        return "Inspection only."
    if action == "watch":
        return _watch(target, seconds)
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError("Controls require an interactive terminal")
    if stopped != (action == "resume"):
        raise ValueError("Choose resume for a stopped process only")
    restart = action in ("restart", "force-restart")
    app = _application(target.path) if restart else None
    if restart and app is None:
        raise ValueError("Restart requires an installed Mac application")
    if action == "pause":
        print(f"Pause duration {seconds} s. Locks remain held. Requests may time out.")
    elif action != "resume":
        print("Termination can lose work. Save first. No automatic escalation.")
    phrase = f"{action} {target.pid}"
    if input(f"Type {phrase} to proceed: ") != phrase:
        return "Cancelled."
    if time.monotonic() - start > 12:
        raise ValueError("Confirmation expired")
    if action == "resume":
        _change(target, False)
        return "Resumed and verified."
    if action == "pause":
        _change(target, True)
        try:
            _wait(lambda: _stopped(target), 2)
            print("Pause verified. Press Ctrl+C to end it early.", flush=True)
            time.sleep(seconds)
        finally:
            if _stopped(target):
                _change(target, False)
        return "Pause ended. Resume verified."
    if app and _application(target.path) != app:
        raise ValueError("Application changed")
    return _exit(target, action in ("force", "force-restart"), app)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("action", choices=ACTIONS, nargs="?", default="inspect")
    parser.add_argument("--born", type=float, help="require the sampled process start time")
    parser.add_argument("--seconds", type=int, choices=range(1, 61), metavar="1..60", default=10)
    args = parser.parse_args()
    try:
        print(request(Target.read(args.pid), args.action, args.seconds, born=args.born))
    except (
        OSError,
        psutil.Error,
        subprocess.SubprocessError,
        plistlib.InvalidFileException,
        EOFError,
        KeyboardInterrupt,
    ) as exc:
        parser.exit(
            1, f"Control interrupted or unavailable ({type(exc).__name__}). Check process state.\n"
        )
    except ValueError as exc:
        parser.exit(1, f"{str(exc)!a}\n")


if __name__ == "__main__":
    main()
