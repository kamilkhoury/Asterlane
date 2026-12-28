"""Local inventory evidence and bounded paging for authorized asset exports."""

import os
import sys
import time
import json
import threading
import ipaddress
import re
import subprocess
import concurrent.futures
import socket
import tempfile
import stat
from pathlib import Path
from urllib.parse import unquote, urlsplit


def command(*args):
    return subprocess.check_output(
        args, stderr=subprocess.DEVNULL, timeout=8, env=dict(os.environ, LC_ALL="C")
    ).decode(errors="replace")


def clean(v):
    return " ".join(str(v).split())[:180]


def queues(text):
    rows = []
    for line in text.splitlines():
        m = re.match(r"device for (.+?): (.+)", line)
        if not m:
            continue
        name, uri = m.groups()
        try:
            u = urlsplit(uri)
            host = u.hostname or ""
            local = host in ("localhost", "::1") or host.startswith("127.")
            label = unquote(u.netloc.split("@")[-1]).split("._")[0] if u.scheme == "dnssd" else name
            kind = "Local queue" if local else "Printer"
            medium = {"dnssd": "Bonjour", "usb": "USB", "bluetooth": "Bluetooth"}.get(
                u.scheme, u.scheme.upper()
            )
            rows.append([kind, clean(label), medium, "Configured", clean(name)])
        except ValueError:
            continue
    return rows


def bonjour(service):
    try:
        r = subprocess.run(
            ["/usr/bin/dns-sd", "-B", service, "local."], capture_output=True, timeout=4
        )
        if r.returncode:
            raise OSError()
        raw = r.stdout
    except subprocess.TimeoutExpired as e:
        raw = e.stdout or b""
    if b"STARTING" not in raw:
        raise OSError()
    active = set()
    for line in raw.decode(errors="replace").splitlines():
        cols = line.split(None, 6)
        if len(cols) == 7 and cols[1] in ("Add", "Rmv") and cols[5].rstrip(".") == service:
            key = (clean(cols[6]), cols[3])
            (active.add if cols[1] == "Add" else active.discard)(key)
    return active


def merge(rows, services):
    found = {}
    for service, ads in services.items():
        for name, iface in ads:
            found.setdefault((name, iface), []).append(service.split(".")[0][1:].upper())
    for (name, iface), kinds in found.items():
        try:
            interface = socket.if_indextoname(int(iface))
        except (ValueError, OSError):
            interface = iface
        match = next(
            (r for r in rows if r[2] == "Bonjour" and r[1].casefold() == name.casefold()), None
        )
        extra = match[4] + " · " if match else ""
        item = ["Printer", name, " + ".join(sorted(kinds)), "Advertised", extra + interface]
        if match:
            match[:] = item
        else:
            rows.append(item)
    return rows


def neighbors(text):
    # Cache entries are observations, never proof of physical device identity.
    out = {}
    for line in text.splitlines():
        m = re.search(r"\(([^)]+)\) at (\S+) on (\S+)", line)
        parts = line.split()
        if m:
            ip, mac, interface = m.groups()
        elif "lladdr" in parts and "dev" in parts:
            ip = parts[0]
            mac = parts[parts.index("lladdr") + 1]
            interface = parts[parts.index("dev") + 1]
        elif len(parts) >= 2:
            ip, mac = parts[:2]
            interface = parts[2] if len(parts) > 2 and sys.platform != "win32" else ""
        else:
            continue
        try:
            address = ipaddress.ip_address(ip.split("%")[0])
        except ValueError:
            continue
        if address.is_multicast or address.is_loopback or address.is_unspecified:
            continue
        if not re.fullmatch(r"[\da-fA-F]{1,2}([:-][\da-fA-F]{1,2}){5}", mac):
            continue
        parts = [int(x, 16) for x in re.split("[:-]", mac)]
        if parts[0] & 1 or not any(parts):
            continue
        key = (tuple(parts), interface)
        out.setdefault(key, []).append(str(address))
    return [
        [
            "Neighbor",
            clean(", ".join(sorted(set(ips)))),
            clean(iface) or "LAN",
            "Cached",
            "IPv4 / IPv6" if len(ips) > 1 else "Address cache",
        ]
        for (_, iface), ips in out.items()
    ]


def mac_bluetooth(data):
    rows = []
    for field, status in [
        ("device_connected", "Connected"),
        ("device_not_connected", "Known · disconnected"),
    ]:
        for item in data.get(field, []):
            for name, v in item.items():
                category = clean(v.get("device_minorType", v.get("device_majorType", "Bluetooth")))
                kind = "Printer" if "printer" in (name + " " + category).lower() else "Peripheral"
                rows.append([kind, clean(name), "Bluetooth", status, category])
    return rows


