"""Read-only transfer evidence. No browser history, request URLs or downloads opened."""

import os
import time
import json
import socket
import sys
import datetime
import ipaddress
import re
import subprocess
import threading
import stat
from copy import copy
from itertools import islice
from pathlib import Path

from asterlane_core.transfer_ledger import Ledger, identity
from asterlane_core.operations import OperationLog
from asterlane_core.download_history import Directory


def read(path, limit=1500000):
    try:
        st = path.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_size > limit:
            return None
        with path.open("rb") as f:
            data = f.read(limit + 1)
        if len(data) <= limit:
            return json.loads(data)
    except (ValueError, OSError, RecursionError):
        pass


def model_service(home, service):
    """Select an explicitly configured root or one matching model manifest."""
    configured = os.environ.get(f"ASTERLANE_{service}_DIR")
    base = Path(home) / "Library/Application Support"
    names = {"GLM53": "GLM-5.3", "DS1214": "DeepSeek-V4.1-Flash-1214"}
    candidates = [Path(configured).expanduser()] if configured else base.glob(f"*-{service}")
    matches = []
    for directory in candidates:
        if not directory.is_absolute() or directory.is_symlink() or not directory.is_dir():
            continue
        manifest = read(directory / "manifest.json")
        if isinstance(manifest, list) and any(
            isinstance(repo, dict)
            and isinstance(repo.get("id"), str)
            and repo["id"].split("/")[-1].startswith(names[service])
            for repo in manifest
        ):
            matches.append(directory)
    if len(matches) > 1 or configured and not matches:
        raise ValueError(f"Select one valid {service} directory")
    return matches[0] if matches else None


def model_snapshot(home, service):
    root = model_service(home, service)
    return mirror(root) if root else None


def peers120(root, rows, now):
    if not isinstance(rows, list) or not rows:
        return []
    import hashlib

    cfg = read(root / "exchange.json")
    allowed = cfg.get("peers") if isinstance(cfg, dict) else None
    if not isinstance(allowed, dict):
        return []

    def numeric(n):
        return type(n) in (float, int) and 0 <= n <= 1e20

    def fresh(t):
        return numeric(t) and -2 <= now - t < 45

    def text(v):
        return isinstance(v, str) and len(v) <= 256 and v.isprintable()

    out = []
    for r in rows[:64]:
        if not isinstance(r, dict) or not text(r.get("name")) or not fresh(r.get("received120")):
            continue
        p = allowed.get(r["name"])
        if (
            not isinstance(p, dict)
            or p.get("watchDownloads") is not True
            or not text(p.get("ip"))
            or r.get("ip") != p["ip"]
        ):
            continue
        pin = p.get("pin")
        if not isinstance(pin, str) or not re.fullmatch("[0-9a-f]{64}", pin):
            continue
        identity = hashlib.sha256(json.dumps(["pair", pin]).encode()).hexdigest()
        if identity != r.get("identity120"):
            continue
        v = r.get("view")
        if v is not None:
            if not isinstance(v, dict) or not fresh(v.get("ts")):
                continue

            def items(k, limit, test):
                a = v.get(k, [])
                return isinstance(a, list) and len(a) <= limit and all(test(x) for x in a)

            if not items("apps", 10, text) or not items(
                "activeRefs113", 2, lambda x: text(x) and re.fullmatch("[0-9a-f]{24}", x)
            ):
                continue
            if any(
                v.get(k) != None and not text(v[k])
                for k in ("host", "route", "network", "ip", "gateway")
            ):
                continue
            if any(
                v.get(k) != None and not numeric(v[k])
                for k in ("rx", "count", "partialCount", "problems", "mirrorTime")
            ):
                continue
            if not items(
                "partials",
                6,
                lambda x: (
                    isinstance(x, dict)
                    and text(x.get("name"))
                    and text(x.get("app"))
                    and numeric(x.get("size"))
                ),
            ):
                continue
            if not items(
                "items",
                4,
                lambda x: (
                    isinstance(x, dict)
                    and text(x.get("name"))
                    and all(
                        x.get(k) == None or numeric(x[k])
                        for k in ("total", "done", "expected", "shards")
                    )
                ),
            ):
                continue
        out.append(r)
    return out


