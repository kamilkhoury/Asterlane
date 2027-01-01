import tempfile
import time
import unittest
from pathlib import Path

from wave_monitor import WaveMonitor
from wave_ledger import Ledger


class WaveControls(unittest.TestCase):
    def test_no_creation_or_reading_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "private"
            self.assertEqual(WaveMonitor(root).sample()["jobs"], [])
            self.assertFalse(root.exists())

    def test_stale_or_replayed_control_cannot_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "lines"
            src.write_bytes(b"one\ntwo\n")
            root = Path(tmp) / "work"
            ledger = Ledger(root)
            job = ledger.submit(src)
            monitor = WaveMonitor(root)
            row = monitor.sample()["jobs"][0]
            self.assertNotIn("config", row)
            req = dict(action="pause", value=job, revision=row["revision"], observed=time.time())
            for ts in (time.time()-20, time.time()+5, float("nan")):
                monitor.control(dict(req, observed=ts))
                self.assertEqual(ledger.status(job)["state"], "queued")
            monitor.control(req)
            self.assertEqual(ledger.status(job)["state"], "paused")
            new = monitor.sample()["jobs"][0]
            monitor.control(dict(req, action="stop"))
            self.assertEqual(ledger.status(job)["state"], "paused")
            ledger.control(job, "resume")
            monitor.control(dict(req, action="stop",revision=new["revision"]))
            self.assertEqual(ledger.status(job)["state"], "queued")
