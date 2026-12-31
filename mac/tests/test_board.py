"""Mac board fixtures with no registry reads or configuration changes."""

import json
import unittest
from unittest.mock import Mock, patch

from asterlane_core import board


class PlatformTests(unittest.TestCase):
    def test_positive_and_unknown(self):
        raw = (
            "hw.targettype: J123d\nhw.packages: 1\nhw.nperflevels: 2\n"
            "hw.physicalcpu: 12\nhw.logicalcpu: 12\nhw.cachelinesize: 128\n"
            "hw.perflevel0.name: Efficiency\nhw.perflevel0.physicalcpu: 4\n"
            "hw.perflevel0.logicalcpu: 4\nhw.perflevel0.cpusperl2: 4\n"
            "hw.perflevel0.l2cachesize: 4194304\nhw.perflevel1.logicalcpu: 8\n"
        )
        view = board._layout(raw)
        self.assertEqual(view["target"], "J123d")
        self.assertEqual(view["physicalCores"], 12)
        self.assertEqual(view["cacheLine"], 128)
        low, unknown = view["levels"]
        self.assertEqual(low["l2"], 4194304)
        self.assertEqual(low["coresPerL2"], 4)
        self.assertIsNone(unknown["name"])
        self.assertIsNone(unknown["l2"])

    def test_invalid_or_private_values(self):
        raw = (
            "hw.nperflevels: 1\nhw.targettype: unrelated\nhw.serial: unrelated\n"
            "hw.perflevel0.logicalcpu: 8\nhw.perflevel0.name: unrelated\n"
            "hw.perflevel0.cpusperl2: 12\nhw.perflevel0.l2cachesize: -1\n"
            "hw.cachelinesize: 128\nhw.cachelinesize: 128\nhw.physicalcpu: 0"
        )
        view = board._layout(raw)
        self.assertNotIn("unrelated", json.dumps(view))
        self.assertIsNone(view["physicalCores"])
        self.assertIsNone(view["cacheLine"])
        self.assertIsNone(view["levels"][0]["coresPerL2"])
        self.assertIsNone(view["levels"][0]["l2"])
        self.assertEqual(board._layout("hw.nperflevels: 9999999999999")["levels"], [])

    def test_no_handle_retention_or_negative_device_claims(self):
        api = Mock()
        api.IOServiceMatching.side_effect = [1, 2, 0]
        api.IOServiceGetMatchingService.side_effect = [42, 0]
        with patch.object(board.c, "CDLL", return_value=api), patch.object(
                board, "_DRIVERS", {"ane": b"a", "usb": b"b", "jpeg": b"c"}):
            self.assertEqual(board._devices(), {"ane": True})
        api.IOObjectRelease.assert_called_once_with(42)
        self.assertEqual(api.IOServiceGetMatchingService.call_count, 2)

    def test_provider_failures_are_independent(self):
        with patch.object(board.subprocess, "check_output", side_effect=OSError), patch.object(
                board, "_devices", return_value={"usb": True}):
            view = board.mac_platform()
            self.assertEqual(view["devices"], {"usb": True})
            self.assertIsNone(view["target"])
        with patch.object(board.subprocess, "check_output", return_value="hw.packages: 1"), patch.object(
                board, "_devices", side_effect=OSError):
            view = board.mac_platform()
            self.assertEqual(view["packages"], 1)
            self.assertEqual(view["devices"], {})
