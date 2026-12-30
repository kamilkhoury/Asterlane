"""Read-only device probes. No network listeners or controller writes."""

import ctypes as c
import struct
import sys
import os
import json
import time
import subprocess
import collections
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _chip():
    brand = subprocess.check_output(
        ["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"], timeout=2
    ).decode().split()
    return brand[1] if len(brand) > 1 and brand[0] == "Apple" else ""


def _tachometers(read):
    # Preserve the controller index across missing readings. A stopped fan is valid.
    def rpm(key):
        v = read(key)
        return round(v) if valid(v, 0, 30000) else None

    for i in range(4):
        name = f"F{i}"
        current = rpm(name + "Ac")
        if current is None:
            continue
        low, high = rpm(name + "Mn"), rpm(name + "Mx")
        if high == 0 or (low is not None and high is not None and low >= high):
            low = high = None
        yield dict(id=name + "Ac", rpm=current, min=low, max=high)


def apple(fans=None):
    io = c.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
    io.IOServiceMatching.restype = c.c_void_p
    service = io.IOServiceGetMatchingService(0, c.c_void_p(io.IOServiceMatching(b"AppleSMC")))
    if not service:
        return {}
    conn = c.c_uint()
    task = c.c_uint.in_dll(c.CDLL(None), "mach_task_self_")
    try:
        if io.IOServiceOpen(service, task, 0, c.byref(conn)):
            return {}
    finally:
        io.IOObjectRelease(service)

    def read(key):
        data = bytearray(80)
        data[:4] = key.encode()[::-1]
        for op in (9, 5):
            data[42] = op
            buf = c.create_string_buffer(80)
            n = c.c_size_t(80)
            if (
                io.IOConnectCallStructMethod(conn, 2, bytes(data), c.c_size_t(80), buf, c.byref(n))
                or n.value != 80
                or buf.raw[40]
            ):
                return
            if op == 9:
                data[28:40] = buf.raw[28:40]
                if int.from_bytes(data[28:32], "little") != 4 or data[32:36][::-1] != b"flt ":
                    return
            else:
                return struct.unpack_from("<f", buf.raw, 48)[0]

    try:
        if fans is not None:
            fans.extend(_tachometers(read))
        try:
            chip = _chip()
        except (OSError, UnicodeError, subprocess.SubprocessError):
            chip = ""
        keys = {
            "M2": ("Tp1h Tp1t Tp1p Tp1l Tp01 Tp05 Tp09 Tp0D Tp0X Tp0b Tp0f Tp0j", "Tg0f Tg0j"),
            "M1": ("Tp09 Tp0T Tp01 Tp05 Tp0D Tp0H Tp0L Tp0P Tp0X Tp0b", "Tg05 Tg0D Tg0L Tg0T"),
        }
        keys["M3"] = (
            "Te05 Te0L Te0P Te0S Tf04 Tf09 Tf0A Tf0B Tf0D Tf0E Tf44 Tf49 Tf4A Tf4B Tf4D Tf4E",
            "Tf14 Tf18 Tf19 Tf1A Tf24 Tf28 Tf29 Tf2A",
        )
        keys["M4"] = (
            "Te05 Te0S Te09 Te0H Tp01 Tp05 Tp09 Tp0D Tp0V Tp0Y Tp0b Tp0e",
            "Tg0K Tg0L Tg0d Tg0e Tg0j Tg0k",
        )
        result = {}
        # Temperature channels only. A T prefix alone does not identify a sensor.
        groups = dict(zip(("CPU", "GPU"), keys.get(chip, ())))
        groups["Board"] = "Tm0P"
        groups["SMC TB"] = "TB0T TB1T TB2T"
        groups["Auxiliary"] = "TW0P TL0P Ts0P Ts1P"
        for kind, names in groups.items():
            for name in names.split():
                v = read(name)
                if v is not None and 12 < v < 125:
                    result[kind + " · " + name] = round(v, 1)
        return result
    finally:
        io.IOServiceClose(conn)


def text(p):
    try:
        return p.read_text(errors="replace").strip()
    except OSError:
        return ""