def local(bt):
    rows = []
    issues = []
    services = {}

    def add(label, fn):
        try:
            rows.extend(fn())
        except Exception:
            issues.append(label)

    if sys.platform == "darwin":
        cache = []
        for program in ("arp", "ndp"):
            try:
                cache.append(command("/usr/sbin/" + program, "-an"))
            except Exception:
                issues.append(program)
        rows.extend(neighbors("\n".join(cache)))
        add("CUPS", lambda: queues(command("/usr/bin/lpstat", "-v")))
        if bt is None:
            issues.append("Bluetooth")
        else:
            rows.extend(bt.get("inventory", []))
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            calls = {k: pool.submit(bonjour, k) for k in ("_ipp._tcp", "_ipps._tcp")}
            for k, call in calls.items():
                try:
                    services[k] = call.result()
                except Exception:
                    issues.append(k)
        merge(rows, services)
    elif sys.platform.startswith("linux"):
        add("IP cache", lambda: neighbors(command("ip", "neigh", "show")))
        add("CUPS", lambda: queues(command("lpstat", "-v")))
        add(
            "BlueZ",
            lambda: [
                ["Peripheral", clean(x.split(" ", 2)[2]), "Bluetooth", "Paired", "BlueZ"]
                for x in command("bluetoothctl", "devices", "Paired").splitlines()
                if x.startswith("Device ")
            ],
        )
    elif sys.platform == "win32":
        add("IPv4 cache", lambda: neighbors(command("arp", "-a")))
        for kind, cmd in [
            ("Printer", "Get-Printer | Select-Object -ExpandProperty Name"),
            (
                "Peripheral",
                "Get-PnpDevice -Class Bluetooth -PresentOnly | Select-Object -ExpandProperty FriendlyName",
            ),
        ]:
            add(
                kind,
                lambda: [
                    [
                        kind,
                        clean(x),
                        "Windows" if kind == "Printer" else "Bluetooth",
                        "Configured" if kind == "Printer" else "Present",
                        "OS inventory",
                    ]
                    for x in command(
                        "powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd
                    ).splitlines()
                    if x.strip()
                ],
            )
    else:
        issues.append("Local platform")
    rows.sort(key=lambda r: (r[3] != "Advertised", r[0] == "Neighbor", r[1]))
    return dict(stamp=int(time.time()), rows=rows[:1000], total=len(rows), issues=issues)


FIELDS = ("id", "site", "rack", "vlan", "kind", "name", "status", "observed", "source")


def validate(raw):
    if len(raw) > 32 * 1024**2:
        raise ValueError()
    rows = json.loads(raw)
    if not isinstance(rows, list) or not 1 <= len(rows) <= 100000:
        raise ValueError()
    seen = set()
    result = []
    for r in rows:
        if not isinstance(r, dict) or set(r) - set(FIELDS):
            raise ValueError()
        if any(type(x) != str or len(x) > 180 for x in r.values()):
            raise ValueError()
        row = [clean(r.get(field, "")) for field in FIELDS]
        key = (row[1], row[0])
        if not all(key) or not row[5] or key in seen:
            raise ValueError()
        seen.add(key)
        result.append(row)
    return result


class Fleet:
    def __init__(self, root):
        self.file = root / "devices.json"
        self.request = ("", 0)
        self.wake = threading.Event()
        self.view = {}
        self.guard = threading.Lock()
        self.error = ""

    def query(self, v):
        q, n = json.loads(v)
        self.request = (clean(q).casefold(), max(0, min(int(n), 4999)))
        self.wake.set()

    def load(self, path):
        if path.is_symlink() or not stat.S_ISREG(path.stat().st_mode):
            raise ValueError()
        with path.open("rb") as f:
            raw = f.read(32 * 1024**2 + 1)
        return raw, validate(raw)

    def replace(self, path):
        with self.guard:
            tmp = None
            try:
                raw, _ = self.load(Path(path))
                self.file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=self.file.parent, delete=False) as f:
                    tmp = Path(f.name)
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, self.file)
                self.error = ""
            except Exception:
                self.error = "Import rejected. Check schema, size and duplicate site IDs."
            finally:
                if tmp:
                    tmp.unlink(missing_ok=True)
                self.wake.set()

    def run(self):
        rev = None
        rows = []
        index = []
        last = None
        while True:
            self.wake.clear()
            try:
                if self.file.exists():
                    st = self.file.stat()
                    key = (st.st_ino, st.st_mtime_ns, st.st_size)
                    if key != rev:
                        _, new = self.load(self.file)
                        index = [" ".join(row).casefold() for row in new]
                        rows = new
                        rev = key
                else:
                    rows = []
                    index = []
                    rev = None
                q, page = self.request
                if last != (rev, q, page, self.error):
                    matched = [i for i, line in enumerate(index) if q in line]
                    start = min(page, max(0, (len(matched) - 1) // 20)) * 20
                    self.view = dict(
                        rows=[rows[i] for i in matched[start : start + 20]],
                        count=len(matched),
                        total=len(rows),
                        start=start,
                        query=q,
                        error=self.error,
                        stamp=rev[1] // 10**9 if rev else None,
                    )
                    last = (rev, q, page, self.error)
            except Exception:
                self.view = dict(
                    error="Registry unreadable. Check devices.json",
                    rows=[],
                    total=0,
                    count=0,
                    start=0,
                )
                last = None
            self.wake.wait(5)

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        return self
