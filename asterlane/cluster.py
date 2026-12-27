"""Single-use scheduling requests for an explicitly trusted POSIX share."""

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import subprocess
import time
from pathlib import Path

import psutil


def _require(ok):
    if not ok:
        raise ValueError("Check pool, permissions, recipe, identity and freshness")


def _label(value):
    _require(isinstance(value, str) and re.fullmatch("[a-z0-9_-]{1,48}", value))
    return value


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _read(path, limit=16384, root=None, private=True):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root)
    with os.fdopen(fd, "rb") as stream:
        st = os.fstat(fd)
        _require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size <= limit)
        _require(st.st_uid == os.getuid() and not st.st_mode & (0o077 if private else 0o022))
        data = stream.read(limit + 1)
        end = os.stat(path, dir_fd=root, follow_symlinks=False)
        _require(
            os.path.samestat(st, end)
            and st.st_mtime_ns == end.st_mtime_ns
            and len(data) == st.st_size
        )
        return data


def _local(path, pool):
    path = Path(path).absolute()
    _require(path.resolve(strict=True) == path and not path.is_relative_to(pool))
    return path


def _recipe(path, pool):
    doc = json.loads(_read(_local(path, pool)))
    _require(isinstance(doc, dict) and set(doc) == {"name", "version", "cwd", "argv", "inputs"})
    name, version = _label(doc["name"]), _label(doc["version"])
    cwd = _local(doc["cwd"], pool)
    st = cwd.stat()
    _require(
        cwd.is_dir()
        and not pool.is_relative_to(cwd)
        and st.st_uid == os.getuid()
        and not st.st_mode & 0o022
    )
    args = doc["argv"]
    _require(
        isinstance(args, list)
        and 1 <= len(args) <= 64
        and all(isinstance(s, str) and "\0" not in s for s in args)
    )
    program = Path(args[0])
    _require(program.is_absolute())
    program = _local(program.resolve(strict=True), pool)
    st = program.stat()
    _require(
        program.is_file()
        and st.st_uid in (0, os.getuid())
        and not st.st_mode & 0o022
        and os.access(program, os.X_OK)
    )
    inputs = doc["inputs"]
    _require(isinstance(inputs, list) and 1 <= len(inputs) <= 16)
    hashes = []
    for entry in inputs:
        _require(
            isinstance(entry, str) and Path(entry).name == entry and entry not in ("", ".", "..")
        )
        data = _read(cwd / entry, 4 * 1024 * 1024, private=False)
        hashes.append((entry, hashlib.sha256(data).hexdigest()))
    revision = hashlib.sha256(_encode([name, version, program.name, args[1:], hashes])).hexdigest()
    return name, revision, cwd, [str(program), *args[1:]]


