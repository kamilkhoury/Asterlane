"""Local workload evidence and admission policy. No process control or network probes."""

import collections
import platform
import os
import sys
import time
import json
import re
import threading
import subprocess
import coordinated as gate
from asterlane_core import arp, smb_sessions, live_connections, transport_events
from asterlane_core.connection_history import parse as parse_connections
from asterlane_core.demand import Demand
from asterlane_core.topology import arp_output

G = 1024**3
CATEGORIES = {
    "Build": r"^(clang(\+\+)?|cc1(plus)?|rustc|swift-frontend|javac|msbuild|ninja|gcc|g\+\+|esbuild|cmake|compile)(-\d+)?$",
    "Testing": r"^(pytest|jest|vitest|testhost|vstest.console|rspec|ctest|xctest)$",
    "Inference": r"^(llama-server|ollama|vllm|llama-cli|mlx_lm.*)$",
    "Media": r"^(ffmpeg|blender|handbrakecli|davinci resolve|encoder)$",
    "Transfer": r"^(rsync|curl|wget|aria2c|rclone|scp|sftp)$",
    "Virtualization": r"^(qemu.*|vmware.*|virtualbox.*|vmmem.*|com.apple.virtualization.*|docker.*)$",
    "Database": r"^(postgres|mysqld|sqlservr|mongod|redis-server|pg_dump|pg_restore)$",
    "System": r"^(system|launchd|systemd|kernel_task|kernel|svchost|services|csrss|windowserver|dwm|init)$",
}
PATTERNS = [(k, re.compile(v)) for k, v in CATEGORIES.items()]


def role(name, label, cpu, io):
    if label in ("Type check", "TypeScript"):
        return "Build"
    if label.startswith("Vitest"):
        return "Testing"
    name = name.lower().removesuffix(".exe")
    for k, p in PATTERNS:
        if p.fullmatch(name):
            return k
    if io >= 20e6:
        return "High I/O"
    if cpu >= 50:
        return "Compute"
    return "Unclassified"


def ancestry(pid, parents):
    seen = []
    while pid > 1 and pid in parents and pid not in seen and len(seen) < 48:
        seen.append(pid)
        pid = parents[pid]
    return seen


def traffic(raw):
    rows = {}
    for line in raw.splitlines():
        a = line.rsplit(",", 3)
        if (
            len(a) < 3
            or not a[1].isdigit()
            or not a[2].isdigit()
            or not re.search(r"\.\d+$", a[0])
            or "<->" in a[0]
        ):
            continue
        name, pid = a[0].rsplit(".", 1)
        rows[(name, int(pid))] = (int(a[1]), int(a[2]))
    return rows


def socket_detail(raw):
    """Only numeric transport tuples from the same nettop observation."""
    transport, _, pair = raw.partition(" ")
    if transport not in {"tcp4", "tcp6", "udp4", "udp6"}:
        return None
    sides = pair.split("<->")
    if len(sides) != 2:
        return None
    ports = []
    for side in sides:
        sep = "." if transport.endswith("6") and "]:" not in side else ":"
        host, _, text = side.strip().rpartition(sep)
        if not host or not re.fullmatch(r"[0-9]{1,5}", text) or not 0 < int(text) <= 65535:
            return None
        ports.append(int(text))
    return dict(protocol=transport[:3].upper(), localPort=ports[0], remotePort=ports[1])