live90 = (0, {})
refresh106 = threading.Event()


def counts90(name, st, t, row=None, fallback=True, feed=None):
    stamp, rows = (feed or live90)[:2]
    if row is None and fallback:
        row = rows.get(name)
    if not row or not 0 <= t - stamp < 8:
        return None, None, None
    done, total = row
    if type(done) != int or type(total) != int or not 0 <= done <= total or total <= 0:
        return None, None, None
    if st.st_size > total or abs(st.st_size - done) > max(8 * 1024**2, total * 0.01):
        return None, None, None
    return done, total, done / total


class InterfaceMap(dict):
    """Keep on-link IPv6 prefixes local to the existing address snapshot."""
    def __init__(self):
        super().__init__()
        self.prefixes = {}


def interfaces():
    result = InterfaceMap()
    if sys.platform == "darwin":
        raw = subprocess.check_output(
            ["/sbin/ifconfig", "-a"], timeout=3, text=True, stderr=subprocess.DEVNULL
        )
        for block in re.split(r"\n(?=\w+: flags)", raw):
            for ip in re.findall(r"\binet6? ([\da-fA-F.:]+)", block):
                # A scoped or duplicate local address cannot prove one adapter.
                name = block.split(":", 1)[0]
                result[ip] = name if result.get(ip, name) == name else None
            for raw_ip, bits in re.findall(r"\binet6 ([\da-fA-F:]+) prefixlen (\d+)", block):
                try:
                    network = ipaddress.IPv6Network((raw_ip, int(bits)), strict=False)
                except ValueError:
                    continue
                if 64 <= network.prefixlen < 128:
                    result.prefixes[raw_ip] = network
        for ip in [addr for addr, name in result.items() if not name]:
            del result[ip]
            result.prefixes.pop(ip, None)
    else:
        import psutil

        for iface, rows in psutil.net_if_addrs().items():
            for addr in rows:
                result[addr.address.split("%")[0]] = iface
    return result


def endpoint(raw):
    pair = []
    for src in raw.split(" ", 1)[-1].split("<->"):
        try:
            host = (
                src.strip()
                .rsplit("." if ":" in src and src.count(":") > 1 and "." in src else ":", 1)[0]
                .strip("[]")
                .split("%")[0]
            )
            ip = ipaddress.ip_address(host)
            if ip.is_loopback or ip.is_unspecified:
                return None
            pair.append(str(ip))
        except ValueError:
            return None
    return pair if len(pair) == 2 else None


