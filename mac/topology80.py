"""Local, read-only hardware inventory. Keep absence distinct from zero."""

import csv
import os
import platform
import plistlib
import json
import subprocess
import threading
import time
import sys
import re
import math
from pathlib import Path

M = 2**20


def run(args, timeout=5):
    return subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=timeout).decode(
        errors="replace"
    )


def read(p):
    try:
        return p.read_text().strip()
    except OSError:
        return ""


def number(v):
    try:
        n = float(str(v).split()[0])
        return n if math.isfinite(n) and n >= 0 else None
    except (ValueError, IndexError):
        return None


def scale(x, n):
    a = number(x)
    return round(a / n, 3) if a != None else None


speeds = [0, 2.5, 5, 8, 16, 32, 64, 128]


def link(g, w):
    g = number(g)
    w = number(w)
    if g not in range(1, len(speeds)) or w not in (1, 2, 4, 8, 12, 16, 32):
        return None
    return [int(g), int(w)]


def reg(n):
    return link(n & 15, (n >> 4) & 63) if isinstance(n, int) and n & 65535 != 65535 else None


def decode(speed, width):
    n = number(speed)
    return link(speeds.index(n), width) if n in speeds else None


def pci(name, addr, cap, now, slot="", parent="", errors=None):
    return dict(name=name, bus=addr, cap=cap, now=now, slot=slot, parent=parent, errors=errors)


def apple(nodes):
    rows = []
    for i, x in enumerate(nodes):
        name = x.get("IORegistryEntryName", "PCI")
        slot = x.get("AAPL,slot-name", "")
        if isinstance(slot, bytes):
            slot = slot.decode(errors="replace").strip("\x00")
        rows.append(
            pci(
                name,
                "IO " + str(x.get("IORegistryEntryID", i)),
                reg(x.get("IOPCIExpressLinkCapabilities")),
                reg(x.get("IOPCIExpressLinkStatus")),
                str(slot),
            )
        )
    return rows


def mac():
    from asterlane_core.board import mac_platform

    raw = subprocess.check_output(
        ["/usr/sbin/ioreg", "-a", "-r", "-d", "1", "-c", "IOPCIDevice"], timeout=4
    )
    return dict(
        board=run(["/usr/sbin/sysctl", "-n", "hw.model"]).strip(),
        sockets="SoC",
        platform=mac_platform(),
        pci=apple(plistlib.loads(raw)),
        slots=[],
        controllers=["Unified memory · CPU and GPU share RAM"],
        ecc=None,
    )


def bus(x):
    return re.sub("^00000000:", "0000:", str(x).lower())


def linux(root=Path("/sys")):
    base = root / "bus/pci"
    rows = []
    slots = []
    devices = list((base / "devices").glob("*"))
    for slot in sorted((base / "slots").glob("*")):
        a = read(slot / "address")
        if a:
            slots.append([slot.name, a, [d.name for d in devices if d.name.split(".")[0] == a]])
    for d in devices:
        kind = read(d / "class")[2:6]
        name = {
            "0108": "NVMe",
            "0106": "SATA",
            "0200": "Ethernet",
            "0280": "Network",
            "0300": "Display",
            "0302": "3D",
            "0604": "Bridge",
            "0c03": "USB",
        }.get(kind, "PCI")
        if (d / "driver").exists():
            name += " · " + (d / "driver").resolve().name

        def field(k):
            return decode(read(d / (k + "_link_speed")), read(d / (k + "_link_width")))

        errs = [
            int(v)
            for f in d.glob("aer_dev_*")
            for v in re.findall(r"(?m)^TOTAL_ERR_\w+\s+(\d+)", read(f))
        ]
        rows.append(
            pci(
                name + " " + read(d / "vendor") + ":" + read(d / "device"),
                d.name,
                field("max"),
                field("current"),
                next((s for s, a, n in slots if d.name in n), ""),
                d.resolve().parent.name,
                sum(errs) if errs else None,
            )
        )
    cpus = {
        read(i) for i in (root / "devices/system/cpu").glob("cpu*/topology/physical_package_id")
    } - {""}
    ecc = [
        int(v)
        for p in (root / "devices/system/edac/mc").glob("mc*/ue_count")
        if (v := read(p)).isdigit()
    ]
    return dict(
        board=read(root / "class/dmi/id/board_name"),
        sockets=len(cpus) or None,
        slots=slots,
        pci=rows,
        ecc=sum(ecc) if ecc else None,
        controllers=[p.name for p in (root / "class/block").glob("*") if (p / "device").exists()],
    )


