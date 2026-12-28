"""Battery feedback loop. Only cooperative jobs stop at their own safe boundaries."""

from collections import deque
from statistics import mean
from math import isfinite

from asterlane_core.verification import power_evidence


class ChargePlan:
    def __init__(self, stage=0):
        self.stage = stage
        self.samples = deque(maxlen=12)
        self.since = None
        self.last = None
        self.plateau = None
        self.processed = None
        self.signature = None
        self.target = None
        self.evidence = None
        self.lastReason = "Waiting for current power data"

    def evaluate(self, t, b, enabled, target=90):
        target = 100 if target == 100 else 90
        stamp = b.get("stamp")
        level = b.get("level")
        flow = b.get("net")
        valid = (
            all(type(x) in (int, float) and isfinite(x) for x in (stamp, level, flow))
            and 0 < stamp and 0 <= t - stamp <= 100 and 0 <= level <= 100
            and type(b.get("ac")) is bool
        )
        actual, full, voltage = b.get("actual"), b.get("full"), b.get("voltage")
        gap = None
        if (type(actual) in (int, float) and type(full) in (int, float)
                and 0 < actual <= full < 1_000_000):
            gap = full - actual
        if target != self.target:
            self.target = target
            self.since = self.plateau = None
            self.samples.clear()
            self.evidence = None

        def result(why):
            return dict(
                stage=self.stage,
                target=target,
                why=why,
                automatic=enabled,
                percent=[100, 50, 15, 0][self.stage],
                mean=round(mean(x[2] for x in self.samples), 1) if self.samples else None,
                stale=not valid,
                evidence=self.evidence if valid and enabled else None,
            )

        if not enabled:
            self.__init__()
            return result("Observe only")
        if not valid:
            self.evidence = None
            self.samples.clear()
            self.since = None
            self.plateau = None
            return result("Waiting for current power data")
        emergency = level <= 10 and (not b["ac"] or flow < -1)
        if emergency:
            self.stage = 3
            self.since = None
            self.lastReason = "Pause at checkpoints"
        signature = (level, flow, b["ac"], b.get("current"), actual, full,
                     b.get("fullCharge"), b.get("charging"))
        if self.processed is not None and stamp <= self.processed:
            if stamp < self.processed or self.signature != signature:
                valid = False
                self.samples.clear()
                self.since = None
                self.plateau = None
                self.evidence = self.signature = None
                return result("Power timestamp moved backwards" if stamp < self.processed
                              else "Conflicting battery samples")
            if not power_evidence(b) or b["change5"] < 0:
                self.since = self.plateau = None
            return result(self.lastReason if not emergency else "Pause at checkpoints")
        current = b.get("current")
        conflict = current is not None and (
            type(current) not in (int, float) or not isfinite(current) or current * flow < 0
        )
        current_ok = power_evidence(b) and b["change5"] >= 0
        self.signature = signature
        self.processed = stamp
        if self.samples and (stamp - self.samples[-1][0] > 100 or b["ac"] != self.samples[-1][3]):
            self.samples.clear()
            self.since = None
            self.plateau = None
        self.samples.append((stamp, level, flow, b["ac"], gap, current_ok))
        while self.samples and t - self.samples[0][0] > 360:
            self.samples.popleft()
        rows = list(self.samples)
        recent = rows[-3:]
        declining = len(rows) >= 2 and max(x[1] for x in rows) - level >= 2
        change = b.get("change5")
        if type(change) not in (int, float) or not isfinite(change):
            change = 0
        declining = declining or change <= -2
        # Full and remaining capacity can be recalibrated together. Compare their gap.
        prior = [x[4] for x in rows[:-1] if x[4] is not None]
        loss = max(0, gap - min(prior)) if prior and gap is not None else None
        raw_drop = loss is not None and loss > 1
        # A rounded charge percentage can stay full during a real discharge.
        # Scale the escalation bands to this battery, independently of flow.
        high = b["ac"] and level >= target
        material = loss is not None and loss >= full * 0.004
        sustained = (loss is not None and loss >= full * 0.02
                     and len(rows) >= 3 and stamp - rows[0][0] >= 90)
        self.evidence = dict(span=round(stamp - rows[0][0]), count=len(rows),
                             loss=loss, full=full if gap is not None else None,
                             deficit=gap, levelDrop=max(x[1] for x in rows) - level)
        falling = raw_drop or max(x[1] for x in rows) > level or change < 0
        steady = b["ac"] and level >= target and not conflict and not falling
        # At most 5% of full energy per hour, with a 5 W ceiling.
        allowance = 0
        if gap is not None and type(voltage) in (int, float) and 0 < voltage < 100_000:
            allowance = min(5, full * voltage / 1_000_000 * 0.05)
        reserve = (steady and len(rows) >= 2 and all(
            x[4] is not None and x[5] and x[1] >= target and x[2] >= -allowance for x in rows[-2:]
        ))
        losing = not conflict and len(recent) >= 2 and all(x[2] < -2 for x in recent[-2:])
        positive = (
            not conflict and not falling
            and len(recent) >= 2
            and all(x[5] and x[2] >= -0.5 for x in recent[-2:])
            and level >= recent[-2][1]
        )
        if b["ac"] and (b.get("fullCharge") or level >= 80) and positive and abs(flow) < 1:
            if self.plateau is None:
                self.plateau = t
        else:
            self.plateau = None
        capped = self.plateau is not None and t - self.plateau >= 900
        if emergency:
            return result(self.lastReason)
        retained = False
        if high and not declining and not conflict and losing and not reserve:
            # Do not escalate on every small new gap. An inherited full hold
            # can ease one step after an observed high-reserve plateau.
            limit = 3 if sustained else 2 if material or self.evidence["levelDrop"] >= 1 else 1
            retained = self.stage == 3 and limit < 3
            if self.stage < limit and (self.last is None or t - self.last >= 60):
                self.stage += 1
                self.last = t
            elif (self.stage == 3 and b.get("fullCharge") is True and limit == 1
                  and gap is not None and gap <= full * 0.05
                  and len(rows) >= 3 and stamp - rows[0][0] >= 90
                  and all(x[4] is not None and x[5] and x[1] >= target for x in rows)
                  and max(x[4] for x in rows) - min(x[4] for x in rows) <= 1):
                retained = False
                self.stage = 2
                self.last = t
            self.since = None
        elif high and conflict and not declining:
            self.since = None
        elif (declining or (losing and not reserve)) and (b["ac"] or level <= 35):
            self.since = None
            if self.last is None or t - self.last >= 60 or (level <= 20 and self.stage < 3):
                self.stage = min(
                    3, max(self.stage + 1, 3 if level <= 20 else 2 if level <= 30 else 1)
                )
                self.last = t
                self.samples.clear()
                self.samples.append((stamp, level, flow, b["ac"], gap, current_ok))
        elif self.stage and b["ac"] and (positive or reserve):
            if self.since is None:
                self.since = stamp
            if stamp - self.since >= 90 and len(rows) >= 3:
                floor = 0 if level >= target or capped else 1 if level >= 40 else 2
                if self.stage > floor and (
                    capped or level >= target or min(x[2] for x in recent[-2:]) >= 8
                ):
                    self.stage -= 1
                    self.last = t
                    self.since = stamp
                    self.samples.clear()
                    self.samples.append((stamp, level, flow, b["ac"], gap, current_ok))
        else:
            self.since = None
        self.lastReason = (
            "Stable charge plateau · testing recovery"
            if capped and level < target
            else [
                "Monitoring",
                "Reduced concurrency",
                "Background intake held",
                "Pause at checkpoints",
            ][self.stage]
        )
        if self.stage and self.since is not None and (level >= target or capped):
            seconds = max(0, 90 - (stamp - self.since))
            review = f"review after {seconds:.0f}s" if seconds else "awaiting fresh sample"
            self.lastReason = f"Stage {self.stage} · stable charge · {review}"
        elif retained:
            self.lastReason = "Stage 3 retained · AC deficit · recovery timer not started"
        elif high and conflict:
            self.lastReason = "Conflicting battery readings · waiting for agreement"
        elif self.stage and high and losing and not reserve:
            reason = "measured reserve loss" if material or declining else "AC deficit"
            self.lastReason = f"Stage {self.stage} · {reason} · watching charge"
        elif self.stage and not current_ok and not falling:
            self.lastReason = "Recovery needs current and a five-minute power trend"
        elif self.stage and falling:
            self.lastReason = f"Stage {self.stage} · battery charge falling"
        return result(self.lastReason)