def linux(root=Path("/sys/class/hwmon")):
    out = {}
    for dev in sorted(root.glob("hwmon*")):
        chip = text(dev / "name")
        for p in sorted(dev.glob("temp*_input")):
            kind = (
                "CPU"
                if chip in ("coretemp", "k10temp", "zenpower", "cpu_thermal")
                else "GPU"
                if chip in ("amdgpu", "nouveau", "i915", "xe")
                else chip
            )
            try:
                v = int(text(p)) / 1000
            except ValueError:
                continue
            if -20 < v < 130:
                out[
                    f"{kind} · {dev.name} · {text(dev / (p.name[:-5] + 'label')) or p.name[:-6]}"
                ] = round(v, 1)
    return out


def local(fans=None):
    if sys.platform == "darwin":
        return apple(fans)
    if sys.platform == "linux":
        return linux()
    if os.name == "nt":
        exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        script = """Get-CimInstance -Namespace root/LibreHardwareMonitor -Class Sensor -ErrorAction Stop | Where-Object {$_.SensorType -eq 'Temperature'} | Select-Object Name,Value,Parent | ConvertTo-Json -Compress"""
        v = json.loads(
            subprocess.check_output(
                [str(exe), "-NoProfile", "-NonInteractive", "-Command", script],
                timeout=4,
                stderr=subprocess.DEVNULL,
            )
        )
        return {
            str(x["Name"]) + " · " + str(x["Parent"]): round(x["Value"], 1)
            for x in (v if isinstance(v, list) else [v])
            if valid(x["Value"])
        }
    return {}


def valid(v, lo=-30, hi=135):
    return type(v) in (float, int) and lo <= v <= hi


def checked(r):
    if not isinstance(r, dict) or not valid(r.get("ts"), 1, 4102444800):
        raise ValueError()
    import storage95

    o = {"ts": int(r["ts"])}
    if "volumeIO" in r:
        o["volumeIO"] = storage95.counters(r["volumeIO"])
    for k in ["board", "model", "cpu", "ram", "link", "health", "source"]:
        if type(r.get(k)) == str:
            o[k] = r[k][:120]
    for k in ["ramGiB", "availableGiB", "cpuPct"]:
        if valid(r.get(k), 0, 100 if k == "cpuPct" else 1e7):
            o[k] = round(r[k], 2)
    o["sensors"] = {str(k)[:70]: v for k, v in list(r.get("sensors", {}).items())[:128] if valid(v)}
    return o


def readjson(path):
    import stat

    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError()
    with path.open("rb", buffering=0) as f:
        b = f.read(65537)
    if len(b) > 65536:
        raise ValueError()
    return json.loads(b)


def remote(folder):
    path = folder / "hardware81.json"
    if not path.exists():
        return []
    from asterlane_core.verification_scope import configured_mount

    devices = []
    drive = configured_mount(folder)
    mounted = None
    for spec in readjson(path)[:32]:
        if not isinstance(spec, dict):
            continue
        label = str(spec.get("name", "Device"))[:80]
        sid = __import__("hashlib").sha256(str(spec.get("file") or label).encode()).hexdigest()[:24]
        try:
            out = checked(spec["snapshot"]) if "snapshot" in spec else {}
            feed = spec.get("file")
            if feed:
                try:
                    if not Path(feed).is_absolute():
                        raise ValueError()
                    path = Path(feed)
                    if spec.get("rotation") is True:
                        import re

                        names = [
                            n
                            for n in os.listdir(path.parent)
                            if re.fullmatch("sample-[0-9]{10}[.]json", n)
                        ]
                        sample = None
                        for name in sorted(names, reverse=True)[:3]:
                            try:
                                candidate = path.with_name(name)
                                sample = checked(readjson(candidate))
                            except (ValueError, KeyError, OSError, TypeError):
                                continue
                            if name != "sample-" + str(sample["ts"]) + ".json":
                                raise ValueError("Mismatched collector timestamp")
                            if sample["ts"] <= time.time() + 10:
                                path = candidate
                                break
                        else:
                            raise ValueError("No recent collector report")
                    now = (
                        sample
                        if spec.get("rotation") and path.name.startswith("sample-")
                        else checked(readjson(path))
                    )
                    if spec.get("rotation") and now.get("volumeIO"):
                        older = [n for n in sorted(names, reverse=True) if n < path.name]
                        if older:
                            try:
                                prior = checked(readjson(path.with_name(older[0])))
                                if older[0] == "sample-" + str(prior["ts"]) + ".json":
                                    import storage95

                                    storage95.rates(now, prior)
                            except (ValueError, KeyError, OSError, TypeError):
                                pass
                    if (
                        path.name.startswith("sample-")
                        and spec.get("rotation")
                        and path.name != "sample-" + str(now["ts"]) + ".json"
                    ):
                        raise ValueError()
                    if now["ts"] > time.time() + 10:
                        raise ValueError()
                    # A live sample owns every changing field, including missing readings.
                    out = {
                        k: out[k] for k in ("board", "model", "cpu", "ram", "ramGiB") if k in out
                    }
                    out.update(now)
                    out["feed"] = True
                    # A configured sensor may belong to an entirely different device.
                    out["drive92"] = False
                    if drive.path and path.is_relative_to(drive.path) and ".." not in path.parts:
                        if mounted is None:
                            mounted = drive.is_mount()
                        out["drive92"] = mounted and path.resolve(strict=True) == path
                except Exception:
                    out["failed"] = True
            devices.append(dict(out, name=label, source120=sid))
        except Exception:
            devices.append(dict(name=label, failed=True, source120=sid))
    return devices


