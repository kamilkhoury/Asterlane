"""Read-only macOS block driver counters. Never combine across a topology change."""

import plistlib
import subprocess
import re
import time


def capture():
    raw = subprocess.check_output(
        ["/usr/sbin/ioreg", "-r", "-c", "IOBlockStorageDriver", "-l", "-d", "2", "-a"], timeout=3
    )
    drivers = {}
    for driver in plistlib.loads(raw):
        stats = driver.get("Statistics")
        if not stats:
            continue
        media = next(
            (
                m
                for m in driver.get("IORegistryEntryChildren", [])
                if m.get("IOObjectClass") == "IOMedia"
            ),
            {},
        )
        key = (driver["IORegistryEntryID"], media.get("IORegistryEntryID"))
        label = media.get("IORegistryEntryName", "").removesuffix(" Media")
        device = media.get("BSD Name", "")
        if not re.fullmatch(r"disk\d+", device):
            device = ""
        drivers[key] = (stats, device, label[:80], media.get("Size"))
    return time.monotonic(), drivers


def compare(prev, cur):
    if not prev or not cur:
        return [], None
    dt = cur[0] - prev[0]
    a, b = prev[1], cur[1]
    if not 0 < dt < 20 or not b:
        return [], None
    ok = a.keys() == b.keys()
    rows = []
    total = [0, 0]
    for key, (new, device, label, size) in b.items():
        row = dict(id=device, model=label, size=size)
        old = a[key][0] if key in a else {}

        def delta(name):
            x, y = old.get(name), new.get(name)
            return y - x if type(x) == type(y) == int and 0 <= x <= y else None

        for j, k in enumerate(("Read", "Write")):

            def diff(name):
                return delta(name + " (" + k + ")")

            name = k.lower()
            n = diff("Bytes")
            ops = diff("Operations")
            ns = diff("Total Time")
            if n is None:
                ok = False
            else:
                total[j] += n
            row[name] = round(n / dt) if n is not None else None
            row[name + "Ops"] = round(ops / dt, 2) if ops is not None else None
            row[name + "Ms"] = round(ns / ops / 1e6, 4) if ops and ns else None
        for counter in ("Errors", "Retries"):
            vals = [delta(counter + " (" + k + ")") for k in ("Read", "Write")]
            row[counter.lower()] = sum(vals) if None not in vals else None
        if device:
            rows.append(row)
    return rows, ([round(n / dt) for n in total] if ok else None)
