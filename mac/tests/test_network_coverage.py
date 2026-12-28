import sqlite3
import unittest

from asterlane_core.network_coverage import compare, summary


class Coverage(unittest.TestCase):
    key = (42, "711", "TCP", 2345, "192.0.2.1", 443, "192.0.2.2")
    before = {"en0": (1000, 100)}
    after = {"en0": (2000, 100)}

    def measure(self, **kw):
        data = dict(ts=100, seconds=5, collector="local", prior=self.before,
                    links_now=self.after, old={}, current={}, incomplete=False)
        return compare(**(data | kw))

    def test_link_only_direction(self):
        result = self.measure()
        self.assertTrue(result["unmatchedRx"])
        self.assertFalse(result["unmatchedTx"])
        self.assertEqual(result["linkRx"], 1000)
        self.assertEqual(result["tcpSeen"], 0)

    def test_layers_and_loopback(self):
        key = self.key
        local = key[:4] + ("::1", 443, "::1")
        out = self.measure(old={key:(100, 20),local:(1, 1)},
                           current={key:(250, 20), local:(1000, 10)})
        self.assertEqual(out["socketRx"], 150)
        self.assertFalse(out["unmatchedRx"])
        self.assertEqual(out["socketTx"], 0)
        first = self.measure(current={key:(250,20)})
        self.assertEqual(first["tcpSeen"], 1)
        self.assertEqual(first["socketRx"], 0)

    def test_missing_reset_and_churn(self):
        for links in (None, {"en1":(2000, 1)}, {"en0":(0, 5)}):
            out = self.measure(links_now=links)
            self.assertIsNone(out["unmatchedRx"])
            self.assertIsNone(out["linkRx"])
        for out in (self.measure(incomplete=True), self.measure(seconds=0),
                    self.measure(seconds=19), self.measure(old={self.key:(10,1)},current={self.key:(0,1)})):
            self.assertIsNone(out["socketRx"])
            self.assertIsNone(out["unmatchedRx"])

    def test_coarse_ownership_does_not_erase_aggregate(self):
        key = (42, "ps-Mon") + self.key[2:]
        out = self.measure(old={key:(1,1)},current={key:(100,1)})
        self.assertEqual(out["state"], "partial")
        self.assertEqual(out["socketRx"], 99)
        self.assertFalse(out["unmatchedRx"])

    def test_reader_expires_and_omits_identity(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("create table coverage_latest(slot,ts,state,rx,tx)")
        db.execute("insert into coverage_latest values(1,100,'partial',1,null)")
        self.assertEqual(summary(db,117), dict(state="partial", scope="sampled",
                         ts=100, unmatchedRx=True, unmatchedTx=None))
        for now in (99,118):
            self.assertEqual(summary(db,now), {"state":"unavailable"})
