"""Local process ancestry and established inbound SSH sockets. Never journal argv."""

import ipaddress
import os
import re
import subprocess
from governor import identity
from asterlane_core.ssh_observation import Observation

_observer = Observation()


def socket_report(raw):
    """A successful command may still return no TCP inventory."""
    if isinstance(raw, str):
        for line in raw.splitlines():
            cols = line.split()
            if (len(cols) >= 6 and cols[0] in {"tcp4", "tcp6", "tcp46"}
                    and cols[1].isdigit() and cols[2].isdigit()
                    and all(re.fullmatch(r".+\.(?:[0-9]+|\*)", cell) for cell in cols[3:5])
                    and cols[5] in {"CLOSED", "LISTEN", "SYN_SENT", "SYN_RECEIVED", "ESTABLISHED",
                                    "CLOSE_WAIT", "FIN_WAIT_1", "CLOSING", "LAST_ACK", "FIN_WAIT_2",
                                    "TIME_WAIT"}):
                return raw
    raise ValueError("TCP inventory unavailable")


def peers(raw, inbound=None):
    result = {}
    for line in raw.splitlines():
        a = line.split()
        m = re.search(r"\bsshd(?:-session)?:(\d+)\b", line)
        if not m or len(a) < 6 or a[5] != "ESTABLISHED":
            continue
        try:
            addr = str(ipaddress.ip_address(a[4].rsplit(".", 1)[0].split("%")[0]))
        except ValueError:
            continue
        pid = int(m[1])
        result[pid] = addr
        if (inbound is not None and a[0] in {"tcp4", "tcp6", "tcp46"}
                and a[3].endswith(".22") and a[4].rsplit(".", 1)[-1].isdigit()):
            inbound.setdefault(pid, set()).add(addr)
    return result


def task(name, args):
    a = args.split()
    if not a or os.path.basename(a[0]) != name:
        return name
    if name == "git":
        return (
            "git " + a[1]
            if len(a) > 1
            and a[1]
            in "status checkout log diff fetch pull push branch worktree merge commit add clone rev-parse grep show".split()
            else name
        )
    if name == "node" and len(a) > 1:
        if a[1].endswith(("/typescript/bin/tsc", "/typescript/lib/tsc.js")):
            if len(a) == 5 and a[3] in ("-p", "--project") and not a[4].startswith("-"):
                a = a[:3]
            return "Type check" if a[2:] in (["--noEmit"], ["--noEmit", "true"]) else "TypeScript"
        if a[1].endswith("vitest.mjs") and "run" in a[2:]:
            return "Vitest run"
        if a[1].endswith("scripts/ops/typecheck.mjs"):
            return "TypeScript"
        if "/vitest/" in a[1] or "vitest.mjs" in a[1]:
            return "Vitest"
        if "pnpm" in a[1]:
            return "pnpm"
    return name


def run(*a):
    p = subprocess.run(a, capture_output=True, text=True, errors="replace", timeout=0.8)
    if p.returncode:
        raise ValueError("Unavailable")
    return p.stdout


def _descendants(jobs, meta, roots):
    # Validate each live link once, including birth order to reject recycled parents.
    limited = False
    checked = {}
    rows = {}
    for pid, row in jobs.items():
        if pid in roots or pid not in meta:
            continue
        p = pid
        chain = []
        while p in jobs and p > 1 and p not in roots and p not in chain and len(chain) < 48:
            chain.append(p)
            p = jobs[p][2]
        if p not in roots or p not in jobs:
            if p in chain or len(chain) == 48:
                limited = True
            continue
        parent = p
        for child in reversed(chain):
            if (child not in meta or not meta[parent][1] or meta[child][1] < meta[parent][1]):
                limited = True
                break
            if child not in checked:
                token = identity(child)
                checked[child] = bool(token and token[0] == meta[child][1])
            if not checked[child]:
                limited = True
                break
            parent = child
        else:
            rows[pid] = p
    return rows, limited


