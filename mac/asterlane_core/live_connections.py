"""Passive socket byte directions. Never infer the initiator or file contents."""

from .connection_history import observations


def empty(state):
    return dict(state=state, ts=None, seconds=None, receiving=None, sending=None, both=None,
                active=None, baselines=None, omitted=None, hidden=0, rows=[])


def measure(previous, parsed, ts, clock):
    old, stamp, prior = previous[:3]
    prior_omitted = len(previous) > 3 and previous[3]
    current, omitted = parsed
    dt = clock - prior if prior is not None else 0
    valid = prior is not None and 0 < dt <= 18 and 0 < ts - stamp <= 18
    if not valid:
        old = {}
    receiving, sending, both = [], [], []
    missing = resets = coarse = baselines = 0
    for _, row in observations(ts, old, current, dt):
        if not row["birth"]:
            missing += 1
            continue
        if row["kind"] == "reset":
            resets += 1
            continue
        if row["kind"] == "baseline":
            baselines += 1
            continue
        if row["birth"].startswith("ps-"):
            coarse += 1
        rx, tx = row["deltaRx"], row["deltaTx"]
        bucket, direction = ((both, "both") if rx and tx else
                             (receiving, "receiving") if rx else (sending, "sending"))
        socket = dict(protocol=row["proto"], localPort=row["port"], remotePort=row["remote"])
        bucket.append(dict(ts=ts, pid=row["pid"], birth=row["birth"], sockets=[socket],
                           app=row["app"], ip=row["local"], remote=row["peer"],
                           rx=rx/dt, tx=tx/dt, deltaRx=rx, deltaTx=tx, direction=direction,
                           source=row["source"], tool=row["tool"]))
    compared = len(current) - baselines - missing - resets
    partial = bool(omitted or (valid and prior_omitted) or resets or missing or coarse)
    state = "partial" if partial else "observing" if valid and compared else "waiting"
    report = empty(state)
    report.update(ts=ts, seconds=dt if valid else None, baselines=baselines, resets=resets,
                  omitted=omitted, missing=missing, coarse=coarse, compared=compared)
    if valid and compared:
        active = len(receiving) + len(sending) + len(both)
        # Reserve space for each direction, then fill spare slots by combined rate.
        rank = lambda row: -(row["deltaRx"] + row["deltaTx"])
        keep, extra = [], []
        for group in (receiving, sending, both):
            group.sort(key=rank)
            keep.extend(group[:40])
            extra.extend(group[40:])
        keep.extend(sorted(extra, key=rank)[:120-len(keep)])
        report.update(receiving=len(receiving)+len(both), sending=len(sending)+len(both),
                      both=len(both), active=active, hidden=active-len(keep), rows=sorted(keep, key=rank))
    # A missing socket in either sample prevents a process-only attribution.
    return (current, ts, clock, omitted), report


def display(live, now, addresses, kind, receivers=()):
    if not live or live["ts"] is None:
        return live or empty("waiting")
    if not 0 <= now - live["ts"] < 18:
        return empty("unavailable")
    rows = []
    mounts = [item for item in receivers if item.get("smb124")]
    match = ("ts", "pid", "birth", "ip", "remote", "sockets")
    for row in live["rows"]:
        link = addresses.get(row["ip"])
        item = dict(row, via=link, network=kind(link))
        if row["source"] == "SMB" and row["pid"] == 0:
            for prior in mounts:
                if all(prior.get(key) == row[key] for key in match):
                    item["smb124"] = prior["smb124"]
                    break
        rows.append(item)
    return dict(live, rows=rows)
