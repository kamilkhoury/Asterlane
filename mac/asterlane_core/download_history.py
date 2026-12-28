"""Join local receipts at display time. Never publish paths to the shared ledger."""
from datetime import datetime
import json
import os
import re
import stat

from . import destinations
from .transfer_ledger import identity, item

_MAX = 8 * 1024 * 1024


def archives(path, now):
    """Use an optional private catalog, without walking volumes on the sampling clock."""
    for directory in (path.parent.parent, path.parent):
        st = directory.lstat()
        if st.st_uid != os.getuid() or st.st_mode != stat.S_IFDIR | 0o700:
            return {}
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        st = os.fstat(stream.fileno())
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077
                or st.st_nlink != 1 or st.st_size > _MAX):
            return {}
        data = stream.read(_MAX + 1)
    if len(data) > _MAX:
        return {}
    models = json.loads(data)["models"]
    if not isinstance(models, dict) or len(models) > 512:
        return {}
    matches = {}
    for model in models.values():
        try:
            report = model["report"]
            if report["label"] != "Receipt matched":
                continue
            when = datetime.fromisoformat(report["when"])
            if not when.tzinfo or not 0 <= now - when.timestamp() < destinations.AGE:
                continue
            sha, size = model["rev"], model["size"]
            key, drive = model["key"], model["drive"]
            if (not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", sha)
                    or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,199}", key)
                    or type(drive) is not int or drive not in (1, 2)
                    or type(size) is not int or not 0 < size < 2**53
                    or not model["items"] or len(model["items"]) != model["n"]
                    or sum(part[1] for part in model["items"]) != size):
                continue
            record = dict(location136=True, modelKey136=key, modelRevision136=sha,
                          drive136=f"Drive {drive}")
            # Two matching archives are ambiguous, even if one drive is currently offline.
            matches[sha, size] = None if (sha, size) in matches else (record, int(when.timestamp()))
        except (KeyError, TypeError, ValueError, IndexError, OSError, OverflowError):
            continue
    return {k: v for k, v in matches.items() if v}


class Directory:
    def __init__(self, root):
        self.root = root
        self.catalog = root.parent / "Model Library" / "state" / "inventory.json"
        self.snapshot = None

    def refresh(self, now):
        remember = destinations.enabled(self.root)
        last = self.snapshot
        if last and last[1] == remember and 0 <= now - last[0] < 12:
            return
        try:
            models = archives(self.catalog, now)
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            models = {}
        saved = destinations.records(self.root, now) if remember else {}
        files = {uid: (r["ts"], r.get("source"), r["size"]) for uid, r in saved.items()}
        self.snapshot = now, remember, files, models

    def enrich(self, downloads, now):
        ledger = downloads.get("ledger14")
        current = self.snapshot
        if not current or not ledger or not 0 <= now - current[0] <= 30:
            return downloads
        _, remember, files, models = current
        history = {r["id"]: r.copy() for r in ledger["history"]}
        for uid, (stamp, source, size) in files.items():
            if not 0 <= now - stamp < destinations.AGE:
                continue
            if source == "File observation" and uid not in history:
                history[uid] = item(source, uid, "Observed file", "Watched folder",
                                    "Observed", stamp, "Origin and completion unknown",
                                    group="history", amount=size, domain="Stored bytes",
                                    confidence="unresolved") | {"id": uid}
            if uid in history and (source == history[uid]["source"] or (
                    not source and history[uid]["source"] in ("Managed CLI", "Managed HTTPS", "File queue")
                    and history[uid]["state"] in ("Done", "Saved", "Complete", "Verified"))):
                history[uid]["location136"] = True

        matched = set()
        for worker in (downloads.get("registered") or {}).get("rows", []):
            pair = worker["revision"], worker["total"]
            if pair not in models or worker["phase"] != "complete":
                continue
            token = (pair[0], worker["destination"], worker["title"])
            if worker.get("parallelWorker"):
                token += (worker["workerId"],)
            row = history.get(identity("Model worker", token))
            if row and row["state"] == "Complete":
                info, _ = models[pair]
                original = worker["destination"]
                reason = "Archive on " + info["drive136"]
                if original in ("Drive 1", "Drive 2") and original != info["drive136"]:
                    reason += " · originally " + original
                row.update(info, name=info["modelKey136"], start=worker.get("started"), reason=reason)
                matched.add(pair)
        # Old workers recorded a whole batch under one ID. Split only when every
        # member can be reconciled. The original receipt remains in the ledger.
        batches = {}
        for key in ("deep95", "mirror"):
            batch = downloads.get(key) or {}
            parts = [(r.get("revision"), r.get("total")) for r in batch.get("repos", [])]
            if (not parts or not batch.get("complete") or batch.get("mismatch")
                    or len(set(parts)) != len(parts) or not all(p in models for p in parts)):
                continue
            uid = identity("Model worker", (key, [p[0] for p in parts]))
            row = history.get(uid)
            if row and row["state"] == "Verified" and row["bytes"] == sum(p[1] for p in parts):
                history.pop(uid)
                batches.update({p: (row, len(parts)) for p in parts})
        for pair, (info, stamp) in models.items():
            if pair in matched or not 0 <= now - stamp < destinations.AGE:
                continue
            row = item("Model worker", ("archive", pair), info["modelKey136"], "Model library",
                       "Receipt matched", stamp, "Archive on " + info["drive136"] + " · verification time",
                       group="history", amount=pair[1], total=pair[1], domain="Archive bytes")
            if pair in batches:
                batch, count = batches[pair]
                reason = "Archive on " + info["drive136"] + " · verified batch of " + str(count)
                row.update(reason=reason, state="Verified", ts=batch["ts"], verified=pair[1])
                if count == 1:
                    row["id"] = batch["id"]
            history[row["id"]] = row | info
        rows = sorted(history.values(), key=lambda r: (-r["ts"], r["id"]))
        omitted = ledger.get("truncated", 0) + max(0, len(rows) - 256)
        return dict(downloads, ledger14=dict(ledger, history=rows[:256], remember136=remember,
                                            truncated=omitted))
