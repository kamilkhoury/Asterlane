"""Short-lived local evidence only. Never feed the scheduler or peer preferences."""
import ipaddress
import os
import selectors
import subprocess
import threading
import time

from governor import identity
from ports125 import endpoint

MAX_ROOTS = 128
LIMIT = 128 * 1024
INTERVAL = 6
TTL = 10


def _read(roots):
    # A numeric local query restricted to known session processes and this account.
    args = ["/usr/sbin/lsof", "-nP", "-a", "-u", str(os.getuid()),
            "-p", ",".join(map(str, roots)), "-iTCP:22", "-sTCP:ESTABLISHED", "-F0pfnPT"]
    deadline = time.monotonic() + 1.5
    data = bytearray()
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc, \
            selectors.DefaultSelector() as poll:
        try:
            poll.register(proc.stdout, selectors.EVENT_READ)
            poll.register(proc.stderr, selectors.EVENT_READ)
            while len(data) <= LIMIT:
                left = deadline - time.monotonic()
                if left <= 0 or not (ready := poll.select(left)):
                    raise TimeoutError
                for key, _ in ready:
                    chunk = os.read(key.fd, 16384)
                    if not chunk:
                        poll.unregister(key.fd)
                    elif key.fileobj is proc.stderr:
                        raise ValueError("Partial inventory")
                    else:
                        data.extend(chunk)
                if not poll.get_map():
                    if proc.wait(timeout=0.25) or len(data) > LIMIT:
                        raise ValueError("Incomplete inventory")
                    return bytes(data)
            raise ValueError("Oversize inventory")
        finally:
            if proc.poll() is None:
                proc.kill()


def _parse(raw, roots):
    if not raw or len(raw) > LIMIT or not raw.endswith(b"\0\n"):
        raise ValueError("Incomplete socket records")
    peers = {}
    pid = None
    for record in raw[:-2].decode("ascii").split("\0\n"):
        if record.startswith("p"):
            pid = int(record[1:])
            if pid not in roots:
                raise ValueError("Unexpected owner")
            continue
        parts = record.split("\0")
        names = [f[1:] for f in parts if f.startswith("n")]
        if (pid is None or len(names) != 1 or "PTCP" not in parts or
                [f for f in parts if f.startswith("TST=")] != ["TST=ESTABLISHED"]):
            raise ValueError("Ambiguous socket")
        local, remote = names[0].split("->")
        host, port = endpoint(local)
        addr, _ = endpoint(remote)
        # The lsof port filter matches either endpoint, including forwarded traffic.
        if port != 22:
            continue
        if any(ipaddress.ip_address(v).is_unspecified or ipaddress.ip_address(v).is_multicast
               for v in (host, addr)):
            raise ValueError("Invalid endpoint")
        peers.setdefault(pid, set()).add(addr)
    return peers


class Observation:
    """One bounded worker. Reload only while verified sessions lack primary evidence."""

    def __init__(self):
        self.lock = threading.Lock()
        self.busy = False
        self.next = 0
        self.result = None

    def _collect(self, roots, start):
        result = None
        try:
            # PID reuse between sampling and dispatch must not redirect the query.
            live = {p: born for p, born in roots.items() if (token := identity(p))
                    and token[:2] == [born, "/usr/libexec/sshd-session"]}
            if live:
                result = (start, live, _parse(_read(live), live))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        finally:
            with self.lock:
                self.result = result
                self.busy = False

    def inspect(self, roots):
        now = time.monotonic()
        with self.lock:
            if not roots or len(roots) > MAX_ROOTS:
                self.result = None
                return None, {}
            if self.result and not 0 <= now - self.result[0] < TTL:
                self.result = None
            if now >= self.next and not self.busy:
                self.next = now + INTERVAL
                self.busy = True
                try:
                    threading.Thread(target=self._collect, args=(dict(roots), now), daemon=True).start()
                except RuntimeError:
                    self.busy = False
            if not self.result:
                return None, {}
            stamp, births, peers = self.result
            return now - stamp, {p: ips for p, ips in peers.items() if roots.get(p) == births[p]}
