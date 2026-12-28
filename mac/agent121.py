"""Opt-in local reader for Asterlane's redacted events. No background installation."""

import argparse
import json
import os
import re
import select
import stat
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from asterlane_core.events import event
from asterlane_core.permissions import HOLD_KINDS, private_bytes, number
from stats121 import FIELDS, valid as metric

ROOT = Path.home() / "Library/Application Support/Asterlane"
MAXAGE = 45


def require(condition):
    if not condition:
        raise ValueError("Invalid local event data")


def read(path):
    obj = json.loads(private_bytes(path, 2**20))
    require(isinstance(obj, dict))
    return obj


def counter(n):
    return type(n) == int and 0 <= n < 2**63


def identifier(v):
    return isinstance(v, str) and re.fullmatch("[0-9a-f]{1,128}", v)


def stream_id(data):
    if "epoch" not in data:
        return None  # Earlier publishers carry a sequence only.
    value = data["epoch"]
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{32}", value))
    return value


def fresh(at, now):
    return number(at) and -2 <= now - at <= MAXAGE


def snapshot(root, now):
    s = read(root / "snapshot121.json")
    require(
        s.get("mode") in ("read", "guard") and fresh(s.get("at"), now) and counter(s.get("seq"))
    )
    require(isinstance(s.get("metrics"), dict) and isinstance(s.get("active"), list))
    metrics = {k: v for k, v in s["metrics"].items() if metric(k, v)}
    return dict(
        mode=s["mode"],
        at=s["at"],
        seq=s["seq"],
        epoch=stream_id(s),
        active=[event(x, False) for x in s["active"]],
        metrics=metrics,
    )


def active(s, e):
    return any(
        x["id"] == e["id"]
        and x["kind"] == e["kind"]
        and x["at"] == e["at"]
        and x["level"] == "red"
        and x["state"] in ("open", "changed")
        for x in s["active"]
    )


def hold(root, key, now):
    s = snapshot(root, now)
    require(
        identifier(key)
        and s["mode"] == "guard"
        and any(
            x["id"] == key
            and x["kind"] in HOLD_KINDS
            and x["level"] == "red"
            and x["state"] in ("open", "changed")
            for x in s["active"]
        )
    )
    with tempfile.NamedTemporaryFile(mode="w", dir=root, delete=False) as f:
        name = Path(f.name)
        try:
            json.dump(dict(id=key, at=int(now)), f)
            f.flush()
            os.fsync(f.fileno())
            os.link(name, root / "request121.json")
        finally:
            name.unlink(missing_ok=True)
    return dict(id=key, state="requested")


def output(obj):
    print(json.dumps(obj, allow_nan=False, separators=(",", ":")), flush=True)


def current(root, e, now, epoch):
    try:
        s = snapshot(root, now)
        return (
            fresh(e["at"], now)
            and (root / "events121.json").is_file()
            and s["epoch"] == epoch and active(s, e)
        )
    except (OSError, ValueError, TypeError, RecursionError):
        return False


def batch(root, since, now, emit=output, advisor=None):
    seq, _ = read_batch(root, since, now, emit, advisor)
    return seq


