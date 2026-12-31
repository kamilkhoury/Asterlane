"""Deterministic counter fixtures. No real charging or process controls."""
import json
import unittest
from unittest.mock import patch

from asterlane_core import power_intelligence as pi


def reading(stamp, **values):
    return dict(dict(stamp=stamp, input=80, load=120, net=-40, ac=True, rated=100,
                     level=85, full=7000, voltage=12000), **values)


def raw(n, load=120, supply=80, offset=0):
    return dict(PowerTelemetryData=dict(
        SystemPowerInAccumulatorCount=n,
        SystemLoadAccumulatorCount=n + 1 + offset,
        AccumulatedSystemPowerIn=n * supply * 1000,
        AccumulatedSystemLoad=(n + 1) * load * 1000,
    ))


def port(n, active=True):
    return pi._port_rows([dict(PortTypeDescription="USB-C", PortNumber=2, ConnectionActive=active,
                               TransportsActive=["CC"], ConnectionCount=n,
                               **{"Plug Event Count": n * 2 - 1})])


class PowerIntelligenceTests(unittest.TestCase):
    def test_reserve_and_flow_are_independent_of_percentage_history(self):
        from lifecycle import direction, reserve_title

        for net, change, label in [(36.5, -2, "Charging"), (-7, 2, "Discharging")]:
            sample = reading(120, level=9, net=net, current=net * 80, change5=change)
            history = direction(sample, 120, None)["history"]
            self.assertIn("over 5 min", history)
            self.assertEqual(reserve_title(9, True, net, sample["current"]), "Urgent · 9% · " + label)

    def test_unconfirmed_reserve_alerts_do_not_guess_a_direction(self):
        from lifecycle import reserve_title

        for net, current in [(None, 1), (-30, 150), (10, -750)]:
            self.assertEqual(reserve_title(15, False, net, current), "Low · 15% · Flow unconfirmed")
        self.assertEqual(reserve_title(15, False, 0, 0), "Low · 15% · Balanced")

    def setUp(self):
        self.monitor = pi.Monitor()
        self.read = self.monitor.observe

    def test_unique_paired_means_and_reserve(self):
        self.assertIsNone(self.read(reading(100), raw(100), 100)["average"])
        saved = self.read(reading(160, input=62, load=154, net=-92), raw(155), 161)
        self.assertEqual(saved["average"], dict(input=80, load=120, net=-40,
                                               count=55, seconds=60, at=160))
        self.assertEqual(saved["minutes"], 101)
        self.assertCountEqual(saved["diagnosis"], ["above_capacity", "deficit"])
        self.assertEqual(self.read(reading(160), raw(155), 175)["average"], saved["average"])
        self.assertEqual(len(self.monitor.discharge), 1)
        self.assertIsNone(self.read(reading(160, level=5), raw(155), 180)["minutes"])
        self.assertIsNone(self.read(reading(160, full=0), raw(155), 181)["minutes"])

    def test_freshness_bounds_and_clock_regression(self):
        for age, state in [(-1, "unknown"), (10, "fresh"), (11, "held"),
                           (90, "held"), (91, "stale")]:
            view = self.read(reading(100), raw(10), 100 + age)
            self.assertEqual(view["state"], state)
            self.assertIsNone(view["minutes"])
        v = self.read(reading(99), raw(50), 99)
        self.assertIsNone(v["average"])
        self.assertEqual(self.read({}, {}, 100)["diagnosis"], ["unknown"])

    def test_missing_reset_and_different_windows(self):
        for bad in (raw(8), raw(10), raw(70, offset=1), raw(70, supply=0),
                    raw(70, supply=501), {}, dict(PowerTelemetryData=None)):
            m = pi.Monitor()
            m.observe(reading(10), raw(10), 10)
            v = m.observe(reading(70), bad, 70)
            self.assertIsNone(v["average"])
            self.assertIsNone(v["minutes"])
        self.read(reading(100), raw(100), 100)
        self.assertIsNone(self.read(reading(200), raw(200), 200)["average"])

    def test_charging_or_full_cannot_raise_false_deficit(self):
        self.read(reading(100), raw(100), 100)
        for flow in (0, -.01, 5):
            v = self.read(reading(160, load=80-flow, net=flow, level=100), raw(160), 160)
            self.assertNotIn("deficit", v["diagnosis"])
            self.assertIsNone(v["minutes"])
        v = self.read(reading(160, net=40), raw(160), 160)
        self.assertIn("mismatch", v["diagnosis"])
        self.assertIsNone(v["minutes"])

    def test_rapid_samples_and_loss_of_external_power(self):
        for i in range(30):
            self.assertIsNone(self.read(reading(100+i), raw(100+i), 100+i)["minutes"])
        self.assertEqual(self.read(reading(130), raw(130), 130)["minutes"], 101)
        detached = self.read(reading(131, ac=False, input=0, net=-120), raw(131), 131)
        self.assertIn("unplugged", detached["diagnosis"])
        self.assertEqual(detached["events"][0]["kind"], "detached")
        self.assertIsNone(detached["minutes"])
        self.assertIsNone(detached["average"])

    def test_no_adapter_serials_or_assumed_port_mapping(self):
        a = dict(AdapterVoltage=20000, Current=5000, Watts=100, SerialNumber="private")
        b = dict(AdapterDetails=a, BestAdapterIndex=1, AppleRawAdapterDetails=[
            dict(Watts=65), a, dict(Watts=65)], ExternalConnected=True)
        view = self.read(reading(100), b, 100, 100, port(86))
        self.assertNotIn("private", json.dumps(view))
        self.assertEqual([x["selected"] for x in view["adapters"]], [False, True, False])
        self.assertEqual(view["adapters"][1]["volts"], 20)
        self.assertEqual(view["adapters"][1]["amps"], 5)
        self.assertFalse(view["events"])
        self.assertNotIn("reconnections", view["diagnosis"])
        self.assertEqual(view["ports"][0]["name"], "USB-C 2")
        self.assertFalse(pi._port_rows([{}, None, {"PortTypeDescription": "HDMI"}]))

    def test_switches_and_observed_reconnects_only(self):
        self.read(reading(100), {}, 100, 100, port(88))
        v = self.read(reading(115, rated=65), {}, 115, 115, port(89))
        self.assertNotIn("reconnections", v["diagnosis"])
        v = self.read(reading(130), {}, 130, 130, port(90))
        self.assertCountEqual(v["diagnosis"], ["reconnections", "source_changes"])
        self.assertEqual(sum(e["count"] for e in v["events"] if e["kind"]=="reconnect"), 2)
        v = self.read(reading(145), {}, 145, 145, port(1))
        self.assertEqual(len(v["events"]), 4)
        for now in range(146, 800, 60):
            v = self.read(reading(now), {}, now)
        self.assertFalse(v["events"])

    def test_display_history_does_not_refresh_or_fill_missing_values(self):
        initial = self.read(reading(100), raw(10), 100)
        expected = dict(stamp=100, input=80, load=120, net=-40)
        self.assertEqual(initial["lastSample"], expected)
        initial["lastSample"]["input"] = 0
        missing = reading(110, input=None, rated=65)
        incomplete = self.read(missing, {}, 111)
        self.assertIsNone(missing["input"])
        self.assertIsNone(incomplete["minutes"])
        self.assertEqual(incomplete["lastSample"], expected)
        self.assertEqual(incomplete["sourceChangedAt"], 111)
        for r, now in [(reading(140, net=40), 140), (reading(260), 200), ({}, 280)]:
            self.assertEqual(self.read(r, {}, now)["lastSample"], expected)
        self.assertIsNone(self.read({}, {}, 281)["lastSample"])
        recovered = self.read(reading(282, input=0, net=-120, ac=False), {}, 282)
        self.assertEqual(recovered["lastSample"]["input"], 0)
        self.assertIsNone(self.read({}, {}, 250)["lastSample"])

    def test_transition_survives_event_list_rotation(self):
        self.read(reading(100), {}, 100)
        self.read(reading(100, rated=65), {}, 101)
        for t in range(102, 130):
            view = self.read(reading(100, rated=65), {}, t, t, port(t))
        self.assertFalse(any(e["kind"] == "rating" for e in view["events"]))
        self.assertEqual(view["sourceChangedAt"], 101)
        self.assertEqual(view["lastSample"]["stamp"], 100)

    def test_sample_is_additive_and_private(self):
        r = reading(100)
        with patch.object(pi._ports, "read", return_value=(None, [])), \
             patch.object(pi, "_monitor", pi.Monitor()), patch.object(pi.time,"time",return_value=100):
            pi.observe(r, raw(10))
        self.assertEqual(r.pop("intelligence")["state"], "fresh")
        self.assertEqual(r, reading(100))

    def test_expire_unavailable_registry(self):
        p = pi.Ports()
        p.snapshot = (100, port(1))
        p.due = float("inf")
        self.assertEqual(p.read(145)[0], 100)
        self.assertEqual(p.read(146), (None, []))

    def test_do_not_project_old_supply_across_transition(self):
        self.read(reading(100), raw(100), 100)
        v = self.read(reading(160, rated=65), raw(160), 160)
        self.assertEqual(v["average"]["load"], 120)
        self.assertIsNone(v["minutes"])
        self.assertNotIn("above_capacity", v["diagnosis"])
        v = self.read(reading(220, rated=65), raw(220), 220)
        self.assertEqual(v["minutes"], 101)
        self.assertIn("above_capacity", v["diagnosis"])

    def test_usb_disconnect_or_insufficient_counter_coverage(self):
        self.read(reading(100), raw(100), 100, 100, port(99))
        v = self.read(reading(160), raw(103), 160, 160, port(99, False))
        self.assertFalse(v["events"])
        self.assertIsNone(v["minutes"])
        self.assertNotIn("deficit", v["diagnosis"])

    def test_registry_parse_failure_isolated_and_gate_released(self):
        p = pi.Ports()
        p.gate.acquire()
        with patch.object(pi.subprocess, "check_output", return_value=b"<?xml invalid"):
            p._capture()
        self.assertFalse(p.gate.locked())
        self.assertEqual(p.snapshot, (None, []))
