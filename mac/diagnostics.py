"""Local GPU measurements, bounded stack sampling and cooperative lock-cycle prevention."""

import collections
import threading
import time
import re
import subprocess
import tempfile
from pathlib import Path


class CyclePrevented(RuntimeError):
    pass


class GuardedLock:
    # All ownership transitions are serialized. No thread is interrupted while holding a lock.
    gate = threading.Condition()
    waiting = {}
    prevented = collections.deque(maxlen=12)

    def __init__(self, name):
        self.name = name
        self.owner = None
        self.depth = 0

    def _is_owned(self):
        return self.owner == threading.get_ident()

    def acquire(self, blocking=True, timeout=-1):
        me = threading.get_ident()
        deadline = time.monotonic() + timeout
        with self.gate:
            try:
                while self.owner not in (me, None):
                    if not blocking:
                        return False
                    self.waiting[me] = (self, time.monotonic())
                    path = [self.name]
                    other = self.owner
                    while other in self.waiting and other != me:
                        nxt = self.waiting[other][0]
                        path.append(nxt.name)
                        other = nxt.owner
                    if other == me:
                        self.prevented.append([int(time.time()), path])
                        raise CyclePrevented("Circular wait prevented · " + " → ".join(path))
                    left = deadline - time.monotonic() if timeout >= 0 else None
                    if left is not None and left <= 0:
                        return False
                    self.gate.wait(left)
                self.owner = me
                self.depth += 1
                return True
            finally:
                self.waiting.pop(me, None)

    def release(self):
        with self.gate:
            if not self._is_owned():
                raise RuntimeError("Wrong lock owner")
            self.depth -= 1
            if not self.depth:
                self.owner = None
                self.gate.notify_all()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *a):
        self.release()

    @classmethod
    def report(cls):
        with cls.gate:
            return dict(
                prevented=list(cls.prevented),
                waiting=[
                    [lock.name, round(time.monotonic() - stamp, 2)]
                    for lock, stamp in cls.waiting.values()
                ],
            )


class GPUTracker:
    def __init__(self):
        self.prev = {}
        self.time = None
        self.busySince = None
        self.until = 0
        self.device = None

    def sample(self, util, meta, automatic, rows=None, t=None, *, device=None):
        # Device utilization and client counters must originate in the same registry tree.
        if not rows or type(device) is not int or device <= 0 or t is None:
            self.__init__()
            return dict(scores={}, interval=None, available=False, device=None,
                        heavy=0, limited=False, watching=False)
        dt = t - self.time if self.time is not None and self.device == device else 0
        self.device = device
        if not 0 < dt <= 12:
            self.prev.clear()
            self.busySince = None
            self.until = 0
            dt = 0
        latest = {}
        totals = collections.defaultdict(int)
        apis = collections.defaultdict(set)
        for client in rows:
            p = re.match(r"pid (\d+),", str(client.get("IOUserClientCreator", "")))
            if not p or "IORegistryEntryID" not in client:
                continue
            pid = int(p[1])
            for i, item in enumerate(client.get("AppUsage") or []):
                v = item.get("accumulatedGPUTime")
                api = str(item.get("API", "unknown"))
                if type(v) != int or v < 0:
                    continue
                key = (client["IORegistryEntryID"], pid, meta.get(pid, [None, None])[1], api, i)
                latest[key] = v
                old = self.prev.get(key)
                if old is None or v < old:
                    continue
                totals[pid] += v - old
                if v > old:
                    apis[pid].add(api)
        self.prev = latest
        self.time = t
        scores = {
            str(pid): [round(n / 1e6 / dt, 2), sorted(apis[pid])] for pid, n in totals.items()
        }
        count = sum(x[0] >= 30 for x in scores.values())
        multi = type(util) in (float, int) and 92 <= util <= 100 and count >= 2
        if multi:
            if self.busySince == None:
                self.busySince = t
            if t - self.busySince >= 10 and automatic:
                self.until = t + 12
        else:
            self.busySince = None
        if not automatic or not scores:
            self.until = 0
        return dict(
            scores=scores,
            device=device,
            interval=round(dt, 2) if dt else None,
            available=bool(latest),
            heavy=count,
            limited=bool(t < self.until),
            watching=multi,
        )


def classify(text):
    # Retain no raw paths, arguments, stack contents or addresses.
    graph = text.partition("Call graph:")[2].split("Total number in stack")[0]
    threads = re.split(r"(?m)^\s*(?=\d+\s+Thread_[A-Fa-f0-9]+\b)", graph)
    threads = [x for x in threads if re.match(r"\d+\s+Thread_", x)]
    out = []
    for section in threads:
        line = section.splitlines()[0]
        n = int(line.split()[0])
        for kind, pattern in [
            (
                "mutex",
                r"__psynch_mutexwait|__ulock_wait\w*|__psynch_rw_\w+|_pthread_mutex_firstfit_lock_wait|os_unfair_lock_lock_slow",
            ),
            ("queue", r"_dispatch_sync_f_slow|__DISPATCH_WAIT_FOR_QUEUE__"),
            ("condition", r"__psynch_cvwait|semaphore_wait_trap|semaphore_timedwait_trap"),
            ("sleep", r"nanosleep|__semwait_signal"),
            ("event loop", r"mach_msg2_trap|kevent64|kevent|poll|__select"),
        ]:
            match = re.search(r"(?m)^[^\n\d]*(\d+)\s+(" + pattern + r")\b", section)
            if match and int(match[1]) >= 0.8 * n:
                out.append(("com.apple.main-thread" in line, kind, match[2]))
                break
    return dict(
        threads=len(threads),
        waits=len(out),
        main=next((sig for main, kind, sig in out if main and kind in ("mutex", "queue")), None),
        types=dict(collections.Counter(kind for _, kind, _ in out)),
    )


class WaitStudy:
    def __init__(self):
        self.state = {}
        self.thread = None

    def begin(self, token):
        if self.thread and self.thread.is_alive():
            return
        self.state = {"token": token, "message": "Sampling two one-second windows…"}
        self.thread = threading.Thread(target=self.run, args=(token,), daemon=True)
        self.thread.start()

    def run(self, token):
        from governor import identity

        try:
            pid, born = map(int, token.split("/"))
            start = identity(pid)
            if not start or start[0] != born:
                raise ValueError()
            data = []
            for i in range(2):
                if i:
                    time.sleep(2)
                if (identity(pid) or [])[:2] != start[:2]:
                    raise ValueError()
                with tempfile.TemporaryDirectory(prefix="asterlane-study-") as d:
                    path = Path(d) / "snapshot"
                    subprocess.run(
                        ["/usr/bin/sample", str(pid), "1", "20", "-file", str(path)],
                        check=True,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=11,
                    )
                    if path.stat().st_size > 24 * 1024**2:
                        raise ValueError()
                    data.append(classify(path.read_text(errors="replace")))
                if (identity(pid) or [])[:2] != start[:2] or not data[-1]["threads"]:
                    raise ValueError()
            signal = data[0]["main"] and data[0]["main"] == data[1]["main"]
            message = (
                "Repeated main-thread synchronization wait. A deadlock is unconfirmed. Check dependencies and unsaved work."
                if signal
                else "No repeated main-thread lock wait identified. This does not rule out a hang."
            )
            self.state = dict(token=token, message=message, samples=data, ts=int(time.time()))
        except Exception:
            self.state = dict(
                token=token,
                message="Study unavailable. The process changed, denied sampling or returned no readable stack.",
                ts=int(time.time()),
            )
