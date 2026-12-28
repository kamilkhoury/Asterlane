"""Passive local calibration. One prior observation per ten-second bucket for one hour.
Throughput is activity, not capacity. No benchmark, remote query or control actions.
"""

from asterlane_core.baseline import Baseline
from asterlane_core.measurements import (
    SCHEMA,
    battery_level,
    storage_pair,
    current,
    numeric,
    fresh,
    pair,
    key,
    percent,
    label,
    resource,
)


class Engine:
    def __init__(self, db):
        self.baseline = Baseline(db)

    def sample(self, s):
        t = int(s["ts"])
        self.baseline.begin(t)
        hw = s.get("hw") or {}
        b = s.get("power") or {}
        radio = s.get("radio") or {}
        limits = s.get("limits124") or (s.get("diagnosis") or {}).get("limits") or {}
        checks = {
            x[0]: x[2]
            for x in s.get("checks") or []
            if isinstance(x, (tuple, list)) and len(x) >= 3
        }
        ac = b.get("ac") if current(t, b.get("stamp"), 100) else None
        profile = (
            "External power"
            if ac is True
            else "Battery power"
            if ac is False
            else "Power source unknown"
        )
        host = key(
            hw.get("model"), s.get("chip"), s.get("cores"), s.get("ram"), s.get("gpuCount"), profile
        )
        resources = {}
        devices = []

        def add(
            k,
            name,
            value,
            unit,
            source,
            group="",
            at=t,
            basis="Observed",
            capacity=None,
            identity="",
            check="",
        ):
            quality = checks.get(check)
            if quality in ("Stale", "Conflict"):
                value = None
            r = resource(k, name, value, unit, source, at, group, basis, capacity)
            if quality in ("Stale", "Conflict"):
                r["reason"] = quality + " source evidence"
            elif value is not None and quality in ("Matched", "Checked"):
                r["confidence"] = "high"
            if group:
                devices.append(r)
            else:
                resources[k] = r
            r["count"], r["baseline"], r["p95"], r["peak"] = self.baseline.stats(
                key(host, k, identity), value, at
            )
            return r

        def utilization(r, threshold):
            # The user ceiling stays fixed. Only the early activity band learns.
            watch = threshold - 15
            if r["count"] >= 12:
                watch = max(threshold - 25, min(threshold - 5, r["p95"]))
            r.update(watch=watch, high=threshold)
            if r["value"] is not None and r["value"] >= watch:
                r.update(
                    state="productive",
                    reason="High utilization alone does not establish contention",
                )

        def throughput(r, floor):
            x = r["value"]
            cap = r["capacity"]
            if cap:
                r.update(watch=cap * 0.8, high=cap * 0.9)
            elif r["count"] >= 12 and r["p95"] > 0:
                r.update(
                    watch=max(floor, r["p95"]),
                    high=max(floor * 1.25, r["p95"] * 1.25),
                    basis="Observed activity, not capacity",
                )
            if x is None:
                return
            if not cap:
                r["reason"] = "Throughput limit unknown"
            if x >= (r["watch"] or floor):
                r.update(
                    state="productive",
                    reason="Traffic near reported link rate"
                    if cap
                    else "Elevated throughput without confirmed delay",
                )
            if cap and x > cap * 1.05:
                r.update(
                    capacity=None,
                    watch=None,
                    high=None,
                    confidence="low",
                    reason="Measured rate exceeds reported link rate",
                    basis="Rate disagreement",
                )

        cpuLimit = limits.get("cpu", 90)
        if not numeric(cpuLimit, 99) or cpuLimit < 60:
            cpuLimit = 90
        cpu = add(
            "cpu",
            "CPU",
            percent(s.get("cpu")),
            "%",
            "Host CPU ticks",
            check="CPU",
            capacity=100,
            basis="Logical processor time",
        )
        utilization(cpu, cpuLimit)
        for i, x in enumerate((s.get("coresLive") or [])[:256], 1):
            utilization(
                add(
                    "core" + str(i),
                    "Logical CPU " + str(i),
                    percent(x),
                    "%",
                    "Processor ticks",
                    "CPU",
                    capacity=100,
                    basis="Logical processor time",
                ),
                cpuLimit,
            )
        cores = s.get("cores")
        loads = hw.get("loads") or []
        backlog = bool(
            numeric(cores, 1024) and cores and loads and numeric(loads[0]) and loads[0] > cores
        )
        busy = cpu["value"] is not None and cpu["value"] >= cpuLimit
        distress = s.get("thermal") in ("Serious", "Critical") or s.get("pressure") == "Critical"
        seconds = self.baseline.duration(
            (host, "cpu", cpuLimit), busy and backlog and s.get("processScanValid", True)
        )
        cpu["duration"] = seconds
        if seconds >= 10:
            cpu.update(
                state="critical" if distress and seconds >= 30 else "warning",
                reason="Sustained CPU load and one-minute load above logical processor count",
                contention=True,
            )
        gpuAt = s.get("gpuAt", t)
        gpu = add(
            "gpu",
            "GPU",
            percent(s.get("gpu")) if fresh(t, gpuAt, 20) else None,
            "%",
            "GPU device utilization",
            at=gpuAt,
            check="GPU",
            capacity=100,
            basis="Device activity",
        )
        utilization(gpu, 90)
        jobs = s.get("gpuJobs") or {}
        seconds = self.baseline.duration(
            (host, "gpu"),
            gpu["value"] is not None
            and gpu["value"] >= 92
            and jobs.get("available")
            and numeric(jobs.get("heavy"))
            and jobs["heavy"] >= 2
            and s.get("processScanValid", True),
        )
        gpu["duration"] = seconds
        if seconds >= 10:
            gpu.update(
                state="critical" if distress and seconds >= 30 else "warning",
                reason="Sustained GPU use with multiple active GPU clients",
                contention=True,
            )
        cards = (s.get("fabric") or {}).get("cards") or []
        if not cards and s.get("chip"):
            devices.append(dict(gpu, id="gpu1", group="GPU", label=label(s["chip"])))
        for i, c in enumerate(cards[:16], 1):
            stamp = (c.get("metricTimes") or {}).get("load", s["fabric"].get("stamp"))
            utilization(
                add(
                    "gpu" + str(i),
                    label(c.get("name")) or "GPU " + str(i),
                    percent(c.get("load")) if fresh(t, stamp, 20) else None,
                    "%",
                    label(c.get("backend")) or "Device utilization",
                    "GPU",
                    stamp,
                    "Device activity",
                    100,
                    c.get("id"),
                ),
                90,
            )

        drives = [d for d in (s.get("disk124") or [])[:32] if isinstance(d, dict)]
        disk = add(
            "disk",
            "Disk I/O",
            pair(s.get("read"), s.get("write")),
            "B/s",
            "Block device counters",
            identity=sorted(
                (str(d.get("id")), str(d.get("model")), str(d.get("size"))) for d in drives
            ),
        )
        throughput(disk, 1e6)
        for i, d in enumerate(drives):
            name = label(d.get("id")) or "drive" + str(i)
            ident = key(host, name, d.get("model"), d.get("size"))
            stamp = d.get("ts", t)
            x = pair(d.get("read"), d.get("write")) if fresh(t, stamp, 15) else None
            row = add(
                name,
                label(d.get("model")) or name,
                x,
                "B/s",
                "Drive counters",
                "Disk",
                stamp,
                identity=ident,
            )
            throughput(row, 1e6)
            delayed = False
            for direction in ("read", "write"):
                latency = d.get(direction + "Ms")
                ops = d.get(direction + "Ops")
                if x is None or not numeric(ops) or ops < 5 or not numeric(latency):
                    latency = None
                latencyKey = key(ident, direction)
                n, median, p95, _ = self.baseline.stats(latencyKey, latency, stamp)
                threshold = max(20, p95 * 2) if n >= 12 else None
                row[direction + "Ms"] = latency
                row[direction + "WatchMs"] = threshold
                if latency is not None and threshold and latency >= threshold:
                    # An incident should not train away its own healthy reference.
                    self.baseline.discard(latencyKey)
                    delayed = True
            if self.baseline.duration((ident, "delay"), delayed) >= 10:
                row.update(
                    state="warning",
                    contention=True,
                    reason="Sustained operation latency at least twice the prior 95th percentile",
                )
                if disk["value"] is not None:
                    disk.update(
                        state="warning",
                        contention=True,
                        reason="Sustained operation delays on " + name,
                    )
            if x is not None and numeric(d.get("errors")) and d["errors"] > 0:
                row.update(state="warning", reason="Drive error counter increased")
        links = s.get("links") or {}
        groups = radio.get("groups") or {}
        adapters = radio.get("adapters") or {}
        names = sorted(set((groups.get("lan") or []) + (groups.get("wifi") or [])))
        linkRows = []
        for name in names[:32]:
            a = adapters.get(name) or []
            if len(a) < 3 or a[1] not in ("active", "up") or not fresh(t, radio.get("stamp"), 120):
                continue
            # Wi-Fi TX PHY rate is not download capacity. Only use negotiated wired rates.
            cap = (
                a[2] * 125000
                if name in groups.get("lan", []) and numeric(a[2], 1e7) and a[2] > 0
                else None
            )
            rates = links.get(name) or []
            value = pair(*rates, max) if len(rates) == 2 else None
            row = add(
                "link:" + label(name),
                label(name),
                value,
                "B/s",
                "Peak interface direction",
                "Network",
                basis="Negotiated wired rate" if cap else "Observed",
                capacity=cap,
                identity=(a[0], cap),
                check="Links",
            )
            throughput(row, 1e6)
            linkRows.append(row)
        value = pair(s.get("physicalRx"), s.get("physicalTx"), max)
        if radio.get("stamp") is not None and not fresh(t, radio["stamp"], 120):
            value = None
        cap = (
            linkRows[0]["capacity"]
            if len(linkRows) == 1 and linkRows[0]["value"] == value
            else None
        )
        net = add(
            "network",
            "Network",
            value,
            "B/s",
            "Peak physical direction",
            capacity=cap,
            identity=[(r["id"], r["capacity"]) for r in linkRows],
            basis="Negotiated wired rate" if cap else "Observed",
            check="Links",
        )
        throughput(net, 1e6)

        for k, name, field, levels, check in [
            (
                "memory",
                "Memory",
                "pressure",
                {"Normal": "normal", "Elevated": "warning", "Critical": "critical"},
                "RAM",
            ),
            (
                "thermal",
                "Thermal",
                "thermal",
                {
                    "Nominal": "normal",
                    "Fair": "normal",
                    "Serious": "warning",
                    "Critical": "critical",
                },
                "",
            ),
        ]:
            x = s.get(field)
            row = add(
                k,
                name,
                x if x in levels else None,
                "",
                "Operating system",
                basis="Pressure state",
                check=check,
            )
            if row["value"] is not None:
                row.update(
                    state=levels[x],
                    confidence="high",
                    reason=name + " state reported by the operating system",
                    contention=k == "memory" and x in ("Elevated", "Critical"),
                )

        low = limits.get("low", 20)
        urgent = limits.get("urgent", 10)
        if not (numeric(low, 100) and numeric(urgent, 100) and urgent < low):
            low, urgent = 20, 10
        level = battery_level(t, b)
        battery = add(
            "battery",
            "Battery",
            level,
            "%",
            "Battery charge",
            at=b.get("stamp"),
            capacity=100,
            check="Battery",
            basis="Low charge thresholds",
        )
        battery.update(watch=low, high=urgent)
        if battery["value"] is not None and level <= low:
            flow = b.get("net")
            if ac is False or (type(flow) in (int, float) and -1000 <= flow < -1):
                battery.update(
                    state="critical" if level <= urgent else "warning",
                    reason="Low charge while drawing battery power",
                )
            elif ac is True and b.get("charging") is True:
                battery.update(reason="Low charge with charging reported")
            else:
                battery.update(
                    state="warning", confidence="low", reason="Low charge and charging unconfirmed"
                )

        total, free = storage_pair(s.get("local"))
        reserve = limits.get("diskGB")
        if numeric(reserve) and reserve > 0:
            high = reserve * 1e9
            watch = high * 2
        elif total:
            watch = max(5e9, min(50e9, 0.1 * total), 0.05 * total)
            high = watch / 2
        else:
            watch = high = None
        storage = add(
            "storage",
            "Local free space",
            free,
            "B",
            "Home filesystem",
            capacity=total,
            basis="Free space thresholds",
            identity=total,
            check="Storage" if checks.get("Storage") == "Conflict" else "",
        )
        storage.update(watch=watch, high=high)
        if storage["value"] is not None and free < watch:
            storage.update(
                state="critical" if free < high else "warning",
                reason="Free space below the storage alert threshold",
            )

        sensors = s.get("sensors81") or (s.get("fabric") or {}).get("sensors") or {}
        if isinstance(sensors, dict):
            sensors = sensors.get("devices") or []
        remaining = 32
        for d in sensors[:32]:
            if not isinstance(d, dict) or not isinstance(d.get("volumeIO"), dict):
                continue
            for volume, io in d["volumeIO"].items():
                if not remaining:
                    break
                if not isinstance(io, dict):
                    continue
                remaining -= 1
                token = key(d.get("source120") or d.get("name"), volume, io.get("dev"))
                at = d.get("ts")
                valid = (
                    not d.get("failed")
                    and d.get("feed") is True
                    and fresh(t, at, 90)
                    and numeric(io.get("interval"), 120)
                    and io["interval"] >= 1
                )
                v = pair(io.get("read"), io.get("write")) if valid else None
                r = add(
                    "nas:" + token,
                    (label(d.get("name")) or "NAS") + " · " + label(volume),
                    v,
                    "B/s",
                    "Remote volume report",
                    "NAS",
                    at,
                )
                throughput(r, 1e6)
                if v is not None:
                    r.update(
                        confidence="low",
                        contention=False,
                        reason="Remote counters only. Device capacity unknown.",
                    )
        self.baseline.save()
        return dict(
            ts=t,
            profile=profile,
            resources=resources,
            devices=devices,
            schema=SCHEMA,
            persisted=self.baseline.persisted,
        )
