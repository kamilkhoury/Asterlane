import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from asterlane.cluster import Pool


@unittest.skipUnless(os.name == "posix" and os.getuid() != 0, "Unprivileged POSIX only")
class ClusterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.folder = self.base / "share"
        self.cwd = self.base / "local"
        self.folder.mkdir(mode=0o700)
        self.cwd.mkdir(mode=0o700)
        self.key = self.base / "key"
        self.key.write_bytes(secrets.token_bytes(32))
        self.key.chmod(0o600)
        self.recipe = self.base / "recipe"
        self.script = self.cwd / "task"
        self.script.write_text("echo started >> count\nsleep 0.6\n")
        self.script.chmod(0o600)
        self.recipe.write_text(
            json.dumps(
                {
                    "name": "check",
                    "version": "v1",
                    "argv": ["/bin/sh", "task"],
                    "inputs": ["task"],
                    "cwd": str(self.cwd),
                }
            )
        )
        self.recipe.chmod(0o600)
        self.pool = Pool(self.folder, self.key)
        self.pool.__enter__()
        self.addCleanup(self.pool.__exit__)
        self.pool.init(1)
        self.pool.submit("a", "operator", self.recipe)

    def test_guard_before_claim(self):
        from unittest.mock import Mock

        guard = Mock(state="memory")
        guard.blocked.return_value = True
        result = self.pool.work("a", "peer", "operator", self.recipe, guard)
        self.assertEqual(result, {"state": "deferred", "reason": "memory"})
        self.assertEqual(self.pool.status("a")["state"], "pending")
        self.assertFalse((self.cwd / "count").exists())

    def test_workers(self):
        self.pool.submit("b", "operator", self.recipe)
        command = [
            sys.executable,
            "-B",
            "-m",
            "asterlane.cluster",
            str(self.folder),
            "--key",
            str(self.key),
            "work",
            "a",
            "--peer",
            "first",
            "--issuer",
            "operator",
            "--recipe",
            str(self.recipe),
        ]
        with subprocess.Popen(command, stdout=subprocess.PIPE) as worker:
            for _ in range(300):
                if (self.cwd / "count").exists() or worker.poll() is not None:
                    break
                time.sleep(0.01)
            self.assertEqual(self.pool.work("b", "peer", "operator", self.recipe)["state"], "busy")
            self.assertTrue(
                self.pool.work("a", "peer", "operator", self.recipe)["state"].startswith("claimed")
            )
            out = worker.communicate(timeout=5)[0]
            self.assertEqual(json.loads(out)["state"], "complete")
        self.assertEqual(self.pool.work("a", "peer", "operator", self.recipe)["worker"], "first")
        self.assertEqual((self.cwd / "count").read_text(), "started\n")

    def test_reject_mismatch(self):
        with self.assertRaises(ValueError):
            self.pool.work("a", "peer", "unapproved", self.recipe)
        with self.assertRaises(FileExistsError):
            self.pool.submit("a", "operator", self.recipe)
        self.script.write_text("exit 1")
        with self.assertRaises(ValueError):
            self.pool.work("a", "peer", "operator", self.recipe)
        self.assertEqual(self.pool.status("a")["state"], "pending")

    def test_private_files(self):
        with self.assertRaises(ValueError):
            self.pool.status("../pool")
        with self.assertRaises(ValueError):
            Pool(self.folder, self.folder / "pool")
        self.recipe.chmod(0o644)
        with self.assertRaises(ValueError):
            self.pool.work("a", "peer", "operator", self.recipe)

    def test_expiry_and_modified_record(self):
        with patch("asterlane.cluster.time.time", return_value=time.time() + 3700):
            self.assertEqual(
                self.pool.work("a", "peer", "operator", self.recipe)["state"], "expired"
            )
        req = self.folder / "a.request"
        req.write_bytes(req.read_bytes().replace(b"operator", b"someone"))
        with self.assertRaises(ValueError):
            self.pool.status("a")
