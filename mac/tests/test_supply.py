"""Boundary cases for adapter evidence and independently observed supply changes."""
import json
import unittest
from unittest.mock import patch

from asterlane_core import power_intelligence as pi, supply


def option(watts, mv=20000):
    return {"Voltage (mV)": mv, "Max Current (mA)": watts * 1000000 // mv,
            "Max Power (mW)": watts * 1000, "UUID": "restricted"}


def pd(n, watts, winning=False):
    data = dict(PowerSourceName="USB-PD", ParentPortNumber=n,
                ParentPortTypeDescription="USB-C", PowerSourceOptions=[option(15), option(watts)])
    if winning:
        data["WinningPowerSourceOption"] = option(watts)
    return data


def frame(t, i=0, watts=65, **attributes):
    r = dict(ac=True, level=85, input=50, load=80, net=-30, stamp=t, rated=watts,
             voltage=12000, full=7300)
    desc = dict(Watts=watts, Current=watts*50, AdapterVoltage=20000)
    raw = dict(AdapterDetails=dict(desc, **attributes), AppleRawAdapterDetails=[desc, desc],
               BestAdapterIndex=i, ExternalConnected=True,
               PowerTelemetryData=dict(SystemLoadAccumulatorCount=t, SystemPowerInAccumulatorCount=t,
                                       AccumulatedSystemLoad=t*80000, AccumulatedSystemPowerIn=t*50000))
    return r, raw


class SourceTests(unittest.TestCase):
    def test_conflicting_adapter_fields_do_not_select_or_record(self):
        for field, value in [("AdapterVoltage", 15000), ("Current", 3000), ("Watts", 100)]:
            monitor = pi.Monitor()
            monitor.observe(*frame(100, watts=100), 100)
            bad = monitor.observe(*frame(160, **{field: value}), 160)
            self.assertFalse(any(x["selected"] for x in bad["adapters"]))
            self.assertIsNone(bad["minutes"])
            self.assertFalse(bad["events"])
            self.assertIn("mismatch", bad["diagnosis"])

    def test_equal_watt_change_ends_forecast_and_marks_history(self):
        read = pi.Monitor().observe
        read(*frame(100), 100)
        self.assertIsNotNone(read(*frame(160), 160)["minutes"])
        change = read(*frame(180, i=1), 180)
        self.assertEqual(change["events"][0]["kind"], "source")
        self.assertTrue(change["average"]["mixed"])
        self.assertEqual(change["sourceChangedAt"], 180)
        self.assertIsNone(change["minutes"])
        resumed = read(*frame(220, i=1), 220)
        self.assertNotIn("mixed", resumed["average"])
        self.assertIsNotNone(resumed["minutes"])

    def test_stale_future_and_missing_do_not_create_rating_events(self):
        for stamp in (80, 201, None):
            read = pi.Monitor().observe
            read(*frame(140), 140)
            r, raw = frame(185, watts=100)
            r["stamp"] = stamp
            bad = read(r, raw, 200)
            self.assertFalse(bad["events"])
            self.assertFalse(bad["adapters"])
            restored = read(*frame(210), 210)
            self.assertFalse(restored["events"])
            self.assertNotIn("source_changes", restored["diagnosis"])

    def test_held_change_drops_forecast_until_fresh(self):
        read = pi.Monitor().observe
        read(*frame(100), 100)
        self.assertIsNotNone(read(*frame(160), 160)["minutes"])
        held = read(*frame(160, i=1), 180)
        self.assertFalse(held["events"])
        self.assertIsNone(held["minutes"])

    def test_conflicting_port_and_active_contract(self):
        snapshot = supply.Timeline().record(100, *supply.elections([pd(1, 65, True)]), "periodic")
        view = pi.Monitor().observe(*frame(100, watts=100), 100, topology=snapshot)
        self.assertEqual(view["supply"]["state"], "conflict")
        self.assertFalse(view["supply"]["ports"][0]["selected"])
        self.assertTrue(snapshot["ports"][0]["selected"])

    def test_fallback_during_a_single_presentation_frame(self):
        read = pi.Monitor().observe
        read(*frame(100, watts=100), 100)
        read(*frame(145, watts=100), 145)
        log = supply.Timeline()
        log.record(145, *supply.elections([pd(2, 100, True)]), "notifications")
        log.record(146, *supply.elections([pd(1, 65, True)]), "notifications")
        topology = log.record(147.29, *supply.elections([pd(2, 100, True)]), "notifications")
        data = read(*frame(150, watts=100), 150, topology=topology)
        self.assertTrue(data["average"]["mixed"])
        self.assertEqual(data["sourceChangedAt"], 147.29)
        self.assertIn("source_changes", data["diagnosis"])
        self.assertIsNone(data["minutes"])
        self.assertEqual(data["supply"]["events"][0]["seconds"], 1.29)


