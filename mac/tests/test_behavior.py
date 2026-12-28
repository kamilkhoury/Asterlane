"""Artificial counters in a disposable ledger. No Internet connection or live state."""

from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from asterlane_core import behavior, connection_history as ledger


class BehaviorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.marker = self.root / "record-connections"
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)
        self.db = ledger._open(self.root)
        self.addCleanup(self.db.close)
        self.t = int(time.time()) - 15
        self.scope = (50, "778", "TCP", 49919, "8.8.8.8", 443, "192.0.2.3")
        self.monitor = behavior.Behavior(self.root)

    def seed(self, count=16, tool="git", rate=32*1024, age=100):
        with self.db:
            for i in range(count):
                self.db.execute(ledger.INSERT, ledger.event(
                    self.t-age-i, "activity", tool=tool, peer="1.1.1.1", pid=36, birth="444",
                    proto="TCP", port=44000+i, remote=443, seconds=10, deltaTx=10*rate))

    def send(self, i, key=None, *, name="git-remote", rate=behavior.MIN_RATE, received=1,
             interval=5, continuity=True):
        with self.db:
            row = (received*i, rate*i*interval, name, "Git", name)
            return self.monitor.observe(self.db, self.t+interval*i, {key or self.scope:row}, continuity)

    def series(self, key=None, **kwargs):
        self.monitor = behavior.Behavior(self.root)
        return [self.send(i, key, **kwargs) for i in range(4)]

    def test_thresholds_and_expiry(self):
        self.seed()
        a, b, c, d = self.series()
        self.assertTrue(all(s["state"] == "watching" for s in (a, b, c)))
        finding, = d["reviews"]
        self.assertEqual(finding["baseline"], 32768)
        self.assertEqual(finding["rate"], 131072)
        self.assertEqual(finding["seconds"], 15)
        self.assertEqual(finding["bytes"], 15*131072)
        self.assertTrue(finding["guarded"])
        self.assertIn("deferred", behavior.hold(self.root,"git"))
        self.assertEqual(behavior.hold(self.root,"curl"), behavior.UNAVAILABLE)
        self.assertIsNone(behavior.hold(self.root,"ssh"))
        with patch.object(time, "time", return_value=finding["until"]):
            self.assertEqual(behavior.hold(self.root,"git"), behavior.UNAVAILABLE)
        with patch.object(time,"time",return_value=self.t):
            self.assertEqual(behavior.hold(self.root,"git"), behavior.UNAVAILABLE)
        self.send(4,rate=0)
        self.assertEqual(behavior.hold(self.root,"git"), behavior.UNAVAILABLE)

    def test_false_positive_boundaries(self):
        self.seed(15)
        status = self.series()[-1]
        self.assertEqual(status["state"], "learning")
        self.assertEqual((status["eligible"],status["trained"]),(1,0))
        self.seed(1)
        for kwargs in [{"rate":131071}, {"interval":4}, {"received":5*65536}, {"name":"ssh"},
                       {"name":"Other"}, {"continuity":False}, {"interval":19}]:
            self.assertFalse(self.series(**kwargs)[-1]["reviews"])
        for index, bad in [(0,0),(1,None),(1,"ps-unknown"),(3,445),(5,445),(4,"127.0.0.1"),
                           (4,"1.1.1.1"),(4,"ff02::1"),(4,"::1")]:
            key = list(self.scope)
            key[index] = bad
            self.assertFalse(self.series(tuple(key))[-1]["reviews"])
        self.seed(1,rate=131072)
        self.assertFalse(self.series()[-1]["reviews"])

    def test_change_reset_gap_and_workload_isolation(self):
        self.seed()
        self.series()
        replacement = (50,"900",*self.scope[2:])
        self.assertFalse(self.send(4, replacement)["reviews"])
        self.series()
        self.assertFalse(self.send(4, rate=0)["reviews"])
        self.series()
        self.assertFalse(self.send(4, received=0)["reviews"])
        self.series()
        self.assertFalse(self.send(4, continuity=False)["reviews"])
        self.assertEqual(behavior.hold(self.root,"git"), behavior.UNAVAILABLE)
        self.seed(tool="Safari")
        browser, = self.series(name="Safari")[-1]["reviews"]
        self.assertFalse(browser["guarded"])
        self.assertIsNone(behavior.hold(self.root,"Safari"))

    def test_bounded_results_and_retention(self):
        self.seed(age=8*86400)
        status = self.series()[-1]
        self.assertEqual(status["state"], "learning")
        self.assertEqual((status["eligible"],status["trained"]),(1,0))
        self.seed(count=160)
        self.monitor=behavior.Behavior(self.root)
        with self.db:
            for i in range(4):
                rows = {(*self.scope[:3], p, *self.scope[4:]):(0, 999999*i, "git", "Git", "git")
                        for p in range(5000,5020)}
                result=self.monitor.observe(self.db,self.t+5*i,rows,True)
        self.assertEqual((len(result["reviews"]),result["hidden"]),(8,12))
        self.assertEqual(result["reviews"][0]["samples"],128)
        self.assertEqual(len(self.monitor.findings), 20)
        self.assertIs(result["reviews"][0], self.monitor.findings[0])

    def test_delayed_retry_requires_new_valid_sample(self):
        self.seed()
        self.series()
        after = self.t+15
        retry = (behavior.advice(self.root, "git")[1], after, time.monotonic())
        wait = lambda: behavior.advice(self.root, "git", retry=retry)[0]
        self.assertEqual(wait(), behavior.UNAVAILABLE)
        with patch.object(time, "time", return_value=after+5):
            self.send(4)
            self.assertIn("deferred", wait())
        with patch.object(time, "time", return_value=after+10):
            self.send(5, rate=105000)
            self.assertIsNone(wait())
            self.assertEqual(behavior.hold(self.root, "git", fresh_after=after), behavior.UNAVAILABLE)
        with patch.object(time, "time", return_value=after+15):
            self.send(6, rate=0)
            self.assertEqual(wait(), behavior.UNAVAILABLE)
        with patch.object(time, "time", return_value=after+60):
            self.assertEqual(wait(), behavior.UNAVAILABLE)

    def test_rolled_back_table_and_recovery(self):
        self.seed()
        self.db.execute("BEGIN")
        self.monitor.observe(self.db, self.t, {}, False)
        self.db.rollback()
        self.assertEqual(behavior.hold(self.root, "git"), behavior.UNAVAILABLE)
        self.send(1, continuity=False)
        self.assertEqual(behavior.hold(self.root, "git"), behavior.UNAVAILABLE)
        self.send(3)
        self.assertIsNone(behavior.hold(self.root, "git"))

    def test_guard_reads_only_committed_private_decisions(self):
        self.seed()
        self.series()
        with self.db:
            self.db.execute("UPDATE outbound_review SET tools='[]'")
            self.assertIn("deferred", behavior.hold(self.root, "git"))
        self.assertEqual(behavior.hold(self.root, "git"), behavior.UNAVAILABLE)
        self.marker.chmod(0o644)
        self.assertIn("unavailable",behavior.hold(self.root,"git"))
        self.marker.chmod(0o600)
        with self.db:
            self.db.execute("UPDATE outbound_review SET tools='broken'")
        self.assertIn("unavailable",behavior.hold(self.root,"git"))
        self.assertEqual(self.db.execute("PRAGMA quick_check").fetchone()[0], "ok")

    def test_per_tool_readiness(self):
        self.seed(tool="git")
        self.seed(tool="curl")
        state = self.series(name="ssh")[-1]
        self.assertFalse(state["available"])
        self.assertEqual(state["guardTools"]["git"], "unavailable")
        self.assertEqual(behavior.hold(self.root, "npm"), behavior.UNAVAILABLE)
        state = self.series(name="npm")[-1]
        self.assertEqual(state["guardTools"]["npm"], "learning")
        self.assertFalse(state["available"])
        state = self.series(name="curl", rate=5)[-1]
        self.assertEqual(state["guardTools"], {"curl": "ready", "git": "unavailable"})
        self.assertIsNone(behavior.hold(self.root, "curl"))
        self.assertEqual(behavior.hold(self.root, "git"), behavior.UNAVAILABLE)
        self.assertFalse(self.send(4, name="curl", rate=0)["available"])

    def test_flow_union_and_disappearance(self):
        self.seed()
        sibling = (51, *self.scope[1:])

        def sample(i, sends):
            rows = {k:(i, sent*1000000, "git", "Git", "git") for k, sent in sends.items()}
            with self.db:
                return self.monitor.observe(self.db, self.t+i*5, rows, i > 0)

        for change in ("quiet", "missing", "reset", "reused", "restart"):
            with self.subTest(change=change):
                for i in range(4):
                    state = sample(i, {self.scope:i, sibling:i})
                self.assertEqual(len(state["reviews"]), 2)
                ticket = behavior.advice(self.root, "git")[1]
                retry = ticket, self.t+15, time.monotonic()
                flows = {self.scope:4, sibling:3}
                if change == "missing":
                    flows.pop(sibling)
                if change == "reset":
                    flows[sibling] = 0
                if change == "reused":
                    flows[(51,"998",*sibling[2:])] = flows.pop(sibling)
                if change == "restart":
                    self.monitor = behavior.Behavior(self.root)
                sample(4, flows)
                sample(5, flows)
                with patch.object(time, "time", return_value=self.t+25):
                    reason = behavior.advice(self.root, "git", retry=retry)[0]
                    self.assertEqual(reason, None if change == "quiet" else behavior.UNAVAILABLE)

    def test_new_finding_retires_previous_ticket(self):
        self.seed()
        sibling = (51, *self.scope[1:])
        with self.db:
            for i in range(6):
                rows = {self.scope:(i, 1000000*min(4,i),"git","Git","git"),
                        sibling:(i, 1000000*min(3,max(i-1,0)),"git","Git","git")}
                self.monitor.observe(self.db, self.t+5*i, rows, i > 0)
                if i == 3:
                    prior = self.monitor.watch["git"][2]
                if i == 4:
                    current = self.monitor.watch["git"][2]
                    self.assertNotEqual(current, prior)
        with patch.object(time, "time", return_value=self.t+25):
            retry = (prior, self.t+15, time.monotonic()-1)
            self.assertEqual(behavior.advice(self.root, "git", retry=retry)[0], behavior.UNAVAILABLE)
            self.assertIsNone(behavior.advice(self.root, "git", retry=(current, *retry[1:]))[0])

    def test_boot_clock_and_permission_change(self):
        self.seed()
        self.series(rate=5)
        self.assertIsNone(behavior.hold(self.root,"git"))
        with patch.object(behavior, "_boot", return_value="other"):
            self.assertEqual(behavior.hold(self.root,"git"), behavior.UNAVAILABLE)
        with patch.object(time, "monotonic", return_value=time.monotonic()+behavior.TTL):
            self.assertEqual(behavior.hold(self.root,"git"), behavior.UNAVAILABLE)
        self.marker.rename(self.root/"prior")
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)
        self.assertEqual(behavior.hold(self.root, "git"), behavior.UNAVAILABLE)
