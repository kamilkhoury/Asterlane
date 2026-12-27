"""Fetch one public HTTPS file and publish only the expected SHA-256."""

import argparse
import hashlib
import json
import os
import re
import ssl
import stat
import tempfile
import time
from contextlib import closing
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit

from .copy_queue import (
    CHUNK,
    REPORT,
    STAGING,
    TRANSIENT,
    _digest,
    _directory,
    _Pacer,
    _Progress,
    _regular,
    _stamp,
    status,
)

ATTEMPTS = 3
TIMEOUT = 20
DEADLINE = 24 * 3600
_STRONG = re.compile(r'"[!#-~]{1,256}"')


def _address(url):
    if not re.fullmatch(r"[!-~]{1,4096}", url) or any(c in url for c in "?@#\\"):
        raise ValueError("Only credential-free public links are accepted")
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if (
        parsed.scheme != "https"
        or (not parsed.port and ":" in parsed.netloc)
        or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in host.split(".")
        )
        or len(host) > 253
    ):
        raise ValueError("Expected a valid HTTPS host")
    return parsed


def _header(reply, name):
    values = reply.headers.get_all(name, [])
    if len(values) > 1:
        raise ValueError("Ambiguous response headers")
    return values[0] if values else None


def _metadata(reply, offset, tag, total):
    if reply.status in (408, 429, 500, 502, 503, 504):
        raise ConnectionError("Temporary service failure")
    if reply.status != (206 if offset else 200):
        raise ValueError("Unexpected status or redirect")
    if _header(reply, "Transfer-Encoding") is not None or _header(
        reply, "Content-Encoding"
    ) not in (None, "identity"):
        raise ValueError("Unverifiable encoding")
    length = _header(reply, "Content-Length") or ""
    if not re.fullmatch("[0-9]{1,18}", length):
        raise ValueError("Missing or invalid length")
    received = _header(reply, "ETag") or ""
    if not _STRONG.fullmatch(received):
        received = None
    span = _header(reply, "Content-Range")
    if offset:
        if (
            not tag
            or received != tag
            or int(length) != total - offset
            or span != f"bytes {offset}-{total - 1}/{total}"
        ):
            raise ValueError("Remote file or range changed")
    elif span is not None:
        raise ValueError("Unexpected range")
    return received, offset + int(length)


def _checkpoint(note, stream, digest, tag, total):
    os.fsync(stream.fileno())
    data = {"bytes": stream.tell(), "prefix": digest.hexdigest(), "etag": tag, "total": total}
    _write_record(note, data)


def _write_record(note, data):
    with tempfile.NamedTemporaryFile("w", dir=note.parent, delete=False) as tmp:
        json.dump(data, tmp)
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        os.replace(tmp.name, note)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def _resume(note, stream, progress):
    offset = os.fstat(stream.fileno()).st_size
    digest = hashlib.sha256()
    if not offset:
        return digest, None, None
    with _regular(note, private=True) as saved:
        row = json.loads(saved.read(1024))
    if not isinstance(row, dict) or "prefix" not in row:
        raise ValueError("Invalid checkpoint")
    tag, total = row.get("etag"), row.get("total")
    saved_size = row.get("bytes")
    if (
        type(total) is not int
        or not offset <= total < 10**18
        or type(saved_size) is not int
        or not 0 <= saved_size <= offset
        or (saved_size < total and (not isinstance(tag, str) or not _STRONG.fullmatch(tag)))
    ):
        raise ValueError("Insufficient evidence for resume")
    progress.total = total
    while stream.tell() < saved_size:
        block = stream.read(min(CHUNK, saved_size - stream.tell()))
        if not block:
            raise ValueError("Prefix disappeared")
        digest.update(block)
        progress.report("resuming", stream.tell())
    if stream.tell() != saved_size or digest.hexdigest() != row.get("prefix"):
        raise ValueError("Retained prefix changed")
    return digest, tag, total


