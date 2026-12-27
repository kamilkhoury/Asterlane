import os
import tempfile
import unittest
from pathlib import Path

from asterlane.integrity import decide, ledger, observe


@unittest.skipUnless(os.name == "posix", "Requires private POSIX storage")
class IntegrityTests(unittest.TestCase):
    def test_parent_refusal_before_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "link").symlink_to(root)
            with self.assertRaises(ValueError), ledger(root / "link" / "state"):
                self.fail("Unexpected access")
            self.assertFalse((root / "state").exists())

    def test_decisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            state = root / "state"
            a, b = root / "a", root / "b"
            with ledger(state) as db:
                for f in (a, b):
                    f.write_text("old")
                    self.assertEqual(observe(db, state, f)[1], "baseline")
                a.write_text("new")
                b.unlink()
                ids = [observe(db, state, f)[0] for f in (a, b)]
                b.write_text("replacement")
                with self.assertRaises(ValueError):
                    decide(db, ids)
                self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], 4)
                b.unlink()
                accepted = decide(db, ids)
                with self.assertRaises(ValueError):
                    decide(db, ids)
            with ledger(state) as db:
                opened = decide(db, accepted, True)
                self.assertEqual(len(opened), 2)
                self.assertEqual(len(decide(db, [opened[0]])), 1)
                self.assertEqual(a.read_text(), "new")
                self.assertFalse(b.exists())
                with self.assertRaises(ValueError):
                    observe(db, state, state / "ledger.sqlite")
                b.symlink_to(a)
                with self.assertRaises(OSError):
                    observe(db, state, b)