def mirror(root):
    doc = read(root / "status.json")
    if not isinstance(doc, dict):
        return None
    m = read(root / "manifest.json") or []
    ts = int(datetime.datetime.fromisoformat(doc["updated"]).timestamp())
    if not m or len(m) > 8:
        raise ValueError("No pinned manifest")
    records = []
    mismatch = set(doc["files"]) - set(j["id"] for j in m)
    first = {}

    def stamp(x):
        return int(datetime.datetime.fromisoformat(x).timestamp())

    try:
        with (root / "activity.log").open("rb") as f:
            for line in f.read(1048576).decode(errors="replace").splitlines():
                bits = line.split(" ", 3)
                if len(bits) == 4 and bits[1] == "verified":
                    first.setdefault(bits[2], stamp(bits[0]))
    except (OSError, ValueError):
        pass
    for repo in m[:8]:
        name = repo["id"]
        files = doc["files"].get(name, {})
        expected = repo["siblings"]
        table = {x["rfilename"]: x for x in expected}
        if len(table) != len(expected) or set(files) - table.keys():
            mismatch.add(name)
        checked = []
        sha = 0
        for k, v in files.items():
            x = table.get(k, {})
            digest = x.get("lfs", {}).get("sha256") if x.get("lfs") else x.get("blobId")
            if (
                not digest
                or v.get("hash") != digest
                or v.get("size") != x.get("size")
                or not re.fullmatch("[a-f0-9]{64}" if x.get("lfs") else "[a-f0-9]{40}", digest)
            ):
                mismatch.add(name)
                continue
            checked.append(stamp(v["verified"]))
            sha += int(bool(x.get("lfs")))
        if sum(n.endswith(".safetensors") for n in files) != doc["shards"].get(name, 0):
            mismatch.add(name)
        records.append(
            dict(
                first=first.get(name),
                last=max(checked, default=None),
                checked=len(checked),
                sha=sha,
                revision=repo.get("sha"),
                name=name[:100],
                done=sum(int(x["size"]) for x in files.values()),
                total=sum(int(x["size"]) for x in expected),
                count=len(files),
                files=len(expected),
                shards=doc["shards"].get(name, 0),
                expected=sum(x["rfilename"].endswith(".safetensors") for x in expected),
            )
        )
    if records and (
        sum(x["total"] for x in records) != doc["totalBytes"]
        or sum(x["done"] for x in records) != doc["verifiedBytes"]
        or any(not 0 <= x["done"] <= x["total"] for x in records)
    ):
        raise ValueError("Inconsistent manifest")
    if not 0 <= doc["verifiedBytes"] <= doc["totalBytes"] or doc["totalBytes"] <= 0:
        raise ValueError("Invalid totals")
    health = read(root / "health102.json", 4096)
    info = doc.get("transfer102")
    if not (
        isinstance(health, dict)
        and isinstance(info, dict)
        and health.get("session") == info.get("session")
        and health.get("session")
        and all(
            type(health.get(k)) == int and health[k] >= 0
            for k in (
                "checking",
                "checkingTotal",
                "checkingFiles",
                "idle",
                "streams",
                "heartbeat",
                "pulses",
                "retries",
            )
        )
        and health["checking"] <= health["checkingTotal"]
        and health["streams"] <= 6
        and health["checkingFiles"] <= 5
    ):
        health = None
    else:
        counters = {"session": info["session"]} | {
            k: health[k]
            for k in (
                "network106",
                "retained106",
                "lastByte106",
                "limit107",
                "retainedShards",
                "adaptive112",
                "watch112",
                "warn112",
                "deadline112",
            )
            if type(health.get(k)) == int and health[k] >= 0
        }
        health = {
            **counters,
            **{
                k: health[k]
                for k in (
                    "checking",
                    "checkingTotal",
                    "checkingFiles",
                    "idle",
                    "streams",
                    "heartbeat",
                    "pulses",
                    "retries",
                )
            },
        }
    complete = (
        doc["status"] == "Verified"
        and doc["verifiedBytes"] == doc["totalBytes"]
        and not doc["partialBytes"]
        and not doc.get("problems")
        and all(r["checked"] == r["files"] and r["expected"] == r["shards"] for r in records)
    )
    if doc["status"] == "Verified" and not complete:
        mismatch.add("Incomplete receipt")
    stopped = False
    if health and not complete:
        pid = info.get("pid")
        if type(pid) == int and pid > 1:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                stopped = True
            except PermissionError:
                pass
    report = read(root / "failure106.json", 4096) or {}
    if info and report.get("session") == info.get("session") and not complete:
        stopped = True
    # This worker counts only safetensors in its retained + wire counters.
    if isinstance(info, dict) and "retainedShards" in info:
        meta = sum(
            v["size"]
            for files in doc["files"].values()
            for name, v in files.items()
            if not name.endswith(".safetensors")
        )
        for block in (info, health):
            if block and type(block.get("retained106")) is int:
                block["retained106"] += meta
    return dict(
        counterReport={
            k: info.get(k)
            for k in ("network106", "retained106", "heartbeat", "session")
            if k in info
        }
        if isinstance(info, dict)
        else {},
        complete=bool(complete and not mismatch),
        mismatch=bool(mismatch),
        stopped=stopped,
        health=health,
        ts=ts,
        state=doc["status"],
        verified=doc["verifiedBytes"],
        total=doc["totalBytes"],
        partial=doc["partialBytes"],
        speed=doc["networkMBs"],
        issues=len(doc.get("problems", {})),
        repos=records,
    )