def flows(raw, prev, dt, endpoints=None, lan=None, all91=None, storage=None, details=None, smb=None,
          smb_rates=None):
    current = {}
    owner = None
    counts = {}
    for line in raw.splitlines():
        a = line.rsplit(",", 3)
        if len(a) != 4:
            continue
        if "<->" not in a[0]:
            owner = int(a[0].rsplit(".", 1)[1]) if re.search(r"\.\d+$", a[0]) else None
            continue
        if owner is None or not a[1].isdigit() or not a[2].isdigit():
            continue
        if not a[0].startswith(("tcp", "udp")):
            continue
        if re.search(r"(?<![\d.])127\.0\.0\.1[.:]|(?<![\da-fA-F:])::1\.", a[0]):
            continue
        peer = None
        # Idle or low-volume kernel sockets need not appear in the ranked receivers.
        if smb is not None and owner == 0 and a[0].rstrip().endswith((":445", ".445")):
            if smb_sessions.candidate(owner, socket_detail(a[0])):
                import downloads85

                hosts = downloads85.endpoint(a[0])
                if hosts:
                    peer = hosts[1]
                    smb.setdefault(peer, set()).add(hosts[0])
        key = (owner, hash(a[0]))
        v = (int(a[1]), int(a[2]))
        # Keep resets, new sockets and duplicate tuples distinct from an idle interval.
        if peer and smb_rates is not None:
            deltas = smb_rates.setdefault(peer, {})
            old = prev.get(key)
            deltas[key] = ((v[0] - old[0], v[1] - old[1])
                           if key not in deltas and old and old[0] <= v[0] and old[1] <= v[1]
                           else None)
        current[key] = v
        if key not in prev or not 0 < dt <= 18:
            continue
        dif = [(x - y) / dt for x, y in zip(v, prev[key])]
        if min(dif) < 0:
            continue
        # Port traffic is host-wide. It cannot establish which file a process read.
        if (
            storage is not None
            and a[0].startswith("tcp")
            and a[0].rstrip().endswith((":445", ".445"))
        ):
            storage["rx"] += round(dif[0])
            storage["tx"] += round(dif[1])
            storage["samples"] += 1
        if all91 is not None and max(dif) > 0 and len(all91) < 2048:
            import downloads85

            hosts = downloads85.endpoint(a[0])
            if hosts:
                row = [owner, round(dif[0]), round(dif[1]), *hosts, a[0][:3].upper()]
                all91.append(smb_sessions.KernelFlow(row, key) if peer else row)
        if max(dif) < 1024:
            continue
        if lan is not None and len(lan) < 512:
            import downloads85
            import collector90

            pair = downloads85.endpoint(a[0])
            if pair and collector90.private(pair[1]):
                lan.append([owner, round(dif[0]), round(dif[1]), pair[1]])
        if endpoints is not None and dif[0] >= 1024 and len(endpoints) < 1024:
            import downloads85

            hosts = downloads85.endpoint(a[0])
            if hosts:
                row = [owner, round(dif[0]), round(dif[1]), *hosts]
                endpoints.append(row)
                if details is not None:
                    details.append((row, socket_detail(a[0])))
        row = counts.setdefault(owner, [0, 0, 0, 0])
        for i, x in enumerate(dif):
            row[i] += round(x)
            row[2 + i] += int(x >= 1024)
    return current, counts


