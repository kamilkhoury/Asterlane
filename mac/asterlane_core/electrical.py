"""Read-only Mac power details. Project selected fields, never registry records or paths."""

import math
import re


def _number(value, lo, hi):
    if type(value) in (int, float) and lo <= value <= hi and math.isfinite(value):
        return value


def _uint(value, limit=2**53 - 1):
    return value if type(value) is int and 0 <= value <= limit else None


def _flag(value):
    return value if type(value) is bool else None


def _scale(value, lo, hi):
    v = _number(value, lo, hi)
    return None if v is None else v / 1000


def _ratio(n, d):
    return round(100 * n / d, 2) if n is not None and d else None


def _section(data, key):
    v = data.get(key)
    return v if isinstance(v, dict) else {}


def sample(b, raw, now):
    """Use the existing battery poll. A clock reset or source transition invalidates live detail."""
    stamp = _uint(b.get("stamp"))
    transition = _section(b, "intelligence").get("sourceChangedAt")
    if not stamp or not 0 <= now - stamp <= 90 or (transition and stamp <= transition):
        return {}
    p = _section(raw, "PowerTelemetryData")
    charger = _section(raw, "ChargerData")
    data = _section(raw, "BatteryData")
    connected = b.get("ac") is True
    volts = _scale(p.get("SystemVoltageIn"), 0, 60000) if connected else None
    amps = _scale(p.get("SystemCurrentIn"), 0, 10000) if connected else None
    computed = round(volts * amps, 3) if volts is not None and amps is not None else None
    supply = _number(b.get("input"), 0, 500)
    delta = round(computed - supply, 3) if computed is not None and supply is not None else None
    adapter = dict(volts=volts, amps=amps, computedW=computed, deltaW=delta,
                   errors=_uint(p.get("PowerTelemetryErrorCount")),
                   notChargingCode=_uint(charger.get("NotChargingReason")) if connected else None,
                   slowChargingCode=_uint(charger.get("SlowChargingReason")) if connected else None)
    measured = _scale(b.get("voltage"), 1000, 30000)
    current = _scale(b.get("current"), -50000, 50000)
    actual = _uint(b.get("actual"), 50000)
    full = _uint(b.get("full"), 50000) or None
    design = _uint(b.get("design"), 50000) or None
    nominal = _uint(raw.get("NominalChargeCapacity", data.get("NominalChargeCapacity")), 50000) or None
    limit = _uint(b.get("DesignCycleCount9C"), 50000) or None

    def energy(mah):
        # This is a point estimate at today's terminal voltage, not integrated stored energy.
        return round(measured * mah / 1000, 2) if measured and mah is not None else None

    def minutes(key):
        # Ignore firmware sentinel values, including 65535 and 65534.
        return _uint(raw.get(key, data.get(key)), 10080) or None

    charging = _flag(b.get("charging"))
    flow = _number(b.get("net"), -500, 500)
    coherent = flow is not None and current is not None and flow * current > 0
    full_eta = empty_eta = None
    if coherent and connected and charging and flow > 0 and b.get("fullCharge") is False:
        full_eta = minutes("AvgTimeToFull")
    if coherent and b.get("ac") is False and charging is False and flow < 0:
        empty_eta = minutes("AvgTimeToEmpty")
    pack = dict(installed=_flag(raw.get("BatteryInstalled")), critical=_flag(raw.get("AtCriticalLevel")),
                chargeCapable=_flag(raw.get("ExternalChargeCapable")), fullyCharged=_flag(b.get("fullCharge")),
                charging=charging, volts=measured, amps=current, currentMah=actual, fullMah=full,
                designMah=design, nominalMah=nominal, fullDesignPct=_ratio(full, design),
                cycleLimit=limit, cyclePct=_ratio(_uint(b.get("cycles"), 100000), limit),
                remainingWh=energy(actual), fullWh=energy(full), tempC=_number(b.get("temp"), -50, 120),
                minutesToFull=full_eta, minutesToEmpty=empty_eta)
    return dict(stamp=stamp, pack=pack, adapter=adapter)


def profiles(text, at):
    """Parse only known custom profile keys. Unsupported fields remain unknown."""
    names = {"AC Power:": "ac", "Battery Power:": "battery", "UPS Power:": "ups"}
    found = {}
    row = None
    for raw in (text or "")[:16384].splitlines():
        line = raw.strip()
        if line.endswith(":"):
            name = names.get(line)
            row = {}
            if name:
                found[name] = row if name not in found else {}
            continue
        if row is not None and (m := re.fullmatch(r"([a-z]+)\s+([0-9]{1,6})", line)):
            key, value = m.groups()
            row[key] = int(value) if key not in row else None

    def project(values):
        if not values:
            return None
        code = values.get("powermode")
        item = dict(modeCode=code, mode={0: "automatic", 1: "low", 2: "high"}.get(code))
        for key in ("sleep", "displaysleep", "disksleep"):
            item[key] = values.get(key)
        for key in ("powernap", "womp", "tcpkeepalive"):
            item[key] = {1: True, 0: False}.get(values.get(key))
        return item

    return dict(at=at, **{name: project(found.get(name)) for name in names.values()}) if found else {}


def sleep_holds(text):
    """Assertion summary bits are statuses. Never parse process names or assertion comments."""
    wanted = {"PreventSystemSleep": "system", "PreventUserIdleSystemSleep": "idle",
              "PreventUserIdleDisplaySleep": "display", "InternalPreventDisplaySleep": "internalDisplay"}
    result = {}
    for raw in (text or "")[:4096].splitlines():
        if raw.startswith("Listed by owning process:"):
            break
        parts = raw.split()
        if len(parts) == 2 and parts[0] in wanted and parts[1] in ("0", "1"):
            result[wanted[parts[0]]] = parts[1] == "1"
    return result


def display(battery, profiles, low_power, health, now):
    """Join separately timed signals after policy, storage and remote reporting."""
    out = battery.copy()
    detail = out["electrical"] = out.get("electrical", {}).copy()
    if profiles and 0 <= now - profiles["at"] < 90:
        detail["profiles"] = profiles
    at, active = low_power
    if _uint(at) and 0 <= now - at <= 15 and type(active) is bool:
        out.update(lowPower=active, lowPowerAt=at)
    at = health.get("healthAt")
    if _uint(at) and 0 <= now - at <= 360:
        out.update(upsInstalled=health.get("upsInstalled"), healthAt=at)
    return out
