"""Optional interval estimates. Never use these to compose a total or gate work."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import threading
import time
from xml.parsers.expat import ExpatError

_DEVICES = ("cpu", "gpu", "ane")
_UNITS = {"J": 1, "mJ": 1e3, "uJ": 1e6, "µJ": 1e6, "nJ": 1e9}
_MAX_BYTES = 256 * 1024


def _valid(value, maximum):
    return type(value) in (float, int) and 0 <= value <= maximum


def _view(state, source="IOReport"):
    return dict(source=source, state=state, at=None, seconds=None, cpu=None, gpu=None,
                ane=None, reason={k: "missing" for k in _DEVICES})


def _put(row, key, watts):
    if _valid(watts, 500):
        row[key] = round(watts, 6)
        row["reason"][key] = "estimated"
        row["state"] = "live"
    else:
        row["reason"][key] = "invalid"


def _estimate(row, key, before, after, elapsed):
    if key not in before or key not in after:
        return
    row["reason"][key] = "invalid"
    old, new = before[key], after[key]
    if not all(isinstance(v, list) and len(v) == 2 and type(v[0]) is int
               and 0 <= v[0] < 2**63 and isinstance(v[1], str) for v in (old, new)):
        return
    if old[1] != new[1] or old[1] not in _UNITS or new[0] < old[0]:
        return
    if old[0] == new[0]:
        row["reason"][key] = "stationary"
        return
    _put(row, key, (new[0] - old[0]) / _UNITS[old[1]] / elapsed)


def _window(previous, current):
    start, tick, before = previous
    end, stop, after = current
    elapsed = stop - tick
    if not 1 <= elapsed <= 8 or abs(end - start - elapsed) > .5:
        return _view("stale")
    row = _view("unavailable")
    row.update(at=end, seconds=elapsed)
    for key in _DEVICES:
        _estimate(row, key, before, after, elapsed)
    return row


class _Reader:
    """One worker per monitor. Keep only the current and previous observation."""

    def __init__(self):
        self.child = self.previous = self.latest = None
        self.retry = self.failures = self.last = 0
        self.buffer = b""

    def _close(self):
        if self.child:
            self.child.stdin.close()
            self.child.stdout.close()
            try:
                self.child.wait(timeout=.05)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.poll()
        self.child = self.previous = self.latest = None
        self.buffer = b""

    def _drain(self, now, tick):
        proc = self.child
        if proc.poll() is not None:
            raise OSError("Reader exited")
        os.write(proc.stdin.fileno(), b".")
        try:
            packet = os.read(proc.stdout.fileno(), 4096)
        except BlockingIOError:
            packet = None
        if packet == b"" or tick - self.last > 15:
            raise OSError("Reader unavailable")
        if packet:
            self.buffer += packet
            if len(self.buffer) > 4096:
                raise ValueError("Oversized reading")
            while b"\n" in self.buffer:
                line, self.buffer = self.buffer.split(b"\n", 1)
                at, stamp, counters = json.loads(line)
                if not (_valid(at, now + .5) and _valid(stamp, tick + .5)
                        and isinstance(counters, dict)):
                    raise ValueError("Invalid reading")
                reading = at, stamp, counters
                if self.previous:
                    self.latest = _window(self.previous, reading)
                    self.failures = 0
                self.previous, self.last = reading, stamp

    def read(self, enabled, changed_at):
        if not enabled:
            self._close()
            self.retry = self.failures = 0
            return _view("disabled")
        if sys.platform != "darwin" or os.geteuid() == 0 or os.uname().machine != "arm64":
            return _view("unsupported")
        tick, now = time.monotonic(), time.time()
        if tick < self.retry or self.failures >= 3:
            return _view("unavailable")
        try:
            if self.child is None:
                self.child = subprocess.Popen(
                    [sys.executable, "-IBS", str(Path(__file__).with_name("domains_worker.py")),
                     str(os.getpid())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, bufsize=0)
                self.last = tick
                for pipe in (self.child.stdout, self.child.stdin):
                    os.set_blocking(pipe.fileno(), False)
            self._drain(time.time(), time.monotonic())
        except (ValueError, OSError, TypeError, RecursionError, subprocess.SubprocessError):
            self._close()
            self.failures += 1
            self.retry = tick + 30 * self.failures
            return _view("unavailable")
        if self.latest is None:
            return _view("warming")
        row = self.latest
        if row["at"] is None or not (-.5 <= now - row["at"] <= 10 and -.5 <= tick - self.last <= 10):
            return _view("stale")
        if changed_at is not None and (not _valid(changed_at, now + 1)
                                       or row["at"] - row["seconds"] < changed_at):
            return _view("warming")
        return {**row, "reason": row["reason"].copy()}


_reader = _Reader()
_lock = threading.Lock()


def read(enabled=True, changed_at=None):
    with _lock:
        return _reader.read(enabled is True, changed_at)


class _Unique(dict):
    def __setitem__(self, key, value):
        if key in self:
            raise ValueError("Repeated plist key")
        super().__setitem__(key, value)


def parse_powermetrics(raw):
    """Parse one user-requested Apple sample. Return no process or host identifiers."""
    empty = _view("unavailable", "powermetrics")
    if not isinstance(raw, bytes) or len(raw) > _MAX_BYTES:
        return empty
    data = raw.strip().removesuffix(b"\0").strip()
    if (not data.startswith((b"<?xml", b"<plist")) or b"\0" in data
            or data.count(b"<plist") != 1):
        return empty
    try:
        report = plistlib.loads(data, fmt=plistlib.FMT_XML, dict_type=_Unique)
    except (ValueError, TypeError, ExpatError, plistlib.InvalidFileException,
            RecursionError, OverflowError, IndexError, AttributeError):
        return empty
    if not isinstance(report, dict) or report.get("invalid"):
        return empty
    duration, device = report.get("elapsed_ns"), report.get("processor")
    if (not _valid(duration, 8e9) or duration < 5e8
            or not isinstance(device, dict) or device.get("invalid")):
        return empty
    seconds = duration / 1e9
    result = _view("unavailable", "powermetrics")
    for key in _DEVICES:
        # Apple reports average mW and, on some models, interval mJ.
        if key + "_power" not in device:
            continue
        mw = device[key + "_power"]
        if not _valid(mw, 500000):
            return empty
        if key + "_energy" in device:
            mj = device[key + "_energy"]
            if not _valid(mj, 4e6) or abs(mj - mw * seconds) > max(2, .05 * mj):
                return empty
        _put(result, key, mw / 1000)
    if result["state"] != "live":
        return empty
    if "combined_power" in device and all(result[k] is not None for k in _DEVICES):
        total = device["combined_power"]
        if (not _valid(total, 500000)
                or abs(total - 1000 * sum(result[k] for k in _DEVICES)) > max(2, .02 * total)):
            return empty
    result.update(at=time.time(), seconds=seconds)
    return result


if __name__ == "__main__" and sys.argv[1:] == ["--parse"]:
    print(json.dumps(parse_powermetrics(sys.stdin.buffer.read(_MAX_BYTES + 1)), allow_nan=False))
