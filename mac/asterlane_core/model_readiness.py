"""Explicit local archive inspection. No model imports, service probes or discovery."""

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time

from .permissions import private_bytes

SUMMARY = "model-inspection.json"
FORMATS = ("GGUF", "Safetensors", "Mistral Safetensors")
ARCH = ("Header only", "Unidentified", "Mistral hybrid MXFP4", "Qwen", "Llama", "Gemma")
MAX_FILES = 1024


def require(ok):
    if not ok:
        raise ValueError("Unsupported or inconsistent model metadata")


def regular(path):
    st = path.lstat()
    require(stat.S_ISREG(st.st_mode) and 0 < st.st_size < 2**60)
    return st


def read(path, limit, *, prefix=False):
    before = regular(path)
    require(prefix or before.st_size <= limit)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        require(os.path.samestat(before, os.fstat(f.fileno())))
        b = f.read(min(limit, before.st_size))
    require(len(b) == min(limit, before.st_size))
    return b


def obj(raw):
    value = json.loads(raw)
    require(isinstance(value, dict))
    return value


def selected(path):
    p = Path(os.path.abspath(path))
    require(p.resolve(strict=True) == p)
    return p


def match_rows(weights, mapping, matrices):
    """Check the actual BF16 samples. Two editions can share all configuration hashes."""
    by_shard = {}
    for key, sample in matrices.items():
        if re.fullmatch(r"layers\.[0-9]+\.attention\.w[qo]\.weight", key):
            name = mapping.get(key)
            require(name is not None)
            by_shard.setdefault(name, []).append((key, sample))
    require(0 < len(by_shard) <= 4)
    for name, items in by_shard.items():
        path = weights / name
        size = regular(path).st_size
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
            length = int.from_bytes(f.read(8), "little")
            require(0 < length <= 4 * 2**20)
            header = obj(f.read(length))
            for key, sample in items:
                tensor = header.get(key)
                require(isinstance(tensor, dict) and tensor.get("dtype") == "BF16")
                rows, width = tensor.get("shape", ())
                start, end = tensor.get("data_offsets", ())
                require(all(type(n) is int for n in (rows, width, start, end))
                        and 0 <= start < end <= size - length - 8
                        and width == sample.get("width") and rows >= sample["rows"]
                        and end - start == rows * width * 2)
                n = sample["rows"] * width * 2
                require(0 < n <= 65536)
                f.seek(8 + length + start)
                block = f.read(n)
                require(len(block) == n and hashlib.sha256(block).hexdigest() == sample.get("weight_sample_sha256"))


def components(path, receipt, weights, mapping):
    """An explicitly supplied test report is historical evidence, never authority."""
    data = obj(read(selected(path), 2**20))
    require(isinstance(data.get("models"), dict) and len(data["models"]) <= 128)
    rows = [r for r in data["models"].values() if isinstance(r, dict)
            and r.get("repository") == receipt["repository"] and r.get("revision") == receipt["revision"]]
    require(len(rows) == 1)
    tok, samples = rows[0].get("tokenizer"), rows[0].get("components")
    require(isinstance(tok, dict) and isinstance(samples, dict))
    require(isinstance(tok.get("text_ids"), dict) and tok["text_ids"] and tok.get("chat_ids"))
    matrices = samples.get("projections")
    require(isinstance(matrices, dict) and 0 < len(matrices) <= 32)
    for m in matrices.values():
        require(isinstance(m, dict) and type(m.get("rows")) is int and m["rows"] > 0
                and type(m.get("max_abs_error")) in (int, float) and 0 <= m["max_abs_error"] < 1e10)
    match_rows(weights, mapping, matrices)


