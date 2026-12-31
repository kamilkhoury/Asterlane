"""Collector continuity and conservative process hints in an isolated private root."""

import json
import socket
import struct
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from asterlane_core import live_connections, sample_service as service, transport_events as events


class RecoveryTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.flag = self.root / "record-connections"
        self.flag.write_bytes(b"on\n")
        self.flag.chmod(0o600)
        self.history = SimpleNamespace(root=self.root, status={})
        self.stop = Mock()
        self.stop.is_set.return_value = False
        self.samples = service.stream(self.history, self.stop)
        self.addCleanup(self.samples.close)

    def test_state_column_preserves_owner_and_only_tags_closed_tcp(self):
        from universal import traffic
        raw = (",state,bytes_in,bytes_out,\nSome, app.51,,12,99,\n"
               "tcp4 a<->b,Closed,,,\ntcp6 a<->b,CloseWait,,,\n"
               "udp4 a<->b,Closed,,,\ntcp6 a<->b,Closed,0,9,\n")
        result = service._normalize(raw)
        self.assertEqual(traffic(result), {("Some, app", 51): (12, 99)})
        self.assertEqual(result.splitlines()[1:], ["tcp4 a<->b,,,Closed", "tcp6 a<->b,,,",
                                                    "udp4 a<->b,,,", "tcp6 a<->b,0,9,"])
        self.assertEqual(service._normalize(",bytes_in,bytes_out,"), ",bytes_in,bytes_out,")
        for bad in ("", ",other,state,", ",state,bytes_in,bytes_out,\nbroken"):
            with self.assertRaises(ValueError):
                service._normalize(bad)

    def test_bounded_retry_then_local(self):
        with patch.object(service, "frames", side_effect=EOFError) as attach, \
                patch.object(service, "collect", return_value=("", {}, 10, 10)):
            for attempts, count in enumerate((1, 3, 12, 2), 1):
                self.assertIs(next(self.samples), service.Gap.DISCONNECTED)
                for _ in range(count):
                    self.assertIsNone(next(self.samples)[1])
                self.assertEqual(attach.call_count, attempts)
            self.assertEqual(self.history.status["collector"], "local")

    def test_buffered_overlap_then_new_baseline(self):
        seed = ("", {}, 5, 5)
        old = (("", {}, 10, 10), ("a", 2), seed)
        fresh = (("", {}, 15, 15), ("a", 3), old[0])
        with patch.object(service, "frames", side_effect=[EOFError, iter((old, fresh))]), \
                patch.object(service, "collect", return_value=old[0]):
            self.assertIs(next(self.samples), service.Gap.DISCONNECTED)
            self.assertEqual(next(self.samples), (old[0], None, None))
            self.assertIs(next(self.samples), service.Gap.SWITCH)
            self.assertEqual(next(self.samples), (fresh[0], fresh[1], None))
            self.assertEqual(self.history.status["collector"], "independent")

    def test_revocation_during_fallback(self):
        with patch.object(service, "frames", side_effect=EOFError) as frames, \
                patch.object(service, "collect", return_value=("", {}, 5, 5)):
            self.assertIs(next(self.samples), service.Gap.DISCONNECTED)
            next(self.samples)
            self.stop.wait.side_effect = lambda delay: self.flag.unlink()
            self.assertIs(next(self.samples), service.Gap.ACCESS)
            self.assertEqual(list(self.samples), [])
            self.assertEqual(frames.call_count, 1)

    def test_replaced_grant_cannot_resume_pending_reader(self):
        with patch.object(service, "frames", side_effect=OSError), \
                patch.object(service, "collect") as collect:
            self.assertIs(next(self.samples), service.Gap.CONNECT)
            self.flag.rename(self.root / "previous")
            self.flag.write_bytes(b"on\n")
            self.flag.chmod(0o600)
            self.assertEqual(list(self.samples), [])
            collect.assert_not_called()

    def test_stop_during_local_wait(self):
        with patch.object(service, "frames", side_effect=EOFError) as frames, \
                patch.object(service, "collect", return_value=("", {}, 5, 5)):
            self.assertIs(next(self.samples), service.Gap.DISCONNECTED)
            next(self.samples)
            self.stop.wait.side_effect = lambda delay: setattr(self.stop.is_set, "return_value", True)
            self.assertEqual(list(self.samples), [])
            self.assertEqual(frames.call_count, 1)

    def test_discontinuous_frames(self):
        a, b = "a"*32, "b"*32
        reader, writer = socket.socketpair()
        self.addCleanup(writer.close)
        self.addCleanup(reader.close)
        for epoch, seq, age in [(a, 1, 5), (a, 3, 4), (b, 1, 3), (b, 2, 60), (b, 3, 1)]:
            item = ["", {}, int(time.time())-age, time.monotonic()-age]
            data = json.dumps([epoch, seq, item]).encode()
            writer.sendall(struct.pack("!I", len(data)) + data)
        with patch.object(service, "attach", return_value=reader):
            frames = service.frames(self.root, threading.Event())
            self.addCleanup(frames.close)
            self.assertEqual(next(frames)[1], (a, 1))
            for expected in [(a, 3), (b, 1), (b, 3)]:
                self.assertIs(next(frames), service.Gap.STALE if expected == (b, 3) else service.Gap.SEQUENCE)
                _, cursor, seed = next(frames)
                self.assertEqual(cursor, expected)
                self.assertIsNone(seed)

    def test_failed_fallback_discards_overlapping_ring_and_seed(self):
        old = (("", {}, 10, 10), ("a", 2), None)
        fresh = (("", {}, 15, 15), ("a", 3), old[0])
        with patch.object(service, "frames", side_effect=[TimeoutError, iter((old, fresh))]), \
                patch.object(service.time, "monotonic", return_value=11), \
                patch.object(service, "collect", side_effect=service.subprocess.TimeoutExpired("private", 5)):
            self.assertIs(next(self.samples), service.Gap.TIMEOUT)
            self.assertIs(next(self.samples), service.Gap.LOCAL_TIMEOUT)
            self.assertEqual(next(self.samples), (fresh[0], fresh[1], None))

    def test_wire_failure_and_new_baseline(self):
        reader, writer = socket.socketpair()
        self.addCleanup(writer.close)
        self.addCleanup(reader.close)
        item = ["", {}, int(time.time()), time.monotonic()]
        for seq, row in enumerate((item, None, item, ["invalid"]), 1):
            data = json.dumps(["a"*32, seq, row]).encode()
            writer.sendall(struct.pack("!I", len(data)) + data)
        with patch.object(service, "attach", return_value=reader):
            self.assertEqual(next(self.samples)[1][1], 1)
            self.assertIs(next(self.samples), service.Gap.ABSENT)
            self.assertEqual(next(self.samples)[1:], (("a"*32, 3), None))
            self.assertIs(next(self.samples), service.Gap.INVALID)

    def test_complete_frame_has_one_deadline(self):
        # Time spent waiting for a delayed header cannot be spent on its payload again.
        clock = [0.]
        sock = Mock()
        def ready(read, write, error, delay):
            clock[0] += delay
            return (read if clock[0] >= 14 else [], [], [])
        sock.recv.return_value = b"head"
        with patch.object(service.time, "monotonic", side_effect=lambda: clock[0]), \
                patch.object(service.select, "select", side_effect=ready):
            deadline = service.FRAME_TIMEOUT
            self.assertEqual(service._read(sock, 4, self.stop, deadline), b"head")
            sock.recv.side_effect = lambda size: b"x"
            with self.assertRaises(TimeoutError):
                service._read(sock, 12, self.stop, deadline)
            self.assertEqual(clock[0], 15)

    def test_process_hints_require_clean_pairs_and_unchanged_peers(self):
        events.enable(self.root)
        self.addCleanup(events.disable)
        key = (25, "4400", "TCP", 2345, "192.0.2.3", 443, "192.0.2.2")
        quiet = {key: (10, 2, "git", "Git", "git")}
        moving = {key: (11, 2, "git", "Git", "git")}

        def observe(first, second, before=0, after=0):
            prior, _ = live_connections.measure(({}, 0, None), (first, before), 5, 5)
            owners = {25: "4400"}
            events.process_only({("git", 25): (1, 2)}, {("git", 25): (2, 2)},
                                owners, owners, prior, (second, after), 10, 10)
            return events.drain()[0]

        row, = observe(quiet, quiet)
        self.assertIn("idle", row["reason"])
        self.assertEqual(row["deltaRx"], 1)
        for field in ("peer", "port", "remote", "local", "flow_id"):
            self.assertIsNone(row[field])
        for case in [(quiet, {}), ({}, quiet), (quiet, moving), (moving, quiet),
                     ({}, {}, 1), (quiet, quiet, 1), (quiet, quiet, 0, 1)]:
            self.assertEqual(observe(*case), [])