class Traffic:
    def __init__(self, history=None):
        self.history = history
        self.live = live_connections.empty("waiting")
        self.previous_live = ({}, 0, None)
        self.last = {}
        self.t = 0
        self.view = None
        self.flowPrev = {}
        self.mounts = smb_sessions.MountCache()
        self.snapshot = None
        self.receivers = {}
        self.births = {}

    def observe(self, data, t, births=None):
        dt = t - self.t
        rates = []
        stamp = int(time.time())
        recent = {k: v for k, v in self.receivers.items() if 0 <= stamp - v[3] <= 120}
        for k, new in data.items():
            token = births.get(k[1]) if births is not None else None
            if births is not None and (not token or self.births.get(k[1]) != token):
                continue
            old = self.last.get(k)
            if old and 0 < dt < 35 and all(x >= y for x, y in zip(new, old)):
                rx, tx = [round((x - y) / dt) for x, y in zip(new, old)]
                # Process counters include local IPC. Never add these to link throughput.
                if dt <= 18 and new[0] > old[0]:
                    recent[k, token] = [k[0][:100], k[1], new[0] - old[0], stamp, round(dt, 3), token]
                if rx + tx > 1024:
                    rates.append([k[0], k[1], rx, tx])
        self.view = (
            sorted(rates, key=lambda x: -sum(x[2:]))[:12] if self.last and 0 < dt < 35 else None
        )
        self.births = births or {}
        self.receivers = recent
        self.last = data
        self.t = t

    def run(self, stop):
        from asterlane_core.sample_service import Gap, stream

        for sample in stream(self.history, stop):
            try:
                if sample is None or isinstance(sample, Gap):
                    raise OSError("Traffic sample unavailable")
                (raw, tokens, stamp, now), cursor, seed = sample
                dt = now - self.t
                ends = []
                details = []
                lan = []
                all91 = []
                storage = dict(rx=0, tx=0, samples=0)
                counters = traffic(raw)
                try:
                    parsed = (self.history.observe(raw, tokens, stamp, now, cursor=cursor, seed=seed,
                                                   links=self.history.link_sample(now))
                              if self.history is not None else parse_connections(raw, tokens))
                    if self.history is not None:
                        transport_events.process_only(self.last, counters, self.births, tokens,
                                                      self.previous_live, parsed, stamp, now)
                    self.previous_live, self.live = live_connections.measure(
                        self.previous_live, parsed, stamp, now)
                except (ValueError, TypeError, AttributeError, OverflowError, KeyError):
                    self.previous_live = ({}, 0, None)
                    self.live = live_connections.empty("unavailable")
                prior = {k: v for k, v in self.flowPrev.items()
                         if k[0] in tokens and self.births.get(k[0]) == tokens[k[0]]}
                smb, deltas = {}, {}
                self.flowPrev, counts = flows(raw, prior, dt, ends, lan, all91, storage, details,
                                              smb, deltas)
                top = sorted(details, key=lambda pair: -pair[0][1])[:60]
                self.observe(counters, now, tokens)
                missing = len({pid for _, pid in counters} - tokens.keys())
                coarse = sum(token.startswith("ps-") for token in tokens.values())
                health = dict(
                    state="Partial" if missing or coarse else "Observing",
                    detail=f"{len(tokens)} identified · {coarse} second-resolution · {missing} unavailable. "
                           "Processes between samples may be missed.",
                    ts=int(time.time()),
                )
                self.snapshot = (
                    dict(
                        receivers=list(self.receivers.values()),
                        receiverHealth=health,
                        births=tokens,
                        rows=counts,
                        storage445=storage if storage["samples"] else None,
                        all91=sorted(all91, key=lambda x: -x[1] - x[2])[:256],
                        lan90=lan,
                        endpoints=[row for row, _ in top],
                        smb124=self.mounts.match(top, smb, now, (stamp, dt, deltas)),
                        socketRows=[detail for _, detail in top],
                        interval=round(dt, 1),
                        ts=stamp,
                    )
                    if self.last and 0 < dt <= 18
                    else None
                )
            except (subprocess.SubprocessError, OSError):
                self.previous_live = ({}, 0, None)
                self.live = live_connections.empty("unavailable")
                self.mounts.observed = (0, {})
                self.mounts.sample = None
                if self.history is not None:
                    self.history.unavailable(sample if isinstance(sample, Gap) else Gap.PROCESSING)
                self.view = None
                self.snapshot = None
                self.flowPrev = {}
                self.last = {}
                self.t = 0


def neighbors():
    def table(cmd):
        return subprocess.check_output(
            ["/usr/sbin/" + cmd, "-an"], timeout=0.5, stderr=subprocess.DEVNULL, text=True
        )

    try:
        result = arp.by_address(arp_output(lambda: table("arp")))
    except (OSError, subprocess.SubprocessError, ValueError):
        result = {}
    try:
        for line in table("ndp").splitlines():
            parts = line.split()
            if len(parts) >= 4 and ":" in parts[0]:
                address = parts[0].split("%")[0]
                result.setdefault(address, set()).add(arp.unicast(parts[1]))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return result


