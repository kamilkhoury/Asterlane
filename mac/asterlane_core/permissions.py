"""Application permission and response policy. No model or service imports."""

import json
import os
import stat

HOLD_KINDS = frozenset(("cpu", "memory", "thermal", "disk", "battery"))
HOLD_SECONDS = 60
FRESH_SECONDS = 15
POWER_SECONDS = 100


def number(value):
    return type(value) in (int, float) and -1e20 < value < 1e20


def private_bytes(path, limit, secret=False, *, consume=False):
    """Validate and read a single descriptor. Never follow a symlink or block on a FIFO."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & (0o077 if secret else 0o022)
            or info.st_size > limit
        ):
            raise ValueError("Unsafe local record")
        raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("Oversize local record")
        if consume:
            if not os.path.samestat(info, path.lstat()):
                raise ValueError("Replaced local record")
            path.unlink()
        return raw


def preferences(path, latest):
    """Restore only explicit choices. Never infer consent from the presence of a model."""
    try:
        cfg = json.loads(private_bytes(path, 4096, secret=True))
        if (
            isinstance(cfg, dict)
            and cfg.get("mode") in ("off", "guard", "read")
            and type(cfg.get("floor")) is int
            and 0 <= cfg["floor"] <= latest
            and all(type(cfg.get(k, False)) is bool for k in ("auto", "direct"))
        ):
            return cfg["mode"], cfg.get("direct", False), cfg.get("auto", False), cfg["floor"]
    except (ValueError, OSError, RecursionError):
        pass
    return "off", False, False, latest


def take_request(path, mode, stamp, now):
    """Discard private requests outside guard mode to prevent delayed activation."""
    try:
        req = json.loads(private_bytes(path, 511, secret=True, consume=True))
        if (
            mode == "guard"
            and isinstance(req, dict)
            and set(req) == {"id", "at"}
            and isinstance(req["id"], str)
            and 0 < len(req["id"]) <= 128
            and number(req["at"])
            and number(stamp)
            and 0 <= stamp - req["at"] <= FRESH_SECONDS
            and 0 <= now - req["at"] <= FRESH_SECONDS
        ):
            return req["id"]
    except (ValueError, OSError, RecursionError):
        pass
    return None


def eligible(sample, kind, now):
    """Policy for one bounded admission hold. Never stop in-flight work."""
    try:
        stamp = sample["ts"]
        if not number(stamp) or not 0 <= now - stamp <= FRESH_SECONDS:
            return False
        limits = sample["diagnosis"].get("limits") or {}
        if kind == "cpu":
            from intelligence import contention124

            limit = limits.get("cpu", 90)
            return (
                number(limit)
                and number(sample.get("cpu"))
                and 0 <= limit <= sample["cpu"] <= 100
                and contention124(sample, "cpu", True)
            )
        if kind == "memory":
            return sample.get("pressure") == "Critical"
        if kind == "thermal":
            return sample.get("thermal") in ("Serious", "Critical")
        if kind == "disk":
            total, free = sample["local"]
            gb = limits.get("diskGB")
            if gb is not None and (not number(gb) or gb < 0):
                return False
            return (
                number(total)
                and number(free)
                and total > 0
                and 0 <= free <= total
                and free < (gb * 1e9 if gb else max(5e9, min(50e9, 0.1 * total), 0.05 * total) / 2)
            )
        if kind == "battery":
            b = sample["power"]
            limit = limits.get("urgent", 10)
            return (
                number(b.get("stamp"))
                and 0 <= stamp - b["stamp"] <= POWER_SECONDS
                and number(b.get("level"))
                and number(limit)
                and 0 <= b["level"] <= limit <= 100
                and (b.get("ac") is False or (number(b.get("net")) and b["net"] < 0))
            )
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        pass
    return False