def inspect(path, receipt=None, report=None):
    path = selected(path)
    require(report is None or receipt is not None)
    fmt, arch, tokenizer = "Safetensors", "Unidentified", False
    config = index = None
    mapping = {}
    if path.is_file() and path.suffix.lower() == ".gguf":
        raw = read(path, 24, prefix=True)
        require(len(raw) == 24 and raw[:4] == b"GGUF" and int.from_bytes(raw[4:8], "little") in (2, 3))
        require(int.from_bytes(raw[8:16], "little") > 0 and regular(path).st_size > 24)
        fmt, arch, shards = "GGUF", "Header only", [path]
    else:
        require(path.is_dir())
        native = (path / "params.json").exists()
        if native:
            fmt = "Mistral Safetensors"
        config = path / ("params.json" if native else "config.json")
        cfg = obj(read(config, 2**20))
        converted = cfg.get("converted")
        if (native and isinstance(converted, dict) and converted.get("PackMxfp4RoutedExperts") is True
                and cfg.get("hybrid_layer_pattern")):
            arch = "Mistral hybrid MXFP4"
        elif not native:
            key = cfg.get("model_type")
            if isinstance(key, str):
                arch = next((a for a in ARCH[3:] if key.lower().startswith(a.lower())), arch)
        for filename in (("tekken.json",) if native else ("tokenizer.json", "tokenizer.model")):
            candidate = path / filename
            if candidate.exists():
                regular(candidate)
                tokenizer = True
                break
        base = "consolidated" if native else "model"
        index = path / (base + ".safetensors.index.json")
        if index.exists():
            mapping = obj(read(index, 16 * 2**20)).get("weight_map")
            require(isinstance(mapping, dict) and 0 < len(mapping) <= 250000)
            require(all(isinstance(v, str) for v in mapping.values()))
            names = set(mapping.values())
            require(len(names) <= MAX_FILES and all(
                isinstance(k, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,190}\.safetensors", k)
                for k in names))
            shards = [path / name for name in sorted(names)]
        else:
            index = None
            shards = [path / (base + ".safetensors")]
        for shard in shards:
            head = read(shard, 9, prefix=True)
            require(head[8:] == b"{" and 2 <= int.from_bytes(head[:8], "little")
                    < min(100_000_000, regular(shard).st_size - 8))
    size = sum(regular(f).st_size for f in shards)
    require(size < 2**53)
    revision = None
    if receipt is not None:
        data = obj(read(selected(receipt), 2**20))
        digests = data.get("sha256")
        require(isinstance(data.get("repository"), str) and data["repository"]
                and isinstance(data.get("revision"), str) and re.fullmatch("[0-9a-f]{40}", data["revision"])
                and isinstance(digests, dict) and data.get("shards") == len(shards))
        revision = data["revision"][:12]
        for f in shards:
            digest = digests.get(f.name)
            require(isinstance(digest, str) and re.fullmatch("[0-9a-f]{64}", digest))
        for f in (config, index):
            if f is not None:
                require(hashlib.sha256(read(f, 16 * 2**20)).hexdigest() == digests.get(f.name))
        if report is not None:
            components(report, data, path, mapping)
    return dict(at=int(time.time()), format=fmt, architecture=arch, weightBytes=size,
                shards=len(shards), tokenizer=tokenizer, receipt=receipt is not None,
                components=report is not None, revision=revision)


def validate(row):
    require(isinstance(row, dict) and set(row) == {
        "at", "format", "architecture", "weightBytes", "shards", "tokenizer", "receipt", "components", "revision"})
    require(row["format"] in FORMATS and row["architecture"] in ARCH)
    require(type(row["at"]) is int and 0 < row["at"] <= time.time() + 2)
    require(type(row["weightBytes"]) is int and 0 < row["weightBytes"] < 2**53)
    require(type(row["shards"]) is int and 0 < row["shards"] <= MAX_FILES)
    require(all(type(row[k]) is bool for k in ("tokenizer", "receipt", "components")))
    require(not row["components"] or row["receipt"])
    require((not row["receipt"] and row["revision"] is None) or
            (row["receipt"] and isinstance(row["revision"], str)
             and re.fullmatch("[0-9a-f]{12}", row["revision"])))
    return row


def publish(home, report):
    info = home.lstat()
    require(home.resolve() == home and stat.S_ISDIR(info.st_mode)
            and info.st_uid == os.getuid() and not info.st_mode & 0o022)
    raw = json.dumps(validate(report)).encode()
    with tempfile.NamedTemporaryFile(dir=home, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(raw)
            f.flush()
            os.replace(tmp, home / SUMMARY)
        finally:
            tmp.unlink(missing_ok=True)


class Latest:
    """The worker reads only a bounded local summary. Archive access is CLI-only."""

    def __init__(self):
        self.next = 0
        self.row = None

    def get(self, home):
        now = time.monotonic()
        if now >= self.next:
            self.next = now + 15
            try:
                self.row = validate(obj(private_bytes(home / SUMMARY, 1024, secret=True)))
            except (ValueError, TypeError, RecursionError, OSError):
                self.row = None
        return self.row