def preferred(engine, root, origin, births, now):
    # Report the exact gate used by this assessment without recording peer identifiers.
    status = origin["peerAssessment"] = dict(
        stamp=now, observed=origin.get("observedSessions"), confirmed=origin.get("sessions"),
        candidates=None, matched=None, state="Unavailable",
    )
    if origin.get("socketState") == "Unavailable":
        status["state"] = "TCP inventory unavailable"
        return {}
    if sys.platform != "darwin" or origin.get("state") != "Live":
        status["state"] = origin.get("state") or "Collector unavailable"
        return {}
    try:
        cfg = json.loads((root / "preferred-peer.json").read_text())
        mac = cfg["mac"].lower()
        addresses = cfg["addresses"]
        if not isinstance(addresses, list) or not arp.unicast(mac) or not re.fullmatch(
            r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", mac
        ):
            status["state"] = "Invalid peer configuration"
            return {}
    except FileNotFoundError:
        status["state"] = "No preferred peer configured"
        return {}
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        status["state"] = "Peer configuration unavailable"
        return {}
    if not 0 <= now - getattr(engine, "peerTime", -100) < 15:
        engine.peerCache = neighbors()
        engine.peerTime = now
    status["neighborAge"] = round(now - engine.peerTime, 1)
    candidates = {p: r[2] for p, r in origin["rows"].items() if r[2] in addresses}
    matches = {
        p: births[p]
        for p, address in candidates.items()
        if births.get(p) is not None and engine.peerCache.get(address) == {mac}
    }
    unresolved = {address for address in candidates.values() if engine.peerCache.get(address) != {mac}}
    status.update(candidates=len(candidates), matched=len(matches))
    if (status["observed"] or 0) > (status["confirmed"] or 0):
        status["state"] = "Session identity incomplete"
    elif not candidates:
        status["state"] = "No matching source address"
    elif any(not engine.peerCache.get(address) for address in unresolved):
        status["state"] = "Neighbor identity unavailable"
    elif unresolved:
        status["state"] = "Neighbor identity ambiguous or changed"
    elif len(matches) != len(candidates):
        status["state"] = "Process birth unavailable"
    else:
        status["state"] = "Peer identity matched"
    if not matches and status["state"] != "No matching source address":
        status["matched"] = None
    return matches


def prioritize(root, peers):
    # Each waiting request may be passed once. Preserve running entries and wait timestamps.
    if not peers or not (root / "dispatch.json").exists():
        return

    def match(j):
        return (
            not j["running"]
            and j["source"] == "SSH"
            and j["pid"] in peers
            and peers[j["pid"]] == j["birth"]
        )

    if not any(map(match, json.loads((root / "dispatch.json").read_text())["jobs"])):
        return
    with gate.transaction(root) as q:
        jobs = q["jobs"]
        for i, j in enumerate(jobs):
            if not match(j):
                continue
            pos = i
            while pos and not (
                jobs[pos - 1]["running"] or match(jobs[pos - 1]) or jobs[pos - 1].get("passedOnce")
            ):
                pos -= 1
            if pos < i:
                for other in jobs[pos:i]:
                    other["passedOnce"] = True
                jobs.insert(pos, jobs.pop(i))
            break


class Footprints:
    def __init__(self):
        self.samples = collections.deque(maxlen=31)

    def update(self, now, jobs, births):
        if self.samples and not 0 <= now - self.samples[-1][0] <= 20:
            self.samples.clear()
        if not self.samples or now - self.samples[-1][0] >= 10:
            self.samples.append(
                (
                    now,
                    {
                        (r[1], births[r[1]]): r[6]
                        for r in jobs
                        if births.get(r[1]) is not None and r[6] != None
                    },
                )
            )
        while self.samples and now - self.samples[0][0] > 300:
            self.samples.popleft()
        trends = {}
        if len(self.samples) >= 7:
            for key, v in self.samples[-1][1].items():
                if births.get(key[0]) != key[1]:
                    continue
                chain = []
                for t, sample in reversed(self.samples):
                    if key not in sample:
                        break
                    chain.append((t, sample[key]))
                span = chain[0][0] - chain[-1][0]
                delta = v - chain[-1][1]
                if span >= 60 and abs(delta) >= 1024**2:
                    trends[key[0]] = [
                        delta,
                        span,
                        delta >= 256 * 1024**2
                        and sum(a[1] > b[1] for a, b in zip(chain, chain[1:]))
                        >= 0.7 * (len(chain) - 1),
                    ]
        return trends


