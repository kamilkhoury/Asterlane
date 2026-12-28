"""Local cooperative transfer scheduling. Never alters routes, sockets or other processes."""

import contextlib
import json
import os
import threading
import time
import tempfile
import statistics
import collections
import stat
from pathlib import Path

ROOT = Path.home() / "Library/Application Support/Asterlane"
POLICY = ROOT / "bandwidth107.json"


def atomic(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(data, f, allow_nan=False)
    os.replace(f.name, path)


def read(path):
    try:
        st = path.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_size > 16384:
            return {}
        data = json.loads(path.read_bytes())
        if isinstance(data, dict) and 0 <= time.time() - float(data["ts"]) < 15:
            return data
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        pass
    return {}


class Client:
    def __init__(self, kind):
        self.kind = kind
        self.lock = threading.Lock()
        self.bytes = 0
        self.errors = 0
        self.last = 0
        self.active = 0
        self.slow = 0
        self.stamp = 0
        self.policy = {}
        self.next = 0
        self.path = ROOT / ("flow107-%s-%s.json" % (os.getpid(), kind))

    def config(self):
        now = time.monotonic()
        if now - self.stamp >= 1:
            self.policy = read(POLICY)
            self.stamp = now
        return self.policy if self.policy.get("enabled") else {}

    def limit(self, original):
        n = self.config().get("streams" if self.kind in ("http", "glm", "deep") else "copies")
        return n if type(n) == int and 1 <= n <= 6 else original

    def report(self, force=False):
        now = time.monotonic()
        if not force and now - self.last < 1:
            return
        self.last = now
        try:
            atomic(
                self.path,
                dict(
                    kind=self.kind,
                    ts=time.time(),
                    active=self.active,
                    total=self.bytes,
                    slow=self.slow,
                    errors=self.errors,
                ),
            )
        except OSError:
            pass

    @contextlib.contextmanager
    def slot(self, default):
        # Hold permits only during transfers. A lower target never interrupts an open file.
        while True:
            with self.lock:
                if self.active < self.limit(default):
                    self.active += 1
                    self.report()
                    break
            time.sleep(0.35)
        try:
            yield
        except Exception:
            with self.lock:
                self.errors += 1
            raise
        finally:
            with self.lock:
                self.active -= 1
                self.report(self.active == 0 and self.kind != "migration")

    def account(self, n, elapsed=0):
        with self.lock:
            self.bytes += n
            if elapsed > 0.75 and n >= 524288:
                self.slow += 1
            self.report()
            rate = self.config().get("cap")
            if type(rate) != int or not 1000000 <= rate <= 1000000000:
                self.next = 0
                return
            now = time.monotonic()
            self.next = max(self.next, now - elapsed) + n / rate
            delay = min(2, max(0, self.next - now))
        if delay:
            time.sleep(delay)


class Manager:
    def __init__(self, root):
        self.root = root
        self.streams = 3
        self.samples = []
        self.last = {}
        self.recent = collections.deque(maxlen=5)
        self.trial = None
        self.until = 0
        self.cool = 0
        self.reason = "Measuring traffic"
        self.route = None
        self.lastView = {}
        self.window = 0
        self.peak = 0
        self.lastConsumers = set()
        self.history = collections.deque(maxlen=90)
        self.blocks = collections.deque(maxlen=5)
        self.lastSave = 0
        self.decision = ""
        self.prevCounters = {}
        self.level = "Balanced"
        self.userMode = "Auto"

    def set(self, t, n, why):
        self.reason = why
        if n != self.streams:
            self.recent.appendleft([t, self.streams, n, why])
        self.streams = n
        self.samples = []
        self.window = t

    def update(self, s, flows, enabled):
        t = s["ts"]
        mode = self.userMode
        if mode == "Observe":
            enabled = False
        if (
            t - self.lastView.get("ts", 0) < 2
            and mode == self.lastView.get("mode")
            and enabled == self.lastView.get("enabled")
        ):
            return self.lastView
        radio = s.get("radio") or {}
        route = radio.get("route")
        link = (s.get("links") or {}).get(route)
        speed = (radio.get("adapters") or {}).get(route, [None, None, None])[2]
        if route != self.route:
            self.route = route
            self.trial = None
            self.peak = 0
            self.cool = 0
            self.set(t, 3, "Route changed · measuring")
        linkOK = bool(link and 0 <= t - (radio.get("stamp") or 0) <= 120)
        rx, tx = link if linkOK else (None, None)
        fresh = bool(flows and 0 <= t - flows.get("ts", 0) < 18)
        names = {r[1]: str(r[0]).lower() for r in s.get("jobs", [])}
        ssh = 0
        outside = 0
        other = 0
        pools = []
        clients = {}
        managed = 0
        http = 0
        busy = 0
        httpPools = 0
        slow = False
        retry = False
        live = 0
        seen = {}
        for path in self.root.glob("flow107-*.json"):
            item = read(path)
            if not item:
                try:
                    if (
                        time.time() - path.lstat().st_mtime > 3600
                        and path.name[8:].split("-")[0].isdigit()
                        and path.name.split("-")[-1]
                        in ("deep.json", "glm.json", "http.json", "copy.json", "migration.json")
                        and not path.is_symlink()
                        and path.is_file()
                        and path.stat().st_uid == os.getuid()
                    ):
                        path.unlink()
                except OSError:
                    pass
                continue
            try:
                pid = int(path.name.split("-")[1])
                k = item["kind"]
                if (
                    pid not in names and not (pid == os.getpid() and k in ("copy", "http"))
                ) or k not in ("deep", "glm", "http", "copy", "migration"):
                    continue
                total, active, stall, errors = [
                    int(item[x]) for x in ("total", "active", "slow", "errors")
                ]
                if not 0 <= active <= 32 or min(total, stall, errors) < 0:
                    continue
                seen[path] = (t, total, stall, errors)
                at, n, a, b = self.last.get(path, (t, total, 0, 0))
                rate = max(0, (total - n) / max(1, t - at))
                slow |= stall > a
                retry |= errors > b
                pools.append([pid, k, active, round(rate), total, stall, errors])
                managed += rate
                clients[pid] = k
                if active or rate:
                    live += 1
                if k in ("deep", "glm", "http"):
                    http += rate
                    busy += active
                    httpPools += int(active > 0)
            except (KeyError, IndexError, TypeError, ValueError, OverflowError):
                continue
        self.last = seen
        if self.lastConsumers != set(clients):
            if self.trial:
                self.streams = max(1, self.streams - 1)
            self.samples = []
            self.trial = None
            self.lastConsumers = set(clients)
        if fresh:
            import ipaddress

            for pid, r, w, local, remote, proto in flows.get("all91", []):
                if names.get(pid, "").split("/")[-1].startswith(("sshd", "ssh", "sftp", "scp")):
                    ssh += r + w
                try:
                    external = ipaddress.ip_address(remote.split("%")[0]).is_global
                except ValueError:
                    continue
                if external:
                    outside += r
                    if pid not in clients:
                        other += r
        self.blocks.append((int(slow), http))
        # An isolated SMB stall shouldn't starve the Internet receiver.
        slow = sum(x for x, y in self.blocks) >= 3 or (slow and not http and busy > 0)
        self.peak = max(outside, self.peak * 0.998) if fresh else self.peak
        # Only the host runs Manager. Standalone Client workers read its policy.
        from asterlane_core.measurements import battery_level

        b = s.get("power") or {}
        level = battery_level(t, b)
        pressure = (
            s.get("pressure") == "Critical"
            or s.get("thermal") in ("Serious", "Critical")
            or (b.get("ac") is False and level is not None and level < 20)
        )
        saturated = linkOK and speed and max(rx, tx) > speed * 125000 * 0.94
        costs = s.get("costs94") or {}
        costly = any(
            isinstance(x, dict) and (x.get("constrained") or x.get("expensive"))
            for x in [costs.get("default")]
        )
        reason = (
            "Resource pressure"
            if pressure
            else "SSH traffic protected"
            if ssh > 32768
            else "Metered route"
            if costly
            else "Slow destination writes"
            if slow
            else "Transfer error"
            if retry
            else "Link near capacity"
            if saturated
            else "Other downloads active"
            if other > max(3000000, self.peak * 0.30)
            else ""
        )
        cap = 0
        if not enabled:
            self.trial = None
            self.until = 0
            self.set(t, 3, "Observe · no pacing")
        elif mode == "Conserve":
            self.trial = None
            self.set(t, 1, "User reserve" + (" · " + reason if reason else ""))
            self.until = t + 4
        elif (not fresh or not linkOK) and not pressure and ssh <= 32768:
            self.trial = None
            self.set(t, 2, "Limited telemetry · conservative admission")
        elif reason:
            self.trial = None
            self.until = t + 10
            self.cool = t + 12
            self.set(t, 1 if pressure or ssh > 32768 else 2, reason)
        elif t >= self.until:
            if self.streams < 3:
                self.set(t, self.streams + 1, "Headroom returned · restoring capacity")
                self.until = t + 8
            elif (
                httpPools == 1
                and busy == self.streams
                and (not self.trial or t - self.window <= 50)
            ):
                self.samples.append(http)
                if len(self.samples) >= 6:
                    observed = statistics.median(self.samples)
                    self.samples = []
                    if self.trial:
                        base = self.trial
                        self.trial = None
                        if observed < base * 1.05:
                            self.set(
                                t,
                                self.streams - 1,
                                f"No clear gain · reverted ({(observed / base - 1) * 100:+.1f}%)",
                            )
                            self.cool = t + 90
                        else:
                            self.set(
                                t,
                                self.streams,
                                f"Measured gain · retained ({(observed / base - 1) * 100:+.1f}%)",
                            )
                            self.cool = t + 20
                    elif observed > 0 and t >= self.cool and self.streams < 6:
                        self.trial = observed
                        self.set(t, self.streams + 1, "Testing one more stream")
                    else:
                        self.reason = "Steady · monitoring throughput"
            elif self.trial and t - self.window > 50:
                self.trial = None
                self.set(t, self.streams - 1, "Insufficient samples · reverted")
                self.cool = t + 40
            elif not busy:
                self.samples = []
                self.reason = "Ready · no controlled HTTP streams"
        if not busy and not self.trial and self.streams > 3 and t - self.window > 50:
            self.set(t, 3, "Idle · baseline restored")
        if enabled and t < self.until and self.streams == 1:
            cap = max(1000000, int(max(4000000, self.peak * 0.5) / max(1, live)))
        if enabled and mode == "Conserve":
            cap = min(cap or 8000000, 8000000)
        if mode == "Observe":
            cap = 0
        self.history.append([t, round(http), rx, tx, ssh if fresh else None, busy, self.streams])
        usable = [r for r in self.history if r[5] > 0]
        avg = round(sum(r[1] for r in usable) / len(usable)) if usable else None
        peak = max((r[1] for r in usable), default=None)
        p = dict(
            ts=t,
            enabled=bool(enabled),
            streams=self.streams,
            copies=min(6, 2 * self.streams),
            cap=cap,
            reason=self.reason,
            events=list(self.recent),
            managed=round(managed),
            active=busy,
        )
        atomic(self.root / POLICY.name, p)
        if t - self.lastSave >= 6 or self.decision != self.reason:
            try:
                f = self.root / "bandwidth-history110.jsonl"
                if not f.is_symlink() and f.is_file() and f.stat().st_size > 4194304:
                    os.replace(f, f.with_suffix(".previous"))
                fd = os.open(
                    f, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600
                )
                with os.fdopen(fd, "a") as log:
                    info = os.fstat(fd)
                    if (
                        not stat.S_ISREG(info.st_mode)
                        or info.st_uid != os.getuid()
                        or info.st_nlink != 1
                    ):
                        raise OSError("Untrusted bandwidth history")
                    print(
                        json.dumps(
                            [t, route, rx, tx, round(http), busy, self.streams, self.reason]
                        ),
                        file=log,
                    )
                self.lastSave = t
                self.decision = self.reason
            except OSError:
                pass
        self.lastView = dict(
            **p,
            history=list(self.history),
            avg=avg,
            peak=peak,
            groups=pools[:24],
            mode=mode,
            route=route,
            rx=rx,
            tx=tx,
            speed=speed if linkOK else None,
            external=outside if fresh else None,
            ssh=ssh if fresh else None,
            clients=live,
        )
        return self.lastView
