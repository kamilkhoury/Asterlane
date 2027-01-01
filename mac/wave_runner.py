"""Drain independent records through an explicitly chosen, isolated executor."""

import contextlib
import hashlib
import json
from pathlib import Path
import tempfile
import threading

from wave_ledger import BLOCK


class CapacityHold(Exception):
    """The next safe action is to yield to foreground work."""


@contextlib.contextmanager
def heartbeat(db, lease):
    stop = threading.Event()
    failed = threading.Event()

    def renew():
        while not stop.wait(db.ttl / 4):
            try:
                db.renew(lease)
            except Exception:
                failed.set()
                return

    task = threading.Thread(target=renew, daemon=True)
    task.start()
    try:
        yield
        if failed.is_set():
            raise RuntimeError("Lease lost")
    finally:
        stop.set()
        task.join()


def verify_digest(lease, output):
    """Cross-check every answer against the immutable input before committing."""
    output.seek(0)
    with lease.input_path.open("rb") as src:
        for index in range(lease.start, lease.start + lease.count):
            data = src.readline(BLOCK + 1)
            if not data or len(data) > BLOCK:
                raise ValueError("Invalid source length")
            expected = {"id": index, "sha256": hashlib.sha256(data).hexdigest()}
            if json.loads(output.readline(256)) != expected:
                raise ValueError("Digest mismatch")
        if src.read(1) or output.read(1):
            raise ValueError("Record count mismatch")
    output.seek(0)


def drain(db, factory, *, tasks=("digest",), replace=False, max_waves=100, report=lambda record: None):
    """Keep one guest alive only for a bounded run of the same job."""
    count = 0
    with contextlib.ExitStack() as stack:
        guest = previous = None
        while count < max_waves:
            lease = db.claim(tasks=tasks)
            if lease is None:
                break
            try:
                with heartbeat(db, lease), tempfile.TemporaryFile(dir=db.root) as output:
                    if guest and (replace or previous != lease.job or guest.retire()):
                        stack.close()
                        guest = None
                    if not guest:
                        guest = stack.enter_context(factory(lease))
                    previous = lease.job
                    stats = guest.execute(lease, output)
                    if lease.task == "digest":
                        verify_digest(lease, output)
                    guest.check()
                    db.renew(lease)
                    row = db.commit(lease, output, **stats)
            except CapacityHold:
                db.defer(lease, "Capacity hold")
                raise
            except BaseException as error:
                # Never recover an expired lease by acting on the next owner's run.
                with contextlib.suppress(RuntimeError):
                    db.fail(lease, "Worker interrupted", retry=not isinstance(error, ValueError))
                raise
            count += 1
            report(row)
            if row["state"] != "queued":
                stack.close()
                guest = None
    return count


def default_root():
    return Path.home() / "Library/Application Support/Asterlane/Waves"