def windows():
    code = """$ErrorActionPreference='Stop'
 $b=Get-CimInstance Win32_BaseBoard|Select-Object -First 1
 $d=@(Get-PnpDevice -PresentOnly | Where-Object {$_.InstanceId -like 'PCI*'} | ForEach-Object {
 $p=@{}; Get-PnpDeviceProperty -InstanceId $_.InstanceId -ErrorAction SilentlyContinue | ForEach-Object {$p[$_.KeyName]=$_.Data}
 [pscustomobject]@{name=$_.FriendlyName;location=$p['DEVPKEY_Device_LocationInfo'];gen=$p['DEVPKEY_PciDevice_CurrentLinkSpeed'];width=$p['DEVPKEY_PciDevice_CurrentLinkWidth'];max=$p['DEVPKEY_PciDevice_MaxLinkSpeed'];lanes=$p['DEVPKEY_PciDevice_MaxLinkWidth'];slot=$p['DEVPKEY_Device_UINumber']}
 })
 [pscustomobject]@{board=$b.Product;sockets=@(Get-CimInstance Win32_Processor).Count;devices=$d;slots=@(Get-CimInstance Win32_SystemSlot|Select-Object SlotDesignation,CurrentUsage);drives=@(Get-PhysicalDisk -ErrorAction SilentlyContinue|Select-Object FriendlyName,HealthStatus)}|ConvertTo-Json -Depth 4 -Compress"""
    return winparse(
        json.loads(
            run(
                [
                    str(
                        Path(os.environ["SystemRoot"])
                        / "System32/WindowsPowerShell/v1.0/powershell.exe"
                    ),
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    code,
                ],
                35,
            )
        )
    )


def winparse(z):
    return dict(
        board=z.get("board"),
        sockets=z.get("sockets"),
        ecc=None,
        controllers=[
            str(r.get("FriendlyName")) + " · " + str(r.get("HealthStatus"))
            for r in z.get("drives") or []
        ],
        slots=[
            [
                r.get("SlotDesignation"),
                {3: "Available", 4: "In use"}.get(r.get("CurrentUsage"), "Unknown"),
                [],
            ]
            for r in z.get("slots") or []
        ],
        pci=[
            pci(
                v.get("name") or "PCI",
                v.get("location") or "Unmapped",
                link(v.get("max"), v.get("lanes")),
                link(v.get("gen"), v.get("width")),
                str(v.get("slot") or ""),
            )
            for v in (z.get("devices") or [])
        ],
    )


def nvidia(raw, apps=""):
    records = []
    for row in csv.reader(raw.splitlines(), skipinitialspace=True):
        if len(row) < 14:
            continue
        idx, uid, name, addr = row[:4]
        util, total, used, temp, power, clock, gen, width, cap, lanes = map(number, row[4:14])
        jobs = []
        for a in csv.reader(apps.splitlines(), skipinitialspace=True):
            if len(a) == 3 and a[0] == uid and a[1].isdigit():
                jobs.append([int(a[1]), number(a[2])])
        records.append(
            dict(
                backend="CUDA",
                name=name,
                id=uid,
                bus=bus(addr),
                load=util,
                total=total,
                used=used,
                temp=temp,
                power=power,
                clock=clock,
                now=link(gen, width),
                cap=link(cap, lanes),
                jobs=jobs,
                ecc=number(row[14]) if len(row) > 14 else None,
            )
        )
    return records


def nvscan(exe):
    cols = "index,uuid,name,pci.bus_id,utilization.gpu,memory.total,memory.used,temperature.gpu,power.draw,clocks.current.graphics,pcie.link.gen.current,pcie.link.width.current,pcie.link.gen.max,pcie.link.width.max"

    def query(k, f):
        return run([exe, "--query-" + k + "=" + f, "--format=csv,noheader,nounits"])

    try:
        raw = query("gpu", cols + ",ecc.errors.uncorrected.volatile.total")
    except subprocess.SubprocessError:
        raw = query("gpu", cols)
    try:
        apps = query("compute-apps", "gpu_uuid,pid,used_gpu_memory")
    except subprocess.SubprocessError:
        apps = ""
    return nvidia(raw, apps)


