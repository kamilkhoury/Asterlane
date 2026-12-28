import ctypes as C
import struct
import unittest
from unittest.mock import patch

from asterlane_core import link_counters as links


class LinkCounters(unittest.TestCase):
    def setUp(self):
        self.names = [(1, "lo0"), (2, "en0"), (3, "utun0"), (4, "en11"), (5, "enX")]
        self.records = {}
        for index, name in self.names:
            data = bytearray(180)
            data[:len(name)] = name.encode()
            data[52] = 24 if name == "lo0" else 6
            struct.pack_into("=I", data, 60, 1500)
            struct.pack_into("=QQ", data, 116, 2**40 + index, 2**42 + index)
            self.records[index] = data
        self.enterContext(patch.object(links.sys, "platform", "darwin"))
        self.inventory = self.enterContext(patch.object(links.socket, "if_nameindex",
                                                       return_value=self.names))
        self.read = self.enterContext(patch.object(links, "_sysctl", return_value=self.query))
        self.requests = []

    def query(self, mib, length, buf, size, new, new_length):
        index = mib[4]
        self.assertEqual(list(mib), [4, 18, 0, 2, index, 1])
        self.assertEqual((length, new, new_length), (6, None, 0))
        self.requests.append(index)
        data = self.records[index]
        C.cast(size, C.POINTER(C.c_size_t))[0] = len(data)
        if len(data) == len(buf):
            buf.raw = bytes(data)
        return 0

    def test_physical_only_by_default(self):
        self.assertEqual(links.read_links(), {"en0": (2**40+2, 2**42+2),
                                             "en11": (2**40+4, 2**42+4)})
        self.assertEqual(self.requests, [2, 4])

    def test_loopback_only_by_explicit_request(self):
        self.assertIsNone(links.read_links("off"))
        self.assertEqual(links.read_links(True)["lo0"], (2**40+1, 2**42+1))
        self.assertNotIn("lo0", links.read_links())
        self.assertEqual(self.requests.count(1), 1)

    def test_zero_is_a_measurement(self):
        struct.pack_into("=QQ", self.records[2], 116, 0, 0)
        self.assertEqual(links.read_links()["en0"], (0, 0))

    def test_unavailable_sources(self):
        with patch.object(links.sys, "platform", "linux"):
            self.assertIsNone(links.read_links())
        self.inventory.return_value = []
        self.assertIsNone(links.read_links())
        self.inventory.return_value = [(2, "en0")]
        self.assertIsNone(links.read_links(True))
        self.read.assert_not_called()

    def test_short_or_renamed_record_rejects_entire_snapshot(self):
        original = self.records[4]
        for data in (original[:-1], original + b"x", self.records[2]):
            self.records[4] = data
            self.assertIsNone(links.read_links())

    def test_identity_must_remain_stable(self):
        self.inventory.side_effect = [self.names, [(9, "en0"), (4, "en11")]]
        self.assertIsNone(links.read_links())
        self.inventory.side_effect = None
        for invalid in ((2, "en1"), (0, "en1"), (9, "en0")):
            self.inventory.return_value = self.names + [invalid]
            self.assertIsNone(links.read_links())

    def test_unavailable_and_denied(self):
        self.read.return_value = lambda *args: -1
        self.assertIsNone(links.read_links())
        self.read.side_effect = AttributeError
        self.assertIsNone(links.read_links())
        self.inventory.side_effect = PermissionError
        self.assertIsNone(links.read_links())

    def test_only_this_samples_totals_are_returned(self):
        first = links.read_links()
        self.records[2][172:180] = b"x" * 8
        self.assertEqual(links.read_links(), first)
        struct.pack_into("=QQ", self.records[2], 116, 12, 14)
        self.assertEqual(links.read_links()["en0"], (12, 14))
        self.assertNotEqual(first["en0"], (12, 14))

    def test_revalidate_identity_without_reusing_totals(self):
        self.inventory.return_value = list(self.names)
        for n in range(2):
            struct.pack_into("=QQ", self.records[2], 116, n, 7)
            self.assertEqual(links.read_links()["en0"], (n, 7))
        self.assertEqual(self.inventory.call_count, 4)
        self.assertEqual(self.requests, [2, 4, 2, 4])
        self.assertLessEqual(links._inventory.cache_info().currsize, 4)

    def test_reordering_is_not_an_identity_change(self):
        self.inventory.side_effect = [self.names, self.names[::-1]]
        self.assertEqual(set(links.read_links(True)), {"lo0","en0","en11"})
