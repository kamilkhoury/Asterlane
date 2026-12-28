"""Join same-account launch evidence for the local dashboard. No scheduling inputs."""

from collections import Counter, defaultdict
import os

from . import guest_run
from .measurements import label, numeric
from .vm_observation import IMAGE

LIMIT = 32
INVALID = (ValueError, OSError, TypeError, KeyError, RecursionError, OverflowError)


def _guests(root, meta, now):
    try:
        fd = guest_run.directory(root)
    except FileNotFoundError:
        return [], "No guest feed"
    found, missing, conflicts = [], False, False
    try:
        for run in guest_run.files(fd):
            try:
                data = guest_run.read(fd, run)
                pid, vm = data["pid"], data["vm"]
                guest_run.require(pid != vm and str(meta[pid][1]) == data["birth"]
                                  and meta[vm][0] == IMAGE and str(meta[vm][1]) == data["vmBirth"])
                sample = data["sample"]
                if sample is None:
                    missing = True
                    continue
                guest_run.validate(sample, data, now)
                found.append(data)
            except INVALID:
                conflicts = True
    finally:
        os.close(fd)

    # Neither two jobs sharing a cgroup nor two declarations for the same
    # launcher identify one workload. Keep both out of per-job observations.
    owners = Counter(d["pid"] for d in found)
    scopes = Counter(d["sample"]["scope"] for d in found)
    rows = []
    for data in found:
        sample = data["sample"]
        if owners[data["pid"]] > 1 or scopes[sample["scope"]] > 1:
            conflicts = True
            continue
        rows.append(dict(
            run=data["run"], pid=data["pid"], birth=data["birth"],
            vm=data["vm"], vmBirth=data["vmBirth"], scope="cgroup v2", state="Declared",
            cores=round(sample["cpuUs"] * 1000 / sample["elapsedNs"], 4),
            memory=sample["memory"], limit=sample["limit"], unlimited=sample["limit"] is None,
            age=round(now - sample["ts"], 2),
        ))
    status = ("Incomplete feed" if conflicts or missing and rows else
              "Awaiting readings" if missing else "Reported" if rows else "No guest feed")
    return sorted(rows, key=lambda r: r["pid"]), status


def _links(view, now):
    result = defaultdict(list)
    if (not view or view.get("error") or not numeric(view.get("ts"))
            or not 0 <= now - view["ts"] <= 15):
        return result
    for f in view.get("sshForwards", [])[:16]:
        result[f["client"], f["session"]].append(dict(
            ssh=f["ssh"], port=f["port"], lima=f["lima"],
            age=round(now - view["ts"], 2), partial=bool(view.get("partial"))))
    return result


class Trails:
    def __init__(self, root):
        self.root = root

    def snapshot(self, s, meta, view, now):
        """Return CPU cores per host interval and separate guest observations."""
        lineage = s.get("lineage112") or {}
        result = dict(ts=s["ts"], limited=True, observed=None, omitted=0, rows=[],
                      guests=[], guestState="Host scan unavailable",
                      totalCores=None, validCPUCount=None)
        if s.get("processScanValid") is not True or not isinstance(lineage.get("rows"), dict):
            return result
        try:
            result["guests"], result["guestState"] = _guests(self.root, meta, now)
        except INVALID:
            result["guestState"] = "Feed unavailable"
        runs = {g["pid"]: g["run"] for g in result["guests"]}
        links = _links(view, now)
        rows = result["rows"]
        limited = bool(lineage.get("limited", True))
        ceiling = s.get("cores")
        ceiling = ceiling * 100 if type(ceiling) is int and ceiling > 0 else 0
        uid = os.getuid()
        for job in s["jobs"]:
            pid = job[1]
            entry = lineage["rows"].get(pid)
            if not entry:
                continue
            session = entry.get("session")
            if (pid not in meta or session not in meta or entry.get("uid") != uid or
                    not meta[session][1] or not meta[pid][1] or str(meta[pid][1]) != entry["birth"]
                    or meta[session][1] > meta[pid][1] or session == pid):
                limited = True
                continue
            paths = links[pid, session]
            used, cpu = job[6], job[12]
            rows.append(dict(pid=pid, birth=entry["birth"], uid=uid, session=session,
                             sessionBirth=str(meta[session][1]), name=label(job[10]),
                             cores=cpu / 100 if ceiling and numeric(cpu, ceiling) else None,
                             footprint=used if guest_run.uint(used) else None,
                             forward=paths[0] if len(paths) == 1 else None,
                             run=runs.get(pid)))
        readings = [row["cores"] for row in rows if row["cores"] is not None]
        rows.sort(key=lambda row: (row["run"] is None, -(row["cores"] or 0), row["pid"]))
        result.update(limited=limited, observed=len(rows), omitted=max(0, len(rows)-LIMIT),
                      totalCores=round(sum(readings), 4) if readings else None,
                      validCPUCount=len(readings))
        del rows[LIMIT:]
        return result