def amd(root=Path("/sys")):
    cards = []
    for p in sorted((root / "class/drm").glob("card[0-9]*")):
        if not re.fullmatch("card[0-9]+", p.name):
            continue
        d = p / "device"
        if read(d / "vendor") != "0x1002":
            continue
        addr = d.resolve().name
        uid = read(d / "unique_id").removeprefix("0x")
        hw = next((d / "hwmon").glob("hwmon*"), d)
        active = re.search(r"(?im)^.*?([0-9]+)mhz.*\*", read(d / "pp_dpm_sclk"))
        visible = "GPU-" + uid if re.fullmatch("[0-9a-fA-F]{16}", uid) and int(uid, 16) else None
        cards.append(
            dict(
                backend="ROCm",
                name=read(d / "product_name") or "AMD " + read(d / "device"),
                id=visible or addr,
                bus=addr,
                load=number(read(d / "gpu_busy_percent")),
                total=scale(read(d / "mem_info_vram_total"), M),
                used=scale(read(d / "mem_info_vram_used"), M),
                temp=scale(read(hw / "temp1_input"), 1000),
                power=scale(read(hw / "power1_average"), 1e6),
                clock=number(active[1]) if active else None,
                now=decode(read(d / "current_link_speed"), read(d / "current_link_width")),
                cap=decode(read(d / "max_link_speed"), read(d / "max_link_width")),
                jobs=[],
            )
        )
    return cards


def sample_cards():
    if sys.platform == "darwin":
        devices = plistlib.loads(
            subprocess.check_output(
                ["/usr/sbin/ioreg", "-a", "-r", "-d", "1", "-c", "AGXAccelerator"], timeout=3
            )
        )
        out = []
        for i, dev in enumerate(devices):
            x = dev.get("PerformanceStatistics", {})
            out.append(
                dict(
                    name=str(dev.get("model", "Apple GPU")),
                    backend="Metal",
                    cores=dev.get("gpu-core-count")
                    if type(dev.get("gpu-core-count")) is int
                    else None,
                    id="AGX-" + str(dev.get("IORegistryEntryID", i)),
                    registry=dev.get("IORegistryEntryID"),
                    bus="SoC",
                    used=scale(x.get("In use system memory"), M),
                    load=number(x.get("Device Utilization %")),
                    resets=number(x.get("recoveryCount")),
                    jobs=[],
                )
            )
        return out
    cards = amd() if sys.platform.startswith("linux") else []
    paths = (
        [
            Path(os.environ["SystemRoot"]) / "System32/nvidia-smi.exe",
            Path(os.environ.get("ProgramFiles", "C:/Program Files"))
            / "NVIDIA Corporation/NVSMI/nvidia-smi.exe",
        ]
        if os.name == "nt"
        else [
            Path("/usr/bin/nvidia-smi"),
            Path("/usr/local/bin/nvidia-smi"),
            Path("/usr/lib/wsl/lib/nvidia-smi"),
        ]
    )
    exe = next((str(f) for f in paths if f.is_file()), None)
    if exe:
        cards += nvscan(exe)
    return cards


def topology():
    z = mac() if sys.platform == "darwin" else windows() if os.name == "nt" else linux()
    z.update(
        os=platform.system(),
        processor=platform.processor() or platform.machine(),
        threads=os.cpu_count(),
    )
    return z


