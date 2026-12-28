"""One calibration pass before diagnosis. Failure leaves OS protections in effect."""

import time
from asterlane_core.measurements import admission as admission


def create(db):
    try:
        from calibration124 import Engine

        return Engine(db)
    except Exception:
        return None


def apply(engine, s, diag, cont, topology):
    s["limits124"] = dict(diag.limits)
    s["floor120"] = cont.config["disk"]
    start = time.monotonic()
    try:
        cards, stamp = getattr(topology, "cardSample", ([], 0))
        data = engine.sample(
            dict(s, sensors81=topology.reader.rows, fabric=dict(cards=cards, stamp=stamp))
        )
        if data["ts"] != s["ts"] or not data["resources"]:
            raise ValueError()
        s["calibration124"] = data
    except Exception:
        s["calibration124"] = dict(ts=s["ts"], resources={}, profile="Unavailable")
        s.setdefault("errors", []).append("Hardware calibration unavailable")
    s["calibration124"]["costMs"] = round(1000 * (time.monotonic() - start), 2)
