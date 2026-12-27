import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from asterlane.node import Node, link


class NodeTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "POSIX profile")
    def test_private_profile_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp) / "pair.json"
            profile.write_text("{}")
            profile.chmod(0o644)
            with self.assertRaisesRegex(ValueError, "Unsafe"):
                link(profile)

    def test_one_attempt_on_lost_response(self):
        node = object.__new__(Node)
        node.control = True
        node._request = Mock(side_effect=[{"indicator": 0}, TimeoutError()])
        with self.assertRaises(TimeoutError):
            node.set_indicator(0, 1)
        self.assertEqual(node._request.call_count, 2)

    def test_refuse_conflicting_readback(self):
        node = object.__new__(Node)
        node.control = True
        node._request = Mock(side_effect=[{"indicator": 0}, {"indicator": 1}, {"indicator": 0}])
        with self.assertRaisesRegex(ValueError, "readback"):
            node.set_indicator(0, 1)