def _transfer(address, stream, note, progress):
    deadline = time.monotonic() + DEADLINE
    digest, tag, total = _resume(note, stream, progress)
    retained = os.fstat(stream.fileno()).st_size
    for attempt in range(ATTEMPTS):
        offset = stream.tell()
        if offset == total:
            return
        headers = {"Accept-Encoding": "identity"}
        if offset:
            if not tag:
                raise ValueError("Resume requires a strong entity tag")
            headers.update({"Range": f"bytes={offset}-", "If-Range": tag})
        try:
            with closing(
                HTTPSConnection(
                    address.hostname,
                    address.port,
                    timeout=TIMEOUT * (attempt + 1),
                    context=ssl.create_default_context(),
                )
            ) as conn:
                conn.request("GET", address.path or "/", headers=headers)
                with conn.getresponse() as reply:
                    received, length = _metadata(reply, offset, tag, total)
                    if total is not None and (tag != received or length != total):
                        raise ValueError("Remote identity changed")
                    tag, total = received, length
                    progress.total = total
                    if retained == offset:
                        _checkpoint(note, stream, digest, tag, total)
                    pos = last = offset
                    stamp = time.monotonic()
                    progress.report("resuming" if offset < retained else "copying", offset)
                    try:
                        while stream.tell() < total:
                            if time.monotonic() >= deadline:
                                raise ValueError("Transfer deadline reached")
                            # Replay any bytes written after the last durable checkpoint.
                            replay = stream.tell() < retained
                            limit = retained if replay else total
                            block = reply.read1(min(CHUNK, limit - stream.tell()))
                            if not block:
                                raise ConnectionError("Short response")
                            if replay:
                                if stream.read(len(block)) != block:
                                    raise ValueError("Uncommitted tail differs from remote file")
                            elif stream.write(block) != len(block):
                                raise OSError("Incomplete local write")
                            digest.update(block)
                            pos = stream.tell()
                            progress.pacer.pace(len(block))
                            progress.report("resuming" if pos < retained else "copying", pos)
                            if pos - last >= 16 * CHUNK or time.monotonic() - stamp >= 8:
                                _checkpoint(note, stream, digest, tag, total)
                                last, stamp = pos, time.monotonic()
                    finally:
                        if stream.tell() == pos and pos >= retained:
                            _checkpoint(note, stream, digest, tag, total)
                    return
        except OSError as error:
            if (
                not isinstance(error, (ConnectionError, TimeoutError))
                and error.errno not in TRANSIENT
            ):
                raise
            if attempt + 1 == ATTEMPTS or time.monotonic() >= deadline:
                raise
            progress.retry(stream.tell(), 2**attempt)
            time.sleep(2**attempt)


def _publish(address, output, part, note, expected, progress):
    with _regular(part, writable=True) as stream:
        try:
            _transfer(address, stream, note, progress)
            before = _stamp(stream)
            actual = _digest(stream, lambda n: progress.report("verifying", n))
            if (
                actual != expected
                or before != _stamp(stream)
                or before[2] != progress.total
                or not os.path.samestat(part.lstat(), os.fstat(stream.fileno()))
            ):
                raise ValueError("Digest or file identity mismatch")
            os.link(part, output, follow_symlinks=False)
            part.unlink()
            note.unlink(missing_ok=True)
        except KeyboardInterrupt:
            progress.report("paused", min(progress.total, _stamp(stream)[2]))
            raise
        except (OSError, ValueError, HTTPException, RecursionError):
            progress.report("failed", min(progress.total, _stamp(stream)[2]))
            raise
        progress.report("verified", progress.total, expected)
        return expected


def _fetch(url, output, sha256, state=None, limit=None):
    address = _address(url)
    output = Path(output)
    if (
        not re.fullmatch("[0-9a-fA-F]{64}", sha256)
        or not stat.S_ISDIR(output.parent.lstat().st_mode)
        or output.name == STAGING
        or os.path.lexists(output)
    ):
        raise ValueError("Invalid digest or occupied destination")
    stage = output.parent / STAGING
    _directory(stage, create=True)
    expected = sha256.lower()
    key = hashlib.sha256(json.dumps([url, output.name, expected]).encode()).hexdigest()
    part = stage / (key + ".part")
    note = stage / (key + ".json")
    if state is None:
        return _publish(address, output, part, note, expected, _Progress(None, 1, 1, limit))
    root = Path(state)
    _directory(root, create=True)
    if output.resolve() in ((root / REPORT).resolve(), (root / ".asterlane-copy.lock").resolve()):
        raise ValueError("Status overlaps destination")
    return _publish(address, output, part, note, expected, _Progress(root, 1, 1, limit))


