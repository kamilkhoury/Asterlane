"""Socket fixtures. No traffic, files, lookup requests or changes to jobs."""

from unittest import TestCase

from asterlane_core.connection_history import parse
from asterlane_core.live_connections import measure, display
from asterlane_core.peer_inspection import Inspector
from downloads85 import sharing


class LiveTests(TestCase):
    def setUp(self):
        self.previous = ({}, 0, None)

    def sample(self, values, stamp, token="4400", suffix=""):
        raw = "curl.44,20,20,\n" + "".join(
            f"tcp4 192.0.2.1:{1000+i}<->198.51.100.2:443,{rx},{tx},\n"
            for i, (rx, tx) in enumerate(values)
        ) + suffix
        self.previous, report = measure(self.previous, parse(raw, {44: token}), stamp, stamp)
        return report

    def test_observed_nonzero_bytes_not_rounded_rates(self):
        a = self.sample([(4, 5)]*4, 40)
        self.assertEqual(a["state"], "waiting")
        self.assertIsNone(a["active"])
        b = self.sample([(5, 5), (4, 6), (5, 6), (4, 5)], 45)
        self.assertEqual([b[k] for k in ("active", "receiving", "sending", "both")], [3, 2, 2, 1])
        rows = {r["direction"]: r for r in b["rows"]}
        self.assertEqual(rows["sending"]["tx"], .2)
        self.assertEqual(rows["receiving"]["rx"], .2)
        self.assertEqual(rows["both"]["deltaRx"], 1)
        self.assertEqual(rows["both"]["sockets"][0]["localPort"], 1002)
        self.assertEqual(self.sample([(5, 5), (4, 6), (5, 6), (4, 5)], 50)["active"], 0)

    def test_restart_loss_and_reset(self):
        self.sample([(20, 10)], 40)
        self.assertEqual(self.sample([(0, 12)], 45)["resets"], 1)
        self.assertIsNone(self.sample([(10, 20)], 50, "22")["active"])
        self.assertEqual(self.sample([(20, 30)], 55, None)["missing"], 1)
        self.assertIsNone(self.sample([(30, 40)], 60)["active"])
        self.assertIsNone(self.sample([(50, 50)], 79)["active"])
        self.assertIsNone(self.sample([(60, 60)], 75)["active"])
        self.assertEqual(self.sample([(70, 70)], 80)["both"], 1)

    def test_duplicate_and_malformed(self):
        self.sample([(0, 0)], 40)
        suffix = "tcp4 192.0.2.1:1000<->198.51.100.2:443,11,20,\ntcp4 bad<->bad,2,2,"
        b = self.sample([(11, 20)], 45, suffix=suffix)
        self.assertEqual(b["state"], "partial")
        self.assertEqual(b["omitted"], 3)
        self.assertEqual(b["rows"], [])

    def test_top_receivers_cannot_hide_all_uploads(self):
        self.sample([(0, 0)]*151, 40)
        b = self.sample([(5000, 0)]*150 + [(0, 1)], 45)
        self.assertEqual((b["active"], b["hidden"], len(b["rows"])), (151, 31, 120))
        self.assertTrue(any(row["direction"] == "sending" for row in b["rows"]))

    def test_display_and_peer_approval_scope(self):
        self.sample([(0, 0)], 40)
        b = self.sample([(0, 5)], 45)
        out = display(b, 46, {"192.0.2.1": "en0"}, lambda _: "Ethernet")
        self.assertEqual(out["rows"][0]["network"], "Ethernet")
        self.assertNotIn("via", b["rows"][0])
        self.assertEqual(display(b, 63, {}, None)["state"], "unavailable")
        self.assertNotIn("live131", sharing(dict(live131=out)))
        inspector = Inspector()
        inspector.observe({"downloads85": dict(live131=out)}, None, 46)
        self.assertIn("198.51.100.2", inspector.targets)
        inspector.observe({"downloads85": dict(live131=out)}, None, 63)
        self.assertFalse(inspector.targets)

    def test_smb_requires_exact_legacy_sample(self):
        base = ({}, 0, None)
        for stamp in (40, 45):
            text = f"kernel_task.0,20,20,\ntcp4 192.0.2.1:4523<->198.51.100.2:445,{stamp},2,"
            base, live = measure(base, parse(text, {0: "kernel"}), stamp, stamp)
        existing = dict(live["rows"][0], smb124={"names": ["Archive"]})
        def check(prior):
            return display(live, 45, {}, lambda _: None, [prior])["rows"][0]
        self.assertIn("smb124", check(existing))
        self.assertNotIn("smb124", check(dict(existing, ts=44)))
        self.assertNotIn("smb124", check(dict(existing, sockets=[])))
