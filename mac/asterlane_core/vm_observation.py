"""Local review evidence from the current user's existing macOS process scan."""
from .measurements import numeric

SERVICE = "com.apple.Virtualization.VirtualMachine"
IMAGE = ("/System/Library/Frameworks/Virtualization.framework/Versions/A/"
         f"XPCServices/{SERVICE}.xpc/Contents/MacOS/{SERVICE}")
LIMIT = 8


def observe(sample, meta, dt):
    """Process CPU uses 100 percent per logical core. Missing values stay unknown."""
    if sample.get("processScanValid") is not True:
        return None
    interval = dt if numeric(dt) and 0 < dt < 20 else None
    cores = sample.get("cores")
    ceiling = cores * 100 if type(cores) is int and cores > 0 else 0
    rows = []
    for job in sample["jobs"]:
        if len(job) < 13 or job[10] != SERVICE:
            continue
        pid = job[1]
        if type(pid) is not int or pid <= 1:
            continue
        # meta excludes tasks without same-account task statistics. A group label,
        # resident memory or a smoothed ps CPU reading cannot replace this evidence.
        identity = meta.get(pid)
        if not identity or identity[0] != IMAGE:
            continue
        birth = identity[1]
        if type(birth) is not int or not 0 < birth < 2**64:
            continue
        footprint, cpu = job[6], job[12]
        rows.append(dict(
            pid=pid,
            birth=str(birth),
            footprint=footprint if type(footprint) is int and 0 <= footprint < 2**53 else None,
            cpu=cpu if interval and ceiling and numeric(cpu, ceiling) else None,
        ))
    rows.sort(key=lambda r: r["pid"])
    return dict(ts=sample["ts"], count=len(rows), omitted=max(0, len(rows) - LIMIT),
                interval=interval, rows=rows[:LIMIT])


def record(observation, stamp):
    """Reject stale, unbounded or expanded payloads at the journal boundary."""
    if not isinstance(observation, dict) or observation.get("ts") != stamp:
        return None
    if observation.keys() != {"ts", "count", "omitted", "interval", "rows"}:
        return None
    rows, count, omitted = (observation[k] for k in ("rows", "count", "omitted"))
    if (not isinstance(rows, list) or len(rows) > LIMIT or type(count) is not int
            or type(omitted) is not int or omitted < 0 or len(rows) + omitted != count):
        return None
    dt = observation["interval"]
    if dt is not None and not (numeric(dt) and 0 < dt < 20):
        return None
    for r in rows:
        if not isinstance(r, dict) or r.keys() != {"pid", "birth", "footprint", "cpu"}:
            return None
        pid, born, size, cpu = (r[k] for k in ("pid", "birth", "footprint", "cpu"))
        if (type(pid) is not int or pid <= 1 or not isinstance(born, str) or len(born) > 20
                or not born.isascii() or not born.isdecimal() or not 0 < int(born) < 2**64
                or size is not None and (type(size) is not int or not 0 <= size < 2**53)
                or cpu is not None and (dt is None or not numeric(cpu))):
            return None
    return observation
