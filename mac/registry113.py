"""Private bounded history. No request URLs, filenames, remote addresses or shell arguments on disk."""

import hashlib
import json
from bandwidth107 import atomic
from downloads85 import read


class Registry:
    def __init__(self, root):
        self.file = root / "recovery113.json"
        data = read(self.file, 4000000) if self.file.exists() else {}
        if not isinstance(data, dict):
            raise ValueError("Unreadable recovery journal")
        self.rows = data
        self.saved = 0
        self.last = set()

    def sample(self, s):
        t = int(s["ts"])
        d = s["downloads85"]
        now = {}
        changes = False

        def track(
            key, label, mode, state, n=None, total=None, detail="", started=None, heartbeat=None
        ):
            nonlocal changes
            uid = hashlib.sha256(str(key).encode()).hexdigest()[:24]
            r = self.rows.setdefault(
                uid,
                dict(
                    id=uid,
                    label=label,
                    mode=mode,
                    start=int(started or t),
                    seen=t,
                    events=[],
                    peak=0,
                    seconds=0,
                    delta=0,
                ),
            )
            if heartbeat is not None and "clock113" not in r:
                r.update(peak=0, seconds=0, delta=0)
            sample = t if heartbeat is None else heartbeat
            dt = sample - r.get("clock113", sample)
            old = r.get("size")
            if sample > t or dt < 0 or (
                dt == 0 and "clock113" in r and (old != n or r.get("total") != total)
            ):
                # Reject the whole sample. Never rewind the accepted byte/time pair.
                if "clock113" not in r:
                    r.update(state="Check report", speed=None, size=None, total=None, detail="")
                now[uid] = dict(r, state="Check report", speed=None)
                return uid
            if dt > 0 and (total != r.get("total") or (
                old is not None and n is not None and n < old
            )):
                r.update(peak=0, seconds=0, delta=0)
                r.pop("lastByte", None)
                old = None
            speed = r.get("speed") if dt == 0 and abs(t - sample) < 15 else None
            r["clock113"] = sample
            if n is not None and old is not None and n >= old and 0 < dt <= 15:
                speed = (n - old) // dt
                r["peak"] = max(r["peak"], speed)
                r["seconds"] += dt
                r["delta"] += n - old
                if n > old:
                    r["lastByte"] = sample
            if abs(t - sample) >= 15:
                speed = None
            if state != r.get("state"):
                changes = True
                r["events"] = (r["events"] + [[t, state, n]])[-12:]
            r.update(state=state, size=n, total=total, seen=t, speed=speed, detail=detail)
            now[uid] = r
            return uid

        labels = {}
        for row in (d.get("registered") or {}).get("rows", []):
            phase = row["phase"]
            state = (
                "Saved"
                if phase == "complete"
                else "Stale report"
                if abs(t - row["ts"]) > 120
                else {
                    "receiving": "Receiving",
                    "readback": "Verifying",
                    "failed": "Review required",
                    "paused": "Paused",
                }.get(phase, "Check report")
            )
            key = ("registered", row["title"], row["revision"], row["destination"])
            if row.get("parallelWorker"):
                key += (row["workerId"],)
            uid = track(
                key,
                "Registered model",
                "Worker report",
                state,
                row["received"],
                row["total"],
                "Received bytes · worker owns recovery",
                started=row.get("started"),
                heartbeat=row["ts"],
            )
            labels[uid] = row["title"]
        refs = []
        for k, label in [("deep95", "DeepSeek"), ("mirror", "GLM")]:
            x = d.get(k)
            if not x:
                continue
            h = x.get("health") or {}
            revisions = [a.get("revision") for a in x["repos"]]
            ref = hashlib.sha256(json.dumps(revisions).encode()).hexdigest()[:24]
            if (
                revisions
                and all(isinstance(v, str) and len(v) >= 7 for v in revisions)
                and not x["complete"]
                and not x["stopped"]
                and not x.get("mismatch")
                and h.get("streams")
                and abs(t - h.get("heartbeat", 0)) < 20
                and abs(t - x["ts"]) < 45
            ):
                refs.append(ref)
            state = (
                "Verified"
                if x["complete"]
                else "Check report"
                if x["stopped"] or x["mismatch"] or abs(t - x["ts"]) > 45
                else "Read delayed"
                if h.get("watch112")
                else x.get("phase") or x["state"]
            )
            info = str(h.get("retries", 0)) + " retries · " + str(h.get("streams", 0)) + " streams"
            if h.get("deadline112"):
                info += " · longest read limit " + str(h["deadline112"]) + "s"
            track(
                k + ref,
                label,
                "Managed mirror",
                state,
                x.get("received"),
                x["total"],
                info,
                heartbeat=h.get("heartbeat") if not x["complete"] else None,
            )
        d["activeRefs113"] = refs
        for b in d.get("browser", []):
            state = (
                "Scan stale"
                if abs(t - d["ts"]) > 12
                else "Check original app"
                if b["quiet112"] >= b["threshold112"]
                else "Growing"
                if b.get("speed")
                else "Observing"
            )
            track(
                b["id113"],
                b["app"],
                "Native partial",
                state,
                b["received"] if b["received"] != None else b["size"],
                b.get("total"),
                "Quiet " + str(b["quiet112"]) + "s · alert " + str(b["threshold112"]) + "s",
            )
        for q in s["queue"]:
            if q["kind"] in ("Snapshot", "Verified copy"):
                track(
                    q["id"],
                    q["kind"],
                    "File queue",
                    q["state"],
                    q["size"],
                    q.get("total"),
                    str(q.get("attempt", 0)) + " retries",
                    q["since"],
                )
        for x in s["handoff110"]:
            track(
                x["id113"],
                "HTTPS",
                "Public link",
                x["state"],
                x["size"],
                x.get("total"),
                "Local SHA-256 recorded" if x.get("sha") else "Server validator required to resume",
                x["start"],
            )
        for pid, k, count, rate, n, slow, errors in s["bandwidth107"].get("groups", []):
            if k in ("deep", "glm") or not count:
                continue
            track(
                ("pool", pid, k),
                str(k) + " · PID " + str(pid),
                "Worker aggregate",
                "Active",
                n,
                None,
                str(count) + " open · " + str(errors) + " errors",
            )
        for c in d.get("connections", []):
            name = c["app"]
            lower = name.lower()
            if not (c["rx"] or c["tx"]):
                continue
            if any(
                a in lower
                for a in (
                    "softwareupdate",
                    "storedownloadd",
                    "appstore",
                    "installer",
                    "safari",
                    "firefox",
                    "chrome",
                    "finder",
                    "curl",
                    "wget",
                    "rsync",
                    "sftp",
                    "scp",
                    "git",
                    "npm",
                    "brew",
                    "aria2",
                    "pip",
                    "nsurlsession",
                )
            ):
                track(
                    ("app", c["pid"], name, c.get("birth")),
                    name[:48],
                    "Network activity",
                    "Observed",
                    detail="PID "
                    + str(c["pid"])
                    + " · app owns retry · traffic alone cannot prove a download",
                )
        for peer in d.get("peers", []):
            v = peer.get("view") or {}
            if not isinstance(v, dict):
                continue
            fresh = type(v.get("ts")) in (int, float) and abs(t - v["ts"]) < 45
            other = v.get("activeRefs113")
            overlap = fresh and isinstance(other, list) and any(i in other for i in refs)
            track(
                ("peer", peer.get("identity120") or peer["name"]),
                "Paired device",
                "Peer summary",
                "Same revision active"
                if overlap
                else "Reporting"
                if fresh
                else "Stale or unavailable",
                detail="Review before starting another mirror"
                if overlap
                else "Remote owner retains control",
            )
        changes = changes or self.last != set(now)
        self.last = set(now)
        prior = sorted(
            (r for k, r in self.rows.items() if k not in now and t - r["seen"] < 604800),
            key=lambda r: -r["seen"],
        )[:120]
        self.rows = {**{k: self.rows[k] for k in now}, **{r["id"]: r for r in prior}}
        if changes or t - self.saved >= 15:
            atomic(self.file, self.rows)
            self.saved = t
        return [
            dict(r, live=r["id"] in now, label=labels.get(r["id"], r["label"]))
            for r in sorted(now.values(), key=lambda item: (item["start"], item["id"]))[:96] + prior[:32]
        ]