def sample(jobs, meta, *, observation=None):
    d = {r[1]: r for r in jobs}
    ids = [p for p in meta if p in d and d[p][10] in ("git", "node")]
    labels = {}
    state = "Live"
    try:
        raw = run("/usr/sbin/netstat", "-anWvl", "-p", "tcp")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raw = None
        state = "Sockets unavailable"
    # Empty successful output is a visibility gap, independent of managed admission.
    inbound = {}
    try:
        links = peers(socket_report(raw), inbound)
        socket_state = "Live"
    except ValueError:
        links = {}
        socket_state = "Unavailable"
    try:
        for i in range(0, len(ids), 200):
            for line in run(
                "/bin/ps", "-ww", "-p", ",".join(map(str, ids[i : i + 200])), "-o", "pid=,command="
            ).splitlines():
                a = line.split(None, 1)
                if len(a) == 2 and a[0].isdigit() and int(a[0]) in d:
                    p = int(a[0])
                    labels[p] = task(d[p][10], a[1])
    except (OSError, ValueError, subprocess.TimeoutExpired):
        state += " · partial labels"
    sessions = {}
    for p, addr in links.items():
        if p not in meta:
            continue
        tok = identity(p)
        if tok and tok[:2] == [meta[p][1], "/usr/libexec/sshd-session"]:
            sessions[p] = addr
    # Process visibility is independent of network visibility. Without a socket
    # match, never assign a peer, change priority or authorize an action.
    verified = set(sessions)
    candidates = [p for p, (name, *_) in meta.items()
                  if p not in verified and name.rsplit("/", 1)[-1].split(":")[0] == "sshd-session"]
    for p in candidates[:128]:
        tok = identity(p)
        if tok and tok[:2] == [meta[p][1], "/usr/libexec/sshd-session"]:
            verified.add(p)
    if observation is not None:
        observation.update(roots=verified, inbound=inbound)
    descendants, _ = _descendants(d, meta, verified)
    rows = {}
    allow = {}
    totals = {}
    for p, r in d.items():
        chain = []
        x = p
        ssh = None
        while x in d and x > 1 and x not in chain and len(chain) < 48:
            chain.append(x)
            if x in sessions:
                ssh = x
                break
            x = d[x][2]
        name = r[10]
        label = labels.get(p, name)
        addr = sessions.get(ssh)
        cpu = r[12]
        if addr and p != ssh:
            v = totals.setdefault(addr, [0, 0, 0])
            v[0] += 1
            if cpu is not None:
                v[1] += cpu
                v[2] += 1
        if not addr and name not in ("git", "node") and (cpu or r[4] or 0) < 25:
            continue
        why = "No confirmed SSH parent" if not addr else "SSH protected"
        if socket_state != "Live":
            why = "SSH visibility unavailable"
        if addr and name == "git":
            why = "Protected · repository locks possible"
        if addr and label.startswith("Vitest"):
            why = "Protected · timed tests"
        if (
            addr
            and label == "Type check"
            and meta[ssh][0].endswith("@notty")
            and all(i in meta for i in chain)
        ):
            tok = identity(p)
            if (
                tok
                and tok[0] == meta[p][1]
                and tok[1].endswith("/bin/node")
                and tok[1].startswith(("/opt/homebrew/", "/usr/local/", os.path.expanduser("~/")))
            ):
                allow[p] = (ssh, tok[1])
                why = "Eligible for review"
        path = " → ".join(
            labels.get(i, d[i][10].split(":")[0]) + " " + str(i) for i in reversed(chain)
        )
        rows[p] = [r[0], label, addr or "Unconfirmed", cpu, path, why]
    return dict(
        state=state, rows=rows, totals=totals, allow=allow, socketState=socket_state,
        sshProtected=sorted(verified.union(descendants)),
        sessionProcesses=len(verified) if d else None,
        processCoverageLimited=len(verified - sessions.keys()) < len(candidates),
        sessions=len(sessions) if socket_state == "Live" else None,
        observedSessions=len(links) if socket_state == "Live" else None,
    )