def warnings80(board, cards, s, prior):
    warnings = []

    def increased(k, v):
        if v is None:
            return False
        old = prior.get(k)
        prior[k] = v
        return old is not None and v > old

    if board.get("ecc"):
        warnings.append("Uncorrected system memory errors recorded · inspect EDAC")
    for p in board.get("pci", []):
        if increased(p["bus"], p.get("errors")):
            warnings.append(str(p["bus"]) + " · PCIe errors increased")
    for c in cards:
        name = c["name"]
        if c.get("temp") is not None and c.get("tempLimit") and c["temp"] >= c["tempLimit"]:
            warnings.append(name + " · reported device temperature limit reached")
        if c.get("ecc"):
            warnings.append(name + " · uncorrected memory errors")
        if increased(c["id"] + " resets", c.get("resets")):
            warnings.append(name + " · GPU recovery count increased")
        now, cap = c.get("now"), c.get("cap")
        if now and cap and (now[0] < cap[0] or now[1] < cap[1]) and (c.get("load") or 0) >= 70:
            warnings.append(
                name
                + " · below reported link capability during load. Check throughput before diagnosing a bottleneck."
            )
    for reason in ((s.get("review") or {}).get("health") or {}).get("alerts", []):
        warnings.append(reason)
    if s.get("thermal") in ("Serious", "Critical"):
        warnings.append("Thermal pressure · " + s["thermal"])
    if s.get("pressure") == "Critical":
        warnings.append("Critical memory pressure")
    return warnings


def metal_metrics(card, s, stamp):
    # Preserve valid device readings when a newer AGX pulse is incomplete.
    at = s.get("gpuAt", s["ts"])
    paired = (
        type(s.get("gpuDevice")) is int and s["gpuDevice"] > 0
        and type(card.get("registry")) is int and s["gpuDevice"] == card["registry"]
        and type(at) == int and -2 <= s["ts"] - at < 20
    )
    times = card["metricTimes"] = {}
    sources = card["metricSources"] = {}
    for k, v in [
        ("load", number(s.get("gpu"))),
        ("used", scale(s.get("gpuMem"), M)),
        ("cores", s.get("gpuCount")),
    ]:
        if k == "load":
            if v != None and v > 100:
                v = None
            if card.get(k) != None and card[k] > 100:
                card[k] = None
        if k == "cores":
            if type(v) != int or not 0 < v <= 1024:
                v = None
            if card.get(k) != None and not 0 < card[k] <= 1024:
                card[k] = None
            if paired and v and card.get(k) and v != card[k]:
                card["coreConflict"] = True
                card[k] = None
                continue
        if paired and v != None and (card.get(k) == None or at >= stamp):
            card[k] = v
            times[k] = at
            sources[k] = "AGX pulse"
        elif card.get(k) != None:
            times[k] = stamp
            sources[k] = "Metal inventory"
    clients = s.get("gpuJobs") or {}
    if paired and clients.get("available") and clients.get("device") == card["registry"]:
        card["jobs"] = [
            [int(k), None] for k, v in s["gpuJobs"].get("scores", {}).items() if v[0] > 0
        ][:32]
        times["jobs"] = s["ts"]
        sources["jobs"] = "AGX clients"


class Monitor:
    def __init__(self, stop, folder=None):
        import sensors81
        import links82

        self.links = links82.Links(folder or Path.home() / ".asterlane", stop)
        self.reader = sensors81.Reader(folder or Path.home() / ".asterlane", stop)
        self.board = {}
        self.cardSample = ([], 0)
        self.scan = 0
        self.previous = {}
        self.error = ""
        threading.Thread(target=self.run, args=(stop,), daemon=True).start()

    def run(self, stop):
        last = 0
        while not stop.is_set():
            self.reader.tick()
            issues = []
            if time.monotonic() - last > 60 or not last:
                try:
                    self.board = topology()
                    self.scan = int(time.time())
                except Exception:
                    issues.append("Board inventory unavailable")
                last = time.monotonic()
            try:
                self.cardSample = (sample_cards(), int(time.time()))
            except Exception:
                self.cardSample = ([], 0)
                issues.append("GPU provider unavailable")
            self.error = " · ".join(issues)
            stop.wait(6)

    def view(self, s):
        raw, stamp = self.cardSample
        t = s["ts"]
        cards = [dict(c) for c in raw] if -2 <= t - stamp < 20 else []
        board = self.board if 0 <= t - self.scan < 135 else {}
        if len(cards) == 1 and cards[0]["backend"] == "Metal":
            metal_metrics(cards[0], s, stamp)
        return dict(
            network82=self.links.snapshot,
            sensors=self.reader.view(s, cards),
            board=board,
            cards=cards,
            stamp=stamp,
            scan=self.scan,
            error=self.error,
            alerts=warnings80(board, cards, s, self.previous),
        )
