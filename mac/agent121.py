"""Opt-in local reader for Asterlane's redacted events. No background installation."""

import argparse
import json
import os
import re
import select
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from asterlane_core.events import event
from asterlane_core.permissions import HOLD_KINDS, private_bytes, number
from stats121 import valid as metric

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


def read_batch(root, since, now, emit=output, advisor=None, epoch=None):
    started = time.monotonic()

    def live(e):
        return current(root, e, now + time.monotonic() - started, s["epoch"])

    # Wait for the later side of an atomic pair instead of advancing over it.
    data = read(root / "events121.json")
    s = snapshot(root, now)
    require(counter(data.get("seq")) and isinstance(data.get("events"), list))
    require(stream_id(data) == s["epoch"])
    limit = min(s["seq"], data["seq"])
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
        while True:
            try:
                since, epoch = read_batch(root, since, time.time(), advisor=advisor, epoch=epoch)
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
        description="In Asterlane, open Signals and enable local monitoring first."
    )
    modes = p.add_subparsers(dest="mode", required=True)
    for action in ("watch", "advise"):
        reader = modes.add_parser(action)
        reader.add_argument("--since", type=int, default=0)
        reader.add_argument("--epoch", help="Stream ID from the last snapshot")
    modes.add_parser("snapshot")
    modes.add_parser("hold").add_argument("id")
    args = p.parse_args()
    if args.mode == "snapshot":
        output(snapshot(ROOT, time.time()))
        return
    if args.mode == "hold":
        output(hold(ROOT, args.id, time.time()))
        return
    if not counter(args.since):
        p.error("Expected a nonnegative sequence")
    if args.epoch is not None and not re.fullmatch("[0-9a-f]{32}", args.epoch):
        p.error("Expected the stream ID from a snapshot")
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
        sys.exit("Unavailable. Check Signals, monitoring mode, freshness and active incident.")
