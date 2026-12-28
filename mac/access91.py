"""Local configuration evidence. No external IP lookups, packet capture, URLs or proxy credentials."""

import re
import subprocess
import time
import json
import sys


def read(*args):
    return subprocess.check_output(
        args, text=True, timeout=3, stderr=subprocess.DEVNULL, errors="replace"
    )


def proxy_types(raw):
    return [
        v
        for k, v in [
            ("HTTP", "HTTP"),
            ("HTTPS", "HTTPS"),
            ("SOCKS", "SOCKS"),
            ("ProxyAutoConfig", "PAC"),
            ("ProxyAutoDiscovery", "Auto discovery"),
            ("FTP", "FTP"),
        ]
        if re.search(r"(?m)^\s*" + k + r"Enable\s*:\s*1\s*$", raw)
    ]


def tunnel(n):
    return bool(re.match("^(utun|tun|tap|ppp|ipsec|wg)[0-9]+$", n))


def profile(root, gateway):
    p = root / "access91.json"
    if not gateway or p.is_symlink() or not p.is_file() or p.stat().st_size > 4096:
        return None
    a = json.loads(p.read_text())
    if a.get("gateway") != gateway or a.get("medium") not in [
        "Cable",
        "Fiber",
        "Satellite",
        "Cellular",
        "DSL",
        "Fixed wireless",
        "Other",
    ]:
        return None
    return {k: " ".join(str(a.get(k, "")).split())[:64] for k in ("medium", "provider", "model")}


def sample(root, gateway):
    out = {"ts": int(time.time())}
    for name, fn in [
        ("proxy", lambda: proxy_types(read("/usr/sbin/scutil", "--proxy"))),
        (
            "vpn",
            lambda: len(re.findall(r"\(Connected\)", read("/usr/sbin/scutil", "--nc", "list"))),
        ),
        ("tunnels", lambda: sum(tunnel(x) for x in read("/sbin/ifconfig", "-l").split())),
        (
            "tor",
            lambda: sum(
                line.strip().rsplit("/", 1)[-1].lower()
                in ("tor", "tor.real", "tor browser", "torbrowser", "arti")
                for line in read("/bin/ps", "-A", "-o", "comm=").splitlines()
            ),
        ),
        ("profile", lambda: profile(root, gateway)),
    ]:
        try:
            out[name] = fn()
        except Exception:
            out[name] = None
    return out


def poll(owner, root, stop):
    while not stop.is_set():
        if owner.source and sys.platform == "darwin":
            owner.access = sample(root, owner.source[0].get("gateway"))
        stop.wait(20 if owner.source else 1)
