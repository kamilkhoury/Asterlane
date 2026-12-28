"""Compare adjacent link and socket observations without equating their byte counts."""

import ipaddress
import time

from .link_counters import read_links


def links(clock, include_loopback=False):
    """Read current counters only for a fresh, non-replayed socket sample."""
    if not 0 <= time.monotonic() - clock < .5:
        return None
    try:
        data = read_links(include_loopback)
    except (OSError, ValueError, OverflowError):
        return None
    if not data or not 0 <= time.monotonic() - clock < .5:
        return None
    return data


def _nonloopback(key):
    for address in (key[4], key[6]):
        # nettop endpoints are already canonical numeric addresses.
        if ":" not in address:
            if address.startswith("127."):
                return False
            continue
        ip = ipaddress.ip_address(address)
        if ip.is_loopback or getattr(ip, "ipv4_mapped", None) and ip.ipv4_mapped.is_loopback:
            return False
    return True


def _delta(before, after):
    if not before or not after or before.keys() != after.keys():
        return None, None
    if any(getattr(before[k], "ifindex", None) != getattr(after[k], "ifindex", None) for k in before):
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
    if incoming is not None:
        out["interfaces"] = [dict(name=k,rx=links_now[k][0]-prior[k][0],
                                  tx=links_now[k][1]-prior[k][1]) for k in sorted(links_now)]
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
