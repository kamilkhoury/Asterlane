"""macOS passive sensors. Caller owns sampling intervals, state and policy."""

import ctypes as C
import errno
import os
from pathlib import Path
import plistlib
import re
import subprocess as sp
import time
from xml.parsers.expat import ExpatError

import intelligence
from . import domains, electrical, power_intelligence

HOME = Path.home()
L = C.CDLL(None, use_errno=True)


def cmd(*a, timeout=3):
    return sp.check_output(a, timeout=timeout, stderr=sp.DEVNULL).decode(errors="replace")


def sysval(k):
    x = C.c_uint64()
    size = C.c_size_t(8)
    if L.sysctlbyname(k.encode(), C.byref(x), C.byref(size), None, 0) == 0:
        return x.value


def io(k):
    return plistlib.loads(
        sp.check_output(["/usr/sbin/ioreg", "-r", "-c", k, "-a", "-d", "1"], timeout=3)
    )[0]


def signed(x):
    return x - 2**64 if x >= 2**63 else x


def power(condition, *, monitor=False):
    b = io("AppleSmartBattery")
    p = b.get("PowerTelemetryData", {})
    data = b.get("BatteryData") or {}
    r = dict(
        **condition,
        fullCharge=b.get("FullyCharged"),
        actual=b.get("AppleRawCurrentCapacity", data.get("AppleRawCurrentCapacity")),
        full=b.get("AppleRawMaxCapacity", data.get("AppleRawMaxCapacity")),
        design=b.get("DesignCapacity", data.get("DesignCapacity")),
        voltage=b.get("Voltage"),
        current=signed(b.get("InstantAmperage", 0)) if "InstantAmperage" in b else None,
        level=b.get("CurrentCapacity"),
        ac=b.get("ExternalConnected"),
        charging=b.get("IsCharging"),
        rated=b.get("AdapterDetails", {}).get("Watts"),
        stamp=b.get("UpdateTime"),
        cycles=b.get("CycleCount"),
        temp=round(b.get("Temperature", 0) / 100, 1) or None,
    )
    for name, k in [("input", "SystemPowerIn"), ("load", "SystemLoad"), ("net", "BatteryPower")]:
        if k in p:
            r[name] = round(signed(p[k]) / 1000, 2)
    if r.get("load") is not None and r["load"] < 0:
        r["rawLoad"] = r.pop("load")
        r["invalidDemand"] = True
    if r.get("ac") is None:
        try:
            source = cmd("/usr/bin/pmset", "-g", "batt", timeout=2).splitlines()
        except (OSError, sp.SubprocessError):
            source = []
        if source and source[0].strip() in (
            "Now drawing from 'AC Power'",
            "Now drawing from 'Battery Power'",
        ):
            r["ac"] = "AC Power" in source[0]
            r["sourceMethod"] = "pmset"
    intelligence.extend_power(r, b)
    if not monitor:
        return r
    # Diagnostics cannot change the battery observations used by the controller.
    try:
        power_intelligence.observe(r, b)
    except (ArithmeticError, LookupError, OSError, TypeError, ValueError, sp.SubprocessError):
        r.pop("intelligence", None)
    try:
        r["electrical"] = electrical.sample(r, b, int(time.time()))
    except (ArithmeticError, LookupError, TypeError, ValueError):
        r["electrical"] = {}
    try:
        r["domains"] = domains.read(
            enabled=True, changed_at=(r.get("intelligence") or {}).get("sourceChangedAt")
        )
    except (ArithmeticError, LookupError, OSError, TypeError, ValueError, sp.SubprocessError, RuntimeError):
        r["domains"] = {"state": "unavailable"}
    return r


def gpu():
    raw = sp.check_output(
        ["/usr/sbin/ioreg", "-r", "-c", "AGXAccelerator", "-a", "-d", "1"], timeout=1.2
    )
    devices = plistlib.loads(raw)
    return _gpu_metrics(devices[0]) if len(devices) == 1 else {}


