"""Opt-in, account-local socket metadata. No probes, DNS lookup or history."""

import os
import ipaddress
import re
import socket
import time
import threading
import subprocess
import selectors


def read():
    args = ["/usr/sbin/lsof", "-nP", "-a", "-u", str(os.getuid()), "-iTCP", "-iUDP", "-F0pcfnPT"]
    data = bytearray()
    end = time.monotonic() + 4
    with (
        subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p,
        selectors.DefaultSelector() as events,
    ):
        try:
            events.register(p.stdout, selectors.EVENT_READ)
            while len(data) < 2097152:
                if time.monotonic() >= end or not events.select(end - time.monotonic()):
                    raise TimeoutError
                buf = os.read(p.stdout.fileno(), 65536)
                if not buf:
                    return bytes(data), p.wait(timeout=0.5) != 0
                data.extend(buf)
            return bytes(data[: data.rfind(b"\n") + 1]), True
        finally:
            if p.poll() is None:
                p.kill()


def endpoint(s):
    addr, port = s.rsplit(":", 1)
    if addr != "*":
        addr = str(ipaddress.ip_address(addr.strip("[]")))
    if not port.isdecimal() or not 0 < int(port) <= 65535:
        raise ValueError()
    return addr, int(port)


def collect(usage):
    # Compare process start times before and after observation.
    import ctypes as C

    lib = C.CDLL("/usr/lib/libproc.dylib")
    ids = (C.c_int * 16384)()
    n = lib.proc_listallpids(ids, C.sizeof(ids))
    start = {pid: u[0] for pid in ids[: max(0, n)] if pid > 0 and (u := usage(pid))}
    data, partial = read()
    rows = []
    owner = None
    skipped = 0
    for record in data.split(b"\0\n"):
        if not record:
            continue
        parts = record.decode(errors="replace").split("\0")
        fields = {f[0]: f[1:] for f in parts if f}
        if "p" in fields:
            owner = None
            if not fields["p"].isdigit():
                partial = True
                continue
            pid = int(fields["p"])
            u = usage(pid)
            if u and u[0] and start.get(pid) == u[0]:
                owner = (pid, str(u[0]), fields.get("c", "").split("/")[-1][:80])
            continue
        if fields.get("P") not in ("TCP", "UDP"):
            continue
        if fields.get("n", "").endswith(":*"):
            continue
        if not owner:
            skipped += 1
            continue
        try:
            pid, birth, name = owner
            proto = fields["P"]
            fd = int(fields["f"])
            local, _, remote = fields["n"].partition("->")
            addr, port = endpoint(local)
            peer, dst = endpoint(remote) if remote else ("", None)
            state = next(
                (f[4:] for f in parts if f.startswith("TST=")),
                ("CONNECTED" if peer else "BOUND") if proto == "UDP" else "UNKNOWN",
            )
            if not re.fullmatch("[A-Z_0-9]{1,24}", state):
                raise ValueError()
            try:
                service = socket.getservbyport(dst or port, proto.lower())
            except OSError:
                service = ""
            rows.append(
                dict(
                    pid=pid,
                    birth=birth,
                    name=name,
                    proto=proto,
                    local=addr,
                    port=port,
                    peer=peer,
                    remote=dst,
                    state=state,
                    fd=fd,
                    service=service[:40],
                )
            )
        except (KeyError, ValueError, OverflowError):
            skipped += 1
    rows.sort(
        key=lambda r: (r["state"] != "LISTEN", r["state"] != "BOUND", r["pid"], r["port"], r["fd"])
    )
    return dict(
        ts=int(time.time()),
        rows=rows[:2048],
        partial=partial or bool(skipped) or len(rows) > 2048,
        omitted=skipped + max(0, len(rows) - 2048),
    )


class Monitor:
    def __init__(self, stop, usage):
        self.stop = stop
        self.usage = usage
        self.lock = threading.Lock()
        self.until = 0
        self.next = 0
        self.result = None
        self.busy = False
        self.epoch = 0

    def request(self, enabled):
        with self.lock:
            if not enabled:
                self.epoch += 1
                self.until = 0
                self.result = None
                return
            now = time.monotonic()
            self.until = now + 13
            if self.busy or now < self.next:
                return
            self.busy = True
            self.next = now + 5
            threading.Thread(target=self.run, args=(self.epoch,), daemon=True).start()

    def run(self, epoch):
        try:
            r = collect(self.usage)
        except Exception:
            r = dict(ts=int(time.time()), rows=[], error=True, partial=True)
        with self.lock:
            self.busy = False
            if self.epoch == epoch and not self.stop.is_set() and self.until > time.monotonic():
                self.result = r

    def view(self, t, meta):
        with self.lock:
            if self.until <= time.monotonic():
                self.result = None
            r = self.result
        if not r or not 0 <= t - r["ts"] <= 15:
            return None
        rows = [
            row
            for row in r["rows"]
            if row["pid"] in meta and row["birth"] == str(meta[row["pid"]][1])
        ]
        delta = len(r["rows"]) - len(rows)
        return dict(
            r, rows=rows, partial=r["partial"] or bool(delta), omitted=r.get("omitted", 0) + delta
        )
