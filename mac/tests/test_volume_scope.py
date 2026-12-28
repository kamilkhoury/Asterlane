"""Run from the Mac source directory with python3 -B -m unittest discover -s tests."""

import hashlib
import json
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from asterlane_core import verification_scope as scope
import network90
import sensors81
from sentinel86 import Live


class VolumeScopeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.support = self.home / "AppSupport"
        self.support.mkdir(mode=0o700)
        self.profile = self.support / scope.PROFILE
        self.binding = dict(name="Studio", key="a" * 64, endpoint="b" * 64)

    def select(self, binding):
        self.profile.write_text(json.dumps({"mount": binding}))
        self.profile.chmod(0o600)
        return scope.configured_mount(self.support)

    def roots(self):
        return scope.integrity_roots(self.support, self.home, self.home / "Models")

    def test_no_selection_does_not_probe_or_schedule_network_roots(self):
        with patch.object(scope, "share_id") as endpoint:
            for state in (None, "{}", "{", '{"mount":{}}'):
                if state is not None:
                    self.profile.write_text(state)
                    self.profile.chmod(0o600)
                roots, drive = self.roots()
                self.assertIsNone(drive)
                monitor = Live(self.support, roots, threading.Event(), drive)
                self.assertEqual(set(monitor.lanes), {"Downloads", "Local weights"})
            endpoint.assert_not_called()

    def test_wrong_endpoint_rejected_before_reading_share(self):
        drive = self.select(self.binding)
        with patch.object(scope, "share_id", return_value="c" * 64), patch.object(
            scope, "checkpoint"
        ) as checkpoint:
            self.assertFalse(drive.is_mount())
            checkpoint.assert_not_called()

    def test_existing_binding_uses_alias_and_keeps_history_keys(self):
        self.select(self.binding)
        roots, drive = self.roots()
        self.assertEqual(roots["Drive 1"], Path("/Volumes/Studio/AI/Weights"))
        with patch.object(scope, "describe", side_effect=[
            self.binding, PermissionError(), dict(self.binding, key="c" * 64), self.binding
        ]):
            self.assertEqual([drive.is_mount() for _ in range(4)], [True, False, False, True])

    def test_profile_denies_redirection_and_permissive_access(self):
        self.select(self.binding)
        self.profile.chmod(0o644)
        self.assertIsNone(self.roots()[1])
        self.profile.rename(self.home / "other")
        self.profile.symlink_to(self.home / "other")
        self.assertIsNone(self.roots()[1])
        self.profile.unlink()
        for name in ("..", "one/two", "", ".", "bad\nname"):
            self.select(dict(self.binding, name=name))
            self.assertIsNone(self.roots()[1])

    def test_endpoint_is_independent_of_account_and_duplicate_matches_fail(self):
        path = Path("/Volumes/Studio")
        line = f"//operator@server/Studio on {path} (smbfs, nodev)\n"
        with patch.object(scope.subprocess, "check_output", side_effect=[
            line, line.replace("operator", "user"), line + line
        ]):
            digest = hashlib.sha256(b"server/Studio").hexdigest()
            self.assertEqual(scope.share_id(path), digest)
            self.assertEqual(scope.share_id(path), digest)
            with self.assertRaises(ValueError):
                scope.share_id(path)

    def test_local_sensor_is_not_claimed_by_network_device(self):
        sample = self.home / "sample.json"
        sample.write_text(json.dumps({"ts": int(time.time()), "cpuPct": 0}))
        (self.support / "hardware81.json").write_text(json.dumps([{"file": str(sample)}]))
        self.select(self.binding)
        with patch.object(scope, "share_id") as endpoint:
            item = sensors81.remote(self.support)[0]
            self.assertEqual(item["cpuPct"], 0)
            self.assertFalse(item["drive92"])
            endpoint.assert_not_called()

    def test_offline_feed_clears_stale_attribution(self):
        drive = self.select(self.binding)
        state = SimpleNamespace(
            monitor=SimpleNamespace(drive=drive), stop=threading.Event(),
            feed={"old": True}, reports={"old": True}, web93=["old"],
        )
        with patch.object(scope, "share_id", side_effect=PermissionError()), patch.object(
            state.stop, "wait", side_effect=lambda _: state.stop.set()
        ), patch.object(network90, "nas") as nas:
            network90.Map.watch(state)
            nas.assert_not_called()
        self.assertEqual((state.feed, state.reports, state.web93), (None, {}, []))
