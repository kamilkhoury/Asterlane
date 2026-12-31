"""Synthetic measurements. Never change system power or use the host's live preferences."""

import json
import unittest
from unittest.mock import patch

from asterlane_core import electrical as signals, macos


def reading(**kwargs):
    base = dict(stamp=100, ac=True, input=65, load=53, net=12, charging=True,
                fullCharge=False, current=1000, voltage=12000, actual=1500,
                full=4000, design=5000, cycles=300, DesignCycleCount9C=1000)
    return {**base, **kwargs}


def registry():
    return dict(
        BatteryData=dict(NominalChargeCapacity=4100),
        PowerTelemetryData=dict(SystemCurrentIn=3200, SystemVoltageIn=20000,
                                PowerTelemetryErrorCount=0, Private="unrelated"),
        ChargerData=dict(NotChargingReason=0, SlowChargingReason=5),
        AvgTimeToFull=150, AvgTimeToEmpty=330, AtCriticalLevel=False,
        ExternalChargeCapable=True, Serial="unrelated",
    )


class ElectricalTests(unittest.TestCase):
    def test_typed_values_and_measurement_boundaries(self):
        out = signals.sample(reading(), registry(), 100)
        self.assertNotIn("unrelated", json.dumps(out))
        self.assertEqual(out["adapter"], dict(volts=20, amps=3.2, computedW=64,
                         deltaW=-1, errors=0, notChargingCode=0, slowChargingCode=5))
        pack = out["pack"]
        self.assertEqual((pack["fullDesignPct"], pack["cyclePct"]), (80, 30))
        self.assertEqual((pack["remainingWh"], pack["fullWh"]), (18, 48))
        self.assertIs(pack["critical"], False)
        self.assertEqual(pack["nominalMah"], 4100)
        self.assertIsNone(pack["tempC"])
        self.assertIsNone(pack["installed"])
        self.assertEqual(pack["minutesToFull"], 150)
        self.assertIsNone(pack["minutesToEmpty"])

    def test_ac_and_flow_direction(self):
        for b in (reading(net=-1), reading(charging=False), reading(fullCharge=True),
                  reading(current=-1), reading(ac=None)):
            self.assertIsNone(signals.sample(b, registry(), 100)["pack"]["minutesToFull"])
        b = reading(ac=False, input=0, net=-53, charging=False, current=-4400)
        out = signals.sample(b, registry(), 102)
        self.assertEqual(out["pack"]["minutesToEmpty"], 330)
        self.assertIsNone(out["adapter"]["volts"])
        self.assertIsNone(out["adapter"]["computedW"])
        for value in (0, 65535, 65534, False, -1):
            raw = dict(registry(), AvgTimeToEmpty=value)
            self.assertIsNone(signals.sample(b, raw, 101)["pack"]["minutesToEmpty"])

    def test_stale_changed_and_partial(self):
        self.assertEqual(signals.sample(reading(), {}, 190)["stamp"], 100)
        for now in (99, 191):
            self.assertEqual(signals.sample(reading(), {}, now), {})
        self.assertEqual(signals.sample(reading(intelligence={"sourceChangedAt": 100}), {}, 101), {})
        b = reading(actual=0, current=0, voltage=10000, design=False, full=0, cycles=1500)
        raw = dict(PowerTelemetryData={"SystemCurrentIn": 0, "SystemVoltageIn": float("nan")},
                   BatteryData="unknown", ChargerData=None)
        out = signals.sample(b, raw, 102)
        json.dumps(out, allow_nan=False)
        self.assertEqual(out["pack"]["remainingWh"], 0)
        self.assertEqual(out["pack"]["cyclePct"], 150)
        self.assertIsNone(out["pack"]["fullDesignPct"])
        self.assertIsNone(out["adapter"]["computedW"])
        self.assertEqual(out["adapter"]["amps"], 0)

    def test_profile_scope_and_unknowns(self):
        data = signals.profiles(
            "Battery Power:\n sleep 2\n powermode 1\n womp 0\n hibernatefile unrelated\n"
            "AC Power:\n displaysleep 0\n powermode 2\n tcpkeepalive 1\n"
            "Unknown:\n displaysleep 5\nUPS Power:\n powermode 9\n sleep 3\n sleep 4", 120)
        self.assertNotIn("unrelated", json.dumps(data))
        self.assertEqual(data["battery"]["mode"], "low")
        self.assertIs(data["battery"]["womp"], False)
        self.assertEqual(data["ac"]["mode"], "high")
        self.assertEqual(data["ac"]["displaysleep"], 0)
        self.assertIs(data["ac"]["tcpkeepalive"], True)
        self.assertIsNone(data["ups"]["mode"])
        self.assertIsNone(data["ups"]["sleep"])
        self.assertEqual(signals.profiles(None, 100), {})

    def test_sleep_hold_projection(self):
        observed = signals.sleep_holds(
            "Assertion status system-wide:\n  PreventUserIdleSystemSleep 1\n"
            "  PreventSystemSleep 0\nListed by owning process:\n PreventSystemSleep 1")
        self.assertEqual(observed, dict(idle=True, system=False))
        self.assertEqual(signals.sleep_holds(None), {})

    def test_independent_freshness_on_a_batteryless_host(self):
        base = {}
        def project(now):
            return signals.display(base, {"at": 100}, (100, False),
                                   {"healthAt": 100, "upsInstalled": True}, now)
        self.assertIs(project(115)["lowPower"], False)
        self.assertNotIn("lowPower", project(116))
        self.assertIn("profiles", project(189)["electrical"])
        self.assertNotIn("profiles", project(190)["electrical"])
        self.assertIs(project(460)["upsInstalled"], True)
        self.assertIsNone(project(461).get("upsInstalled"))
        self.assertEqual(project(99), {"electrical": {}})
        self.assertEqual(base, {})

    def test_raw_policy_unchanged(self):
        raw = dict(registry(), UpdateTime=100, CurrentCapacity=100, ExternalConnected=True)
        with patch.object(macos, "io", return_value=raw), patch.object(
                macos.power_intelligence, "observe"), patch.object(
                macos.domains, "read", return_value={"state": "warming"}) as component, patch.object(
                macos.time, "time", return_value=105):
            old = macos.power({})
            new = macos.power({}, monitor=True)
        component.assert_called_once_with(enabled=True, changed_at=None)
        self.assertEqual(new.pop("domains"), {"state": "warming"})
        self.assertEqual(new.pop("electrical")["stamp"], 100)
        self.assertEqual(old, new)