def fetch(url, output, sha256, state=None, *, remember=False, recover=False, limit=None):
    _Pacer(limit)
    if state is None:
        if remember or recover:
            raise ValueError("Restart requires a private state directory")
        return _fetch(url, output, sha256, limit=limit)
    root = Path(state)
    _directory(root, create=not recover)
    note = root / "restart.json"
    if output is not None and Path(output).resolve() == note.resolve():
        raise ValueError("Reserved ticket path")
    with _regular(root / ".asterlane-copy.lock", writable=True):
        if os.path.lexists(root / REPORT) and status(root) is None:
            raise ValueError("Unrecognized progress record")
        if recover:
            if remember or any(arg is not None for arg in (url, output, sha256)):
                raise ValueError("Recovery accepts only a state directory")
            with _regular(note, private=True) as saved:
                if _stamp(saved)[2] > 16384:
                    raise ValueError("Oversized ticket")
                data = json.loads(saved.read(16385))
            if (
                not isinstance(data, dict)
                or data.get("kind") != "public-https-v1"
                or not all(isinstance(data.get(k), str) for k in ("url", "output", "sha256"))
                or type(data.get("created")) is not int
                or not 0 <= time.time() - data["created"] <= 7 * 86400
                or type(data.get("claims")) is not int
                or not 0 <= data["claims"] < 3
            ):
                raise ValueError("Invalid or expired ticket")
            url, output, sha256 = data["url"], Path(data["output"]), data["sha256"]
            parent = output.parent.lstat()
            if not output.is_absolute() or data.get("directory") != [parent.st_dev, parent.st_ino]:
                raise ValueError("Destination changed")
            if limit is None:
                limit = data.get("limit")
                _Pacer(limit)
            data["claims"] += 1
        elif remember:
            if os.path.lexists(note):
                raise ValueError("Ticket already present")
            output = Path(output).absolute()
            parent = output.parent.lstat()
            data = {
                "kind": "public-https-v1",
                "url": url,
                "output": str(output),
                "sha256": sha256,
                "directory": [parent.st_dev, parent.st_ino],
                "created": int(time.time()),
                "claims": 0,
                "limit": limit,
            }
        if remember or recover:
            _address(url)
            if (
                not re.fullmatch("[0-9a-fA-F]{64}", sha256)
                or not stat.S_ISDIR(parent.st_mode)
                or output.name == STAGING
                or os.path.lexists(output)
                or output.resolve() in (note.resolve(), (root / REPORT).resolve())
                or len(json.dumps(data)) > 16384
            ):
                raise ValueError("Invalid ticket or occupied destination")
            _write_record(note, data)
        digest = _fetch(url, output, sha256, root, limit)
        if remember or recover:
            note.unlink(missing_ok=True)
        return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?")
    parser.add_argument(
        "--remember", action="store_true", help="save public URL and output privately"
    )
    parser.add_argument(
        "--recover", action="store_true", help="claim an existing private restart ticket"
    )
    parser.add_argument("--limit-mib", type=int, help="adaptive MiB/s ceiling")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--state", type=Path, help="private queue status directory")
    args = parser.parse_args()
    if not args.recover and not (args.url and args.output and args.sha256):
        parser.error("Expected URL, --output and --sha256")
    try:
        digest = fetch(
            args.url,
            args.output,
            args.sha256,
            args.state,
            remember=args.remember,
            recover=args.recover,
            limit=args.limit_mib,
        )
    except KeyboardInterrupt:
        parser.exit(130, "Interrupted. Retained data preserved.\n")
    except (OSError, ValueError, HTTPException, RecursionError):
        parser.exit(1, "Download stopped. Check destination, link, resume support and digest.\n")
    print("Verified SHA-256", digest)


if __name__ == "__main__":
    main()
