"""Read-only model boundary. No network, dispatcher or persistence side effects."""

from asterlane_core.events import ALLOWED
from asterlane_core.permissions import POWER_SECONDS, number

KINDS = ALLOWED | frozenset(("storage", "system", "capacity"))
REQUEST_INTERVAL = 120
MIN_BUDGET = 16 * 2**30
RESIDENT_BUDGET = 36 * 2**30


def blocked(s, cooldown):
    """Resource admission for local advice. Utilization limits reserve headroom."""
    if (
        not isinstance(s, dict)
        or s.get("processScanValid") is not True
        or not isinstance(s.get("clients"), list)
    ):
        return "telemetry"
    if s["clients"]:
        return "clients"
    b = s.get("power")
    if (
        not isinstance(b, dict)
        or b.get("ac") is not True
        or not number(b.get("level"))
        or not 0 <= b["level"] <= 100
        or not number(b.get("stamp"))
        or not number(s.get("ts"))
        or not 0 <= s["ts"] - b["stamp"] <= POWER_SECONDS
    ):
        return "power"
    if s.get("pressure") != "Normal" or s.get("thermal") != "Nominal" or s.get("flags"):
        return "protection"
    cont = s.get("continuity")
    if not isinstance(cont, dict) or not number(cont.get("budget")) or cont["budget"] <= MIN_BUDGET:
        return "memory"
    if not all(number(s.get(k)) and 0 <= s[k] <= 100 for k in ("cpu", "gpu")) or not number(
        cooldown
    ):
        return "telemetry"
    if s["cpu"] >= 75 or s["gpu"] >= 75:
        return "load"
    return "cooldown" if cooldown > 0 else ""


def payload(event):
    """Project a local incident to the entire model-visible field set."""
    if (
        isinstance(event, dict)
        and isinstance(event.get("kind"), str)
        and event["kind"] in KINDS
        and event.get("level") in ("red", "amber")
        and event.get("state") == "open"
    ):
        return {key: event[key] for key in ("kind", "level", "state")}
    return None


def same_incident(sent, current):
    return sent.get("state") == current.get("state") == "open" and all(
        sent.get(k) is not None and sent[k] == current.get(k) for k in ("id", "kind", "level", "at")
    )
