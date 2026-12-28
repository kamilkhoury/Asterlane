"""Passive macOS counters for the bounded install handoff. No worker or actions."""

import os
from pathlib import Path
import re
import shutil
import time

import disk124
from insight import network_summary
from . import acquisition, macos
from .measurements import battery_level, numeric, percent


def _reserve(home):
    folder = home / "Library/Application Support/Asterlane"
    try:
        fd = os.open(folder, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        try:
            acquisition.check_owner(os.fstat(fd))
            value = acquisition.read(fd, "policy.json").get("reserve")
        finally:
            os.close(fd)
    except FileNotFoundError:
        value = 8  # Continuity's default on hosts without customized policy.
    except (OSError, ValueError, AttributeError, RecursionError):
        return None
    return value * 2**30 if type(value) is int and 1 <= value <= 512 else None


def _adapters():
    # Reuse the live classification without invoking device discovery or Bluetooth.
    ports = macos.cmd("/usr/sbin/networksetup", "-listallhardwareports", timeout=0.6)
    names = {n: kind for kind, n in re.findall(r"Hardware Port: (.+)\nDevice: (\S+)", ports)}
    interfaces = macos.cmd("/sbin/ifconfig", "-a", timeout=0.6)
    adapters = {}
    for block in re.split(r"\n(?=\w+: flags)", interfaces):
        name = block.partition(":")[0]
        if name not in names:
            continue
        status = re.search(r"status: (\S+)", block)
        speed = re.search(r"(\d+)(g?)base", block, re.I)
        mbps = int(speed[1]) * (1000 if speed[2] else 1) if speed else None
        adapters[name] = [names[name], status[1] if status else "unknown", mbps]
    return adapters


def _sensor(fn, *args):
    # A failed sensor must leave a gap only in its own series.
    try:
        return fn(*args)
    except Exception:
        return None


def _links(frame, previous, current, elapsed):
    links = {}
    for name in current.keys() & previous.keys():
        pair = list(zip(current[name], previous[name]))
        if len(pair) == 2 and all(type(a) is type(b) is int and a >= b >= 0 for a, b in pair):
            links[name] = [round((a - b) / elapsed) for a, b in pair]
    frame["links"] = links
    channels = {k for k in current.keys() | previous.keys() if k.startswith("en")}
    if channels and channels <= links.keys():
        frame["rx"], frame["tx"] = [sum(links[k][i] for k in channels) for i in (0, 1)]
    network_summary(frame)


class UpdateSensors:
    """One instance per update. The caller archives only history.aggregate(frame)."""

    def __init__(self, home):
        self.home = Path(home)
        self.reserve = _reserve(self.home)
        self.previous = None
        # Match the worker's host calibration identity, without retaining it in history.
        self.model = _sensor(macos.cmd, "/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string")
        if not self.model:
            self.model = _sensor(macos.cmd, "/usr/sbin/sysctl", "-n", "hw.model")

    def read(self):
        start, wall = time.monotonic(), time.time()
        frame = dict(
            ts=int(wall), held=None, power={}, continuity={}, processScanValid=False,
            cores=os.cpu_count(), hw={"model": (self.model or "").strip()},
        )
        cpu = _sensor(macos.ticks)
        mem = _sensor(macos.memory) or {}
        net = _sensor(macos.network) or {}
        net_at = time.monotonic()
        disk = _sensor(disk124.capture)
        prior = self.previous
        self.previous = (start, wall, cpu, mem.get("swapOut"), net, net_at, disk)

        radio = _sensor(_adapters) or {}
        frame["radio"] = dict(adapters=radio, stamp=frame["ts"])
        capacity = _sensor(shutil.disk_usage, self.home)
        if capacity:
            frame["local"] = [capacity.total, capacity.free]
        power = _sensor(macos.power, {}) or {}
        for key in ("load", "rawLoad", "input", "temp", "net", "stamp", "current", "ac", "charging"):
            if key in power:
                frame["power"][key] = power[key]
        frame["power"]["level"] = battery_level(frame["ts"], power)
        gpu = _sensor(macos.gpu) or {}
        frame["gpu"] = percent(gpu.get("gpu"))
        for key in ("gpuAt", "chip", "gpuCount"):
            if key in gpu:
                frame[key] = gpu[key]
        if numeric(gpu.get("gpuMem")):
            frame["gpuMem"] = gpu["gpuMem"]
        for key in ("ram", "pressure", "swap", "compressed", "wired"):
            if key in mem:
                frame[key] = mem[key]
        ram = mem.get("ram")
        if type(ram) is int and ram > 0:
            parts = [mem.get(k) for k in ("anonymous", "wired", "compressed")]
            if all(type(n) is int and 0 <= n <= ram for n in parts) and sum(parts) <= ram:
                frame["continuity"]["used"] = sum(parts)
            if self.reserve is not None:
                frame["continuity"]["guard"] = min(self.reserve, 0.35 * ram)

        # Avoid labeling delayed I/O or a sleep transition as one current snapshot.
        elapsed_capture = time.monotonic() - start
        if elapsed_capture >= 2 or abs(time.time() - wall - elapsed_capture) > 0.5:
            self.previous = None
            raise TimeoutError("Update counters are outside one capture interval.")
        if not prior:
            return frame
        before, stamp, ticks, swapped, network, network_at, devices = prior
        elapsed = start - before
        if not 0 < elapsed < 20 or wall <= stamp or abs(wall - stamp - elapsed) > 0.5:
            return frame
        if cpu and ticks and len(cpu) == len(ticks) == 4:
            delta = [a - b for a, b in zip(cpu, ticks)]
            if min(delta) >= 0 and sum(delta):
                frame["cpu"] = round(100 * (1 - delta[2] / sum(delta)), 1)
        if numeric(swapped) and numeric(mem.get("swapOut")) and mem["swapOut"] >= swapped:
            frame["swapOut"] = round((mem["swapOut"] - swapped) / elapsed)
        rows, total = _sensor(disk124.compare, devices, disk) or ([], None)
        if total is not None:
            frame["read"], frame["write"] = total
            frame["disk124"] = rows
        if network and net and 0 < net_at - network_at < 20:
            _links(frame, network, net, net_at - network_at)
        return frame
