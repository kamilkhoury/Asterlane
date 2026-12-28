"""Temporary private files exercise consent, capture, identity and retention."""

from pathlib import Path
import json
import tempfile
import time
import unittest
from unittest.mock import patch

import transfer110
from Transfer107 import download
from asterlane_core import destinations as store
from asterlane_core.discovery import Discovery
from asterlane_core.transfer_ledger import identity


class Destinations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "state"
        self.root.mkdir(mode=0o700)
        self.marker = self.root / store.MARKER
        self.folder = self.root / store.FOLDER
        self.downloads = self.home / "Downloads"
        self.downloads.mkdir()
        self.path = self.downloads / "Result.txt"
        self.path.write_bytes(b"abc")
        self.uid = "a" * 32
        self.now = int(time.time())

    def allow(self):
        self.marker.write_bytes(b"on\n")
        self.marker.chmod(0o600)

    def rows(self):
        return store.records(self.root, time.time())

    def test_private_consent_required(self):
        store.record(self.root, self.uid, self.path, self.now)
        self.assertFalse(self.folder.exists())
        self.allow()
        self.marker.chmod(0o644)
        self.assertFalse(store.enabled(self.root))
        self.marker.chmod(0o600)
        self.marker.write_bytes(b"on\nmore")
        self.assertFalse(store.enabled(self.root))
        self.allow()
        store.record(self.root, self.uid, self.path, self.now, "example.org")
        row = self.rows()[self.uid]
        self.assertEqual(row["path"], str(self.path))
        self.assertEqual(row["host"], "example.org")
        self.assertEqual(row["ino"], self.path.stat().st_ino)
        self.assertEqual(row["size"], 3)
        self.assertFalse(row["directory"])
        self.assertEqual(self.folder.stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.folder / (self.uid + ".json")).stat().st_mode & 0o777, 0o600)
        self.marker.unlink()
        self.assertEqual(self.rows(), {})

    def test_reject_substitutions_and_non_host_data(self):
        self.allow()
        link = self.downloads / "link"
        link.symlink_to(self.path)
        store.record(self.root, self.uid, link, self.now)
        store.record(self.root, self.uid, self.path, self.now, "user@example.org")
        store.record(self.root, self.uid, self.path, self.now, "example.org?key=abc")
        store.record(self.root, "../" + self.uid, self.path, self.now)
        store.record(self.root, self.uid, self.path, self.now, expected=(1, 2, 3, 4))
        self.assertFalse(self.folder.exists())
        self.folder.symlink_to(self.downloads)
        store.record(self.root, self.uid, self.path, self.now)
        self.assertEqual(self.rows(), {})
        self.assertFalse(list(self.downloads.glob("*.json")))

    def test_conflicting_sidecar_is_preserved(self):
        self.allow()
        self.folder.mkdir(mode=0o700)
        existing = self.folder / (self.uid + ".json")
        existing.write_bytes(b"unexpected")
        store.record(self.root, self.uid, self.path, self.now)
        self.assertEqual(existing.read_bytes(), b"unexpected")
        self.assertEqual(self.rows(), {})

    def test_replacement_does_not_rebind_a_receipt(self):
        self.allow()
        store.record(self.root, self.uid, self.path, self.now)
        self.path.rename(self.home / "old")
        self.path.write_bytes(b"replacement")
        store.record(self.root, self.uid, self.path, self.now)
        self.assertNotEqual(self.path.stat().st_ino, self.rows()[self.uid]["ino"])
        store.record(self.root, "b"*32, self.downloads, self.now)
        self.assertTrue(self.rows()["b"*32]["directory"])

    def test_expiry_and_limit(self):
        self.allow()
        with patch.object(store, "LIMIT", 3):
            for i in range(6):
                store.record(self.root, str(i)*32, self.path, self.now - (6-i))
            self.assertEqual(set(self.rows()), {str(i)*32 for i in (3,4,5)})
        self.assertEqual(store.records(self.root, self.now + store.AGE), {})
        self.assertFalse(list(self.folder.iterdir()))

    def scan(self, native=None):
        return self.scanner.scan(self.home, time.time(), native or {},
                                 lambda *args: (None, None, None))[1]["rows"]

    def test_discovery_correlates_rename_without_claiming_completion(self):
        self.allow()
        self.scanner = Discovery(self.root)
        self.scan()
        self.assertFalse(self.rows())
        partial = self.downloads / "Transfer.part"
        partial.write_bytes(b"test")
        self.scan()
        self.assertFalse(self.rows())
        final = partial.with_suffix(".txt")
        partial.rename(final)
        row, = self.scan()
        self.assertEqual(row["phase"], "renamed")
        self.assertNotIn(str(self.home), json.dumps(row))
        key = identity("File observation", row["id"])
        self.assertEqual(self.rows()[key]["source"], "File observation")
        self.assertEqual(self.rows()[key]["path"], str(final))
        final.unlink()
        self.scan()
        self.assertEqual(self.rows()[key]["path"], str(final))

    def test_scoped_folders_same_name_and_disappearance(self):
        self.allow()
        self.scanner = Discovery(self.root)
        other = self.home / "other"
        other.mkdir()
        info = other.stat()
        native = {"folders": [[str(other), info.st_dev, info.st_ino]]}
        self.scan(native)
        for d in (self.downloads, other):
            (d / "same.txt").write_bytes(b"abc")
        (other / "unfinished.part").write_bytes(b"abc")
        self.scan(native)
        (other / "unfinished.part").unlink()
        self.scan(native)
        self.assertEqual({v["path"] for v in self.rows().values()},
                         {str(d / "same.txt") for d in (self.downloads, other)})

    def test_managed_clients_bind_only_successful_local_files(self):
        self.allow()
        def publish(item, *args, publication, **kwargs):
            p = item[2]
            p.write_bytes(b"data")
            st = p.stat()
            publication.append((st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns))
            return st.st_size

        link = "https://example.org/file?private=discard"
        with patch.object(download, "ROOT", self.root), patch.object(download, "fetch", publish), \
                patch.object(transfer110, "rows", []):
            transfer110.submit(link, self.home / "web", root=self.root).result(timeout=3)
            web, = transfer110.view()
            key = identity("Managed HTTPS", web["id113"])
            self.assertEqual(self.rows()[key]["ts"], web["end"])
            download.tracked((link, "0"*64, self.home / "cli"))
            receipt, = list((self.root / "cli14").iterdir())
            start, ts, *_ = json.loads(receipt.read_text())
            cli = identity("Managed CLI", (receipt.name, start))
            self.assertEqual(self.rows()[cli]["ts"], ts)
            self.assertEqual(self.rows()[cli]["host"], "example.org")
            self.assertNotIn("discard", json.dumps(self.rows()))
        with patch.object(download, "ROOT", self.root), patch.object(download, "fetch", side_effect=OSError):
            with self.assertRaises(OSError):
                download.tracked((link, "0"*64, self.home / "failed"))
        self.assertEqual(len(self.rows()), 2)