class Pool:
    def __init__(self, folder, key):
        _require(os.name == "posix" and os.getuid() != 0)
        self.folder = Path(folder).absolute()
        _require(self.folder.resolve(strict=True) == self.folder)
        self.key_path = _local(key, self.folder)
        self.key = _read(self.key_path, 32)
        _require(len(self.key) == 32)

    def __enter__(self):
        self.fd = os.open(self.folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        st = os.fstat(self.fd)
        if st.st_uid != os.getuid() or st.st_mode & 0o077:
            os.close(self.fd)
            raise ValueError("Private share required")
        return self

    def __exit__(self, *_):
        os.close(self.fd)

    def _check_directory(self):
        info = os.fstat(self.fd)
        if (
            info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or not os.path.samestat(info, self.folder.lstat())
        ):
            raise PermissionError("The pool requires stable owner-only directory permissions")

    def _sign(self, file, record):
        return hmac.digest(self.key, _encode([file, record]), "sha256").hex()

    def _create(self, file, record):
        data = _encode([self._sign(file, record), record])
        fd = os.open(
            file, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=self.fd
        )
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(fd)
        os.fsync(self.fd)
        self._check_directory()

    def _get(self, file):
        tag, record = json.loads(_read(file, 4096, self.fd))
        _require(
            isinstance(tag, str)
            and isinstance(record, dict)
            and hmac.compare_digest(tag, self._sign(file, record))
        )
        return record

    def init(self, limit):
        _require(type(limit) is int and 1 <= limit <= 32)
        with os.scandir(self.fd) as entries:
            _require(next(entries, None) is None)
        self._create("pool", {"limit": limit, "id": secrets.token_hex(16)})

    def submit(self, job, peer, recipe):
        name, revision, _, _ = _recipe(recipe, self.folder)
        pool = self._get("pool")
        self._create(
            _label(job) + ".request",
            {
                "pool": pool["id"],
                "issuer": _label(peer),
                "recipe": name,
                "revision": revision,
                "ts": int(time.time()),
            },
        )

    def _request(self, job):
        pool = self._get("pool")
        request = self._get(_label(job) + ".request")
        _require(
            request["pool"] == pool["id"]
            and type(pool["limit"]) is int
            and 1 <= pool["limit"] <= 32
        )
        return pool, request

    def status(self, job):
        _, request = self._request(job)
        state = dict(
            request, state="pending" if 0 <= time.time() - request["ts"] <= 3600 else "expired"
        )
        try:
            claim = self._get(job + ".claim")
        except FileNotFoundError:
            return state
        _require(claim["request"] == request)
        state.update(worker=claim["worker"], state="claimed, outcome unknown")
        try:
            result = self._get(job + ".result")
        except FileNotFoundError:
            return state
        _require(result["claim"] == claim)
        state.update(state="complete" if result["exit"] == 0 else "failed", exit=result["exit"])
        return state

    def work(self, job, peer, issuer, recipe, guard=None):
        pool, request = self._request(job)
        _require(request["issuer"] == _label(issuer))
        claim = {"worker": _label(peer), "request": request}
        if self.status(job)["state"] != "pending":
            return self.status(job)
        name, revision, cwd, args = _recipe(recipe, self.folder)
        _require([name, revision] == [request["recipe"], request["revision"]])
        if guard and guard.blocked():
            return {"state": "deferred", "reason": guard.state}
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage(cwd)
        if memory.available <= min(8 * 2**30, memory.total * 0.35) or disk.free <= min(
            25 * 10**9, disk.total * 0.35
        ):
            return {"state": "deferred"}
        for i in range(pool["limit"]):
            slot = f"slot-{i}"
            try:
                os.mkdir(slot, 0o700, dir_fd=self.fd)
                break
            except FileExistsError:
                continue
        else:
            return {"state": "busy"}
        release = True
        try:
            _require((name, revision, cwd, args) == _recipe(recipe, self.folder))
            _require(os.path.samestat(os.fstat(self.fd), self.folder.lstat()))
            _require(hmac.compare_digest(self.key, _read(self.key_path, 32)))
            _require(
                self._request(job) == (pool, request) and 0 <= time.time() - request["ts"] <= 3600
            )
            try:
                self._create(job + ".claim", claim)
            except FileExistsError:
                return self.status(job)
            # Once dispatch starts, only a witnessed exit makes the slot reusable.
            release = False
            self._check_directory()
            child = subprocess.Popen(
                args,
                cwd=cwd,
                env={"PATH": os.defpath},
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            code = child.wait()
            self._create(job + ".result", {"claim": claim, "exit": code})
            release = True
            return self.status(job)
        finally:
            if release:
                os.rmdir(slot, dir_fd=self.fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--key", required=True, type=Path)
    subs = parser.add_subparsers(required=True, dest="action")
    subs.add_parser("init").add_argument("--limit", type=int, default=1)
    for name in ("submit", "work", "status"):
        command = subs.add_parser(name)
        command.add_argument("job")
        if name != "status":
            command.add_argument("--peer", required=True)
            command.add_argument("--recipe", type=Path, required=True)
        if name == "work":
            command.add_argument("--issuer", required=True)
            command.add_argument("--guard", type=Path, help="this worker's local guard directory")
    args = parser.parse_args()
    try:
        with Pool(args.folder, args.key) as pool:
            if args.action == "init":
                pool.init(args.limit)
                return
            if args.action == "submit":
                pool.submit(args.job, args.peer, args.recipe)
            guard = None
            if args.action == "work" and args.guard:
                from .response import Admission

                guard = Admission(args.guard)
            result = (
                pool.work(args.job, args.peer, args.issuer, args.recipe, guard)
                if args.action == "work"
                else pool.status(args.job)
            )
            print(json.dumps(result))
            if args.action == "work" and result["state"] != "complete":
                raise SystemExit(1)
    except (OSError, ValueError, KeyError, TypeError, RecursionError, psutil.Error):
        parser.exit(2, "Request not confirmed. Check the pool and local authorization.\n")


if __name__ == "__main__":
    main()
