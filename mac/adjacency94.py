"""Bounded receive-only LLDP and CDP decoding. No user traffic is stored."""

import json
import os
import struct
import time
import subprocess
import signal
import re
import tempfile
from pathlib import Path

FILTER = "(ether proto 0x88cc or (ether dst 01:00:0c:cc:cc:cc and ether[20:2] = 0x2000)) or (ether[12:2] = 0x8100 and (ether[16:2] = 0x88cc or (ether dst 01:00:0c:cc:cc:cc and ether[24:2] = 0x2000)))"


def text(buf):
    return " ".join(buf.decode("utf-8", "replace").split())[:96]


def decode(frame):
    if len(frame) < 18:
        return

    def get(k):
        return int.from_bytes(frame[k : k + 2], "big")

    k = 16 if get(12) == 0x8100 else 12
    code = get(k)
    data = frame[k + 2 :]
    tags = {}
    if code == 0x88CC:
        if frame[:6] not in [
            bytes.fromhex(x) for x in ("0180c200000e", "0180c2000003", "0180c2000000")
        ]:
            return
        order = []
        while len(data) >= 2:
            n = int.from_bytes(data[:2], "big")
            kind = n >> 9
            length = n & 511
            if len(data) < length + 2:
                return
            if kind == 0:
                if length:
                    return
                break
            if kind in (1, 2, 3, 5, 7) and kind in tags:
                return
            tags[kind] = data[2 : length + 2]
            order.append(kind)
            data = data[2 + length :]
        else:
            return
        if order[:3] != [1, 2, 3] or len(tags[3]) != 2 or min(len(tags[1]), len(tags[2])) < 2:
            return

        def ident(x, mac):
            return x[1:].hex(":") if x[0] == mac else text(x[1:])

        device = ident(tags[1], 4)
        port = ident(tags[2], 3)
        ttl = int.from_bytes(tags[3], "big")
        caps = tags.get(7, b"")
        bridge = len(caps) == 4 and bool(int.from_bytes(caps[2:], "big") & 4)
        name = text(tags.get(5, b""))
        model = text(tags.get(6, b""))
        protocol = "LLDP"
    elif (
        code <= 1500
        and frame[:6] == bytes.fromhex("01000ccccccc")
        and data.startswith(bytes.fromhex("aaaa0300000c2000"))
    ):
        if code > len(data) or code < 12 or data[8] not in (1, 2):
            return
        ttl = data[9]
        data = data[12:code]
        while data:
            if len(data) < 4:
                return
            kind, n = struct.unpack(">HH", data[:4])
            if not 4 <= n <= len(data) or kind in (1, 3) and kind in tags:
                return
            tags[kind] = data[4:n]
            data = data[n:]
        device = name = text(tags.get(1, b""))
        port = text(tags.get(3, b""))
        model = text(tags.get(6, b""))
        bridge = bool(int.from_bytes(tags.get(4, b""), "big") & 14)
        protocol = "CDP"
    else:
        return
    if not device or not port:
        return
    return dict(
        device=device,
        name=name or device,
        port=port,
        model=model,
        bridge=bridge,
        protocol=protocol,
        ttl=min(300, ttl),
    )


def parse(raw):
    if len(raw) < 24:
        return []
    fmt = {b"\xd4\xc3\xb2\xa1": "<", b"\xa1\xb2\xc3\xd4": ">"}.get(raw[:4])
    if not fmt or struct.unpack_from(fmt + "I", raw, 20)[0] != 1:
        return []
    i = 24
    rows = []
    while i + 16 <= len(raw) and len(rows) < 32:
        at, _, size, total = struct.unpack_from(fmt + "4I", raw, i)
        i += 16
        if size > 2048 or size > total or i + size > len(raw):
            break
        row = decode(raw[i : i + size])
        i += size
        if row:
            rows.append(dict(row, ts=at))
    return rows


def capture(iface, admin=False):
    if not re.fullmatch(r"en[0-9]{1,4}", iface):
        raise ValueError()
    args = [
        "/usr/sbin/tcpdump",
        "-p",
        "-nn",
        "-i",
        iface,
        "-s",
        "1600",
        "-U",
        "-c",
        "24",
        "-w",
        "-",
        FILTER,
    ]
    if admin:
        args = ["/usr/bin/sudo", "-n"] + args
    p = subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL
    )
    try:
        out, err = p.communicate(timeout=70)
    except subprocess.TimeoutExpired:
        p.send_signal(signal.SIGINT)
        try:
            out, err = p.communicate(timeout=4)
        except subprocess.TimeoutExpired:
            p.terminate()
            out, err = p.communicate(timeout=3)
    if len(out) < 24:
        raise PermissionError("Capture unavailable")
    return parse(out)


def save(root, iface, rows, scope):
    path = root / ("adjacent94-" + iface + ".json")
    with tempfile.NamedTemporaryFile("w", dir=root, delete=False) as f:
        json.dump(dict(ts=int(time.time()), scope=scope, rows=rows), f)
    os.replace(f.name, path)


if __name__ == "__main__":
    from physical94 import interfaces

    if os.geteuid() == 0:
        raise SystemExit("Run the launcher as your regular account.")
    root = Path.home() / "Library/Application Support/Asterlane"
    for a in interfaces():
        if a["kind"] == "Ethernet" and a["active"]:
            iface = a["iface"]
            print("Listening for discovery frames only on", iface, flush=True)
            observations = capture(iface, True)
            save(root, iface, observations, a["scope"])
            print(len(observations), "advertisements received")
