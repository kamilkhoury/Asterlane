"""Join explicit starts and terminal receipts locally. Never record command arguments."""

import fcntl
import json
import os
import re
import tempfile
import time

from . import operations
from .permissions import private_bytes

FILE = "command-starts133.json"
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._+-]{0,63}")


def _load(root, grant):
    try:
        obj = json.loads(private_bytes(root/FILE, 131072, secret=True))
    except FileNotFoundError:
        return {}
    if not isinstance(obj, dict) or obj.get("grant") != list(grant):
        return {}
    rows = obj.get("rows")
    if not isinstance(rows, dict) or len(rows) > operations.LIMIT:
        raise ValueError()
    for key, row in rows.items():
        start, tool, verb, name, pid, token, files = row
        if (not operations.valid([key,start,start,tool,verb,0]) or not isinstance(name,str)
                or name and not LABEL.fullmatch(name) or type(pid) is not int or not 0 <= pid < 2**31
                or type(token) is not int or token < 0
                or files is not None and (type(files) is not int or not 0 < files < 2**40)):
            raise ValueError()
    return rows


def _birth(pid):
    from .macos import usage
    found = usage(pid) if pid else None
    return found[0] if found else 0


def record(root, grant, uid, start, tool, verb, label="", *, verified_files=None):
    """A private project label is optional. Archive checks are separate from an exit code."""
    if not grant or label and not LABEL.fullmatch(label):
        raise ValueError()
    if not operations.valid([uid,start,start,tool,verb,0]) or start < grant[1]:
        raise ValueError()
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    tmp = None
    try:
        for i in range(6):
            try:
                fcntl.flock(fd,fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if i == 5:
                    raise
                time.sleep(.005)
        rows = _load(root, grant)
        pid = os.getpid()
        if verified_files is not None:
            if not any(r[:2] == [uid,start] and r[3:] == [tool,verb,0]
                       for r in operations.load(root/operations.FILENAME)):
                raise ValueError()
            pid = 0
        rows[uid] = [start,tool,verb,label,pid,_birth(pid),verified_files]
        cutoff = time.time() - operations.LIFETIME
        ordered = sorted(rows.items(),key=lambda item:-item[1][0])
        keep = {k:v for k,v in ordered[:operations.LIMIT] if v[0]/1000 >= cutoff}
        with tempfile.NamedTemporaryFile(mode="w",dir=root,delete=False) as f:
            tmp = f.name
            json.dump(dict(grant=grant, rows=keep),f,separators=(",",":"))
            f.flush()
            os.fsync(f.fileno())
        if operations.permission(root) != grant:
            raise PermissionError()
        os.replace(tmp,root/FILE)
        tmp = None
    finally:
        os.close(fd)
        if tmp:
            os.unlink(tmp)


def summary(root, history, now):
    from .transfer_ledger import identity
    grant = operations.permission(root)
    if not grant:
        return [], []
    rows = _load(root,grant)
    results = {}
    notices = []
    for row in history:
        if row.get("tool") in operations.TOOLS and row["source"] != "Publisher":
            results[row["id"]] = {k:row.get(k) for k in ("id","tool","source","name","verb","state","start")}
            results[row["id"]]["end"] = row["ts"]
    for uid,(start,tool,verb,label,pid,token,files) in rows.items():
        if not 0 <= now - start/1000 < operations.LIFETIME or start < grant[1]:
            continue
        source = operations.TOOLS[tool]
        key = identity(source,uid)
        notices.append(dict(kind="operation",ts=start//1000,first=start//1000,
                            source=source,tool=tool,parent=verb,flow_id=key))
        match = results.get(key)
        if match is None:
            live = token and _birth(pid)==token
            match = results[key] = dict(id=key,source=source,tool=tool,verb=verb,start=start/1000,
                                       end=None,state="Running" if live else "Incomplete")
        match["name"] = label or tool+" "+verb
        if files is not None and match["state"]=="Exit 0":
            match.update(verified=True,files=files)
    if grant != operations.permission(root):
        return [], []
    return sorted(results.values(),key=lambda r:(r["state"]!="Running",-(r["end"] or r["start"])))[:6], notices
