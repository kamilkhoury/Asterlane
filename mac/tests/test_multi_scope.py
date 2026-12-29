"""Disposable private folders and local journal fixtures. Never mount a volume."""
from datetime import datetime, timezone
from pathlib import Path
import json
import tempfile
import threading
import time
from unittest import TestCase
from unittest.mock import patch

from asterlane_core import verification_scope as scope
from asterlane_core.verification_accounting import model_name
from bind_volume import bind
from sentinel86 import Book, Live, Monitor, meta


class MultiShareTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.support = self.home / "state"
        self.support.mkdir(mode=0o700)
        self.first = dict(name="Studio", key="a" * 64, endpoint="b" * 64)
        self.second = dict(name="Archive", key="a" * 64, endpoint="c" * 64)
        self.lane = "NAS " + self.second["endpoint"]

    def save(self, item, extra=True):
        with patch("bind_volume.describe", return_value=item):
            bind(None, self.support, True, additional=extra)

    def start(self):
        roots, drive = scope.integrity_roots(self.support, self.home, self.home / "Models")
        return Live(self.support, roots, threading.Event(), drive)

    def test_add_without_replacing_primary_or_probing(self):
        self.save(self.first, False)
        primary = self.support / scope.PROFILE
        before = primary.read_bytes()
        with patch("bind_volume.describe", return_value=self.second):
            bind(None, self.support, additional=True)
        self.assertEqual(set(self.support.iterdir()), {primary})
        self.save(self.second)
        self.assertEqual(primary.read_bytes(), before)
        with patch.object(scope, "share_id") as probe:
            live = self.start()
            view = live.snapshot()
            probe.assert_not_called()
        self.assertEqual(len(view["lanes"]), 4)
        self.assertEqual(live.drive.name, self.first["name"])
        self.assertEqual(live.shares[self.lane].name, self.second["name"])
        self.assertIsNone(view["recorded"])
        self.assertEqual(model_name(self.lane + "/Example/a.safetensors"), "Example")
        self.assertIsNone(model_name("NAS forged/Example/a.safetensors"))

    def test_independent_trust_and_removed_selection(self):
        self.save(self.second)
        live = self.start()
        self.assertIsNone(live.drive)
        with patch.object(scope, "describe", side_effect=[
            self.second, dict(self.second, key="a" * 63 + "0"), self.second
        ]) as probe:
            self.assertTrue(live.available(self.lane))
            self.assertFalse(live.available(self.lane))
            self.assertTrue(live.available(self.lane))
            (self.support / scope.binding_file(self.second)).unlink()
            self.assertFalse(live.available(self.lane))
            self.assertEqual(probe.call_count, 3)

    def test_corrupt_or_duplicate_selection_does_not_extend_scope(self):
        self.save(self.first, False)
        for conflict in (dict(self.first, name="Other"), dict(self.second, name="studio")):
            with self.assertRaises(FileExistsError):
                self.save(conflict)
        self.save(self.second)
        path = self.support / scope.binding_file(self.second)
        path.chmod(0o644)
        live = self.start()
        self.assertEqual(set(live.shares), {scope.PRIMARY})
        self.assertEqual(live.snapshot()["rejected130"], 1)
        path.chmod(0o600)
        path.write_text(json.dumps(dict(self.second, endpoint="e" * 64)))
        self.assertNotIn(self.lane, self.start().shares)
        path.unlink()
        path.symlink_to(self.support / scope.PROFILE)
        self.assertNotIn(self.lane, self.start().shares)

    def test_link_loss_keeps_last_signed_observation(self):
        self.save(self.second)
        live = self.start()
        book = Book(self.support / "Integrity86")
        for name in (scope.PRIMARY, self.lane):
            for inode in (1, 2):
                book.append({name + "/one": dict(state="Recorded", hash="d" * 64,
                                                 meta=[1, 2, 3, 4, 5, 6, inode], at=inode)})
        self.assertEqual(set(book.nas_aliases), {"Drive 1/one", self.lane + "/one"})
        replay = Book.open_witness(book.dir, book.log, book.pin)
        self.assertEqual(replay.nas_aliases, book.nas_aliases)
        before = book.log.read_bytes()
        monitor = Monitor(self.support, live.roots, threading.Event())
        monitor.book = book
        with patch.object(scope, "share_id", return_value="f" * 64):
            monitor.scan()
        self.assertEqual(book.log.read_bytes(), before)

    def test_changed_endpoint_blocks_commit_after_read(self):
        self.save(self.second)
        live = self.start()
        root = self.home / "Weights"
        root.mkdir()
        f = root / "small"
        f.write_bytes(b"content")
        key = self.lane + "/small"
        live.roots[self.lane] = root
        live.book = Book(self.support / "Integrity86")
        from asterlane_core.verification_accounting import Coverage
        coverage = Coverage()
        identity = meta(f.stat())
        coverage.add(key, identity, "first")
        lane = live.lanes[self.lane]
        lane.update(todo=[(1, 7, key, identity)], _coverage=coverage, off=False, at=int(time.time()))
        def attached(_):
            if lane["state"] == "Recording":
                live.stop.set()
                return False
            return True
        with patch.object(live, "available", side_effect=attached):
            thread = threading.Thread(target=live.stream, args=(self.lane,), daemon=True)
            thread.start()
            thread.join(3)
            self.assertFalse(thread.is_alive())
        self.assertFalse(live.fail)
        self.assertTrue(lane["off"])
        self.assertFalse(live.book.rows)

    def test_status_is_fresh_bounded_and_sanitized(self):
        read = lambda: scope.catalog_health(self.support)
        self.assertEqual(read()["state"], "unavailable")
        state = self.home / "Model Library/state"
        state.parent.mkdir(mode=0o700)
        state.mkdir(mode=0o700)
        path = state / "health.json"
        def put(ago):
            stamp = datetime.fromtimestamp(time.time() - ago, timezone.utc).isoformat()
            path.write_text(json.dumps(dict(state="ok", finished=stamp, extra="omit")))
            path.chmod(0o600)
        put(2)
        self.assertEqual(read()["state"], "ok")
        self.assertEqual(set(read()), {"state", "updated", "last"})
        put(380)
        self.assertEqual(read()["state"], "stale")
        put(-90)
        self.assertEqual(read()["state"], "invalid")
        path.write_text("not JSON")
        self.assertEqual(read()["state"], "invalid")

    def test_shared_route_needs_all_endpoints(self):
        from asterlane_core.verification import _path
        view = dict(route="en0", speed=1000)
        proof = dict(age=1, names=["A"])
        sample = {"downloads85": {"connections": [dict(via="en0", ts=99, smb124=proof)]}}
        self.assertTrue(_path(sample, view, ("A", "B"), 100)["uncertain"])
        proof["names"].append("B")
        self.assertEqual(_path(sample, view, ("A", "B"), 100), view)
        self.assertTrue(_path(sample, view, ("A", "B"), 120)["uncertain"])

    def test_external_card_approval_is_primary_only(self):
        from asterlane_core import card_evidence as evidence
        from types import SimpleNamespace

        key = "Drive 1/00 Model Cards.html"
        for publisher in [*evidence.PUBLISHERS, "unknown"]:
            proof = dict(publisher=publisher, shortcut="seen", page="body")
            book = SimpleNamespace(rows={key: dict(card124=proof)})
            row = dict(state="Changed", hash="prior", observed="seen",
                       observedMeta=list(range(7)), review105=dict(action="acknowledge"),
                       card124=proof)
            evidence.observe_card(book, key, row)
            self.assertEqual(bool(book.card_approvals), publisher != "unknown")
            evidence.observe_card(book, self.lane + "/00 Model Cards.html", row)
            self.assertFalse(any(k.startswith(self.lane) for k in book.card_approvals))


