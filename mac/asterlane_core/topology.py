"""Short-lived evidence from the private, signature-checked session pipe."""
import time

_snapshot = None


def validate(value, now):
    if type(value) is not dict or value.get("authorized") is not True:
        return None
    clean = {"authorized": True}
    stamp = value.get("ts")
    if type(stamp) in (int, float) and 0 <= now - stamp < 5:
        clean["ts"] = stamp
        for key, limit in (("tcp", 131072), ("arp", 98304)):
            text = value.get(key)
            if (type(text) is str and len(text) <= limit and text.isascii()
                    and all(row.isprintable() for row in text.split("\n"))):
                clean[key] = text
    return clean


def replace(sample):
    global _snapshot
    _snapshot = sample


def authorized():
    return (_snapshot or {}).get("authorized") is True


def _report(key, read, ttl):
    sample = _snapshot
    if sample and sample.get("authorized") and key in sample:
        if 0 <= time.time() - sample.get("ts", 0) < ttl and sample[key]:
            return sample[key]
    return read()


def arp_output(read):
    return _report("arp", read, 5)


def tcp_output(read):
    # Display only. A cached TCP sample cannot authorize a priority or idle action.
    return _report("tcp", read, 4)