def sharing(view):
    # No file names, paths, process IDs or remote internet endpoints cross the pairing boundary.
    return {
        k: view.get(k)
        for k in (
            "ts",
            "host",
            "route",
            "ip",
            "network",
            "gateway",
            "rx",
            "count",
            "partialCount",
            "problems",
            "apps",
        )
    }


def measure10(cache, key, row, now):
    if not row:
        return
    for attr in ("received", "retained", "asOf", "estimateOnly"):
        row.pop(attr, None)
    if row["mismatch"]:
        row.update(
            phase="Receipt mismatch" if row["mismatch"] else "Worker stopped · awaiting restart",
            growth=None,
        )
        return
    received = row["verified"] + row["partial"]
    t = row["ts"]
    if not 0 <= row["partial"] <= row["total"] - row["verified"] or not -5 <= now - t:
        row.update(phase="Invalid report")
        return
    h = row.get("health") or {}
    report = row.get("counterReport") or {}
    if not row["complete"] and ("retained106" in report or "retained106" in h):
        candidates = []
        for source in (report, h):
            base, net, stamp = (source.get(k) for k in ("retained106", "network106", "heartbeat"))
            if (
                all(type(i) is int and i >= 0 for i in (base, net, stamp))
                and stamp <= now + 5
                and received <= base + net <= row["total"]
            ):
                candidates.append((stamp, base + net))
        if not candidates:
            row.update(phase="Counter conflict · review", growth=None)
            return
        stamp, received = max(candidates)
        row.update(
            received=received,
            retained=True,
            asOf=stamp,
            estimateOnly=not bool(h) or row["stopped"] or now - stamp > 25,
        )
        t = stamp
    else:
        row.update(received=received, asOf=t)
    if row["stopped"] or row.get("estimateOnly"):
        row.update(
            phase="Worker stopped · awaiting restart" if row["stopped"] else "Report stale",
            growth=None,
        )
        return
    session = h.get("session")
    if cache.get(key + "session") != session:
        for suffix in ("", "106", "rate111"):
            cache.pop(key + suffix, None)
        cache[key + "session"] = session
    prev = cache.get(key)
    if (
        not prev
        or t < prev[0]
        or t - prev[0] > 120
        or received < prev[1]
        or prev[4] != row["total"]
    ):
        prev = (t, received, row["verified"], t, row["total"], None, "Measuring")
    if t > prev[0]:
        delta = received - prev[1]
        verified = row["verified"] > prev[2]
        changed = t if delta > 0 or verified else prev[3]
        phase = (
            "Receiving" if delta > 0 else "Verification advanced" if verified else "No byte change"
        )
        prev = (
            t,
            received,
            row["verified"],
            changed,
            row["total"],
            round(delta / (t - prev[0])),
            phase,
        )
    cache[key] = prev
    if row["complete"]:
        phase = "Verified"
    elif now - t > 120:
        phase = "Report stale"
    elif t - prev[3] >= 180:
        phase = "No progress · check transfer"
    else:
        phase = prev[6]
    h = row.get("health")
    if h and phase != "Verified":
        age = now - h["heartbeat"]
        if age > 25 or age < -5:
            phase = "Report stale"
        elif h.get("watch112"):
            phase = "No progress · stream recovery watch"
        elif h["idle"] + age >= 180:
            phase = "No progress · recovery watch"
        elif h["checkingFiles"]:
            phase = (
                "Receiving and verifying"
                if h["streams"] and (prev[5] or 0) > 0
                else "Verifying · transfers open"
                if h["streams"]
                else "Verifying"
            )
        elif h["streams"] and (prev[5] or 0) > 0:
            phase = "Receiving"
        elif h["streams"]:
            phase = "Waiting for data"
        else:
            phase = "Preparing"
    if not row["complete"] and phase == "Receiving" and not h:
        phase = "Report advanced"
    growth = None
    if (
        h
        and "network106" in h
        and phase
        not in (
            "Report stale",
            "Verified",
            "No progress · recovery watch",
            "No progress · stream recovery watch",
        )
    ):
        sample = (h["heartbeat"], h["network106"])
        old = cache.get(key + "106")
        if old and sample[0] == old[0]:
            growth = cache.get(key + "rate111")
        if old and 0 < sample[0] - old[0] <= 25 and sample[1] >= old[1]:
            growth = round((sample[1] - old[1]) / (sample[0] - old[0]))
            cache[key + "rate111"] = growth
            if growth and h["streams"]:
                phase = "Receiving and verifying" if h["checkingFiles"] else "Receiving"
            if not growth and h["streams"]:
                phase = "Verifying · transfers open" if h["checkingFiles"] else "Waiting for data"
        if old is None or sample[0] < old[0] or sample[0] - old[0] >= 10:
            cache[key + "106"] = sample
        if growth and h["streams"]:
            phase = "Receiving and verifying" if h["checkingFiles"] else "Receiving"
        elif h["streams"]:
            phase = "Verifying · transfers open" if h["checkingFiles"] else "Waiting for data"
        if h.get("lastByte106") and now - h["lastByte106"] > 15 and h["streams"]:
            growth = 0
            phase = "Verifying · waiting for bytes" if h["checkingFiles"] else "Waiting for data"
    row.update(phase=phase, growth=growth, lastChange=prev[3])


