"""Whole-host accumulator intervals. No workload identities enter the archive."""

from dataclasses import dataclass

from .measurements import numeric


def reading(power, now):
    info = power.get("intelligence")
    if not isinstance(info, dict) or info.get("state") not in ("fresh", "held"):
        return None
    mean = info.get("average")
    if not isinstance(mean, dict) or mean.get("at") != power.get("stamp"):
        return None
    count = mean.get("count")
    if type(count) is not int or not 1 <= count <= 10000:
        return None
    row = [mean.get(k) for k in ("at", "seconds", "input", "load")]
    row.append(mean.get("mixed", False))
    return row if valid(row, now) else None


def valid(row, now):
    if not isinstance(row, list) or len(row) != 5:
        return False
    end, seconds, incoming, demand, mixed = row
    return (type(end) is int and type(seconds) is int and 0 <= now - end <= 90
            and 0 < seconds <= 90 and end >= seconds and numeric(incoming, 500)
            and numeric(demand, 500) and type(mixed) is bool)


@dataclass
class Totals:
    """Integrate mean W over observed seconds. Convert joules to Wh only once."""

    start: int
    end: int
    covered: int = 0
    intervals: int = 0
    mixed: int = 0
    demand: float = 0
    incoming: float = 0
    charge: float = 0
    draw: float = 0

    def add(self, point):
        end, seconds, watts_in, load, mixed = point
        if end - seconds < self.end:
            return
        self.end = end
        self.covered += seconds
        self.intervals += 1
        self.mixed += mixed
        self.incoming += watts_in * seconds
        self.demand += load * seconds
        net = (watts_in - load) * seconds
        self.charge += max(0, net)
        self.draw += max(0, -net)

    def merge(self, group):
        if group.start < self.end:
            return
        self.end = group.end
        self.covered += group.covered
        self.intervals += group.intervals
        self.mixed += group.mixed
        self.incoming += group.incoming
        self.demand += group.demand
        self.charge += group.charge
        self.draw += group.draw

    def summary(self, end):
        def wh(joules):
            return joules / 3600 if self.covered else None

        return dict(covered=self.covered, missing=end - self.start - self.covered,
                    intervals=self.intervals, mixed=self.mixed, demandWh=wh(self.demand),
                    inputWh=wh(self.incoming), drawWh=wh(self.draw), chargeWh=wh(self.charge),
                    meanW=self.demand / self.covered if self.covered else None)


def groups(rows):
    # Cache at most two totals per chart bucket. The first interval may cross
    # the left window edge or duplicate a preceding bucket after a restart.
    parts = []
    for _, row in rows:
        point = row.get("energy148")
        if not point:
            continue
        start = point[0] - point[1]
        if parts and start < parts[-1].end:
            continue
        if len(parts) < 2:
            parts.append(Totals(start, start))
        parts[-1].add(point)
    return parts
