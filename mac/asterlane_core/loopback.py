"""Join reciprocal local TCP observations for display in the opt-in socket view."""

from ipaddress import ip_address
from os.path import basename

from governor import identity


def _port(value):
    return type(value) is int and 0 < value <= 65535


def _endpoint(host, port):
    if not (_port(port) and isinstance(host, str) and 0 < len(host) <= 39 and "%" not in host):
        return None
    try:
        ip = ip_address(host)
    except ValueError:
        return None
    return (ip, port) if ip.is_loopback else None


def pairs(view, meta, now):
    """Yield client PID, listening PID and service port only for a unique local listener."""
    if not isinstance(view, dict) or view.get("error"):
        return
    rows, ts = view.get("rows"), view.get("ts")
    if not isinstance(rows, list) or len(rows) > 2048 or type(ts) not in (float, int) or not 0 <= now-ts <= 15:
        return
    owners = {}
    listeners = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("proto") != "TCP":
            continue
        pid, port = row.get("pid"), row.get("port")
        if type(pid) is not int or pid <= 1 or pid not in meta or not _port(port):
            continue
        if not meta[pid][1] or str(meta[pid][1]) != row.get("birth"):
            continue
        local = row.get("local")
        if row.get("state") == "LISTEN":
            if local in ("*", "0.0.0.0", "::") or _endpoint(local, port):
                listeners.add((pid, port))
            continue
        if row.get("state") != "ESTABLISHED":
            continue
        a = _endpoint(local, port)
        b = _endpoint(row.get("peer"), row.get("remote"))
        if a and b and a != b and a[0].version == b[0].version:
            owners.setdefault((a, b), set()).add(pid)
    for (a, b), left in owners.items():
        right = owners.get((b, a))
        if len(left) != 1 or not right or len(right) != 1:
            continue
        client, server = next(iter(left)), next(iter(right))
        if client != server and (server, b[1]) in listeners and (client, a[1]) not in listeners:
            yield client, server, b[1]


def forwards(view, meta, now, lineage):
    """SSH-launched clients of a local SSH forward. No guest or workload ownership claim."""
    if not lineage:
        return []
    links = sorted(set(pairs(view, meta, now)))
    checked = {}

    def executable(pid):
        if pid not in checked and len(checked) < 16:
            token = identity(pid)
            checked[pid] = token[1] if token and token[0] == meta[pid][1] else ""
        return checked.get(pid, "")

    results = []
    bridges = {}
    for client, ssh, port in links:
        row = lineage.get(client)
        if not row or row.get("birth") != str(meta[client][1]):
            continue
        session = row.get("session")
        if type(session) is not int or session not in meta or not meta[session][1]:
            continue
        if executable(ssh) != "/usr/bin/ssh":
            continue
        if ssh not in bridges:
            targets = {peer for src, peer, _ in links if src == ssh}
            # Ambiguous or unverified next hops stay unattributed.
            peer = next(iter(targets)) if len(targets) == 1 else None
            bridges[ssh] = peer if peer and basename(executable(peer)) == "limactl" else None
        results.append(dict(client=client, session=session, ssh=ssh, port=port, lima=bridges[ssh]))
        if len(results) == 16:
            break
    return results