class Reader:
    def __init__(self, folder, stop):
        import threading

        self.history = collections.deque(maxlen=60)
        self.rows = []
        self.stamp = 0
        self.state = "Starting"

        def scan():
            while not stop.is_set():
                try:
                    seen = {d["source120"]: d for d in self.rows if d.get("feed")}
                    rows = remote(folder)
                    for i, d in enumerate(rows):
                        prev = seen.get(d["source120"])
                        if (
                            prev
                            and not d.get("failed")
                            and not all(
                                "read" in r for r in (d.get("volumeIO") or {"_": {}}).values()
                            )
                        ):
                            import storage95

                            storage95.rates(d, prev)
                        if prev and (d.get("failed") or d.get("feed") and d["ts"] < prev["ts"]):
                            rows[i] = dict(prev, failed=True)
                    self.rows = rows
                    self.state = ""
                except Exception:
                    self.state = "Check hardware81.json"
                stop.wait(10)

        threading.Thread(target=scan, daemon=True).start()

    def tick(self):
        stamp, fans = int(time.time()), []
        try:
            readings = local(fans)
        except Exception:
            readings = {}
        self.history.append((stamp, readings, fans))

    def _current(self, t):
        # A newer scan can land after the frame timestamp and before publication.
        for at, readings, fans in reversed(self.history.copy()):
            if 0 <= t - at <= 20:
                return at, readings, fans
        return 0, {}, []

    def overview(self, s):
        t = s["ts"]
        stamp, readings, fans = self._current(t)
        point = {}
        if stamp:
            point["ts"] = stamp
            for name, v in readings.items():
                key = name.partition(" · ")[0].lower()
                if key == "smc tb":
                    key = "thermistor"
                elif key not in ("cpu", "gpu", "board"):
                    key = "other"
                if valid(v):
                    point[key] = max(point.get(key, v), v)
            if fans:
                speeds = {int(f["id"][1]): f["rpm"] for f in fans}
                point["fans"] = [speeds.get(i) for i in range(max(speeds) + 1)]
        power = s.get("power") or {}
        if valid(power.get("temp")) and valid(power.get("stamp"), t - 100, t):
            point.update(battery=power["temp"], batteryTs=power["stamp"])
        return point

    def view(self, s, cards):
        t = s["ts"]
        stamp, current, fans = self._current(t)
        rows = []
        if current:
            hist = list(self.history.copy())
            for key, v in current.items():
                a = [x[key] for at, x, _ in hist if key in x and 0 <= stamp - at <= 360]
                rows.append([key, v, min(a), max(a), round(v - a[0], 1) if len(a) > 1 else None])
        for i, card in enumerate(cards):
            if valid(card.get("temp")):
                rows.append(
                    ["GPU " + str(i) + " · " + card["name"], card["temp"], None, None, None]
                )
        power = s.get("power") or {}
        if valid(power.get("temp")) and valid(power.get("stamp"), t - 100, t):
            rows.append(["Battery", power["temp"], None, None, None])
        return dict(ts=stamp, rows=rows, fans=fans, devices=self.rows, state=self.state)
