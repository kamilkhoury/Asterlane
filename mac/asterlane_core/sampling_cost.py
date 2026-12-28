"""Bounded worker timings. Keep timing data out of retained user measurements."""
from collections import deque
from math import ceil


class SamplingCost:
    def __init__(self):
        self.frames = deque(maxlen=60)
        self.previous = None

    def snapshot(self, timings, cadence):
        return dict(
            cadence=cadence,
            stages={name: round(value * 1000, 2) for name, value in timings.items()},
            last=self.previous,
        )

    def finish(self, cadence, started, encoding, encoded, delivered, length):
        duration = delivered - started
        self.frames.append((duration, duration > cadence))
        self.previous = dict(
            encodeMs=round((encoded - encoding) * 1000, 2),
            sendMs=round((delivered - encoded) * 1000, 2),
            totalMs=round(duration * 1000, 2),
            p95Ms=round(sorted(row[0] for row in self.frames)[ceil(len(self.frames)*.95)-1] * 1000, 2),
            missed=sum(row[1] for row in self.frames),
            frames=len(self.frames),
            bytes=length,
            cadence=cadence,
        )
