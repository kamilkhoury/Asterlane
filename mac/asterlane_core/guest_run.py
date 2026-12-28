"""Opt-in local run declarations and a standalone, read-only Linux cgroup emitter."""

import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import time

MAX_RUNS = 16
MAX_BYTES = 2048
TTL = 12
TOKEN = re.compile("[a-f0-9]{32}")
ROOT = Path.home() / "Library/Application Support/Asterlane"
FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
BOUND = {"pid", "birth", "vm", "vmBirth", "run", "created", "sample"}
FIELDS = {"run", "scope", "ts", "elapsedNs", "cpuUs", "memory", "limit"}


def require(ok):
    if not ok:
        raise ValueError("Guest observation unavailable")


def uint(value, limit=2**53 - 1):
    return type(value) is int and 0 <= value <= limit


def token(value):
    return isinstance(value, str) and TOKEN.fullmatch(value)


def directory(root, create=False):
    folder = root / "RunObservations"
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(folder, FLAGS | os.O_DIRECTORY)
    info = os.fstat(fd)
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        os.close(fd)
        raise PermissionError("Private run directory required")
    return fd


def files(fd):
    with os.scandir(fd) as entries:
        names = [e.name for e in itertools.islice(entries, 2 * MAX_RUNS + 1)]
    runs = [k for k in names if token(k)]
    require(len(names) <= 2 * MAX_RUNS and len(runs) <= MAX_RUNS)
    return runs


def decode(raw):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs))
        return result

    require(0 < len(raw) <= MAX_BYTES)
    value = json.loads(raw, object_pairs_hook=unique)
    require(type(value) is dict)
    return value


def read(fd, run):
    require(token(run))
    with os.fdopen(os.open(run, FLAGS, dir_fd=fd), "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                and info.st_uid == os.getuid() and not info.st_mode & 0o077)
        data = decode(stream.read(MAX_BYTES + 1))
    require(data.keys() == BOUND and run == data["run"] and
            all(uint(data[k], 2**31 - 1) and data[k] > 1 for k in ("pid", "vm")) and
            all(isinstance(data[k], str) and re.fullmatch("[1-9][0-9]{0,19}", data[k])
                for k in ("birth", "vmBirth")) and uint(data["created"]))
    return data


def save(fd, data):
    run = data["run"]
    require(token(run))
    temp = "." + secrets.token_hex(16)
    stream = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
    try:
        with os.fdopen(stream, "wb") as f:
            f.write(json.dumps(data, allow_nan=False).encode())
        os.replace(temp, run, src_dir_fd=fd, dst_dir_fd=fd)
    except BaseException:
        os.unlink(temp, dir_fd=fd)
        raise


def validate(sample, declaration, now):
    require(type(sample) is dict and sample.keys() == FIELDS and
            sample["run"] == declaration["run"] and token(sample["scope"]))
    require(uint(sample["ts"]) and declaration["created"] <= sample["ts"]
            and 0 <= now - sample["ts"] < TTL)
    require(uint(sample["elapsedNs"], 10**10) and sample["elapsedNs"] >= 10**9
            and uint(sample["cpuUs"]) and sample["cpuUs"] * 1000 <= sample["elapsedNs"] * 4096)
    require(uint(sample["memory"]) and (sample["limit"] is None or uint(sample["limit"])))


def counters(group):
    cpu = dict(line.split() for line in (group / "cpu.stat").read_text().splitlines())
    return group.stat().st_ino, int(cpu["usage_usec"]), time.monotonic_ns()


def measure(group, run, *, root=Path("/sys/fs/cgroup"), boot_id=Path("/proc/sys/kernel/random/boot_id")):
    """One dedicated leaf cgroup, no command inspection and no guest-side state."""
    group = group.resolve(strict=True)
    require(token(run) and group.is_relative_to(root) and
            group != root and not any(child.is_dir() for child in group.iterdir()))
    ino, before, start = counters(group)
    time.sleep(2)
    end_ino, after, end = counters(group)
    memory = int((group / "memory.current").read_text())
    limit = (group / "memory.max").read_text().strip()
    require(ino == end_ino == group.stat().st_ino and after >= before and
            not any(child.is_dir() for child in group.iterdir()))
    boot = boot_id.read_text().strip()
    require(boot)
    scope = hashlib.sha256(f"{boot}/{ino}".encode()).hexdigest()[:32]
    return dict(run=run, scope=scope, ts=int(time.time()), elapsedNs=end-start,
                cpuUs=after-before, memory=memory, limit=None if limit == "max" else int(limit))


def host(args):
    import fcntl
    from governor import identity
    from asterlane_core.vm_observation import IMAGE

    sample = decode(sys.stdin.buffer.readline(MAX_BYTES + 1)) if args.action == "receive" else None
    fd = directory(ROOT, args.action == "begin")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "begin":
            pid = os.getppid()
            require(pid > 1 and 1 < args.vm < 2**31)
            proc, vm = identity(pid), identity(args.vm)
            require(proc and vm and vm[1] == IMAGE and pid != args.vm)
            run = secrets.token_hex(16)
            names = files(fd)
            require(len(names) < MAX_RUNS and run not in names)
            save(fd, dict(pid=pid, birth=str(proc[0]), vm=args.vm, vmBirth=str(vm[0]),
                          run=run, created=int(time.time()), sample=None))
            print(run)
            return
        data = read(fd, args.run)
        if args.action == "finish":
            os.unlink(args.run, dir_fd=fd)
            return
        validate(sample, data, time.time())
        last = data["sample"]
        require(last is None or (type(last) is dict and last.get("scope") == sample["scope"]
                                 and uint(last.get("ts")) and last["ts"] < sample["ts"]))
        save(fd, dict(data, sample=sample))
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("begin").add_argument("vm", type=int)
    for verb in ("receive", "finish"):
        sub.add_parser(verb).add_argument("run")
    emitter = sub.add_parser("measure")
    emitter.add_argument("run")
    emitter.add_argument("group", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "measure":
            print(json.dumps(measure(args.group, args.run)))
        else:
            host(args)
    except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError):
        parser.exit(1, "Run observation unavailable. Check bindings, permissions and clocks.\n")


if __name__ == "__main__":
    main()
