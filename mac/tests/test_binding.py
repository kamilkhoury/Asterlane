from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bind_volume import bind
from asterlane_core.verification_scope import PROFILE, profile


class BindingTests(unittest.TestCase):
    def test_read_only_and_collision(self):
        with TemporaryDirectory() as folder, patch("bind_volume.describe", return_value={"name": "Test"}):
            support = Path(folder)
            bind(None, support)
            self.assertFalse(list(support.iterdir()))
            bind(None, support, True)
            self.assertEqual(profile(support)["mount"], {"name": "Test"})
            self.assertEqual((support / PROFILE).stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                bind(None, support, True)

    def test_changed_share(self):
        with TemporaryDirectory() as folder, patch("bind_volume.describe", side_effect=[{"a": 1}, {"a": 2}]):
            with self.assertRaises(ValueError):
                bind(None, Path(folder), True)
            self.assertFalse(list(Path(folder).iterdir()))
