"""Public link service. Store a private restart ticket only when explicitly requested."""

from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit
from Transfer107 import download
from asterlane_core import destinations, transport_events
from asterlane_core.transfer_ledger import identity as transfer_id
from bandwidth107 import atomic, ROOT
import time
import os
import json
import hashlib
import stat
import uuid

pool = ThreadPoolExecutor(6)
lock = Lock()
rows = []
active = set()


def view():
    with lock:
        return [r.copy() for r in rows]


def identity(p):
    st = p.parent.stat()
    return [st.st_dev, st.st_ino]


def submit(url, dest, durable=False, root=ROOT, attempt=0, expected=None):
    u = urlsplit(url)
    p = Path(dest)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username != None
        or not p.is_absolute()
        or os.path.lexists(p)
    ):
        raise ValueError("Invalid request or occupied destination")
    if durable and (u.query or u.fragment or len(url) > 4096):
        raise ValueError("Only stable public URLs")
    key = hashlib.sha256(os.fsencode(p)).hexdigest()
    ticket = root / ("restart113-" + key + ".json")
    row = dict(
        id113=uuid.uuid4().hex, host=u.hostname, state="Queued", start=int(time.time()), size=0
    )
    with lock:
        if key in active:
            raise ValueError("Destination busy")
        if len(rows) >= 24:
            old = next((r for r in reversed(rows) if "end" in r), None)
            if old is None:
                raise ValueError("Queue full")
            rows.remove(old)
        if durable:
            if not attempt and ticket.exists():
                raise ValueError("Already reserved")
            parent = identity(p)
            if expected is not None and parent != expected:
                raise ValueError("Destination changed")
            record = dict(url=url, dest=str(p), parent=parent, attempt=attempt, ts=time.time())
            atomic(ticket, record)
        active.add(key)
        rows.insert(0, row)

    def progress(**kv):
        with lock:
            row.update(kv)

    def work():
        try:
            progress(state="Connecting")
            if durable and identity(p) != parent:
                raise ValueError("Destination changed")
            operation = transfer_id("Managed HTTPS", row["id113"])
            publication = []
            n = download.fetch((url, None, p), progress, parent if durable else None,
                               publication=publication,
                               connection=partial(transport_events.ManagedConnection, operation=operation))
            end = int(time.time())
            progress(state="Saved", size=n, end=end)
            if publication:
                destinations.record(root, operation, p, end, u.hostname, expected=publication[0])
            if durable:
                ticket.unlink(missing_ok=True)
        except Exception as e:
            retry = (
                durable
                and attempt < 3
                and isinstance(e, OSError)
                and not isinstance(e, (PermissionError, FileExistsError, download.ssl.SSLError))
            )
            if isinstance(e, download.urllib.error.HTTPError):
                retry = retry and e.code in (408, 429, 500, 502, 503, 504)
            if isinstance(getattr(e, "reason", None), download.ssl.SSLCertVerificationError):
                retry = False
            progress(
                state=("Waiting for retry · " if retry else "Review · ") + type(e).__name__,
                end=int(time.time()),
            )
            if durable:
                record.update(review=not retry, next=time.time() + 60 * 2**attempt)
                atomic(ticket, record)
        finally:
            with lock:
                active.discard(key)

    return pool.submit(work)


def restore(root=ROOT):
    futures = []
    for f in root.glob("restart113-*.json"):
        if len(futures) >= 24:
            break
        try:
            st = f.lstat()
            if (
                not stat.S_ISREG(st.st_mode)
                or st.st_uid != os.getuid()
                or st.st_mode & 0o077
                or st.st_size > 16384
            ):
                continue
            a = json.loads(f.read_bytes())
            p = Path(a["dest"])
            if f.name != "restart113-" + hashlib.sha256(os.fsencode(p)).hexdigest() + ".json":
                continue
            if not 0 <= time.time() - a["ts"] < 604800 or a["attempt"] > 3:
                f.unlink()
                continue
            if (
                a["attempt"] >= 3
                or a.get("review")
                or time.time() < a.get("next", 0)
                or identity(p) != a["parent"]
            ):
                continue
            if os.path.lexists(p):
                continue
            futures.append(submit(a["url"], p, True, root, a["attempt"] + 1, a["parent"]))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return futures


def supervise(root, stop):
    while not stop.is_set():
        try:
            restore(root)
        except OSError:
            pass
        stop.wait(30)