from asterlane_core.discovery import Discovery


def update_progress(lines, now):
    # Software Update reports an operation fraction, including preparation.
    # Individual restore.log percentages restart for each internal step.
    for line in reversed(lines.splitlines()):
        if "Calling client progress block:" not in line:
            continue
        match = re.search(
            r"progress block: phase:([A-Z_]+) stalled:(YES|NO) portionComplete:([0-9.]+)\s", line
        )
        if not match:
            return None
        try:
            at = datetime.datetime.strptime(line[:23], "%Y-%m-%d %H:%M:%S.%f").timestamp()
            value = float(match[3])
        except (ValueError, OverflowError):
            return None
        if ("[PrepareUpdate] Calling" in line and match[1] == "COMPLETED"
                and match[2] == "NO" and value == 1 and 0 <= now - at <= 3600):
            return dict(ts=at, phase="Download and preparation complete", complete=True)
        if not 0 <= now - at <= 25 or not 0 <= value <= 1:
            return None
        phase = match[1]
        if phase.startswith("DOWNLOADING_"):
            label = "Downloading"
        elif phase == "DOWNLOADED_UPDATE":
            label = "Download finished"
        elif phase.startswith(("PREPARING_", "PREFLIGHT_", "UPDATING_", "RELOADING_")):
            label = "Preparing"
        elif phase.startswith("INSTALLING_"):
            label = "Installing"
        else:
            return None
        # A stage label or daemon PID cannot distinguish two installations.
        # Keep the fraction readable when the log withholds an operation identity.
        ids = re.findall(r"\boperation(?:ID|UUID)\s*[:=]\s*([a-f0-9-]{16,64})\b", line, re.I)
        operation = identity("Apple", ids[0].lower()) if len(ids) == 1 else None
        return dict(ts=at, phase=label, phaseKey=phase, operation=operation,
                    fraction=value, stalled=match[2] == "YES")


def system_update(history=False):
    predicate = (
        'process == "softwareupdated" AND subsystem == "com.apple.SoftwareUpdateMacController" '
        'AND category == "SUMacControllerClient" AND eventMessage CONTAINS "Calling client progress block:"'
    )
    if history:
        predicate += ' AND eventMessage CONTAINS "[PrepareUpdate] Calling client progress block: phase:COMPLETED"'
    lines = subprocess.check_output(
        ["/usr/bin/log", "show", "--style", "compact", "--last", "1h" if history else "20s", "--predicate", predicate],
        timeout=12 if history else 4, stderr=subprocess.DEVNULL, text=True, errors="replace",
    )
    return update_progress(lines, time.time())


