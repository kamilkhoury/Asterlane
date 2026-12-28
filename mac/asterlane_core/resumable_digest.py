"""Small signed restart points for the live verifier's sequential SHA-256 reads."""
import ctypes as C
from functools import cache
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from .permissions import private_bytes

INTERVAL = 64 * 2**20
MAX_AGE = 7 * 86400
_ERRORS = (OSError, ValueError, TypeError, RuntimeError, subprocess.SubprocessError)


class _Context(C.Structure):
    # CC_SHA256_CTX in CommonCrypto/CommonDigest.h. Never persist the data buffer.
    _fields_ = [("count", C.c_uint32 * 2), ("hash", C.c_uint32 * 8),
                ("wbuf", C.c_uint32 * 16)]


class _SHA256:
    def __init__(self, api):
        self.api = api
        self.ctx = _Context()
        if api[0](C.byref(self.ctx)) != 1:
            raise ValueError("Cannot initialize SHA-256")

    def update(self, data):
        if self.api[1](C.byref(self.ctx), data, len(data)) != 1:
            raise ValueError("SHA-256 update failed")

    def hexdigest(self):
        digest = (C.c_ubyte * 32)()
        if self.api[2](digest, C.byref(self.ctx)) != 1:
            raise ValueError("SHA-256 finalization failed")
        return bytes(digest).hex()

    def restore(self, offset, words):
        self.ctx.count[:] = (offset & 0xffffffff, offset >> 32)
        self.ctx.hash[:] = words


@cache
def _api():
    if sys.platform != "darwin" or C.sizeof(_Context) != 104:
        return None
    try:
        lib = C.CDLL(None)
        api = (lib.CC_SHA256_Init, lib.CC_SHA256_Update, lib.CC_SHA256_Final)
        ctx = C.POINTER(_Context)
        api[0].argtypes = [ctx]
        api[1].argtypes = [ctx, C.c_void_p, C.c_uint32]
        api[2].argtypes = [C.c_void_p, ctx]
        # Confirm the platform's public context format before enabling checkpoints.
        data = bytes(range(256))
        first = _SHA256(api)
        first.update(data)
        second = _SHA256(api)
        second.restore(len(data), first.ctx.hash[:])
        second.update(b"test")
        if (first.ctx.count[:] == [len(data), 0]
                and second.hexdigest() == hashlib.sha256(data + b"test").hexdigest()):
            return api
    except (AttributeError, ValueError, OSError, C.ArgumentError):
        pass
    return None


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


class RestartPoint:
    """One writer per lane. A checkpoint never changes a journal or a baseline."""

    def __init__(self, book, lane, size, binding):
        self.book = book
        self.path = book.dir / ("partial-" + hashlib.sha256(lane.encode()).hexdigest() + ".json")
        self.token = hashlib.sha256(_encode([lane, size, binding])).hexdigest()
        self.size = size
        self.next = INTERVAL
        self.last = None

    def begin(self):
        api = _api()
        if not api:
            return hashlib.sha256(), 0
        h = _SHA256(api)
        try:
            payload, signature = json.loads(private_bytes(self.path, 2048, secret=True))
            if type(signature) is not str:
                raise ValueError()
            self.book.signature(payload, signature)
            version, token, stamp, pos, words = payload
            if (version != "sha256-v1" or token != self.token or type(stamp) is not int
                    or not 0 <= time.time() - stamp <= MAX_AGE
                    or type(pos) is not int or not 0 < pos < self.size or pos % 64
                    or not isinstance(words, list) or len(words) != 8
                    or not all(type(x) is int and 0 <= x < 2**32 for x in words)):
                raise ValueError()
            h.restore(pos, words)
            self.next = pos + INTERVAL
            self.last = _encode([payload, signature])
            return h, pos
        except _ERRORS:
            return h, 0

    def save(self, h, pos):
        if pos < self.next or pos >= self.size or pos % 64 or not isinstance(h, _SHA256):
            return
        self.next = pos + INTERVAL
        if h.ctx.count[:] != [pos & 0xffffffff, pos >> 32]:
            return
        payload = ["sha256-v1", self.token, int(time.time()), pos, h.ctx.hash[:]]
        try:
            raw = _encode([payload, self.book.sign(_encode(payload))])
            with tempfile.NamedTemporaryFile(dir=self.book.dir, delete=False) as f:
                try:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
                    os.replace(f.name, self.path)
                finally:
                    Path(f.name).unlink(missing_ok=True)
            self.last = raw
        except _ERRORS:
            # Optional local caching must not strand a healthy read on a full disk.
            self.next = self.size

    def clear(self):
        try:
            if self.last and private_bytes(self.path, 2048, secret=True) == self.last:
                self.path.unlink()
        except _ERRORS:
            pass
