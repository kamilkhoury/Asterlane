"""Real file reads, disposable journal keys and the native digest provider."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest import TestCase, skipUnless
from unittest.mock import patch

from asterlane_core import resumable_digest as rd
from sentinel86 import Book, digest, meta


@skipUnless(sys.platform == "darwin", "Requires CommonCrypto")
class RestartTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.book = Book(self.root / "journal")
        self.source = self.root / "test.bin"
        self.data = bytes(range(256)) * 700 + b"trailing bytes"
        self.source.write_bytes(self.data)
        self.enterContext(patch.object(rd, "INTERVAL", 65536))
        self.point = self.make()
        self.count = 0

    def make(self, generation=None, lane="Downloads"):
        stat = self.source.stat()
        return rd.RestartPoint(self.book, lane, stat.st_size,
                               [self.source.name, meta(stat), generation])

    def read(self, point, interrupt=False, restored=None):
        def wait(dt):
            self.count += round(dt * 2**20)
            return interrupt and self.count >= 81920

        wait.block_size = 4096
        return digest(self.source, meta(self.source.stat()), wait, 2**20,
                      restart=point, restored=restored)

    def interrupted(self):
        with self.assertRaises(InterruptedError):
            self.read(self.point, interrupt=True)
        self.assertEqual(self.count, 81920)
        self.assertEqual(self.book.log.read_bytes(), b"")
        self.assertEqual(self.point.path.stat().st_mode & 0o777, 0o600)
        raw = self.point.path.read_bytes()
        self.assertLess(len(raw), 2048)
        self.assertNotIn(self.source.name.encode(), raw)
        self.assertNotIn(self.data[:64], raw)
        self.count = 0
        return raw

    def test_resume_reopens_and_hashes_only_suffix(self):
        self.interrupted()
        self.book = Book(self.book.dir)
        point = self.make()
        offsets = []
        self.assertEqual(self.read(point, restored=offsets.append), hashlib.sha256(self.data).hexdigest())
        self.assertEqual(offsets, [65536])
        self.assertEqual(self.count, len(self.data) - offsets[0])
        self.point.clear()
        self.assertTrue(point.path.exists())
        point.clear()
        self.assertFalse(point.path.exists())

    def test_changed_source_new_generation_and_other_lane_start_fresh(self):
        self.interrupted()
        self.assertEqual(self.make(generation="new").begin()[1], 0)
        self.assertEqual(self.make(lane="Local weights").begin()[1], 0)
        replacement = self.root / "replaced"
        replacement.write_bytes(self.data[::-1])
        replacement.replace(self.source)
        self.assertEqual(self.read(self.make()), hashlib.sha256(self.data[::-1]).hexdigest())
        self.assertEqual(self.count, len(self.data))

    def test_corrupt_expired_or_forged_state_never_resumes(self):
        raw = self.interrupted()
        with patch.object(rd.time, 'time', return_value=time.time() + rd.MAX_AGE + 2):
            self.assertEqual(self.make().begin()[1], 0)
        row = json.loads(raw)
        row[0][4][0] ^= 1
        for changed in (b'{', b'0' * 2049, json.dumps(row).encode()):
            self.point.path.write_bytes(changed)
            self.assertEqual(self.make().begin()[1], 0)

    def test_signed_malformed_offset_is_rejected(self):
        payload, _ = json.loads(self.interrupted())
        payload[3] += 1
        self.point.path.write_bytes(rd._encode([payload, self.book.sign(rd._encode(payload))]))
        self.assertEqual(self.make().begin()[1], 0)

    def test_unavailable_backend_and_checkpoint_write_failure(self):
        for key, value in (("_api", None), ("_api", rd._api())):
            self.count = 0
            with patch.object(rd, key, return_value=value), patch.object(self.book, 'sign', side_effect=OSError):
                self.assertEqual(self.read(self.make()), hashlib.sha256(self.data).hexdigest())
                self.assertEqual(self.count, len(self.data))
                self.assertFalse(self.point.path.exists())

    def test_only_read_latency_triggers_a_slow_block(self):
        # Real digest and checkpoint, simulated timing for local work and reads.
        delays = []

        def delayed(now, duration):
            delays.append((now, duration))

        def progress(dt):
            return False

        progress.block_size = 65536
        # Three reads with long gaps between them, then an EOF check.
        with patch("sentinel86.time") as clock:
            clock.monotonic.side_effect = (1, 1.1, 5, 5.1, 10, 10.5, 12)
            result = digest(self.source, meta(self.source.stat()), progress, 2**20,
                            restart=self.point, slow_read=delayed)
        self.assertEqual(delays, [(10.5, .5)])
        self.assertEqual(result, hashlib.sha256(self.data).hexdigest())
        self.assertTrue(self.point.path.exists())
