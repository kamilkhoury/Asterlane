"""Read-only host telemetry with one previous observation per collector."""

import math
import os
import time
from heapq import nlargest
from typing import NamedTuple

import psutil

MAX_INTERVAL = 10
MAX_JOBS = 20
MAX_WORKLOADS = 256
_UNAVAILABLE = (psutil.Error, OSError, NotImplementedError, ValueError, OverflowError)


def _system_root():
    if os.name != "nt":
        return "/"
    drive = os.environ.get("SystemDrive", "")
    if (
        len(drive) != 2
        or drive[0] not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
        or drive[1] != ":"
    ):
        raise ValueError("Missing local system drive")
    return drive + "\\"


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _capacity(total, available):
    if _number(total) and total and _number(available) and available <= total:
        return total, available
    return None, None


def volume_paths(entries):
    """Require explicit labels so neither mount paths nor remote accounts reach the UI."""
    paths = {}
    for entry in entries:
        label, _, path = entry.partition("=")
        path = os.path.normpath(path)
        if (
            len(paths) >= 8
            or not 1 <= len(label) <= 32
            or not label.isprintable()
            or label != label.strip()
            or not os.path.isabs(path)
            or label.casefold() in {"system", *(name.casefold() for name in paths)}
            or path in paths.values()
        ):
            raise ValueError("Use up to eight distinct LABEL=absolute-mount entries.")
        paths[label] = path
    return paths


def volume_capacity(path):
    def mounted():
        matches = [p for p in psutil.disk_partitions(all=True) if p.mountpoint == path]
        if len(matches) != 1:
            raise ValueError("Mount unavailable")
        return matches[0]

    # A disappearing mount may yield plausible parent-filesystem readings.
    try:
        before = mounted()
        usage = psutil.disk_usage(path)
        total, free = _capacity(usage.total, usage.free)
        if total is None or before != mounted():
            raise ValueError("Unstable mount")
        return {"total": total, "free": free, "fs": before.fstype, "ts": time.time()}
    except psutil.Error as exc:
        raise ValueError("Volume unavailable") from exc


def _cpu(rows):
    result = []
    for row in rows:
        # Guest ticks are already counted in user and nice on Linux.
        # Keep busy separate to avoid cancellation on fully idle cores.
        busy = sum(
            value
            for field, value in row._asdict().items()
            if field not in {"idle", "iowait", "guest", "guest_nice"}
        )
        idle = row.idle + getattr(row, "iowait", 0)
        result.append((busy, idle))
    return result


def _load(current, previous):
    if not current or len(current) != len(previous):
        return None, [None] * len(current)
    cores = []
    elapsed = active = 0
    for (busy, idle), (old_busy, old_idle) in zip(current, previous):
        used, waiting = busy - old_busy, idle - old_idle
        ticks = used + waiting
        if not _number(used) or not _number(waiting) or not ticks:
            cores.append(None)
            continue
        elapsed += ticks
        active += used
        cores.append(round(100 * used / ticks, 1))
    # Never rescale a subset of cores to represent the entire host.
    return (None if None in cores else round(100 * active / elapsed, 1)), cores


def _rate(current, previous, field, seconds):
    # A changed set of interfaces or drives invalidates the aggregate delta.
    if not seconds or not current or current.keys() != previous.keys():
        return None
    delta = 0
    for key, row in current.items():
        new = getattr(row, field)
        old = getattr(previous[key], field)
        if not _number(new) or not _number(old) or new < old:
            return None
        delta += new - old
    return round(delta / seconds)


def _jobs(previous, seconds):
    counters = {}
    rows = []
    identities = {}
    fields = ["pid", "create_time", "name", "cpu_times", "memory_info"]
    for proc in psutil.process_iter(fields):
        info = proc.info
        pid, born = info["pid"], info["create_time"]
        if pid == 0 or not _number(born):
            continue
        identities[pid] = (born, proc)
        cpu = None
        times = info["cpu_times"]
        if times:
            key = pid, born
            total = times.user + times.system
            if _number(total):
                counters[key] = total
                if seconds and key in previous and previous[key] <= total:
                    cpu = round(100 * (total - previous[key]) / seconds, 1)
        rss = getattr(info["memory_info"], "rss", None)
        name = "".join(c for c in (info["name"] or "")[:80] if c.isprintable())
        rows.append(
            {
                "pid": pid,
                "name": name or "Unknown",
                "cpu": cpu,
                "rss": rss if _number(rss) else None,
            }
        )

    def order(row):
        return (row["cpu"] if row["cpu"] is not None else -1, row["rss"] or 0)

    ranked = nlargest(MAX_WORKLOADS, rows, key=order)
    workloads = []
    # Recheck identity after enumeration. A recycled PID cannot inherit a parent link.
    for row in ranked:
        born, proc = identities[row["pid"]]
        details = {}
        try:
            if hasattr(proc, "as_dict"):
                details = proc.as_dict(attrs=["ppid", "nice", "status"])
                if not proc.is_running():
                    continue
        except _UNAVAILABLE:
            details = {}
        parent = details.get("ppid")
        if parent not in identities or identities[parent][0] > born or parent == row["pid"]:
            parent = None
        priority = details.get("nice")
        if isinstance(priority, int):
            priority = getattr(priority, "name", int(priority))
        else:
            priority = None
        workloads.append(
            dict(row, parent=parent, born=born, priority=priority, status=details.get("status"))
        )
    return counters, ranked[:MAX_JOBS], workloads, len(rows)


