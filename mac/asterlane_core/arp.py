"""IPv4 cache observations. A cache hit does not establish presence or ownership."""

import ipaddress
import re


def unicast(value):
    if not re.fullmatch(r"[0-9a-fA-F]{1,2}(:[0-9a-fA-F]{1,2}){5}", value):
        return None
    raw = bytes(int(part, 16) for part in value.split(":"))
    if any(raw) and not raw[0] & 1:
        return raw.hex(":")


def inventory(raw, stamp):
    """Return an aggregate for display and distinct candidates for local identity checks."""
    entries = {}
    malformed = False
    recognized = False
    for line in (raw or "").splitlines():
        if not line.strip():
            continue
        match = re.search(r"\(([0-9.]+)\) at (\S+) on ([A-Za-z0-9._-]+)(?:\s|$)", line)
        if not match:
            malformed = True
            continue
        addr, value, iface = match.groups()
        try:
            ip = ipaddress.IPv4Address(addr)
        except ValueError:
            malformed = True
            continue
        if ip.is_multicast or ip.is_unspecified or ip.is_loopback or value.lower() == "ff:ff:ff:ff:ff:ff":
            recognized = True
            continue
        mac = unicast(value)
        if mac or value == "(incomplete)":
            recognized = True
        # Preserve incomplete and conflicting observations to prevent a false unique match.
        entries.setdefault((addr, iface), set()).add(mac)
    count = sum(len(macs) == 1 and None not in macs for macs in entries.values())
    if not recognized:
        state, count = "Unavailable", None
        reason = "No IPv4 cache report" if not malformed and not entries else "Unreadable IPv4 cache report"
    elif malformed or count != len(entries):
        state, count = "Partial", count or None
        reason = "Unresolved or conflicting IPv4 entries"
    else:
        state, reason = "Observed", "Resolved IPv4 entries by address and interface"
    return dict(state=state, count=count, ts=stamp, reason=reason), entries


def by_address(raw):
    """Cross-interface conflicts remain ambiguous even when each interface is consistent."""
    result = {}
    for (ip, _), values in inventory(raw, 0)[1].items():
        result.setdefault(ip, set()).update(values)
    return result
