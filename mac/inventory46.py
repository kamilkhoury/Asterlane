"""Bounded, local observations. Never launch a discovered executable."""

import os
import subprocess
import threading
import collections


class Inventory:
    def __init__(self):
        self.tracked = {}
        self.baseline = None
        self.first = {}
        self.recent = collections.deque(maxlen=40)
        self.signatures = {}
        self.busy = False
        self.files = {}
        self.next = 0

    def inspect(self, token, meta):
        pid, started = map(int, token.split("/"))
        if self.busy or pid not in meta or meta[pid][1] != started:
            return
        path = meta[pid][0]
        if not path.startswith("/") or path.startswith(("/Volumes/", "/Network/", "/net/")):
            return
        self.busy = True

        def check():
            try:
                identity = lambda: (lambda f: (f.st_dev, f.st_ino, f.st_mtime_ns, f.st_size))(
                    os.stat(path)
                )
                initial = identity()
                if os.path.realpath(path).startswith(("/Volumes/", "/Network/", "/net/")):
                    return
                r = subprocess.run(
                    ["/usr/bin/codesign", "--verify", "--strict", path],
                    capture_output=True,
                    timeout=10,
                )
                label = (
                    "Signature verified on disk"
                    if not r.returncode
                    else "Unsigned or verification failed"
                )
                if identity() == initial:
                    self.signatures[token] = (initial, label)
            except Exception:
                self.signatures[token] = (None, "Check unavailable")
            finally:
                self.busy = False

        threading.Thread(target=check, daemon=True).start()

    def update(self, jobs, meta, t):
        visible = {}
        paths = {}
        live = {}
        check = t >= self.next
        if check:
            self.next = t + 60
        for r in jobs:
            pid = r[1]
            if pid not in meta:
                continue
            path, start, _ = meta[pid]
            token = f"{pid}/{start}"
            if path not in paths:
                if len(self.first) < 4096:
                    self.first.setdefault(path, t)
                if (
                    check
                    and path.startswith(
                        (
                            "/Applications/",
                            "/Users/",
                            "/opt/",
                            "/private/tmp/",
                            "/private/var/folders/",
                            "/var/folders/",
                            "/tmp/",
                        )
                    )
                    and not path.startswith("/Users/Shared/Network/")
                ):
                    # One path stat per minute. Skip symlinks and dataless iCloud entries.
                    try:
                        f = os.lstat(path)
                        if not getattr(f, "st_flags", 0) & 0x40000000 and len(self.files) < 4096:
                            old = self.files.get(path)
                            state = (f.st_dev, f.st_ino, f.st_mtime_ns, f.st_size)
                            self.files[path] = (
                                state,
                                old is not None and (old[0] != state or old[1]),
                            )
                    except OSError:
                        pass
                paths[path] = self.files.get(path, (None, False))
            state, changed = paths[path]
            peak, count, base, last = self.tracked.get(token, (0, 0, r[6], False))
            cpu = r[12] if r[12] != None else 0
            spike = cpu >= 80
            live[token] = (max(peak, cpu), count + int(spike and not last), base, spike)
            growth = r[6] - base if base != None and r[6] != None else None
            flags = []
            if changed:
                flags.append("File changed")
            if (
                self.baseline is not None
                and path not in self.baseline
                and t - self.first.get(path, t) < 300
            ):
                flags.append("New path")
            if (
                path.startswith(
                    ("/tmp/", "/private/tmp/", "/private/var/folders/", "/var/folders/")
                )
                or "/Downloads/" in path
            ):
                flags.append("Temporary or download path")
            if live[token][1] >= 3:
                flags.append("Repeated CPU bursts")
            if growth and growth >= 512 * 2**20:
                flags.append("Growing memory")
            if spike and not last:
                self.recent.appendleft([t, r[10], pid, round(cpu, 1)])
            sig = self.signatures.get(token)
            visible[pid] = dict(
                path=path,
                peak=round(live[token][0], 1),
                bursts=live[token][1],
                growth=growth,
                flags=flags,
                signature=sig[1] if sig and (not state or sig[0] == state) else None,
            )
        if self.baseline is None:
            self.baseline = set(paths)
        self.tracked = live
        self.signatures = {k: v for k, v in list(self.signatures.items()) if k in live}
        return dict(rows=visible, recent=list(self.recent), busy=self.busy)
