"""Opt-in single GET. Keep curl's observed peer separate from file verification."""

import ipaddress
import json
import os
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

from . import operations
from .permissions import private_bytes

FILE = "curl-peers134.json"
FORMAT = "%{stderr}%{num_connects} %{local_ip} %{local_port} %{remote_ip} %{remote_port}"


def validate(command):
    if (len(command) != 4 or command[:2] != ["/usr/bin/curl", "--output"]
            or command[2] in ("", "-") or any(ord(c) <= 32 or c == "\\" for c in command[3])):
        raise ValueError()
    url = urlsplit(command[3])
    if (not url.hostname or url.username is not None or url.port == 0 or
            not (url.scheme == "https" or url.scheme == "http" and url.hostname in ("127.0.0.1", "::1"))):
        raise ValueError()


def parse(raw):
    """A single completed TCP peer can be a proxy. Never label it as an origin."""
    if len(raw) > 160 or b"%" in raw:
        raise ValueError()
    count, local, port, peer, remote = raw.decode("ascii").split()
    a, b = ipaddress.ip_address(local), ipaddress.ip_address(peer)
    if (count != "1" or a.version != b.version or a.is_unspecified or b.is_unspecified
            or not all(n.isdecimal() and 0 < int(n) <= 65535 for n in (port, remote))):
        raise ValueError()
    return [str(a), int(port), str(b), int(remote)]


def download(command, report):
    validate(command)
    # Never let -o or --write-out target a supplied path. stdout is the already
    # opened output file. Silent curl writes only the fixed report to stderr.
    args = [command[0], "-q", "--silent", "--fail", "--globoff", "--http1.1"]
    if report:
        args.extend(("--write-out", FORMAT))
    args.extend(("--url", command[3]))
    fd = os.open(command[2], os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as out, subprocess.Popen(args, stdout=out, stderr=subprocess.PIPE) as proc:
        while True:
            try:
                raw = proc.communicate()[1]
                break
            except KeyboardInterrupt:
                continue
    if not report:
        return proc.returncode, None
    try:
        peer = parse(raw)
    except ValueError:
        peer = None
    return proc.returncode, peer


def _load(root, grant):
    try:
        data = json.loads(private_bytes(root / FILE, 65536, secret=True))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or data.get("grant") != list(grant):
        return {}
    rows = data.get("rows")
    if not isinstance(rows, dict) or len(rows) > operations.LIMIT:
        raise ValueError()
    return rows


def save(root, grant, receipts, report):
    """Called with the receipt directory locked. Keep only exact retained curl IDs."""
    path = root / FILE
    if report is None and not os.path.lexists(path):
        return
    from .transfer_ledger import identity
    rows = _load(root, grant)
    if report:
        uid, peer = report
        rows.setdefault(identity("CLI", uid), peer)
    keep = {}
    for uid, _, _, tool, _, code in receipts:
        if tool == "curl" and code != "Held":
            key = identity("CLI", uid)
            if key in rows:
                keep[key] = rows[key]
    if report is None and keep == rows:
        return
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=root, delete=False) as stream:
            tmp = stream.name
            json.dump(dict(grant=grant, rows=keep), stream, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        if operations.permission(root) != grant:
            raise PermissionError()
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp:
            os.unlink(tmp)


class Reader:
    """Reuse only a validated, unchanged journal under the same history grant."""

    def __init__(self):
        self.identity = None
        self.rows = {}

    def load(self, root, grant):
        try:
            st = (root / FILE).lstat()
        except FileNotFoundError:
            self.identity, self.rows = None, {}
            return {}
        identity = (grant, st.st_dev, st.st_ino, st.st_ctime_ns, st.st_size)
        if self.identity != identity:
            self.rows = _load(root, grant)
            self.identity = identity
        return self.rows


def events(root, receipts, reader=None):
    grant = operations.permission(root)
    if not grant:
        return []
    rows = reader.load(root, grant) if reader else _load(root, grant)
    if not rows:
        return []
    now = time.time()
    batch = []
    for receipt in receipts:
        key = receipt["id"]
        if (key not in rows or receipt.get("source") != "CLI" or receipt.get("tool") != "curl"
                or receipt.get("state") not in ("Exit 0", "Failed")
                or not 0 <= now - receipt["ts"] < operations.LIFETIME
                or receipt["start"] < grant[1] / 1000):
            continue
        fields = rows[key]
        if not isinstance(fields, list) or len(fields) != 4:
            raise ValueError()
        local, port, peer, remote = fields
        if not (isinstance(local, str) and isinstance(peer, str)
                and type(port) is int and type(remote) is int
                and parse(f"1 {local} {port} {peer} {remote}".encode("ascii")) == fields):
            raise ValueError()
        ts = int(receipt["ts"])
        batch.append(dict(kind="connect", ts=ts, first=ts, parent=key, flow_id=key,
                          app="curl", source="CLI", proto="TCP", reason="curl reported peer",
                          local=local, port=port, peer=peer, remote=remote))
    return batch if operations.permission(root) == grant else []