def read_batch(root, since, now, emit=output, advisor=None, epoch=None, *, observed=None):
    started = time.monotonic()

    def live(e):
        return current(root, e, now + time.monotonic() - started, s["epoch"])

    # Wait for the later side of an atomic pair instead of advancing over it.
    data = read(root / "events121.json")
    s = snapshot(root, now)
    require(counter(data.get("seq")) and isinstance(data.get("events"), list))
    require(stream_id(data) == s["epoch"])
    limit = min(s["seq"], data["seq"])
    if observed is not None and s["seq"] == data["seq"]:
        observed.append(s["at"])
    stream = s["epoch"] or "legacy"
    rows = [event(x) for x in data["events"]]
    require(all(x["seq"] <= data["seq"] for x in rows))
    if (epoch is not None and stream != epoch) or since > limit:
        # Split writes can temporarily put one head behind the reader.
        if data["seq"] != s["seq"]:
            return since, epoch
        reason = "epoch" if epoch is not None and stream != epoch else "rollback"
        emit(dict(state="resync", reason=reason, snapshot=s))
        return limit, stream
    for x in sorted(rows, key=lambda v: v["seq"]):
        n = x["seq"]
        if n <= since or n > limit:
            continue
        if n > since + 1:
            emit(dict(state="gap", first=since + 1, last=n - 1))
        if advisor is None:
            emit(x)
        elif (
            x["level"] == "red"
            and x["state"] in ("open", "changed")
            and fresh(x["at"], now)
            and active(s, x)
            and live(x)
        ):
            try:
                answer = advisor(dict(x, state="open"))
                result = {
                    k: answer[k]
                    for k in ("state", "advice", "reason")
                    if isinstance(answer.get(k), str)
                }
                if not result.get("state"):
                    raise ValueError
            except Exception:
                result = dict(state="unavailable", reason="Advice unavailable")
            if live(x):
                emit(dict(event=x, result=result))
        since = n
    if since < limit:
        emit(dict(state="gap", first=since + 1, last=limit))
        since = limit
    return since, stream


def publication(root):
    """Only cache the identity of the publisher's two private, atomic files."""
    stamps = []
    for filename in ("snapshot121.json", "events121.json"):
        info = (root / filename).lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and not info.st_mode & 0o077 and info.st_nlink == 1 and info.st_size <= 2**20)
        stamps.append((info.st_dev, info.st_ino, info.st_ctime_ns, info.st_mtime_ns, info.st_size))
    return tuple(stamps)


class Reader:
    """Coalesce unrelated directory writes. Never cache a decision or incident data."""

    def __init__(self):
        self.previous = None

    def poll(self, root, since, now, emit=output, advisor=None, epoch=None):
        stamp = publication(root)
        start = time.monotonic()
        if self.previous:
            last, cursor, at, wall, deadline = self.previous
            if (last == stamp and cursor == (since, epoch) and wall <= now
                    and fresh(at, now) and start < deadline):
                return cursor
        self.previous = None
        observed = []
        cursor = read_batch(root, since, now, emit, advisor, epoch, observed=observed)
        try:
            unchanged = stamp == publication(root)
        except (OSError, ValueError):
            # A mode change after emission must not roll back a delivered cursor.
            unchanged = False
        if observed and unchanged:
            self.previous = stamp, cursor, observed[0], now, start + 5
        return cursor


# Restrict evidence to the host totals already shared in a redacted snapshot.
EVIDENCE = {
    "cpu": ("cpu",), "gpu": ("gpu", "gpuMem"),
    "memory": ("wired", "compressed", "swap", "swapOut"),
    "disk": ("ssd", "read", "write"), "power": ("load", "input", "net"),
    "battery": ("level", "input", "net"), "network": ("physicalRx", "physicalTx"),
    "wait": ("wait", "liveRate"), "slow": ("liveRate",),
}


def evidence(root, key, now):
    """Return an active incident with related host measurements, never inferred causes."""
    require(identifier(key))
    before = publication(root)
    s = snapshot(root, now)
    records = read(root / "events121.json")
    require(stream_id(records) == s["epoch"] and counter(records.get("seq"))
            and records["seq"] == s["seq"] and isinstance(records.get("events"), list)
            and len(records["events"]) <= 128 and before == publication(root))
    rows = [event(r) for r in records["events"]]
    require(all(r["seq"] <= s["seq"] for r in rows))
    matches = [r for r in s["active"] if r["id"] == key]
    require(len(matches) == 1 and matches[0]["at"] <= s["at"])
    incident = matches[0]
    relevant = EVIDENCE.get(incident["kind"], ())
    values = {k: [s["metrics"][k], FIELDS[k][1]] for k in relevant if k in s["metrics"]}
    history = [r for r in rows if r["id"] == key]
    latest = max(history, key=lambda x: x["seq"], default=None)
    return dict(epoch=s["epoch"], seq=s["seq"], incident=incident, lastTransition=latest,
                snapshotAt=s["at"], snapshotAgeSeconds=max(0, round(now - s["at"], 2)),
                hostMetrics=values, missing=[k for k in relevant if k not in values],
                policyPublished=any(r["state"] == "held" for r in history) or None,
                jobDeferred=None)