class Monitor:
    def __init__(self, root, home=None):
        self.root = root
        self.home = home or Path.home()
        self.meters10 = {}
        self.model_owners = {}
        self.addr = {}
        self.discovery = Discovery(root)
        self.destinations136 = Directory(root)
        self.local = {}
        self.peers = []
        self.history = []
        self.prev = 0
        self.update = None
        self.prepared = None
        self.update_access = None
        self.update_sample = None
        self.ledger = Ledger(root)
        self.operations = OperationLog(root)

    def scan(self, t):
        flags = []
        feed = live90
        native = feed[2] if len(feed) > 2 and 0 <= t - feed[0] < 8 else {}
        partial, discovery = self.discovery.scan(
            self.home, t, native, lambda *args: counts90(*args, feed=feed)
        )
        if discovery["offline"]:
            flags.append("Monitored folder unavailable")
        if discovery["truncated"]:
            flags.append("File or publisher observation limit reached")
        if discovery["skipped"]:
            flags.append("Some entries could not be attributed")
        try:
            glm = model_snapshot(self.home, "GLM53")
        except (KeyError, ValueError, TypeError, OverflowError, AttributeError):
            glm = None
            flags.append("Mirror report unreadable")
        if t - self.prev >= 20:
            try:
                self.addr = interfaces()
            except Exception:
                self.addr = {}
            self.prev = t
        peers = read(self.root / "download-peers.json", 250000)
        self.peers = (
            peers.get("rows", [])[:64]
            if isinstance(peers, dict) and isinstance(peers.get("rows"), list)
            else []
        )
        try:
            deep = model_snapshot(self.home, "DS1214")
        except (KeyError, ValueError, TypeError, OverflowError, AttributeError):
            deep = None
            flags.append("DeepSeek report unreadable")
        measure10(self.meters10, "glm", glm, t)
        measure10(self.meters10, "ds", deep, t)
        try:
            registered = model_reports(self.root / "ModelTransfers", self.model_owners)
        except (ValueError, OSError):
            registered = dict(rows=[], errors=1)
        if registered["errors"]:
            flags.append("Some model reports unavailable")
        if self.ledger.enabled:
            try:
                self.destinations136.refresh(t)
            except (OSError, TypeError, ValueError, RecursionError):
                flags.append("Local destinations unavailable")
        receipts, status = self.operations.scan(native, t) if self.ledger.enabled else ([], "Disabled")
        self.local = dict(
            operationReceipts=receipts, operationStatus=status, operationOverflow=native.get("endedOverflow", 0),
            registered=registered,
            deep95=deep,
            ts=int(t),
            host=socket.gethostname()[:90],
            browser=partial,
            discovery=discovery,
            mirror=glm,
            flags=flags[:4],
            partialCount=len(partial),
        )

    def watch_update(self, stop):
        initial = True
        while not stop.is_set():
            try:
                reading = system_update()
                if reading and reading.get("complete"):
                    self.prepared = reading
                    reading = None
                self.update = reading
                if initial and not reading and not self.prepared:
                    self.prepared = system_update(history=True)
                self.update_access = True
                self.update_sample = int(time.time())
            except (OSError, subprocess.SubprocessError, ValueError):
                self.update_access = False
            initial = False
            stop.wait(8 if self.update else 16)

    def start(self, stop):
        if sys.platform == "darwin":
            threading.Thread(target=self.watch_update, args=(stop,), daemon=True).start()

        def loop():
            while not stop.is_set():
                try:
                    self.scan(time.time())
                except Exception:
                    self.local = {}
                refresh106.wait(2)
                refresh106.clear()

        threading.Thread(target=loop, daemon=True).start()
        return self

    def frame(self):
        # Workers replace their published snapshots. Pin those references before
        # the frame clock is read, while sharing the single consumer's ledger.
        return copy(self)

    def view(self, s, flows=None, live=None):
        a = dict(self.local)
        update = self.update
        if update and 0 <= s["ts"] - update["ts"] <= 25:
            a["systemUpdate"] = update
        # An earlier success is history only. Loss of a new heartbeat cannot revive it.
        a["updateAccess"] = self.update_access
        a["updateSample"] = self.update_sample
        r = s.get("radio") or {}
        route = r.get("route")
        kind = lambda n: (r.get("adapters", {}).get(n) or [None])[0]
        names = {j[1]: j[0] for j in s.get("jobs", [])}
        conns = []
        if flows and 0 <= s["ts"] - flows.get("ts", 0) < 18:
            if "receivers" in flows:
                births = flows.get("births") or {}
                current = {r[1]: r[5] for r in flows["receivers"]
                           if len(r) >= 6 and r[5] and births.get(r[1]) == r[5]
                           and 0 <= flows["ts"] - r[3] <= 1}
                a["inbound"] = dict(ts=flows["ts"], rows=flows["receivers"], births=current)
            from asterlane_core.smb_sessions import candidate
            details = flows.get("socketRows") or []
            for i, (pid, rx, tx, ip, peer) in enumerate(flows.get("endpoints", [])[:60]):
                name = "Kernel · no user process" if pid == 0 else names.get(pid)
                if not name:
                    continue
                link = self.addr.get(ip)
                conns.append(
                    dict(
                        pid=pid,
                        birth=(flows.get("births") or {}).get(pid),
                        ts=flows["ts"],
                        sockets=[details[i]] if i < len(details) and details[i] else [],
                        app=name,
                        ip=ip,
                        remote=peer,
                        via=link,
                        network=kind(link),
                        rx=rx,
                        tx=tx,
                    )
                )
                if i < len(details) and candidate(pid, details[i]):
                    evidence = flows.get("smb124", {}).get(peer)
                    if evidence and 0 <= s["ts"] - flows["ts"] + evidence["age"] < 20:
                        conns[-1]["smb124"] = evidence
        if live is not None:
            from asterlane_core.live_connections import display
            a["live131"] = display(live, s["ts"], self.addr, kind, conns)
        a.update(
            route=route,
            ip=next((ip for ip, n in self.addr.items() if n == route and ":" not in ip), None),
            network=kind(route),
            gateway=((s.get("fabric") or {}).get("network82") or {}).get("gateway"),
            rx=s.get("physicalRx"),
            count=len(conns),
            problems=sum(
                x["issues"] + int(x["mismatch"] or x["stopped"])
                for x in (a.get("mirror"), a.get("deep95"))
                if x
            ),
            apps=list(dict.fromkeys(str(c["app"])[:48] for c in conns))[:10],
            connections=conns,
            peers=peers120(self.root, self.peers, s["ts"]),
        )
        a["ledger14"] = self.ledger.snapshot(s, a, flows, self.prepared)
        a.pop("operationReceipts", None)
        if "systemUpdate" in a:
            # Reuse the ledger's exact comparison in the operation panel.
            row = next((row for row in a["ledger14"]["rows"] if row["source"] == "Apple"), {})
            a["systemUpdate"] = dict(update, moving=row.get("moving", False),
                                     meterKey=row.get("id"))
        return a