class ChannelPacingTests(TestCase):
    def setUp(self):
        from asterlane_core.verification import ReadBudget

        self.budget = ReadBudget(("Store",))
        self.routes = {"Store": {"en1"}}
        self.wifi = dict(name="en1", speed=400)
        self.cost = dict(wifi=True, available=True, constrained=False, expensive=False)
        self.view = dict(mode="Auto", enabled=True, route="en2", rx=0, tx=0,
                         speed=1000, ssh=0, external=0, active=0)
        self.sample = dict(
            bandwidth107=self.view, cpu=24, pressure="Normal", thermal="Nominal",
            power=dict(stamp=99, ac=True), links={"en1": [0, 0], "en2": [0, 0]},
            radio=dict(stamp=99, adapters={"en1": ["Wi-Fi", "active", None],
                                          "en2": ["Ethernet", "active", 1000]}, wifi=self.wifi),
            costs94=dict(wireless=self.cost))

    def tick(self, t, stage=0, age=0):
        self.view["ts"] = t
        self.wifi["stamp"] = t - age
        self.budget.observe(self.sample, stage, now=t, wall=t, paths=(self.routes, t + 5))
        return self.budget.current(t)[0]

    def test_unranked_idle_channel(self):
        from asterlane_core.smb_sessions import MountCache
        from universal import flows

        cache = MountCache()
        raw = ("kernel_task.0,1,2,\n"
               "tcp4 192.0.2.1:51234<->192.0.2.2:445,0,0,\n"
               "app.42,1,2,\n"
               "tcp4 192.0.2.3:51234<->192.0.2.2:445,0,0,")
        smb, top = {}, []
        flows(raw, {}, 5, endpoints=top, details=[], smb=smb)
        self.assertEqual(top, [])
        cache.next_check = 200
        cache.result = 99, {"192.0.2.2": ["Store"]}
        with patch("asterlane_core.smb_sessions.time.monotonic", return_value=100), \
                patch("asterlane_core.smb_sessions.time.time", return_value=100):
            self.assertEqual(cache.match(top, smb, 99), {})
            self.assertEqual(cache.paths({"192.0.2.1": "en1"}, 99), (self.routes, 108))
            self.assertFalse(cache.paths({}, 75)[0])
            cache.observed = 91, smb
            self.assertFalse(cache.paths({}, 99)[0])
            cache.observed, cache.result = (99, smb), (80, cache.result[1])
            self.assertFalse(cache.paths({}, 99)[0])

    def test_wireless_route_uses_its_own_fresh_counters(self):
        self.assertEqual(self.tick(100), 8)
        self.wifi["speed"] = 450
        self.assertEqual(self.tick(104), 12)
        self.assertIn("en1", self.budget.explain(104)["release"])
        self.assertEqual(self.tick(108), 18)
        self.sample["links"]["en1"] = [30_000_000, 0]
        self.assertEqual(self.tick(110), 0)

    def test_stale_or_ambiguous_links_yield(self):
        self.tick(100)
        self.assertGreater(self.tick(104), 8)
        self.assertLessEqual(self.budget.current(109)[0], 8)
        self.assertLessEqual(self.tick(110, age=6), 8)
        self.assertIn("unconfirmed", self.budget.current(110)[1])
        self.routes["Store"].add("en2")
        self.assertLessEqual(self.tick(114), 8)
        self.routes["Store"] = {"en1"}
        self.cost["expensive"] = True
        self.assertLessEqual(self.tick(118), 8)
        self.cost["expensive"] = False
        self.assertLessEqual(self.tick(120), 8)
        self.assertGreater(self.tick(124), 8)

    def test_workload_and_power_limits_remain_authoritative(self):
        self.tick(100)
        self.assertGreater(self.tick(104), 8)
        self.view["ssh"] = 80_000
        self.assertLessEqual(self.tick(106), 8)
        for t in range(108, 124, 2):
            self.assertLessEqual(self.tick(t), 6.25)
        self.view["ssh"] = 0
        self.assertLessEqual(self.tick(124, stage=3), 8)
        self.assertEqual(self.budget.current(124)[1], "Checkpoint protection")

    def full_idle(self, middle=146, **capacity):
        self.sample["chargePlan"] = dict(stage=0, stale=False)
        power = self.sample["power"]
        power.update(stamp=100, level=100, change5=0, actual=7731, full=7734,
                     voltage=12618, fullCharge=True, charging=False, net=0, current=0)
        power.update(capacity)
        for t in range(100, 190, 2):
            if t == middle:
                power["stamp"] = t
            self.tick(t)
        power.update(stamp=190, net=-.19)
        return power

    def test_one_small_full_ac_fluctuation(self):
        for net, current in ((-.19, 0), (0, -14), (-.18, -14), (-.25, 0)):
            with self.subTest(net=net, current=current):
                self.setUp()
                p = self.full_idle()
                p.update(net=net, current=current)
                self.assertGreater(self.tick(190), 8)
                self.assertEqual(self.budget.current(190)[1], "Stable full charge on AC")
                self.assertFalse(self.budget.explain(190)["probe"])
                self.assertGreater(self.tick(192), 8)  # Same sensor stamp.
                self.assertEqual((p["net"], p["current"]), (net, current))
                p["stamp"] = 194
                self.assertLessEqual(self.tick(194), 8)  # Second distinct loss.

    def test_full_ac_evidence_boundaries(self):
        for changes in (dict(net=-.26), dict(current=-20), dict(current=1),
                        dict(voltage=None), dict(actual=None), dict(actual=7730),
                        dict(full=7735), dict(change5=-1), dict(level=99), dict(ac=False),
                        dict(fullCharge=False), dict(charging=True), dict(stamp=189),
                        dict(stamp=146), dict(stamp=145), dict(stamp=89)):
            with self.subTest(changes=changes):
                self.setUp()
                self.full_idle().update(changes)
                self.assertLessEqual(self.tick(190), 8)
        for case in (dict(middle=None), dict(actual=7600), dict(actual=1999, full=2000)):
            with self.subTest(case=case):
                self.setUp()
                self.full_idle(**case)
                self.assertLessEqual(self.tick(190), 8)

    def test_full_ac_respects_other_protections(self):
        for stage in (1, 2, 3):
            self.setUp()
            self.full_idle()
            self.sample["chargePlan"]["stage"] = stage
            self.assertLessEqual(self.tick(190, stage), 8)
        for guard in (dict(held=True), dict(responseHold122=True), dict(cpu=75),
                      dict(thermal="Fair"), dict(pressure="Elevated"),
                      dict(chargePlan=dict(stage=0, stale=True))):
            with self.subTest(guard=guard):
                self.setUp()
                self.full_idle()
                self.sample.update(guard)
                self.assertLessEqual(self.tick(190), 8)

    def full_charge(self, stage=1, **overrides):
        self.wifi["speed"] = 866
        power = self.sample["power"]
        power.update(level=100, ac=True, change5=0, actual=7646, full=7724,
                     net=3.64, current=339, charging=True, fullCharge=False)
        power.update(overrides)
        for t in range(100, 192, 2):
            self.sample["radio"]["stamp"] = t
            if t in (100, 146, 190):
                power["stamp"] = t
            rate = self.tick(t, stage)
            if t < 190:
                self.assertLessEqual(rate, 8)
        return rate

    def test_full_ac_requires_stable_raw_samples(self):
        for changes in ({}, dict(net=4.75), dict(net=0, current=0, charging=False, fullCharge=True)):
            with self.subTest(changes=changes):
                self.setUp()
                self.assertEqual(self.full_charge(**changes), 12)
                info = self.budget.explain(190)
                self.assertEqual((info["count"], info["span"], info["gain"]), (3, 90, 0))
                self.assertEqual(info["reason"], "Steady full charge on AC")
                self.assertFalse(info["probe"])
                self.assertEqual(self.tick(194, 1), 12)
                self.assertLessEqual(self.budget.current(199)[0], 8)
        for changes in (dict(actual=7240), dict(actual=None), dict(level=99), dict(change5=None),
                        dict(net=0, current=0), dict(current=0), dict(net=-.01, current=-1),
                        dict(ac=False), dict(charging=False)):
            with self.subTest(changes=changes):
                self.setUp()
                self.assertLessEqual(self.full_charge(**changes), 8)
        for stage in (2, 3):
            self.setUp()
            self.assertLessEqual(self.full_charge(stage=stage), 8)

    def test_distinct_samples_and_stage_limits(self):
        self.wifi["speed"] = 866
        power = self.sample["power"]
        power.update(stamp=100, level=100, change5=0, actual=7646, full=7724,
                     net=4.75, current=400, charging=True)
        for t in range(100, 192, 2):
            if t == 160:
                power["stamp"] = t
            self.assertEqual(self.tick(t, 1), 8)
        self.assertEqual(self.budget.explain(190)["count"], 2)
        power["stamp"] = 192
        self.wifi["speed"] = 400
        self.assertEqual(self.tick(192, 1), 9)  # half the normal Wi-Fi budget
        power.update(stamp=194, net=16, current=1300)
        self.tick(194, 1)
        self.wifi["speed"] = 866
        power.update(stamp=196)
        self.assertGreater(self.tick(196, 1), 12)  # ordinary strong charging
        self.assertEqual(self.tick(198, 3), 8)

    def test_plateau_withdrawal(self):
        for change in (dict(actual=7645), dict(full=7725), dict(current=-1), dict(net=-.01),
                       dict(level=99), dict(ac=False), dict(change5=-1), dict(stamp=191, net=None),
                       dict(stamp=190, net=5), dict(stamp=189), dict(stamp=193), dict(stamp=91)):
            with self.subTest(change=change):
                self.setUp()
                self.assertEqual(self.full_charge(), 12)
                self.sample["power"].update({"stamp": 192, **change})
                self.assertLessEqual(self.tick(192, 1), 8)
        for guard in (dict(pressure="Elevated"), dict(thermal="Fair"), dict(cpu=75),
                      dict(held=True), dict(responseHold122=True), dict(chargePlan=dict(stale=True))):
            self.setUp()
            self.assertEqual(self.full_charge(), 12)
            self.sample.update(guard)
            self.assertLessEqual(self.tick(192, 1), 8)
        self.setUp()
        self.full_charge()
        self.sample["links"]["en1"] = [55_000_000, 0]
        self.assertEqual(self.tick(192, 1), 0)
        self.sample["links"]["en1"] = [0, 0]
        self.assertLessEqual(self.tick(194, 2), 8)

    def test_slow_reads_and_fresh_recovery(self):
        self.tick(100)
        self.assertEqual(self.tick(104), 12)
        self.budget.slow_read(104, .349)
        self.assertEqual(self.budget.current(104)[0], 12)
        self.budget.slow_read(104, .35)
        self.assertEqual(self.budget.explain(104)["next"], 2)
        self.assertEqual(self.budget.current(105), (8, "Slow NAS read"))
        self.assertEqual(self.budget.current(106), (8, "Waiting for fresh telemetry"))
        self.assertEqual(self.tick(108), 12)
        self.budget.slow_read(114, .4)
        self.tick(114)
        self.assertEqual(self.budget.explain(114)["next"], 10)
        for t in range(116, 124, 2):
            self.assertLessEqual(self.tick(t), 8)
        self.assertEqual(self.tick(124), 12)
        self.budget.slow_read(125, 1)
        self.assertEqual(self.budget.explain(125)["next"], 10)
        self.budget.slow_read(124.5, .4)
        self.assertEqual(self.budget.explain(125)["next"], 10)
