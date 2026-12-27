import os
import tempfile
import unittest
from pathlib import Path

from asterlane.archive import Archive


@unittest.skipUnless(os.name == "posix", "Private records require POSIX")
class RecoveryTests(unittest.TestCase):
    def test_restart_preserves_measured_values(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            Archive(path).update({"ts": 3601, "cpu": 35, "gpu": 53, "rx": 0})
            archive = Archive(path)
            row = archive.update({"ts": 3605, "cpu": None, "gpu": None, "rx": 10})[0]
            self.assertEqual((row["cpu"], row["gpu"], row["rx"]), (35, 53, 0))

    def test_first_valid_per_counter(self):
        with tempfile.TemporaryDirectory() as root:
            archive = Archive(Path(root))
            row = archive.update({"ts": 3601})[0]
            self.assertIsNone(row["gpu"])
            archive.update({"ts": 3603, "gpu": 0})
            row = archive.update({"ts": 3605, "cpu": 35, "gpu": 40})[0]
            self.assertEqual((row["cpu"], row["gpu"]), (35, 0))
            row = archive.update({"ts": 3661, "cpu": 45, "gpu": 20})[0]
            self.assertEqual((row["cpu"], row["gpu"]), (40, 10))