class _Observation(NamedTuple):
    monotonic: float
    wall: float
    cpu: list
    disk: dict
    network: dict
    jobs: dict


class Collector:
    """Sample serially in one producer. Consumers share its completed snapshot."""

    def __init__(self, processes=False, disk_devices=False):
        self.disk_devices = disk_devices is True
        self.processes = processes is True
        self._previous = None

    def sample(self):
        start = time.monotonic()
        wall = time.time()
        prior = self._previous
        seconds = None
        # Some monotonic clocks pause during sleep. Discard either kind of gap.
        if (
            prior
            and 0 < start - prior.monotonic <= MAX_INTERVAL
            and 0 < wall - prior.wall <= MAX_INTERVAL
        ):
            seconds = start - prior.monotonic
        else:
            prior = _Observation(start, wall, [], {}, {}, {})

        errors = []

        def read(source, fn):
            try:
                return fn()
            except _UNAVAILABLE:
                errors.append(source)
                return None

        ticks = read("cpu", lambda: _cpu(psutil.cpu_times(percpu=True))) or []
        cpu, cores = _load(ticks, prior.cpu)
        disk = read("disk", lambda: psutil.disk_io_counters(perdisk=True, nowrap=False)) or {}
        net = read("network", lambda: psutil.net_io_counters(pernic=True, nowrap=False)) or {}
        memory = read("memory", psutil.virtual_memory)
        ram, available = _capacity(memory.total, memory.available) if memory else (None, None)
        swap = getattr(read("swap", psutil.swap_memory), "used", None)
        volume = read("storage", lambda: psutil.disk_usage(_system_root()))
        total, free = _capacity(volume.total, volume.free) if volume else (None, None)
        sensor = getattr(psutil, "sensors_battery", None)
        power = read("battery", sensor) if sensor else None
        level = getattr(power, "percent", None)
        plugged = getattr(power, "power_plugged", None)
        counters, jobs, workloads, observed = {}, [], [], None
        if self.processes:
            counters, jobs, workloads, observed = read(
                "processes", lambda: _jobs(prior.jobs, seconds)
            ) or ({}, [], [], None)

        self._previous = _Observation(start, wall, ticks, disk, net, counters)
        return {
            "ts": int(wall),
            "cpu": cpu,
            "cores": cores,
            "ram": ram,
            "available": available,
            "swap": swap if _number(swap) else None,
            "total": total,
            "free": free,
            "read": _rate(disk, prior.disk, "read_bytes", seconds),
            "write": _rate(disk, prior.disk, "write_bytes", seconds),
            "disks": [
                {
                    "name": "".join(c for c in key[:80] if c.isprintable()),
                    "read": _rate(
                        {key: disk[key]},
                        {key: prior.disk[key]} if key in prior.disk else {},
                        "read_bytes",
                        seconds,
                    ),
                    "write": _rate(
                        {key: disk[key]},
                        {key: prior.disk[key]} if key in prior.disk else {},
                        "write_bytes",
                        seconds,
                    ),
                }
                for key in sorted(disk)[:128]
            ]
            if self.disk_devices
            else None,
            "rx": _rate(net, prior.network, "bytes_recv", seconds),
            "tx": _rate(net, prior.network, "bytes_sent", seconds),
            "battery": level if _number(level) and level <= 100 else None,
            "plugged": plugged if type(plugged) is bool else None,
            "processes": self.processes,
            "jobs": jobs,
            "workloads": workloads,
            "observed": observed,
            "batterySeconds": getattr(power, "secsleft", None)
            if _number(getattr(power, "secsleft", None))
            else None,
            "errors": errors,
        }
