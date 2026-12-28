"""Isolated file, event and model diagnostics. No live service or stored user state."""

from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

import agent121 as agent
import ai122
import inference121
from asterlane_core import model_readiness as archive


class LocalFiles(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()

    def write(self, name, obj):
        p = self.home / name
        with tempfile.NamedTemporaryFile("w", dir=self.home, delete=False) as f:
            json.dump(obj, f)
        os.replace(f.name, p)
        return p


class ReaderTests(LocalFiles):
    def setUp(self):
        super().setUp()
        self.row = dict(id="a1", kind="cpu", level="red", state="open", at=99, process="private")
        self.snapshot = dict(seq=1, epoch="b"*32, at=100, mode="read", active=[self.row],
                             metrics=dict(cpu=0, gpu=10, filename="private"))
        self.events = dict(seq=1, epoch="b"*32, events=[dict(self.row, seq=1)])
        self.save()

    def save(self):
        self.write("snapshot121.json", self.snapshot)
        self.write("events121.json", self.events)

    def test_evidence(self):
        observed = agent.evidence(self.home, "a1", 110)
        self.assertEqual(observed["hostMetrics"], {"cpu": [0, "%"]})
        self.assertNotIn("private", json.dumps(observed))
        self.assertIsNone(observed["jobDeferred"])
        self.assertIsNone(observed["policyPublished"])
        self.events["events"][0]["state"] = "held"
        self.save()
        self.assertTrue(agent.evidence(self.home, "a1", 110)["policyPublished"])
        for key, now in [("b1", 110), ("a1", 146), ("a1", 95)]:
            with self.assertRaises(ValueError):
                agent.evidence(self.home, key, now)
        self.events["seq"] = 2
        self.save()
        with self.assertRaises(ValueError):
            agent.evidence(self.home, "a1", 110)

    def test_unrelated_wakes_and_expiry(self):
        reader = agent.Reader()
        emitted = []
        with patch.object(agent, "read", wraps=agent.read) as reads, patch.object(
                agent.time, "monotonic", return_value=10) as clock:
            cursor = reader.poll(self.home, 0, 100, emitted.append)
            for _ in range(100):
                self.write("unrelated", 1)
                reader.poll(self.home, cursor[0], 101, emitted.append, epoch=cursor[1])
            self.assertEqual((len(emitted), reads.call_count), (1, 2))
            clock.return_value = 15
            reader.poll(self.home, cursor[0], 105, emitted.append, epoch=cursor[1])
            self.assertEqual(reads.call_count, 4)
            with self.assertRaises(ValueError):
                reader.poll(self.home, cursor[0], 146, emitted.append, epoch=cursor[1])

    def test_replacement_gap_split_and_reset(self):
        reader = agent.Reader()
        emitted = []
        reader.poll(self.home, 0, 101, emitted.append)
        self.events.update(seq=4, events=[dict(self.row, seq=4)])
        self.write("events121.json", self.events)
        self.assertEqual(reader.poll(self.home, 1, 102, emitted.append, epoch="b"*32)[0], 1)
        self.snapshot["seq"] = 4
        self.write("snapshot121.json", self.snapshot)
        self.assertEqual(reader.poll(self.home, 1, 103, emitted.append, epoch="b"*32)[0], 4)
        self.assertEqual(emitted[-2], dict(state="gap", first=2, last=3))
        self.snapshot["seq"] = self.events["seq"] = 0
        self.events["events"] = []
        self.save()
        reader.poll(self.home, 4, 104, emitted.append, epoch="b"*32)
        self.assertEqual(emitted[-1]["reason"], "rollback")
        self.snapshot["epoch"] = self.events["epoch"] = "c"*32
        self.save()
        reader.poll(self.home, 0, 105, emitted.append, epoch="b"*32)
        self.assertEqual(emitted[-1]["reason"], "epoch")

    def test_off_unsafe_and_malformed(self):
        reader = agent.Reader()
        reader.poll(self.home, 1, 101)
        path = self.home / "events121.json"
        path.chmod(0o644)
        with self.assertRaises(ValueError):
            reader.poll(self.home, 1, 101)
        self.snapshot["mode"] = "off"
        self.save()
        with self.assertRaises(ValueError):
            reader.poll(self.home, 1, 101)
        path.unlink()
        path.symlink_to("snapshot121.json")
        with self.assertRaises(ValueError):
            reader.poll(self.home, 1, 101)
        self.write("events121.json", [])
        with self.assertRaises(ValueError):
            reader.poll(self.home, 1, 101)


class ArchiveTests(LocalFiles):
    def setUp(self):
        super().setUp()
        self.weight = self.home / "model.safetensors"
        self.weight.write_bytes((2).to_bytes(8, "little") + b"{}\x01")
        self.config = self.write("config.json", dict(model_type="llama"))

    def test_inspection_is_opt_in(self):
        report = archive.inspect(self.home)
        self.assertEqual(report["architecture"], "Llama")
        self.assertFalse(report["tokenizer"])
        self.assertFalse(report["receipt"])
        self.assertNotIn(str(self.home), json.dumps(report))
        self.assertIsNone(archive.Latest().get(self.home))
        archive.publish(self.home, report)
        self.assertEqual(archive.Latest().get(self.home), report)
        with self.assertRaises(ValueError):
            archive.publish(self.home, dict(report, prompt="private"))
        (self.home / archive.SUMMARY).chmod(0o644)
        self.assertIsNone(archive.Latest().get(self.home))

    def test_gguf_and_malformed(self):
        gguf = self.home / "archive.gguf"
        gguf.write_bytes(b"GGUF" + (3).to_bytes(4, "little") + (1).to_bytes(8, "little") + bytes(10))
        self.assertEqual(archive.inspect(gguf)["format"], "GGUF")
        gguf.write_bytes(b"GGUF")
        with self.assertRaises(ValueError):
            archive.inspect(gguf)
        self.weight.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            archive.inspect(self.home)

    def test_index_traversal_and_symlinks(self):
        index = self.write("model.safetensors.index.json", {"weight_map": {"k": "../model.safetensors"}})
        with self.assertRaises(ValueError):
            archive.inspect(self.home)
        index.unlink()
        self.weight.unlink()
        self.weight.symlink_to(self.config)
        with self.assertRaises(ValueError):
            archive.inspect(self.home)

    def test_report_revision_must_match(self):
        identity = dict(repository="local/example", revision="a"*40)
        key = "layers.1.attention.wo.weight"
        sample_bytes = b"\x80\x3f"
        header = json.dumps({key:dict(dtype="BF16", shape=[1, 1], data_offsets=[0, 2])}).encode()
        self.weight.write_bytes(len(header).to_bytes(8, "little") + header + sample_bytes)
        index = self.write("model.safetensors.index.json", dict(weight_map={key:self.weight.name}))
        receipt = self.write("receipt.json", dict(identity, shards=1, sha256={
            self.weight.name: sha256(self.weight.read_bytes()).hexdigest(),
            index.name: sha256(index.read_bytes()).hexdigest(),
            self.config.name: sha256(self.config.read_bytes()).hexdigest()}))
        sample = dict(identity, tokenizer=dict(text_ids={"ok":[1]},chat_ids=[1]),
                      components=dict(projections={key:dict(rows=1,width=1,max_abs_error=0,
                          weight_sample_sha256=sha256(sample_bytes).hexdigest())}))
        report = self.write("report.json", {"models":{"one":sample}})
        result = archive.inspect(self.home, receipt, report)
        self.assertTrue(result["components"])
        self.assertEqual(result["revision"], "a"*12)
        self.weight.write_bytes(self.weight.read_bytes()[:-2] + b"\x89\x3f")
        with self.assertRaises(ValueError):
            archive.inspect(self.home, receipt, report)
        sample["revision"] = "b"*40
        self.write("report.json", {"models":{"one":sample}})
        with self.assertRaises(ValueError):
            archive.inspect(self.home, receipt, report)
        self.write("config.json", {"model_type":"qwen"})
        with self.assertRaises(ValueError):
            archive.inspect(self.home, receipt)


class PhaseTests(unittest.TestCase):
    def test_optional_phase_validation_and_restart(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        tracker = ai122.Tracker(db)
        reply = inference121.usage(dict(timings=dict(queue_ms=0, predicted_ms=50,
            prompt_ms=3.5, time_to_first_token_ms=11, source="secret")))
        tracker.record(dict(state="ready", **reply), time.monotonic(), "test")
        with patch.object(tracker, "_snapshot", return_value={}):
            readings = tracker.sample({}, False, False)
        self.assertEqual(readings["response"]["phases"], dict(
            queueMs=0, prefillMs=3.5, decodeMs=50, firstTokenMs=11))
        self.assertNotIn("secret", json.dumps(readings))
        restored = ai122.Tracker(db)
        self.assertTrue(restored.storage)
        self.assertEqual(restored.data["successes"], 1)
        self.assertIsNone(restored.response)
        invalid = inference121.usage(dict(timings=dict(queue_ms=False, prompt_ms=float("nan"),
            predicted_ms=-1, time_to_first_token_ms="4")))
        self.assertEqual(invalid, {})
