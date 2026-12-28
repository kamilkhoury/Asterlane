"""Offline readers must replay the same signed NAS events as the live book."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from check86 import verify
from sentinel86 import Book, sha
from starlink91 import vendor92


class OfflineTests(unittest.TestCase):
    def test_replay_and_rollback(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            book = Book(folder / "writer")
            for index in (1, 2):
                book.append({"Drive 1/example": dict(
                    at=index, state="Recorded", hash="a" * 64, meta=[1, 2, 3, 4, 5, 6, index])})
            anchor = folder / "anchor"
            book.anchor(anchor)
            checkpoint = anchor / "latest.json"
            pin = sha(checkpoint.read_bytes())
            args = (anchor / "public.pem", checkpoint, book.pin, pin)
            self.assertEqual(verify(book.log, *args), (2, 2))
            reader = Book.open_witness(anchor, book.log, book.pin)
            self.assertEqual(reader.nas_aliases, book.nas_aliases)
            self.assertTrue(reader.nas_aliases)
            self.assertFalse((anchor / "sign.pem").exists())
            lines = book.log.read_bytes().splitlines(keepends=True)
            copy = folder / "snapshot"
            copy.write_bytes(lines[0])
            with self.assertRaises(ValueError):
                verify(copy, *args)
            changed = json.loads(lines[1])
            changed[1]["Drive 1/example"]["hash"] = "b" * 64
            copy.write_bytes(lines[0] + json.dumps(changed).encode())
            with self.assertRaises(ValueError):
                verify(copy, *args)

    def test_absent_vendor_list(self):
        self.assertEqual(vendor92("00:11:22:33:44:55"), "")
        self.assertEqual(vendor92("02:11:22:33:44:55"), "Locally assigned address")