def gpu_frame():
    """Reuse one device snapshot only when all clients are direct, distinct leaves."""
    try:
        raw = sp.check_output(
            ["/usr/sbin/ioreg", "-r", "-a", "-l", "-c", "AGXAccelerator", "-d", "0"],
            timeout=1.2, stderr=sp.DEVNULL,
        )
        stamp = time.monotonic()
        devices = plistlib.loads(raw)
        if len(devices) != 1:
            # Separate per-card inventory remains authoritative without one pulse scope.
            return {}, None, None
        device = devices[0]
        clients = device.get("IORegistryEntryChildren", [])
        registry = device.get("IORegistryEntryID")
        if (type(registry) is int and registry > 0 and clients and all(
            c.get("IOObjectClass") == "AGXDeviceUserClient"
            and not c.get("IORegistryEntryChildren")
            and type(c.get("IORegistryEntryID")) is int
            and c["IORegistryEntryID"] > 0
            for c in clients
        ) and len({c["IORegistryEntryID"] for c in clients}) == len(clients)):
            return _gpu_metrics(device), clients, stamp
        return _gpu_metrics(device), None, None
    except (OSError, sp.SubprocessError, plistlib.InvalidFileException, ExpatError, ValueError,
            AttributeError, KeyError, TypeError, OverflowError):
        pass
    # A shallow retry can recover utilization, never ownership.
    return gpu(), None, None


def _gpu_metrics(a):
    g = a["PerformanceStatistics"]
    return dict(
        gpuDevice=a.get("IORegistryEntryID"),
        gpuAt=int(time.time()),
        chip=a.get("model") if isinstance(a.get("model"), str) else None,
        gpuCount=a.get("gpu-core-count"),
        allocation=g.get("Alloc system memory"),
        recoveries=g.get("recoveryCount"),
        gpu=g.get("Device Utilization %"),
        gpuMem=g.get("In use system memory"),
        renderer=g.get("Renderer Utilization %"),
        tiler=g.get("Tiler Utilization %"),
    )


def ticks():
    v = (C.c_uint32 * 4)()
    n = C.c_uint32(4)
    if L.host_statistics(L.mach_host_self(), 3, v, C.byref(n)) != 0:
        raise ValueError()
    return list(v)


def memory():
    raw = cmd("/usr/bin/vm_stat")
    pg = int(re.search(r"page size of (\d+)", raw)[1])
    v = {k: int(x) * pg for k, x in re.findall(r"([a-zA-Z -]+):\s+(\d+)\.", raw)}
    u = (C.c_uint64 * 4)()
    n = C.c_size_t(C.sizeof(u))
    swap = u[2] if L.sysctlbyname(b"vm.swapusage", u, C.byref(n), None, 0) == 0 else None
    return dict(
        pressure={1: "Normal", 2: "Elevated", 4: "Critical"}.get(
            sysval("kern.memorystatus_vm_pressure_level"), "Unknown"
        ),
        ram=sysval("hw.memsize"),
        swap=swap,
        wired=v["Pages wired down"],
        compressed=v["Pages occupied by compressor"],
        anonymous=v["Anonymous pages"],
        cached=v["File-backed pages"],
        swapIn=v["Swapins"],
        swapOut=v["Swapouts"],
    )


_base = (C.c_uint32 * 2)()
_cpu_scale = (
    (_base[0] / _base[1]) / 1e9 if L.mach_timebase_info(C.byref(_base)) == 0 and _base[1] else None
)
_rusage6 = L.proc_pid_rusage(os.getpid(), 6, C.byref((C.c_uint64 * 64)())) == 0


def usage(pid):
    a = (C.c_uint64 * 64)()
    if L.proc_pid_rusage(pid, 6 if _rusage6 else 4, C.byref(a)) == 0:
        return a[10], a[9], a[18], a[19], a[2] + a[3], a[42] if _rusage6 else None


def project(pid):
    buf = C.create_string_buffer(4096)
    if L.proc_pidinfo(pid, 9, 0, buf, 4096) == 2352:
        s = buf.raw[152:1176].split(b"\0")[0].decode(errors="replace")
        if s.startswith(str(HOME) + "/") and not s.startswith(str(HOME) + "/Library/"):
            return Path(s).name[:55]
    return ""


