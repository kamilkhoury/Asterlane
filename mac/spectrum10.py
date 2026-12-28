"""Read bounded tails of rtl_power CSV exports. Never opens a receiver or sends RF."""

import datetime
import collections
import math
import threading
import stat
from pathlib import Path


def parse(raw):
    bands = collections.OrderedDict()
    bad = 0
    for line in raw.splitlines()[-4096:]:
        try:
            a = line.decode("ascii").split(",")
            label = a[0].strip() + " " + a[1].strip()
            datetime.datetime.strptime(label, "%Y-%m-%d %H:%M:%S")
            lo, hi, step = map(float, a[2:5])
            count = int(a[5])
            values = list(map(float, a[6:]))
            if not (
                0 <= lo < hi <= 1e12
                and 0 < step <= hi - lo
                and 0 < count
                and 1 <= len(values) <= 65536
                and abs((hi - lo) / step - len(values)) <= 1.05
                and all(math.isfinite(x) and -350 <= x <= 200 for x in values)
            ):
                raise ValueError
            key = (lo, hi, step, len(values))
            n = math.ceil(len(values) / 240)
            bins = [round(max(values[i : i + n]), 2) for i in range(0, len(values), n)]
            peak = max(range(len(values)), key=lambda i: values[i])
            group = bands.setdefault(key, dict(lo=lo, hi=hi, step=step, block=n, rows=[]))
            group["rows"].append([label, bins, peak, values[peak], count])
            group["rows"] = group["rows"][-40:]
            bands.move_to_end(key)
            if len(bands) > 32:
                bands.popitem(last=False)
        except (ValueError, UnicodeError, IndexError, OverflowError):
            bad += 1
    return dict(bands=list(bands.values()), bad=bad)


class Reader:
    def __init__(self):
        self.view = {}
        self.path = None

    def choose(self, v):
        self.path = Path(v) if v else None
        self.view = {}

    def start(self, stop):
        def loop():
            last = None
            while not stop.wait(3):
                p = self.path
                if not p:
                    last = None
                    continue
                try:
                    st = p.lstat()
                    if not stat.S_ISREG(st.st_mode) or p.suffix.lower() != ".csv":
                        raise ValueError
                    mark = (p, st.st_ino, st.st_mtime_ns, st.st_size)
                    if mark == last:
                        continue
                    with p.open("rb") as f:
                        if st.st_size > 2097152:
                            f.seek(st.st_size - 2097152)
                            f.readline(2097152)
                        data = f.read(2097152)
                    out = parse(data)
                    out.update(file=p.name[:120], at=int(st.st_mtime))
                    last = mark
                except Exception:
                    out = dict(error=True)
                    last = None
                if p == self.path:
                    self.view = out

        threading.Thread(target=loop, daemon=True).start()