def publish(root, view):
    import coordinated

    path = root / "downloads-summary.json"
    c = read(root / "exchange.json") or {}
    if not isinstance(c, dict) or not c.get("shareDownloadsWith"):
        if path.is_file():
            path.unlink()
        return
    fields = sharing(view)
    fields["activeRefs113"] = view.get("activeRefs113", [])[:2]
    fields["items"] = [
        {k: item.get(k) for k in ("name", "shards", "expected", "total", "done")}
        for item in (view.get("mirror") or {}).get("repos", [])
    ][:4]
    fields["mirrorTime"] = (view.get("mirror") or {}).get("ts")
    if c.get("shareDownloadNames") is True:
        fields["partials"] = [
            {"name": x["name"][:64], "size": x["size"], "app": x["app"]}
            for x in view.get("browser", [])[:6]
            if x.get("location", "Downloads") == "Downloads"
        ]
    coordinated.save(path, fields)


def model_reports(folder, owners=None):
    """Read up to 32 local status reports without following paths supplied by workers."""
    if os.name != "posix":
        raise ValueError("Private reports require POSIX")
    rows = []
    errors = 0
    try:
        root = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return {"rows": [], "errors": 0}
    try:
        info = os.fstat(root)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Private transfer directory required")
        with os.scandir(root) as entries:
            candidates = list(islice(entries, 65))
            if len(candidates) > 64:
                errors += 1
            for entry in sorted(candidates[:64], key=lambda e: e.name):
                if not entry.name.endswith(".json"):
                    continue
                if len(rows) >= 32:
                    errors += 1
                    break
                try:
                    fd = os.open(
                        entry.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=root
                    )
                    with os.fdopen(fd, "rb") as f:
                        st = os.fstat(fd)
                        if (
                            not stat.S_ISREG(st.st_mode)
                            or st.st_uid != os.getuid()
                            or st.st_nlink != 1
                            or st.st_mode & 0o077
                            or st.st_size > 4096
                        ):
                            raise ValueError
                        raw = f.read(4097)
                        if len(raw) != st.st_size or os.fstat(fd).st_ctime_ns != st.st_ctime_ns:
                            raise ValueError
                    data = json.loads(raw)
                    row = {}
                    for key in ("title", "destination", "app", "revision", "phase"):
                        v = data[key]
                        if not isinstance(v, str) or not v.isprintable() or not 1 <= len(v) <= 80:
                            raise ValueError
                        row[key] = v
                    if len(row["revision"]) not in (40, 64) or any(
                        c not in "0123456789abcdef" for c in row["revision"]
                    ):
                        raise ValueError
                    for key in ("total", "received", "verified", "files", "checked", "ts"):
                        v = data[key]
                        if type(v) != int or not 0 <= v < 2**53:
                            raise ValueError
                        row[key] = v
                    if not (
                        row["verified"] <= row["received"] <= row["total"]
                        and row["total"]
                        and row["checked"] <= row["files"]
                        and row["files"]
                        and 0 < row["ts"] <= time.time() + 5
                    ):
                        raise ValueError
                    if row["phase"] not in (
                        "receiving",
                        "readback",
                        "complete",
                        "paused",
                        "failed",
                    ):
                        raise ValueError
                    complete = row["phase"] == "complete"
                    if data["complete"] is not complete or (
                        complete
                        and (row["verified"] != row["total"] or row["checked"] != row["files"])
                    ):
                        raise ValueError
                    started = data.get("started")
                    if type(started) is int and 0 < started <= row["ts"]:
                        row["started"] = started
                    row["workerId"] = identity("Model report", entry.name)
                    rows.append(row)
                except (OSError, ValueError, KeyError, TypeError, RecursionError):
                    errors += 1
    finally:
        os.close(root)
    # Heartbeats describe freshness. Atomic replacement must not move a card.
    rows.sort(key=lambda r: (r.get("started", 2**53), r["title"].casefold(),
                             r["destination"], r["revision"], r["workerId"]))
    # Preserve existing journal keys for the original worker even when another
    # worker reports the same model. Hold only current groups in memory.
    previous = owners if owners is not None else {}
    current = {}
    for row in rows:
        key = (row["revision"], row["destination"], row["title"])
        owner = current.setdefault(key, previous.get(key, row["workerId"]))
        if owner != row["workerId"]:
            row["parallelWorker"] = True
    if owners is not None:
        owners.clear()
        owners.update(current)
    return {"rows": rows, "errors": errors}
