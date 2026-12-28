"""Compare adjacent link and socket observations without equating their byte counts."""

import ipaddress
import re
import subprocess
import time


def links(clock):
    # Buffered observations must not inherit a contemporary interface reading.
    if not 0 <= time.monotonic() - clock < .5:
        return None
    from .macos import network

    try:
        counters = network(timeout=.4)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if not 0 <= time.monotonic() - clock < .5:
        return None
    return {k: v for k, v in counters.items() if re.fullmatch(r"en[0-9]+", k)} or None


def _nonloopback(key):
    for address in (key[4], key[6]):
        ip = ipaddress.ip_address(address)
        if ip.is_loopback or getattr(ip, "ipv4_mapped", None) and ip.ipv4_mapped.is_loopback:
            return False
    return True


def _delta(before, after):
    if not before or not after or before.keys() != after.keys():
        return None, None
    if any(after[k][d] < row[d] for k, row in before.items() for d in (0, 1)):
        return None, None
    return tuple(sum(after[k][d] - row[d] for k, row in before.items()) for d in (0, 1))


def compare(ts, seconds, collector, prior, links_now, old, current, incomplete):
    """An unmatched direction is evidence of different observations, never a threat."""
    out = dict(ts=ts, state="waiting", collector=collector, seconds=None,
               linkRx=None, linkTx=None, socketRx=None, socketTx=None,
               unmatchedRx=None, unmatchedTx=None, tcpSeen=None)
    if not 0 < seconds <= 18:
        return out
    incoming, outgoing = _delta(prior, links_now)
    rx = tx = tcp = 0
    partial = bool(incomplete)
    coarse = False
    for key, (r, w, *_) in current.items():
        if not _nonloopback(key):
            continue
        token = key[1]
        # Whole-host observations need no claim about who owned the socket.
        # Mark coarse identities and never use this comparison for enforcement.
        if not token or token.startswith("ps-"):
            coarse = True
        previous = old.get(key)
        if previous is None:
            tcp += int(key[2] == "TCP")
            continue
        if r < previous[0] or w < previous[1]:
            partial = True
            continue
        rx += r - previous[0]
        tx += w - previous[1]
    out.update(seconds=round(seconds, 3), linkRx=incoming, linkTx=outgoing,
               state="partial" if partial or coarse or incoming is None else "observing")
    if not partial:
        out.update(socketRx=rx, socketTx=tx, tcpSeen=tcp)
        if incoming is not None:
            out.update(unmatchedRx=incoming > 0 and not rx, unmatchedTx=outgoing > 0 and not tx)
    return out


def summary(db, now):
    """Return only the latest aggregate signal to authorized local readers."""
    row = db.execute("SELECT ts,state,rx,tx FROM coverage_latest WHERE slot=1").fetchone()
    if not row or not 0 <= now - row[0] < 18 or row[1] not in ("waiting", "observing", "partial"):
        return {"state": "unavailable"}
    return dict(ts=row[0], state=row[1], scope="sampled",
                unmatchedRx=None if row[2] is None else bool(row[2]),
                unmatchedTx=None if row[3] is None else bool(row[3]))