def lineage(snapshot, meta, observation, sockets, trail):
    """Local display only. A server ancestor proves neither a peer nor a human."""
    uid = os.getuid()
    owners = dict.fromkeys(meta, uid)
    for pid, values in snapshot["visibility"].items():
        if values and str(values[0]).isdigit():
            owners[pid] = int(values[0])
    jobs = {r[1]: r for r in snapshot["jobs"]}
    roots = observation.get("roots", set())
    limited = (not snapshot["processScanValid"] or "roots" not in observation
               or snapshot["origin"].get("processCoverageLimited", True))
    inbound = {pid: set(ips) for pid, ips in observation.get("inbound", {}).items()}
    if (sockets and not sockets.get("partial")
            and 0 <= snapshot["ts"] - sockets["ts"] <= 15):
        for row in sockets["rows"]:
            pid = row["pid"]
            if (pid in roots and str(meta[pid][1]) == row["birth"]
                    and row["proto"] == "TCP" and row["state"] == "ESTABLISHED"
                    and row["port"] == 22):
                try:
                    addr = str(ipaddress.ip_address(row["peer"]))
                except ValueError:
                    continue
                inbound.setdefault(pid, set()).add(addr)

    # Secondary evidence is local display data. Never publish it in the origin
    # payload used by automatic scheduling or in history, even on a positive match.
    watched = {p: meta[p][1] for p in roots if p in jobs and p in meta and meta[p][1]
               and not inbound.get(p) and snapshot["processScanValid"]}
    age, extra = _observer.inspect(watched)
    matches = 0
    for pid, addresses in extra.items():
        token = identity(pid)
        if (len(addresses) == 1 and token and
                token[:2] == [watched[pid], "/usr/libexec/sshd-session"]):
            matches += 1
            if sockets is not None and not sockets.get("error") and not sockets.get("partial"):
                inbound.setdefault(pid, set()).update(addresses)
    evidence = dict(scope="Account SSH", sessions=matches or None,
                    age=round(age, 1) if matches else None,
                    state="Not needed" if not watched else "Observed" if matches else "Unconfirmed")
    links, incomplete = _descendants(jobs, meta, roots)
    limited |= incomplete
    rows = {}
    cpu = {}
    for pid, p in links.items():
        row = jobs[pid]
        peers_seen = inbound.get(p, ())
        rows[pid] = dict(session=p, uid=uid, birth=str(meta[pid][1]),
                         peer=next(iter(peers_seen)) if len(peers_seen) == 1 else None)
        if row[4] is None:
            limited = True
        else:
            cpu[row[0]] = cpu.get(row[0], 0) + row[4]

    # Match the group, CPU source, samples and denominator of Sustained demand.
    # Retain only group totals. A missed sample breaks attribution for this window.
    trail[-1] = (*trail[-1][:3], None if limited else cpu)
    winner = snapshot.get("trend", {}).get("cpu")
    average = None
    if winner and all(entry[3] is not None for entry in trail):
        average = round(sum(entry[3].get(winner[0], 0) for entry in trail) / len(trail), 1)
    return dict(rows=rows, owners=owners, limited=limited, trendCPU=average, sshObservation=evidence)


def finish(o, control, meta):
    ranks = {r[1]: r[3] for r in control["ranks"]}
    o.pop("sshProtected", None)
    allow = o.pop("allow", {})
    for p, row in o.get("rows", {}).items():
        if str(p) in control["active"]:
            tok = identity(p)
            row[-1] = (
                "Reduced · verified"
                if tok and tok[0] == meta[p][1] and tok[2] == 4
                else "Readback unavailable"
            )
        elif p in control["pins"]:
            row[-1] = "User protected"
        elif p in ranks:
            row[-1] = ranks[p] + " · " + control["reason"]
        elif p in allow and row[-1] == "Eligible for review":
            row[-1] = "Held · " + (
                control["reason"]
                if not control["enabled"] or control["reason"].startswith("Waiting")
                else "load, cooldown or safety guard"
            )