class Engine:
    def __init__(self, stop=None, *, connection_history=None):
        self.since = {}
        self.last = 0
        self.history = collections.deque(maxlen=60)
        self.traffic = Traffic(connection_history)
        self.footprints = Footprints()
        self.demand = Demand()
        self.starts = collections.deque(maxlen=2048)
        self.prev = set()
        if stop is not None and sys.platform == "darwin":
            threading.Thread(target=self.traffic.run, args=(stop,), daemon=True).start()

    def update(self, s, root, births, *, automatic=False):
        now = s["ts"]
        jobs = s["jobs"]
        origin = s.setdefault("origin", {})
        labels = origin.get("rows", {})
        parents = {r[1]: r[2] for r in jobs}
        prev = self.since if 0 < now - self.last <= 15 else {}
        hot = {}
        rows = []
        counts = collections.Counter()
        bykind = {}
        visible = set()
        for r in jobs:
            p = r[1]
            name = r[10]
            cpu = r[12] if len(r) > 12 and r[12] != None else r[4]
            cpu = cpu or 0
            io = (r[7] or 0) + (r[8] or 0)
            item = labels.get(p)
            label = item[1] if item else ""
            kind = role(name, label, cpu, io)
            peer = item[2] if item and item[2] != "Unconfirmed" else ""
            k = (p, births.get(p))
            visible.add(k)
            if self.prev and k[1] != None and k not in self.prev and 0 < now - self.last <= 15:
                self.starts.append((now, name))
            if cpu >= 50 or io >= 20e6:
                hot[k] = prev.get(k, now)
            span = max(0, now - hot.get(k, now))
            counts[kind] += 1
            if kind in (
                "Build",
                "Testing",
                "Media",
                "Transfer",
                "Compute",
                "High I/O",
                "Inference",
            ):
                if label in ("Type check", "TypeScript", "Vitest run") or span >= 8:
                    bykind[p] = {
                        "Build": "types",
                        "Testing": "tests",
                        "Transfer": "transfer",
                        "Media": "media",
                    }.get(kind, "compute")
            reason = item[-1] if item and item[-1] != "No confirmed SSH parent" else "Observed only"
            if r[2] == 1 and kind not in ("System", "Unclassified"):
                reason += " · service or detached"
            rows.append(
                [
                    p,
                    name,
                    kind,
                    round(cpu, 1),
                    int(io) if r[7] != None or r[8] != None else None,
                    int(span),
                    peer,
                    reason,
                    r[2],
                    r[5],
                ]
            )
        self.since = hot
        self.prev = visible
        self.last = now
        restart = collections.Counter(name for t, name in self.starts if 0 <= now - t <= 60)
        external = []
        for p, k in bykind.items():
            chain = ancestry(p, parents)
            if chain and not any(x in bykind for x in chain[1:]):
                external.append([k, chain])
        c = s.get("continuity") or {}
        stage = (s.get("chargePlan") or {}).get("stage", 0)
        reasons = list(c.get("reason") or [])
        if stage:
            reasons.insert(0, (s.get("chargePlan") or {}).get("why") or f"Charge protection · stage {stage}")
        if s.get("pressure") in ("Elevated", "Critical") and "Memory pressure" not in reasons:
            reasons.insert(0, "Memory pressure")
        if s.get("responseHold122") is True:
            reasons.append("Local incident hold")
        if not jobs or not s.get("portable") and origin.get("state") != "Live":
            reasons.append("Incomplete process sample")
        if any(a[2] == "Conflict" and a[0] in ("CPU", "RAM") for a in s.get("checks", [])):
            reasons.append("Conflicting telemetry")
        unsafe = (
            s.get("pressure") in ("Elevated", "Critical")
            or not jobs
            or (not s.get("portable") and origin.get("state") != "Live")
            or "Conflicting telemetry" in reasons
        )
        from integrate124 import admission

        data = dict(
            headroom124=admission(s),
            ts=now,
            cpu=s.get("cpu"),
            busy=stage >= 1
            or s.get("profile") not in ("Balanced", "Build", "Performance")
            or bool(s.get("portable")),
            budget=c.get("budget") or 0,
            block=unsafe
            or stage >= 3
            or not s.get("admission")
            or bool(s.get("held"))
            or bool(s.get("journalFailure")),
            backgroundHold=bool(
                s.get("responseHold122") is True
                or stage >= 2
                or (s.get("gpuJobs") or {}).get("limited")
                or s.get("wait")
                or "Battery" in s.get("flags", [])
            ),
            hold=", ".join(reasons[:2]) or (
                "Safety or telemetry hold" if not s.get("admission") or s.get("held")
                or s.get("journalFailure") or (s.get("gpuJobs") or {}).get("limited")
                or s.get("wait") or "Battery" in s.get("flags", []) else ""
            ),
            external=external,
        )
        peers = preferred(self, root, origin, births, now) if not s.get("portable") else {}
        origin["preferred"] = list(peers)
        for pid in peers:
            labels[pid][-1] = "Preferred SSH · exempt from automatic demotion"
        for row in rows:
            if row[0] in peers:
                row[7] = labels[row[0]][-1]
        data["preferredCount"] = (origin.get("peerAssessment") or {}).get("matched")
        data["peerAssessment"] = origin.get("peerAssessment")
        if sys.platform == "darwin" and not s.get("portable"):
            import acceleration

            data["metal"] = acceleration.sample(self, s, data, stage)
        data["demand122"] = s["demand122"] = self.demand.sample(
            s, data["headroom124"], automatic is True and s.get("mode") == "Adaptive", time.time()
        )
        gate.save(root / "dispatch-health.json", data)
        prioritize(root, peers)
        q = gate.status(root, data)
        origin["queue"] = q
        q["preferredCount"] = data["preferredCount"]
        if "metal" in data:
            log = acceleration.read(root / "metal.json", {})
            owner = log.get("owner")
            q["metal"] = "Reserved" if owner and gate.alive(*owner) else data["metal"]
            q["routes"] = log.get("events", [])[:5]
        if not self.history or self.history[-1][1:4] != [q["cap"], q["reason"], len(q["rows"])]:
            self.history.append(
                [
                    now,
                    q["cap"],
                    q["reason"],
                    len(q["rows"]),
                    s.get("cpu"),
                    round(data["budget"] / G, 2),
                ]
            )
        managed = {x[0] for x in q["rows"] if x[4] == "Running"}
        for r in rows:
            if managed and managed.intersection(ancestry(r[0], parents)):
                r[7] = "Managed · " + r[7]
            elif r[0] in bykind:
                r[7] = "External · " + r[7]
        radio = s.get("radio") or {}
        power = s.get("power") or {}
        caps = [
            ["Platform", platform.system() + " · " + platform.machine()],
            ["Logical processors", s.get("cores") or os.cpu_count()],
            [
                "Process identity",
                str(sum(v is not None for v in births.values())) + " / " + str(len(jobs)),
            ],
            ["GPU", "Measured" if s.get("gpu") != None else "Unavailable"],
            ["Battery", "Measured" if power.get("level") != None else "Unavailable"],
            ["Thermal", s.get("thermal") or "Unknown"],
            [
                "Network interfaces",
                len(radio.get("adapters") or {})
                if radio.get("adapters") is not None
                else "Unknown",
            ],
            [
                "Mounted shares",
                len(set(s.get("nas") or {}) | set(s.get("share95") or {}))
                if (s.get("nas") is not None or s.get("share95") is not None)
                and s.get("nasStamp") and -5 <= now - s["nasStamp"] <= 90
                else "Unknown",
            ],
            ["Process controls", "Observe only" if s.get("portable") else "Guarded macOS controls"],
            ["Execution events", "Sampled · short jobs may be missed"],
        ]
        peers = []
        try:
            snap = json.loads((root / "peer-view.json").read_text())
            if 0 <= now - snap["ts"] <= 45:
                peers = snap["rows"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        origin["system"] = dict(
            trends=self.footprints.update(now, jobs, births),
            flows={
                k: v
                for k, v in self.traffic.snapshot.items()
                if k not in ("endpoints", "socketRows", "lan90", "all91", "receivers", "receiverHealth", "births")
            }
            if self.traffic.snapshot and time.monotonic() - self.traffic.t < 18
            else None,
            rows=sorted(rows, key=lambda x: -(x[3] + min(100, (x[4] or 0) / 1e6))),
            counts=counts,
            activity=[[n, k] for n, k in restart.most_common(8) if k >= 5],
            history=list(self.history),
            caps=caps,
            traffic=self.traffic.view if time.monotonic() - self.traffic.t < 35 else None,
            peers=peers,
        )
        return q