def process_rows(model_root, last, dt, observations=None, priorities=None):
    rows = []
    now = {}
    names = {}
    meta = {}
    for line in cmd(
        "/bin/ps", "-A", "-o", "pid=,ppid=,state=,pcpu=,rss=,etime=,uid=,nice=,pri=,comm="
    ).splitlines():
        a = line.split(None, 9)
        if len(a) != 10:
            continue
        pid, ppid, state, cpu, rss, age, uid, nice, pri, path = a
        pid = int(pid)
        ppid = int(ppid)
        if priorities is not None and pri.lstrip("-").isdigit():
            priorities[pid] = [int(pri), int(nice) if nice.lstrip("-").isdigit() else None]
        name = path.rsplit("/", 1)[-1][:75]
        match = re.search(r"/([^/]+)\.app/", path)
        group = match[1] if match else name
        u = usage(pid)
        key = str(pid) + "-" + str(u[0] if u else name)
        pr = ""
        if observations is not None and (
            not u or uid != str(os.getuid()) or not nice.lstrip("-").isdigit()
        ):
            why = (
                errno.errorcode.get(C.get_errno(), "Unavailable")
                if not u
                else "Different owner"
                if uid != str(os.getuid())
                else "Priority unavailable"
            )
            buf = C.create_string_buffer(4096)
            image = (
                buf.value.decode(errors="replace")
                if why != "ESRCH" and L.proc_pidpath(pid, buf, 4096) > 0
                else ""
            )
            observations[pid] = [uid, why, image]
        if name == "llama-server":
            group = (
                "Qwen · Local"
                if path == str(model_root / "AI/Weights/Qwen4-GGUF/llama-server")
                else "Other llama.cpp"
            )
        elif "Virtualization.framework/" in path:
            group = "Virtual machines"
        elif (
            name.lower().startswith(
                (
                    "node",
                    "python",
                    "ruby",
                    "java",
                    "deno",
                    "cargo",
                    "go",
                    "swift",
                    "tsc",
                    "bun",
                    "npm",
                    "clang",
                    "make",
                    "git",
                )
            )
            and not match
        ):
            pr = project(pid)
            group = (pr + " · " + name) if pr else name
        ft = rd = wr = growth = interval = watts = None
        if u:
            if uid == str(os.getuid()) and nice.lstrip("-").isdigit():
                meta[pid] = (path, u[0], int(nice))
            ft = u[1]
            now[key] = u
            if key in last and 0 < dt < 20:
                if (
                    len(u) > 5
                    and len(last[key]) > 5
                    and u[5] != None
                    and last[key][5] != None
                    and u[5] >= last[key][5]
                ):
                    watts = round((u[5] - last[key][5]) / 1e9 / dt, 5)
                    if watts > 500:
                        watts = None
                if _cpu_scale and u[4] >= last[key][4]:
                    interval = round((u[4] - last[key][4]) * _cpu_scale * 100 / dt, 1)
                growth = round((ft - last[key][1]) / dt)
                rd = max(0, round((u[2] - last[key][2]) / dt))
                wr = max(0, round((u[3] - last[key][3]) / dt))
        rows.append(
            [
                group,
                pid,
                ppid,
                state,
                round(float(cpu), 1),
                int(rss) * 1024,
                ft,
                rd,
                wr,
                age,
                name,
                growth,
                interval,
                watts,
            ]
        )
        names[pid] = name
    if observations is not None:
        for row in rows:
            if row[1] in observations:
                observations[row[1]].append(names.get(row[2], "Parent unavailable"))
    return rows, now, meta


def _loopback(fields):
    from .link_counters import Counters
    if len(fields) not in (10, 11):
        return None
    link = re.fullmatch(r"<Link#([0-9]{1,10})>", fields[2])
    raw = fields[-5], fields[-2]
    if not link or not all(re.fullmatch(r"[0-9]{1,20}", v) for v in raw):
        return None
    index = int(link[1])
    values = tuple(map(int, raw))
    if 0 < index <= 0x7fffffff and max(values) < 2**64:
        return Counters(values, index)
    return None


def network(*, timeout=3, loopback=None):
    d = {}
    lines = cmd("/usr/sbin/netstat", "-ibn", timeout=timeout).splitlines()
    if not lines or lines[0].split() != (
        "Name Mtu Network Address Ipkts Ierrs Ibytes Opkts Oerrs Obytes Coll".split()
    ):
        return d
    # Point-to-point interfaces can omit Address. The seven counters stay aligned.
    for line in lines[1:]:
        a = line.split()
        if (loopback is not None and len(a) >= 3 and a[0].rstrip("*") == "lo0"
                and a[2].startswith("<Link")):
            loopback(_loopback(a))
        if (
            len(a) in (10, 11)
            and a[2].startswith("<Link")
            and not a[0].startswith("lo")
            and a[-5].isdigit()
            and a[-2].isdigit()
        ):
            d[a[0].rstrip("*")] = (int(a[-5]), int(a[-2]))
    return d
