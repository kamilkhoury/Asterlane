"""Associate kernel TCP samples with recently mounted SMB endpoints on this Mac."""
import ipaddress
import json
from pathlib import PurePosixPath
import subprocess
import sys
import threading
import time


class SessionMap(dict):
    """Publish mount diagnostics atomically with the existing peer-to-mount map."""
    def __init__(self):
        super().__init__()
        self.details = {}


def sessions(raw):
    """Retain only direct volume names. A session can serve multiple mounts."""
    if len(raw) > 1024 * 1024:
        return {}
    mounts = json.loads(raw)
    if not isinstance(mounts, dict) or len(mounts) > 256:
        return {}
    matches = SessionMap()
    for path, info in mounts.items():
        mount = PurePosixPath(path)
        if mount.parent != PurePosixPath('/Volumes') or str(mount) != path:
            continue
        name = mount.name
        if not name.isprintable() or len(name) > 96 or name in {'.', '..'}:
            continue
        channels = info.get('multi_channel_status') if isinstance(info, dict) else None
        if not isinstance(channels, dict):
            continue
        active = 0
        complete = len(channels) <= 256
        for channel in channels.values():
            if not isinstance(channel, dict) or not isinstance(channel.get('state'), str):
                complete = False
                continue
            if channel['state'] != 'session active':
                continue
            if str(channel.get('port')) != '445':
                complete = False
                continue
            try:
                ip = ipaddress.ip_address(str(channel.get('server_inet')))
            except ValueError:
                complete = False
                continue
            # nettop drops scope IDs. Do not merge link-local peers across adapters.
            if ip.is_link_local or ip.is_unspecified or ip.is_multicast or ip.is_loopback:
                complete = False
                continue
            matches.setdefault(str(ip), set()).add(name)
            active += 1
        if active:
            # The session flag is independent of both channel count and adapter count.
            session = info.get('session_info')
            flag = session.get('mc_on') if isinstance(session, dict) else None
            negotiated = True if flag == 'yes' else False if flag == 'no' else None
            matches.details[name] = (active if complete else None, negotiated)
    for host in matches:
        matches[host] = sorted(matches[host])
    return matches


def collect():
    raw = subprocess.check_output(
        ['/usr/bin/smbutil', 'multichannel', '-a', '-f', 'json'],
        stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2,
    )
    return sessions(raw)


def candidate(pid, detail):
    return (pid == 0 and detail and detail.get('protocol') == 'TCP'
            and detail.get('remotePort') == 445)


class KernelFlow(list):
    """Keep the exact TCP/445 sample key through ranking, outside serialized rows."""
    __slots__ = ("key",)

    def __init__(self, row, key):
        super().__init__(row)
        self.key = key


def bandwidth_frame(traffic, frame, addresses, mapped_at):
    """Exclude on-link SMB from internet demand only. Preserve all interface counters."""
    sample, sessions = frame
    prefixes = getattr(addresses, "prefixes", None)
    if not traffic or not sample or not prefixes:
        return traffic
    observed, (stamp, interval, deltas) = sample
    now, wall = time.monotonic(), time.time()
    if stamp != traffic["ts"] or not 0 <= wall - stamp < 9 or not .05 <= interval <= 18:
        return traffic
    paths, _ = MountCache.resolve(observed, sessions, addresses, mapped_at, now, wall)
    if not paths:
        return traffic
    mounts = sessions[1]
    details = getattr(mounts, "details", {})

    def on_link(row):
        if not isinstance(row, KernelFlow):
            return False
        local, peer = row[3:5]
        via, network = addresses.get(local), prefixes.get(local)
        sockets, names = deltas.get(peer, {}), mounts.get(peer)
        if (not via or not via.startswith("en") or not network or not names
                or local not in observed[1].get(peer, ()) or sockets.get(row.key) is None):
            return False
        return (ipaddress.ip_address(peer) in network
                and all(paths.get(name) == {via} and details.get(name, (None,))[0] == len(sockets)
                        for name in names))

    rows = traffic.get("all91", ())
    other = [row for row in rows if not on_link(row)]
    return dict(traffic, all91=other) if len(other) != len(rows) else traffic


class MountCache:
    """One producer per traffic loop. Never delay the next sample on a sleeping NAS."""
    def __init__(self):
        self.request = None
        self.sample = None
        self.next_check = 0
        self.observed = (0, {})
        self.result = (0, {})

    def _refresh(self):
        try:
            data = collect()
        except (OSError, subprocess.SubprocessError, ValueError, RecursionError):
            data = {}
        self.result = (time.monotonic(), data)

    def paths(self, addresses, stamp):
        """Private mount-to-interface evidence, independent of displayed receiver ranks."""
        return self.resolve(self.observed, self.result, addresses, stamp, time.monotonic(), time.time())

    @staticmethod
    def resolve(observed, result, addresses, stamp, now, wall):
        seen, endpoints = observed
        at, mounts = result
        age = wall - stamp
        expires = min(seen + 9, at + 20, now + 25 - age)
        if not 0 <= age < 25 or not max(seen, at) <= now < expires:
            return {}, now
        paths = {}
        for peer, names in mounts.items():
            links = {addresses.get(ip) for ip in endpoints.get(peer, ())} or {None}
            for name in names:
                paths.setdefault(name, set()).update(links)
        return paths, expires

    def match(self, observations, sockets=None, observed=0, counters=None):
        if sys.platform != 'darwin':
            return {}
        peers = {row[4] for row, detail in observations if candidate(row[0], detail)}
        self.observed = observed, sockets or {}
        # Publish the deltas and their endpoints together, outside shared traffic reports.
        self.sample = (self.observed, counters) if counters else None
        if not peers and not sockets:
            return {}
        now = time.monotonic()
        if now >= self.next_check and not (self.request and self.request.is_alive()):
            self.next_check = now + 15
            self.request = threading.Thread(target=self._refresh, daemon=True)
            try:
                self.request.start()
            except RuntimeError:
                self.result = (0, {})
        at, mounts = self.result
        if not 0 <= now - at < 20:
            return {}
        return {ip: dict(names=mounts[ip][:8], count=len(mounts[ip]), age=int(now-at))
                for ip in peers if ip in mounts}
