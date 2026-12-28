"""Derived catalog coverage. Never grants trust or schedules a read."""

from math import ceil

from .verification_scope import nas_lane

MODEL_LIMIT = 32
QUEUE_LIMIT = 4096
CATEGORIES = ("verified", "first", "renew", "other", "review")
PENDING = ("first", "renew", "other")


def model_name(key):
    if not key.endswith(".safetensors") or not (
        key.startswith("Local weights/") or nas_lane(key.partition("/")[0])
    ):
        return None
    parts = key.split("/", 2)
    if len(parts) == 3 and parts[1].isprintable() and len(parts[1]) <= 100:
        return parts[1]
    return None


def counts():
    row = dict(total=0, bytes=0, receipts=0, matched=0, conflicts=0, reused=0, aliases=0, resolved=0)
    for group in CATEGORIES:
        row[group] = row[group + "Bytes"] = 0
    return row


class Coverage:
    """One catalog generation. Only the journal writer and catalog mutate it, under lock."""

    def __init__(self):
        self.root = counts()
        self.models = {}
        self.pending = {}
        self.omitted = 0

    def add(self, key, meta, group, receipt=None, digest=None, *, alias=False, resolved=False, reason=None):
        name = model_name(key)
        if name and name not in self.models:
            self.models[name] = counts()
        size = meta[0]
        if group in PENDING:
            # Reference existing catalog identities, never copy the file or its metadata.
            self.pending[key] = (meta, group, receipt, reason)
        for row in (self.root, self.models[name]) if name else (self.root,):
            row["total"] += 1
            row["bytes"] += size
            row[group] += 1
            row[group + "Bytes"] += size
            if group == "verified":
                row["reused"] += 1
                row["aliases"] += int(alias)
            elif group == "review" and resolved:
                row["resolved"] += 1
            if receipt:
                row["receipts"] += 1
                if group in ("verified", "review") and digest:
                    if receipt != (size, digest):
                        row["conflicts"] += 1
                    elif group == "verified":
                        row["matched"] += 1

    def committed(self, batch, generation):
        for key, record in batch.items():
            pending = self.pending.get(key)
            if not pending or (generation and generation != record.get("rehash")):
                continue
            meta, previous, receipt, _ = pending
            signed = record["state"] == "Recorded"
            if record.get("meta" if signed else "observedMeta") != meta:
                continue  # A rescan replaced this file while the read was in progress.
            del self.pending[key]
            name = model_name(key)
            target = "verified" if signed else "review"
            for row in (self.root, self.models[name]) if name in self.models else (self.root,):
                row[previous] -= 1
                row[previous + "Bytes"] -= meta[0]
                row[target] += 1
                row[target + "Bytes"] += meta[0]
                if not signed and record.get("review105", {}).get("action") in ("acknowledge", "generated"):
                    row["resolved"] += 1
                digest = record.get("hash" if signed else "observed")
                if receipt and digest:
                    if receipt != (meta[0], digest):
                        row["conflicts"] += 1
                    elif signed:
                        row["matched"] += 1

    def publish(self):
        # Detach each row so readers never wait for a signed append or mix generations.
        if len(self.models) > MODEL_LIMIT:
            self.omitted = len(self.models) - MODEL_LIMIT
            self.models = {n: self.models[n] for n in sorted(self.models)[:MODEL_LIMIT]}
        rows = [dict(self.models[name], name=name) for name in sorted(self.models)]
        return dict(self.root, models=rows, omitted=self.omitted)


def _range(amount, speeds):
    if amount and speeds and 0 < min(speeds) < max(speeds):
        return [ceil(amount / max(speeds)), ceil(amount / min(speeds))]
    return None


