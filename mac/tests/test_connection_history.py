"""Local counter and privacy checks. The fixture never opens a network socket."""

from contextlib import closing
from pathlib import Path
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from asterlane_core import connection_history as ledger


def sample(rx, tx, name="git", pid=51, port=443, local=52204):
    return (f"{name}.{pid},1,1,\n"
            f"tcp4 192.0.2.8:{local}<->198.51.100.2:{port},{rx},{tx},\n")


class ConnectionHistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "connections131.sqlite"
        self.marker = self.root / "record-connections"
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)
        self.t = int(time.time()) - 100

    def worker(self):
        instance = ledger.ConnectionHistory(self.root, threading.Event())
        self.addCleanup(instance.close)
        return instance

    def read(self):
        with closing(sqlite3.connect(self.file.as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            self.assertEqual(db.execute("PRAGMA quick_check").fetchone()[0], "ok")
            return [dict(r) for r in db.execute("SELECT * FROM events ORDER BY id")]

    def test_outbound_and_reopen(self):
        w = self.worker()
        for n in range(3):
            w.observe(sample(120, 8+n), {51:"987"}, self.t + 5*n, 100 + 5*n)
        self.assertTrue(w.close())
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        first, = self.read()
        self.assertEqual((first["deltaRx"], first["deltaTx"], first["seconds"]), (0,2,10))
        self.assertEqual((first["local"], first["remote"]), ("192.0.2.8",443))
        w = self.worker()
        self.assertNotIn("page", w.view(self.t))
        w.request(json.dumps(dict(kind="sent", query="git", request=9)))
        self.assertTrue(w.close())
        self.assertEqual(w.view(self.t)["page"]["rows"][0]["id"], first["id"])
        w.request("close")
        self.assertNotIn("page", w.view(self.t))

    def test_barriers_and_filtered_names(self):
        w = self.worker()
        for dt, token, value in [(0,None,12),(5,None,56),(10,"42",105),(15,"42",1),
                                 (20,"43",400),(50,"43",405)]:
            w.observe(sample(value, 0, "/hidden/SECRET?why"), {51:token}, self.t+dt, 100+dt)
        self.assertTrue(w.close())
        rows = self.read()
        self.assertTrue(all(r["deltaRx"] is None and r["deltaTx"] is None for r in rows))
        self.assertEqual(sum(r["kind"]=="gap" for r in rows),1)
        self.assertEqual(sum(r["kind"]=="reset" for r in rows),1)
        self.assertEqual(sum(r["kind"]=="baseline" and r["birth"] is None for r in rows),1)
        self.assertNotIn(b"SECRET", self.file.read_bytes())

    def test_classification_and_receipts_have_distinct_evidence(self):
        w = self.worker()
        w.observe(sample(20,1,"ssh")+sample(20,3,"ssh",port=445), {51:"42"},self.t,100)
        w.attribute(self.t, {51:"42"}, {51:dict(kind="Git",tool="ssh",parent="git")})
        item = dict(source="Managed HTTPS", state="Saved", ts=self.t, start=self.t-5,
                    id="a"*32, name="private-file", bytes=999)
        for _ in range(2):
            w.receipts({"history":[item]},self.t)
        self.assertTrue(w.close())
        a,b,c = self.read()
        self.assertEqual((a["source"],b["source"],c["kind"]),("Git","SMB","receipt"))
        self.assertEqual((c["first"],c["bytes"]),(self.t-5,999))
        self.assertIsNone(c["peer"])
        self.assertIsNone(a["deltaRx"])
        self.assertNotIn(b"private-file",self.file.read_bytes())

    def test_pagination_retention_and_duplicate_tuples(self):
        w=self.worker()
        w.observe("".join(sample(1,0,local=20000+i) for i in range(61)), {51:"3"},self.t,100)
        w.request('{"kind":"git"}')
        self.assertTrue(w.close())
        result = w.view(self.t)["page"]
        self.assertEqual(len(result["rows"]),50)
        with closing(sqlite3.connect(self.file)) as db:
            db.row_factory=sqlite3.Row
            second=ledger._page(db, ("git","",result["next"],1))
            self.assertEqual(len(second["rows"]),11)
            with patch.object(ledger,"LIMIT",10):
                ledger._trim(db,self.t)
                self.assertEqual(ledger._stats(db)["count"],10)
            ledger._trim(db,self.t+8*86400)
            self.assertEqual(ledger._stats(db)["count"],0)
        self.assertEqual(ledger.parse(sample(1,2)*2, {51:"42"}),({},2))

    def test_permission_failure_exposes_no_data(self):
        self.marker.chmod(0o644)
        w=self.worker()
        w.observe(sample(5,5),{51:"51"},self.t,100)
        self.assertTrue(w.close())
        self.assertEqual(w.view(self.t)["state"],"unavailable")
        self.assertFalse(self.file.exists())

    def test_direction_filters_overlap_without_promoting_baselines(self):
        w = self.worker()
        for n in range(2):
            raw = "".join(sample(20 + n*rx, 10 + n*tx, local=port)
                          for port, rx, tx in [(4001,1,0),(4002,0,1),(4003,1,1),(4004,0,0)])
            w.observe(raw, {51:"42"}, self.t + n*5, 100 + n*5)
        self.assertTrue(w.close())
        for kind, ports in (("received",{4001,4003}), ("sent",{4002,4003}),
                            ("both",{4003}), ("baseline",{4004})):
            w = self.worker()
            w.request(json.dumps(dict(kind=kind, query="Git")))
            self.assertTrue(w.close())
            page = w.view(self.t)["page"]
            self.assertEqual({row["port"] for row in page["rows"]}, ports)
            self.assertEqual(len(page["rows"]), len(ports))

    def test_absent_counters_preserve_endpoint_without_inventing_bytes(self):
        raw = "curl.51,1,1,\ntcp6 [2001:db8::1]:52204<->[2001:db8::2]:443,,,\n"
        good = raw.replace(",,,", ",15,19,")
        w = self.worker()
        for i, entry in enumerate((good, raw, good, good.replace(",15,", ",20,"))):
            stamp = self.t + i * 5
            w.observe(entry + sample(100+i, 8), {51:"42"}, stamp, 100+5*i)
            limit = time.monotonic()+2
            while w.status["ts"] != stamp and time.monotonic() < limit:
                time.sleep(.01)
            self.assertEqual(w.status["ts"], stamp)
            self.assertEqual(w.status["state"], "partial" if i in (1,2) else "observing")
        self.assertTrue(w.close())
        rows = self.read()
        self.assertEqual([r["reason"] for r in rows if r["kind"]=="gap"],
                         ["Partial socket sample · 1 no counters"])
        v6 = [r for r in rows if r["local"]=="2001:db8::1"]
        self.assertEqual([r["kind"] for r in v6], ["baseline","baseline","activity"])
        self.assertIsNone(v6[1]["rx"])
        self.assertIsNone(v6[1]["tx"])
        self.assertEqual(v6[2]["deltaRx"], 5)
        self.assertTrue(any(r["deltaRx"] == 3 for r in rows))

    def test_terminal_tcp_is_evidence_and_never_a_zero_or_join(self):
        closed = "app.52,0,0,\ntcp6 [fe80::1]:52100<->[fe80::2]:443,,,Closed\n"
        good = closed.replace(",,,Closed", ",23,19,")
        w = self.worker()
        for i, extra in enumerate((good, closed, good.replace("23,", "42,"), "")):
            ts = self.t + i * 5
            w.observe(sample(100+i, 0) + extra, {51:"42", 52:"43"}, ts, 100+i*5)
            limit = time.monotonic()+2
            while w.status["ts"] != ts and time.monotonic() < limit:
                time.sleep(.01)
            coverage = w.status["coverage"]
            self.assertEqual(coverage["closed"], int(i == 1))
            self.assertEqual(coverage["recovering"], i == 2)
            self.assertEqual(w.status["gaps"], 0)
            if i in (1, 2):
                self.assertIsNone(coverage["socketRx"])
        self.assertTrue(w.close())
        records = self.read()
        local = [r for r in records if r["pid"] == 52]
        self.assertEqual([r["rx"] for r in local], [23, None, 42])
        self.assertTrue(all(r["deltaRx"] is None for r in local))
        self.assertEqual(local[1]["reason"], "TCP closed without byte counters")
        self.assertTrue(any(r["deltaRx"] == 3 for r in records))

    def test_lifecycle_marker_cannot_hide_ambiguity(self):
        closed = sample("", "").replace(",,,", ",,,Closed")
        for text, reason in ((closed * 2, "duplicate"), (closed + sample(1, 0), "duplicate"),
                             (closed.replace("tcp4", "udp4"), "no counters"),
                             (closed.replace("Closed", "CloseWait"), "no counters"),
                             (closed.replace("192.0.2.8", "bad"), "endpoints")):
            terminals, reasons = set(), {}
            rows, n = ledger.parse(text, {51:"42"}, reasons=reasons, closed=terminals)
            self.assertEqual((rows, terminals, reasons), ({}, set(), {reason:n}))
            self.assertGreater(n, 0)

    def test_external_detector_ignores_only_identified_local_closures(self):
        closed = "app.52,0,0,\ntcp6 [fe80::1]:52100<->[fe80::2]:443,,,Closed\n"
        with patch.object(ledger.Behavior, "observe", return_value={}) as observe:
            w = self.worker()
            for i, (row, birth) in enumerate((("", "43"), (closed, "43"), (closed, None),
                    (closed.replace("fe80::2", "2001:db8::9"), "43"), (closed + sample("", ""), "43"))):
                w.observe(sample(10+i, 5, local=5001)+row, {51:"42", 52:birth}, self.t+i*5, 100+i*5)
            self.assertTrue(w.close())
            self.assertEqual([(len(c.args[2]), c.args[3]) for c in observe.call_args_list],
                             [(1,False), (1,True), (0,False), (0,False), (0,False)])

    def test_coverage_groups_legacy_and_current_without_rewriting(self):
        with closing(ledger._open(self.root)) as db:
            for reason in ("Partial socket sample · 1 no counters", "2 ambiguous or incomplete rows",
                           "Sampling interrupted", "Source unavailable", "Collector resumed"):
                db.execute(ledger.INSERT, ledger.event(self.t, "gap", reason=reason))
            stats = ledger._stats(db)
            self.assertEqual((stats["gaps"], stats["partials"], stats["interruptions"]), (5, 2, 2))

    def test_local_recovery_boundary_is_visible_without_a_second_outage(self):
        from asterlane_core import sample_service as service
        from universal import Traffic
        from unittest.mock import Mock
        w = self.worker()
        stop = Mock()
        stop.is_set.return_value = False
        def frame(step, value):
            return (sample(value, 0), {51:"42"}, self.t + 5*step, 100 + 5*step)
        def first():
            yield frame(0, 10), ("a", 1), None
            raise TimeoutError("PRIVATE SOURCE DETAIL")
        resumed = [(frame(2, 200), ("a", 3), frame(1, 90)), (frame(3, 205), ("a", 4), None)]
        traffic = Traffic(w)
        with patch.object(service, "frames", side_effect=[first(), iter(resumed)]), \
                patch.object(service, "collect", return_value=frame(1, 90)), \
                patch.object(w, "link_sample", return_value=None):
            traffic.run(stop)
        self.assertTrue(w.close())
        records = self.read()
        reasons = [r["reason"] for r in records if r["kind"] == "gap"]
        self.assertEqual(reasons, [service.Gap.TIMEOUT.value, "Collector resumed",
                                   service.Gap.SWITCH.value, "Collector resumed"])
        self.assertEqual(w.status["interruptions"], 1)
        self.assertEqual([r["deltaRx"] for r in records if r["kind"] != "gap"], [None, None, 5])
        self.assertEqual(traffic.live["rows"][0]["deltaRx"], 5)
        self.assertNotIn(b"PRIVATE SOURCE DETAIL", self.file.read_bytes())

    def test_partial_reason_and_duplicate_at_capacity(self):
        rows = "".join(sample(10, 2, local=20000+i) for i in range(2048))
        reasons, missing = {}, {}
        good, total = ledger.parse(rows + sample(1, 2) + sample(2,3,local=20000)*2, {51:"42"},
                                   reasons=reasons, unmeasured=missing)
        self.assertEqual((len(good), total, missing), (2047, 4, {}))
        self.assertEqual(reasons, {"limit":1,"duplicate":3})
        self.assertFalse(any(k[3]==20000 for k in good))
        reasons.clear()
        entries = sample("", "") + sample(4,8) + sample(-1, 6, local=20001)
        self.assertEqual(ledger.parse(entries,{51:"42"},reasons=reasons,unmeasured=missing), ({},3))
        self.assertEqual(reasons, {"duplicate":2, "invalid counters":1})
        self.assertFalse(missing)

    def test_duplicate_counter_order(self):
        valid, invalid = sample(4, 8), sample(-1, 2)
        for raw in (valid + invalid, invalid + valid):
            reasons = {}
            self.assertEqual(ledger.parse(raw, {51:"42"}, reasons=reasons), ({}, 2))
            self.assertEqual(reasons, {"duplicate": 2})
