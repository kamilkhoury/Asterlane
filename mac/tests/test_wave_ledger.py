"""Exercise real files, process death, SQLite locking and stale lease fences."""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import wave_ledger as wl


def answer(lease):
    return io.BytesIO(b"".join(
        json.dumps({"id": i, "value": 2 * i}).encode() + b"\n"
        for i in range(lease.start, lease.start + lease.count)
    ))


class LedgerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.src = self.base / "units"
        self.src.write_bytes(b"first\nsecond\nthird")
        self.root = self.base / "state"
        self.ledger = wl.Ledger(self.root)
        self.job = self.ledger.submit(self.src)

    def finish(self):
        while lease := self.ledger.claim():
            self.ledger.commit(lease, answer(lease))

    def test_durable_export(self):
        self.src.unlink()
        observed = []
        while lease := self.ledger.claim():
            observed.append(lease.input_path.read_bytes())
            self.ledger.commit(lease, answer(lease))
            self.ledger = wl.Ledger(self.root)
        self.assertEqual(observed, [b"first\n", b"second\n", b"third"])
        self.assertTrue(self.ledger.verify(self.job))
        with self.assertRaises(OSError):
            self.ledger.archive(self.job, self.base / "missing" / "archive")
        self.assertFalse(self.ledger.status(self.job)["archived"])
        dst = self.ledger.archive(self.job, self.base / "out")
        self.assertEqual([json.loads(x)["id"] for x in dst.read_bytes().splitlines()], [0, 1, 2])
        self.assertTrue(self.ledger.status(self.job)["archived"])
        with self.assertRaises(FileExistsError):
            self.ledger.merge(self.job, dst)
        self.assertEqual(dst.stat().st_size, self.ledger.status(self.job)["bytes"])

    def test_no_duplicate_submission_or_claim(self):
        with ThreadPoolExecutor(4) as pool:
            same = list(pool.map(lambda _: self.ledger.submit(self.src, source="other"), range(5)))
            claims = list(pool.map(lambda _: self.ledger.claim(), range(4)))
        self.assertEqual(len(set(same)), 1)
        self.assertNotIn(self.job, same)
        self.assertEqual(sum(c is not None for c in claims), 1)
        self.assertNotEqual(self.job, self.ledger.submit(self.src, config={"version": "3"}))

    def test_api_fences(self):
        status = self.ledger.status(self.job)
        lease = self.ledger.claim()
        with self.assertRaises(RuntimeError):
            self.ledger.control(self.job, "stop", status["revision"])
        rev = self.ledger.status(self.job)["revision"]
        self.assertEqual(self.ledger.control(self.job, "pause", rev)["state"], "pausing")
        self.ledger.renew(lease)
        after = self.ledger.commit(lease, answer(lease))
        self.assertEqual((after["state"], after["done"]), ("paused", 1))
        self.assertIsNone(self.ledger.claim())
        self.ledger.control(self.job, "resume")
        next_lease = self.ledger.claim()
        self.assertEqual(self.ledger.control(self.job, "stop")["state"], "stopping")
        after = self.ledger.commit(next_lease, answer(next_lease))
        self.assertEqual((after["state"], after["done"]), ("stopped", 2))
        self.assertIsNone(self.ledger.claim())
        self.assertFalse(self.ledger.verify(self.job))
        with self.assertRaises(ValueError):
            self.ledger.control(self.job, "resume")

    def test_defer_and_bounded_failures(self):
        for _ in range(5):
            self.assertEqual(self.ledger.defer(self.ledger.claim())["state"], "queued")
        for expected in ("queued", "queued", "failed"):
            self.assertEqual(self.ledger.fail(self.ledger.claim())["state"], expected)
        self.assertIsNone(self.ledger.claim())
        self.ledger.control(self.job, "resume")
        lease = self.ledger.claim()
        self.ledger.control(self.job, "pause")
        self.assertEqual(self.ledger.defer(lease)["state"], "paused")

    def test_stale_lease(self):
        first = self.ledger.claim()
        with wl._db(self.root, True) as db:
            db.execute("UPDATE jobs SET expiry=0")
        next_claim = self.ledger.claim()
        self.assertGreater(next_claim.generation, first.generation)
        for fn in (self.ledger.renew, self.ledger.fail, self.ledger.defer):
            with self.assertRaises(RuntimeError):
                fn(first)
        with self.assertRaises(RuntimeError):
            self.ledger.commit(first, answer(first))
        self.ledger.commit(next_claim, answer(next_claim))
        self.assertEqual(self.ledger.status(self.job)["done"], 1)

    def test_process_exit_before_checkpoint(self):
        # End only this child after publication but before the receipt transaction.
        prog = """
import io, os, sys
sys.path.insert(0, sys.argv[1])
import wave_ledger as w
store = w.Ledger(sys.argv[2])
lease = store.claim()
w._sync_dir = lambda path: os._exit(37)
store.commit(lease, io.BytesIO(b'{"id":0}'))
"""
        p = subprocess.run([sys.executable, "-IB", "-c", prog,
                            str(Path(wl.__file__).parent), str(self.root)], timeout=8)
        self.assertEqual(p.returncode, 37)
        self.assertEqual(self.ledger.status(self.job)["done"], 0)
        with wl._db(self.root, True) as db:
            db.execute("UPDATE jobs SET expiry=0")
        self.finish()
        self.assertTrue(self.ledger.verify(self.job))
        self.assertEqual(self.ledger.status(self.job)["waves"], 3)

    def test_invalid_output(self):
        lease = self.ledger.claim()
        for data in (b"", b'{}', b'{"id":false}', b'{"id":-1}', b'{"id":0}\n{"id":0}',
                     b"z" * (wl.BLOCK + 1)):
            with self.assertRaises(ValueError):
                self.ledger.commit(lease, io.BytesIO(data))
            self.assertEqual(self.ledger.status(self.job)["done"], 0)
        self.ledger.fail(lease)

    def test_output_corruption(self):
        self.finish()
        f = self.root / (self.job + ".1.result")
        f.chmod(0o600)
        f.write_bytes(b"X" * f.stat().st_size)
        self.assertFalse(self.ledger.verify(self.job))
        with self.assertRaises(ValueError):
            self.ledger.merge(self.job, self.base / "out")
        self.assertFalse((self.base / "out").exists())

    def test_input_tamper_and_output_bound(self):
        p = self.root / (self.job + ".input")
        p.chmod(0o600)
        p.write_bytes(b"x" * p.stat().st_size)
        self.assertIsNone(self.ledger.claim())
        self.assertEqual(self.ledger.status(self.job)["state"], "failed")
        self.src.write_bytes(b"a" * wl.BLOCK + b"\n")
        with self.assertRaises(ValueError):
            self.ledger.submit(self.src)

    def test_boundary_crossing(self):
        self.ledger.control(self.job, "stop")
        self.src.write_bytes((b"x" * (wl.BLOCK - 4)) + b"\nother\nthird\n")
        j = self.ledger.submit(self.src, batch=3)
        first = self.ledger.claim()
        self.assertEqual(first.count, 1)
        self.ledger.commit(first, answer(first))
        second = self.ledger.claim()
        self.assertEqual(second.count, 2)
        self.assertEqual(second.input_path.read_bytes(), b"other\nthird\n")
        self.ledger.commit(second, answer(second))
        self.assertTrue(self.ledger.verify(j))

    def test_adaptive_batch(self):
        self.ledger.control(self.job, "stop")
        self.src.write_bytes(b"u\n"*100)
        self.ledger.submit(self.src, batch=2)
        for worker, guest, pressure, expected in [
            (0.69, 0.74, False, 2), (0.69, 0.74, False, 2), (None, 0.3, False, 2),
            (0.1, 0.1, False, 2), (0.1, 0.1, False, 2), (0.1, 0.1, False, 4),
            (0.7, 0.75, False, 4), (0.4, float("nan"), False, 4),
            (0.0, 0.85, False, 2), (0.1, 0.1, True, 1),
        ]:
            lease = self.ledger.claim()
            row = self.ledger.commit(lease, answer(lease), worker, guest, pressure)
            self.assertEqual(row["batch"], expected)

    def test_scratch_exhaustion(self):
        self.ledger.quota = 20
        self.assertIsNone(self.ledger.claim())
        self.assertEqual(self.ledger.status(self.job)["state"], "paused")
        self.ledger.control(self.job, "resume")
        self.ledger.quota = 30
        lease = self.ledger.claim()
        with self.assertRaises(OSError):
            self.ledger.commit(lease, answer(lease))
        self.assertEqual(self.ledger.status(self.job)["done"], 0)
        self.ledger.defer(lease)
        self.assertFalse(list(self.root.glob(".pending-*")))

    @unittest.skipUnless(os.name == "posix", "Checks Unix modes")
    def test_private_paths(self):
        link = self.base / "link"
        link.symlink_to(self.src)
        with self.assertRaises(OSError):
            self.ledger.submit(link)
        self.root.chmod(0o755)
        with self.assertRaises(PermissionError):
            wl.snapshot(self.root)
        self.root.chmod(0o700)
        for path in self.root.iterdir():
            self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_snapshot_excludes_private_fields(self):
        missing = self.root / "missing"
        self.assertEqual(wl.snapshot(missing), [])
        self.assertFalse(missing.exists())
        lease = self.ledger.claim()
        row = wl.snapshot(self.root)[0]
        self.assertTrue({"config", "token", "input_path", "input_hashes"}.isdisjoint(row))
        self.assertNotIn(lease.token, str(row))
        with wl._db(self.root, True) as db:
            db.execute("UPDATE jobs SET reason='Guarded'")
            self.assertEqual(wl.snapshot(self.root)[0]["state"], "running")

    def test_disk_low(self):
        with mock.patch.object(wl.shutil, "disk_usage", return_value=mock.Mock(free=1)):
            self.assertIsNone(self.ledger.claim())
        self.assertEqual(self.ledger.status(self.job)["state"], "paused")

    def test_filtered_claim_exclusivity(self):
        self.assertIsNone(self.ledger.claim(tasks=()))
        self.assertIsNone(self.ledger.claim(tasks=("new",)))
        other = self.ledger.submit(self.src, task="new")
        lease = self.ledger.claim(tasks=("new",))
        self.assertEqual(lease.job, other)
        self.assertIsNone(self.ledger.claim(tasks=("digest",)))
        self.ledger.commit(lease, answer(lease))
        self.assertEqual(self.ledger.claim(tasks=("digest",)).job, self.job)
        self.assertIsNone(self.ledger.claim(tasks=("new",)))

    def test_archive_bundle(self):
        self.finish()
        bundle = self.base / "bundle"
        self.ledger.archive_bundle(self.job, bundle)
        self.assertTrue(self.ledger.verify_bundle(self.job, bundle))
        with self.assertRaises(FileExistsError):
            self.ledger.archive_bundle(self.job, bundle)
        (bundle / "results.jsonl").write_bytes(b"invalid")
        self.assertFalse(self.ledger.verify_bundle(self.job, bundle))
        self.assertTrue(self.ledger.verify(self.job))

    def test_bundle_interruption(self):
        self.finish()
        bundle = self.base / "bundle"
        with mock.patch.object(wl, "_sync_dir", side_effect=OSError("Disconnected")):
            with self.assertRaises(OSError):
                self.ledger.archive_bundle(self.job, bundle)
        self.assertFalse(self.ledger.verify_bundle(self.job, bundle))
        self.assertFalse((bundle / "COMPLETE").exists())
        self.assertFalse(self.ledger.status(self.job)["archived"])
        self.assertTrue(self.ledger.verify(self.job))

    def test_exclusive_publication(self):
        src = self.base / "new"
        dst = self.base / "old"
        src.write_bytes(b"new")
        dst.write_bytes(b"old")
        with self.assertRaises(FileExistsError):
            wl._publish(src, dst)
        self.assertEqual(dst.read_bytes(), b"old")
        self.assertEqual(src.read_bytes(), b"new")