def watch(root, since, advisor=None, epoch=None):
    q = None
    fd = None
    try:
        if hasattr(select, "kqueue"):
            try:
                fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                q = select.kqueue()
                q.control(
                    [
                        select.kevent(
                            fd,
                            filter=select.KQ_FILTER_VNODE,
                            flags=select.KQ_EV_ADD | select.KQ_EV_CLEAR,
                            fflags=select.KQ_NOTE_WRITE
                            | select.KQ_NOTE_RENAME
                            | select.KQ_NOTE_DELETE,
                        )
                    ],
                    0,
                    0,
                )
            except OSError:
                if q:
                    q.close()
                q = None
        available = None
        reader = Reader()
        while True:
            try:
                since, epoch = reader.poll(root, since, time.time(), advisor=advisor, epoch=epoch)
                available = True
            except BrokenPipeError:
                raise
            except (OSError, ValueError, TypeError, RecursionError):
                if available is not False:
                    print(
                        "Monitoring off, stale or unavailable. Waiting for a current stream.",
                        file=sys.stderr,
                        flush=True,
                    )
                available = False
            if q:
                if q.control(None, 1, 5):
                    time.sleep(0.1)
            else:
                time.sleep(2)
    finally:
        if q:
            q.close()
        if fd is not None:
            os.close(fd)


def main():
    p = argparse.ArgumentParser(
        description="For incident access, enable Read only or Guard in Local assistance."
    )
    modes = p.add_subparsers(dest="mode", required=True)
    for action in ("watch", "advise", "changes"):
        reader = modes.add_parser(action)
        reader.add_argument("--since", type=int, default=0)
        reader.add_argument("--epoch", help="Stream ID from the last snapshot")
    modes.add_parser("snapshot")
    modes.add_parser("hold").add_argument("id")
    modes.add_parser("evidence").add_argument("id")
    model = modes.add_parser("preflight", help="Inspect selected local model files without loading them")
    model.add_argument("path", type=Path)
    model.add_argument("--receipt", type=Path)
    model.add_argument("--components", type=Path)
    model.add_argument("--share", action="store_true", help="Share a path-free summary with the desktop")
    args = p.parse_args()
    if args.mode == "snapshot":
        output(snapshot(ROOT, time.time()))
        return
    if args.mode == "evidence":
        output(evidence(ROOT, args.id, time.time()))
        return
    if args.mode == "preflight":
        from asterlane_core import model_readiness

        try:
            report = model_readiness.inspect(args.path, args.receipt, args.components)
            if args.share:
                model_readiness.publish(ROOT, report)
        except (OSError, ValueError, TypeError, RecursionError, RuntimeError):
            sys.exit("Archive check failed. Check the model path, format, permissions and matching reports.")
        output(report)
        return
    if args.mode == "hold":
        output(hold(ROOT, args.id, time.time()))
        return
    if not counter(args.since):
        p.error("Expected a nonnegative sequence")
    if args.epoch is not None and not re.fullmatch("[0-9a-f]{32}", args.epoch):
        p.error("Expected the stream ID from a snapshot")
    if args.mode == "changes":
        from asterlane_core.history_read import changes

        snapshot(ROOT, time.time())
        result = changes(ROOT, args.since, args.epoch)
        snapshot(ROOT, time.time())
        output(result)
        return
    advisor = None
    if args.mode == "advise":
        from inference121 import advise

        advisor = advise
    watch(ROOT, args.since, advisor, args.epoch)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except BrokenPipeError:
        pass
    except FileExistsError:
        sys.exit("An earlier hold request is pending.")
    except (OSError, ValueError, TypeError, RecursionError):
        sys.exit("Unavailable. Check local permissions, files, reporting mode and freshness.")