def schedule(lane, root, active, rate, speeds):
    """Snapshot the runnable order. A rescan may include the open file again."""
    rows = {x["name"]: x for x in root["models"]}
    for row in [root, *rows.values()]:
        row.update(nextPosition=None, nextReason=None, finishSeconds=None, finishRange=None)
    root["queueDepth"] = None
    todo = lane.get("todo")
    if not root["valid"] or todo is None or len(todo) > QUEUE_LIMIT:
        return
    pending = lane["_coverage"].pending
    queue = []
    seen = set()
    if active:
        key, meta = lane["_active"]
        queue.append((key, meta[0] - root["inFlightBytes"], lane.get("reason")))
        seen.add(key)
    for _, size, key, meta in reversed(todo.copy()):
        details = pending.get(key)
        if not details or key in seen or details[0] != meta:
            continue
        seen.add(key)
        queue.append((key, size, details[3]))
    root["queueDepth"] = len(queue)
    total = 0
    for pos, (key, size, reason) in enumerate(queue, 1):
        total += size
        row = rows.get(model_name(key))
        if pos == 1:
            root.update(nextPosition=pos, nextReason=reason)
        if row:
            if not row["nextPosition"]:
                row.update(nextPosition=pos, nextReason=reason)
            if rate and total:
                row["finishSeconds"] = ceil(total / rate)
                row["finishRange"] = _range(total, speeds)
    # Unstable files may be present in the catalog but not yet runnable.
    if len(queue) != root["remaining"] or total != root["remainingBytes"]:
        for row in rows.values():
            row["finishSeconds"] = row["finishRange"] = None
    elif rate and total:
        root["finishSeconds"] = ceil(total / rate)
        root["finishRange"] = _range(total, speeds)


def annotate(item, lane, now, clock, low):
    """Add ephemeral service estimates to an isolated public lane snapshot."""
    summary = lane.get("_summary")
    if summary is None:
        return
    valid = bool(not item.get("off") and item["at"] and 0 <= now - item["at"] < 120)
    key, meta = lane.get("_active", ("", None))
    queued = lane["_coverage"].pending.get(key)
    reading = item["reading"]
    active = bool(valid and item["state"] == "Reading" and lane.get("_advanced", -5) <= clock
                  and (item.get("tick") or item["readAt"]) <= now
                  and queued and queued[0] == meta and 0 <= reading <= meta[0])
    live = bool(active and not low and reading
                and 0 <= clock - lane.get("_advanced", -5) < 5
                and 0 <= now - (item.get("tick") or item["readAt"]) < 5)
    history = [p for p in lane.get("_history", ()) if 0 <= now - p[0] <= 65 and p[1] > 0 and p[2] > 0]
    commit = [p for p in lane.get("_commits", ()) if 0 <= clock - p[0] <= 21600]
    rate, speeds, basis = None, [], None
    if live and item["readSeconds"] >= 3:
        if history and now - history[-1][0] <= 7:
            # A verified batch interval includes blocked reads, retries and signing.
            # Exclude the initial partial interval and old sessions.
            samples, basis = history, "Current file"
            if len(commit) >= 3 and clock - commit[-1][0] <= 1800 and commit[-1][0] - commit[0][0] >= 30:
                samples = [(b[0], b[1], b[0] - a[0]) for a, b in zip(commit, commit[1:])
                           if b[0] > a[0] and b[1] > 0]
                if len(samples) >= 2:
                    basis = "Completed batches"
                else:
                    samples = history
            rate = round(sum(p[1] for p in samples) / sum(p[2] for p in samples)) or None
            speeds = [amount / duration for _, amount, duration in samples]
        elif lane.get("todo") is None or (not history and item["readSeconds"] < 5):
            rate, basis = lane.get("_rate"), "Current file"
    name = model_name(key) if active else None
    if name:
        item["modelName"] = name
        if item.get("leaf"):
            item["leaf"] = item["leaf"].removeprefix(name + " / ")

    def estimate(row, active):
        left = sum(row[g] for g in PENDING)
        size = sum(row[g + "Bytes"] for g in PENDING)
        progress = min(size, reading) if active else 0
        remaining = size - progress
        eta = ceil(remaining / rate) if remaining and rate else None
        return dict(row, valid=valid, live=live and active, rateBps=rate, remaining=left,
                    etaRange=_range(remaining, speeds), rateBasis=basis,
                    remainingBytes=remaining, inFlightBytes=progress, etaSeconds=eta)

    result = estimate(summary, active)
    result["models"] = [estimate(row, row["name"] == name) for row in summary["models"]]
    result["rateHistory"] = [[stamp, round(amount / elapsed)] for stamp, amount, elapsed in history]
    result["sustainedBps"] = (round(sum(p[1] for p in history) / sum(p[2] for p in history))
                              if rate and history and now - history[-1][0] <= 7 else None)
    schedule(lane, result, active, rate, speeds)
    if lane.get("todo") is not None and result["finishSeconds"] is None:
        for row in [result, *result["models"]]:
            row["etaSeconds"] = row["etaRange"] = None
    item["accounting"] = result
