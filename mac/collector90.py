"""Linux LAN metadata only. No payloads, DNS lookups, listeners or privilege elevation."""

import subprocess
import json
import os
import time
import re
import ipaddress
import tempfile
import sys
from pathlib import Path


def private(x):
    try:
        a = ipaddress.ip_address(x.split("%")[0].strip("[]"))
        a = getattr(a, "ipv4_mapped", None) or a
        if a.is_private and not (
            a.is_unspecified or a.is_loopback or a.is_multicast or a.is_reserved
        ):
            return str(a)
    except (ValueError, AttributeError):
        pass


def parse(data):
    row = None
    for line in data.splitlines():
        if line[:1].isspace():
            if row:
                x = dict(
                    re.findall(r"\b(bytes_sent|bytes_received|bytes_retrans|rtt):([\d.]+)", line)
                )
                row.update(
                    rx=int(x.get("bytes_received", 0)),
                    tx=int(x.get("bytes_sent", 0)),
                    retry=int(x.get("bytes_retrans", 0)),
                    ms=float(x["rtt"]) if "rtt" in x else None,
                )
            continue
        row = None
        try:
            a, b = line.split()[2:4]
            l, p = a.rsplit(":", 1)
            r, q = b.rsplit(":", 1)
            l, r = private(l), private(r)
            if l and r and l != r:
                row = dict(local=l, peer=r, port=int(p), remote=int(q))
                yield row
        except ValueError:
            continue


def run(*args):
    return subprocess.check_output(args, timeout=3, text=True, stderr=subprocess.DEVNULL)


def collect():
    rows = list(parse(run("/usr/bin/ss", "-Hnti", "state", "established")))
    peers = []
    for r in json.loads(run("/usr/sbin/ip", "-j", "neigh", "show")):
        ip = private(r.get("dst"))
        state = (r.get("state") or ["UNKNOWN"])[0]
        if ip and r.get("lladdr") and state not in ("FAILED", "INCOMPLETE"):
            peers.append([ip, state, r.get("dev", "")])
    return dict(
        ts=int(time.time()),
        sessions=rows[:256],
        neighbors=peers[:512],
        limited=len(rows) > 256 or len(peers) > 512,
    )


def publish(folder):
    sample = collect()
    with tempfile.NamedTemporaryFile(mode="w", dir=folder, delete=False) as f:
        json.dump(sample, f)
        f.flush()
        os.fchmod(f.fileno(), 0o640)
    os.replace(f.name, folder / ("lan-%d.json" % sample["ts"]))
    for p in sorted(folder.glob("lan-??????????.json"))[:-12]:
        if re.fullmatch(r"lan-\d{10}\.json", p.name) and not p.is_symlink():
            p.unlink(missing_ok=True)


if __name__ == "__main__":
    if not os.geteuid():
        raise SystemExit("Run unprivileged")
    publish(Path(sys.argv[1]))
