"""Monitoring budgets, scopes and revocation with deterministic clocks."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from asterlane_core import monitoring as m
from asterlane_core.network_coverage import compare
from asterlane_core.link_counters import Counters


HEADER = "Name Mtu Network Address Ipkts Ierrs Ibytes Opkts Oerrs Obytes Coll"
HOST = "en1 1500 <Link#2> addr 5 0 100 6 0 200 0"
LOCAL = "lo0 16384 <Link#1> 5 0 9 6 0 10 0"


class Monitoring(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.grant = self.root / 'record-connections'
        self.grant.write_bytes(b'on\n')
        self.grant.chmod(0o600)
        self.now = 100
        self.clock = self.enterContext(patch.object(m,'time'))
        self.clock.monotonic.side_effect = self.clock.time.side_effect = lambda: self.now
        self.clock.thread_time.return_value = 0
        self.reader = self.enterContext(patch.object(m.network_coverage,'links'))
        self.watch = m.Monitor(self.root)
        self.command = self.enterContext(patch.object(m.macos, 'cmd'))

    def observe(self, *rows):
        self.command.return_value = "\n".join((HEADER, HOST, *rows))
        self.assertEqual(self.watch.overview(), {'en1': (100, 200)})

    def read(self, received, sent, delta=5):
        self.now += delta
        self.observe(f"lo0 16384 <Link#1> 5 0 {received} 6 0 {sent} 0")
        self.reader.return_value = {'en1':(100,200)}
        return self.watch.sample(self.now,False)

    def test_consent_and_expiry(self):
        self.read(3,3)
        self.reader.assert_called_once_with(self.now)
        self.watch.start()
        self.assertEqual(self.read(9,10),{'en1':(100,200)})
        self.assertIsNone(self.watch.view()['sample'])
        self.read(14,15)
        self.assertEqual(self.watch.view()['sample']['rx'],5)
        self.read(14,15)
        self.assertEqual(self.watch.view()['sample']['rx'],0)
        self.watch.start()
        self.read(22,23)
        self.read(22,23)
        self.read(22,23)
        self.assertFalse(self.watch.view()['active'])
        self.assertIsNone(self.watch.view()['sample'])
        self.reader.assert_called_with(self.now)

    def test_revoke(self):
        self.watch.start()
        self.read(0,0)
        self.grant.unlink()
        self.assertIsNone(self.watch.sample(self.now,False))
        self.assertEqual(self.watch.view()['state'],'off')
        self.watch.start()
        self.assertFalse(self.watch.view()['active'])

    def test_reset_gap_and_backlog(self):
        self.watch.start()
        self.read(9,9)
        self.read(10,8)
        self.assertEqual(self.watch.view()['state'],'reset')
        self.watch.start()
        self.read(9,9)
        self.now += 18
        self.assertEqual(self.watch.view()['state'],'gap')
        self.watch.start()
        self.assertIsNone(self.watch.sample(self.now,True))
        self.assertEqual(self.watch.view()['state'],'busy')

    def test_budget(self):
        self.watch.start()
        self.clock.thread_time.side_effect = [0,.011,1,1.002]
        self.assertIsNone(self.read(10,10))
        self.assertEqual(self.watch.view()['state'],'cost')
        self.watch.start()
        self.assertFalse(self.watch.view()['active'])
        self.assertIsNone(self.read(20,20))
        self.assertEqual(self.reader.call_count,1)
        self.assertEqual(self.read(23,23,55),{'en1':(100,200)})
        self.assertFalse(self.watch.view()['active'])

    def test_cancel_during_read(self):
        self.watch.start()
        def cancel(*args,**kwargs):
            self.watch.stop()
            return {'lo0':(11,11),'en0':(2,3)}
        self.reader.side_effect = cancel
        self.assertEqual(self.watch.sample(self.now,False),{'en0':(2,3)})
        self.assertIsNone(self.watch.view()['sample'])
        self.assertFalse(self.watch.view()['active'])

    def test_missing_and_stale(self):
        self.watch.start()
        self.reader.return_value = None
        self.assertIsNone(self.watch.sample(self.now,False))
        self.assertEqual(self.watch.view()['state'],'unavailable')
        self.assertIsNone(self.watch.sample(self.now-.5,False))
        self.assertEqual(self.reader.call_count,1)

    def test_recovery_without_loopback(self):
        self.watch.start()
        self.observe()
        self.reader.return_value = {'en0': (3,4)}
        self.assertEqual(self.watch.sample(self.now, False), {'en0': (3,4)})
        self.assertFalse(self.watch.view()['active'])
        self.reader.assert_called_with(self.now)

    def test_reopened_after_gap(self):
        self.read(1,2)
        self.now += 22
        self.watch.start()
        self.read(42,42)
        self.assertTrue(self.watch.view()['active'])
        self.assertIsNone(self.watch.view()['sample'])

    def test_reused_interface_names(self):
        before = Counters((10,10), 5)
        after = Counters((100,100), 9)
        report = compare(100,5,'independent',{'en1':before},{'en1':after},{},{},False)
        self.assertIsNone(report['linkRx'])
        self.assertNotIn('interfaces', report)
        self.watch.start()
        for reading in (before, after):
            self.now += 5
            self.observe(LOCAL.replace("#1", f"#{reading.ifindex}"))
        self.assertEqual(self.watch.view()['state'], 'reset')

    def test_interface_totals(self):
        left = {'en1':(1,5),'en2':(7,12)}
        right = {'en1':(5,6),'en2':(10,12)}
        data = compare(100,5,'independent',left,right,{},{},False)
        self.assertEqual(data['linkRx'],7)
        self.assertEqual(data['linkTx'],1)
        self.assertEqual(data['interfaces'][1],dict(name='en2',rx=3,tx=0))

    def test_overview_never_adds_a_query(self):
        self.observe(LOCAL)
        self.watch.start()
        self.observe(LOCAL)
        self.now += 5
        self.observe(LOCAL.replace(" 5 0 9", " address 5 0 19"))
        self.assertEqual(self.watch.view()["sample"]["rx"], 10)
        self.assertEqual(self.command.call_count, 3)
        self.command.assert_called_with("/usr/sbin/netstat", "-ibn", timeout=3)
        self.reader.assert_not_called()
        self.reader.return_value = {"en0": (1,2)}
        self.watch.sample(self.now, False)
        self.reader.assert_called_once_with(self.now)

    def test_malformed_or_repeated_local(self):
        for rows in [(LOCAL, LOCAL), (LOCAL.replace("#1", "#0"),),
                     (LOCAL.replace(" 9 ", " "+str(2**64)+" "),),
                     (LOCAL.replace(" 9 ", " - "),), (LOCAL.replace("#1", "#x"),)]:
            self.watch.start()
            self.observe(*rows)
            self.assertEqual(self.watch.view()["state"], "unavailable")

    def test_cancelled_or_late_overview(self):
        def restart(*args, **kwargs):
            self.watch.stop()
            self.watch.start()
            return HEADER+"\n"+LOCAL
        self.watch.start()
        self.command.side_effect = restart
        self.watch.overview()
        self.assertIsNone(self.watch._prior)
        def late(*args, **kwargs):
            self.now += .5
            return HEADER+"\n"+LOCAL
        self.command.side_effect = late
        self.watch.overview()
        self.assertEqual(self.watch.view()["state"], "gap")
