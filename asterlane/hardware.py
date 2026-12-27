"""Opt-in graphics counters from the macOS I/O registry."""

import os
import plistlib
import select
import subprocess
import sys
import time

MAX_BYTES = 2**20


def parse_graphics(data):
    if len(data) > MAX_BYTES:
        raise ValueError("Registry exceeds the input limit")
    devices = plistlib.loads(data)
    if not isinstance(devices, list) or len(devices) > 32:
        raise ValueError("Invalid registry list")
    result = []
    for device in devices:
        if not isinstance(device, dict):
            continue
        info = device.get("PerformanceStatistics")
        if not isinstance(info, dict):
            continue
        cores = device.get("gpu-core-count")
        row = {"cores": cores if type(cores) is int and 0 < cores < 1000000 else None}
        for name, field in (("load", "Device"), ("renderer", "Renderer"), ("tiler", "Tiler")):
            value = info.get(field + " Utilization %")
            row[name] = value if type(value) in (int, float) and 0 <= value <= 100 else None
        result.append(row)
    return result


def graphics():
    if sys.platform != "darwin":
        raise NotImplementedError("Graphics counters require macOS")
    deadline = time.monotonic() + 2
    with subprocess.Popen(
        ["/usr/sbin/ioreg", "-r", "-c", "IOAccelerator", "-a", "-d", "1"],
        env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as child:
        try:
            data = bytearray()
            while len(data) <= MAX_BYTES:
                delay = deadline - time.monotonic()
                if delay <= 0 or not select.select([child.stdout], [], [], delay)[0]:
                    raise TimeoutError()
                chunk = os.read(child.stdout.fileno(), 8192)
                if not chunk:
                    break
                data.extend(chunk)
            if len(data) > MAX_BYTES or child.wait(timeout=max(0, deadline - time.monotonic())):
                raise OSError("Registry unavailable")
        except subprocess.TimeoutExpired as error:
            raise TimeoutError() from error
        finally:
            if child.poll() is None:
                child.kill()
    try:
        return {"ts": time.time(), "devices": parse_graphics(bytes(data))}
    except (plistlib.InvalidFileException, RecursionError) as error:
        raise ValueError("Invalid registry") from error