class SupplyTests(unittest.TestCase):
    def test_port_order_is_independent_of_adapter_array(self):
        for order in ([pd(3, 65), pd(2, 100, True), pd(1, 65)],
                      [pd(2, 100, True), pd(1, 65), pd(3, 65)]):
            state, ports = supply.elections(order)
            self.assertEqual(state, "selected")
            self.assertEqual([p["watts"] for p in ports], [65, 100, 65])
            self.assertEqual([p["name"] for p in ports if p["selected"]], ["USB-C 2"])
            self.assertNotIn("restricted", json.dumps(ports))
            self.assertEqual((ports[1]["volts"], ports[1]["amps"]), (20, 5))

    def test_ambiguous_or_invalid_contracts(self):
        wrong = pd(2, 100, True)
        wrong["WinningPowerSourceOption"] = option(80)
        for candidates in ([wrong], [pd(2, 100, True), pd(3, 65, True)],
                           [pd(1, 100, True), pd(1, 100)]):
            state, ports = supply.elections(candidates)
            self.assertEqual(state, "conflict")
            self.assertFalse(any(p["selected"] for p in ports))
        self.assertEqual(supply.elections([{}, None, pd(1, -2)])[0], "unknown")
        with self.assertRaises(ValueError):
            supply.elections({})

    def test_loss_return_then_new_contract(self):
        log = supply.Timeline()
        def record(t, *data):
            return log.record(t, *supply.elections(list(data)), "notifications")["events"]
        self.assertEqual(record(100, pd(2, 100, True)), [])
        self.assertEqual(record(101, pd(1, 65))[0]["kind"], "lost")
        self.assertEqual(record(101.4, pd(1, 65, True))[0]["kind"], "switch")
        result = record(102.3, pd(2, 80, True))[0]
        self.assertEqual((result["kind"], result["seconds"]), ("recovery", 1.3))
        events = record(105, pd(2, 100, True))
        self.assertEqual(events[0]["kind"], "rating")
        self.assertEqual(len(record(106, pd(2, 100, True))), 4)
        self.assertEqual(record(80, pd(1, 65, True)), [])
        self.assertEqual(record(180, pd(2, 100, True)), [])

    def test_expired_or_unavailable_counters_do_not_create_a_switch(self):
        log = supply.Timeline()
        log.record(100, *supply.elections([pd(2, 100, True)]), "notifications")
        self.assertFalse(log.record(101, "unavailable", [], "notifications")["events"])
        snap = log.record(103, *supply.elections([pd(1, 65, True)]), "notifications")
        self.assertFalse(snap["events"])
        watcher = supply.Watcher()
        watcher.due = float("inf")
        watcher.snapshot = snap
        live = watcher.read(115, [dict(name="USB-C 1", display=True)])
        self.assertTrue(live["ports"][0]["display"])
        self.assertEqual(watcher.read(115.01, [])["state"], "unavailable")
        self.assertEqual(watcher.read(102, [])["state"], "unavailable")

    def test_periodic_fallback_and_registry_timeout(self):
        watch = supply.Watcher()
        watch.until = 10
        with patch.object(supply, "_register", return_value=None), \
             patch.object(supply, "_read", side_effect=OSError), \
             patch.object(supply.time, "sleep"), \
             patch.object(supply.time, "monotonic", side_effect=[1, 20]):
            watch._watch()
        self.assertEqual(watch.snapshot["state"], "unavailable")
        self.assertEqual(watch.snapshot["mode"], "periodic")
