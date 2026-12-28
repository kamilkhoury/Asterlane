"""Read-only relay for decoded controller events. One JSON record per line."""

import json
import math
import os
import tempfile
import time
import sys
from pathlib import Path

TYPES = (
    "Matter",
    "Zigbee",
    "ZWave",
    "ESPHome",
    "Modbus",
    "CAN",
    "MAVLink",
    "I2C",
    "SPI",
    "GPIO",
    "LoRaWAN",
    "BLE",
)


def convert(event):
    source = event["protocol"]
    ts = event["ts"]
    address = str(event["address"])
    if source not in TYPES or not 0 < ts <= time.time() + 5 or len(address) > 32:
        raise ValueError
    rows = []
    for name, sample in event["readings"].items():
        if not isinstance(sample, list) or len(sample) != 2:
            raise ValueError
        v, u = sample
        if type(v) not in (int, float) or not math.isfinite(v) or not isinstance(u, str):
            raise ValueError
        rows.append(dict(id=name, value=v, unit=u, bus=source + " · " + address))
    return dict(ts=ts, rows=rows)


def store(path, doc):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        json.dump(doc, tmp, allow_nan=False)
    os.replace(tmp.name, path)


if __name__ == "__main__":
    for line in sys.stdin:
        store(Path(sys.argv[1]), convert(json.loads(line)))
