import sys, os, tempfile, hashlib, json, shutil, contextlib, io, fcntl
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import transfer as t


def expect(fn, kind=t.Review):
    try:
        fn()
    except kind:
        return
    raise RuntimeError("Expected rejection")


def test(tmp, target):
    t.STATE = tmp / "jobs"
    src = tmp / "Original Ω"
    src.mkdir()
    (src / "Nested").mkdir()
    (src / "Nested" / "empty").mkdir()
    (src / "Nested" / "item").write_bytes(b"1234")
    (src / "rel").symlink_to("Nested/item")
    (src / "broken").symlink_to("nowhere")
    (src / "tool").write_bytes(b"#!/bin/sh\n")
    (src / "tool").chmod(0o700)
    (src / "zero").touch()
    for i in range(12):
        (src / ("file " + str(i))).write_bytes(os.urandom(777))
    big = src / "weights"
    big.write_bytes(os.urandom(t.LARGE + 77))
    if t.lib.setxattr(os.fsencode(src / "tool"), b"org.asterlane.test", b"tested", 6, 0, 0) != 0:
        raise RuntimeError("xattr fixture")
    expect(lambda: t.create(src, src))
    with mock.patch.object(t.shutil, "disk_usage", return_value=shutil._ntuple_diskusage(1, 1, 0)):
        expect(lambda: t.create(src, target))
    f = t.create(src, target)
    j = t.Job(f)
    part = j.box / (hashlib.sha256(b"weights").hexdigest() + ".part")
    part.write_bytes(b"wrong")
    expect(lambda: j.copy(big, j.dest / "weights", t.fingerprint(big)))
    part.write_bytes(big.read_bytes()[: t.BLOCK])
    with (f.parent / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        expect(lambda: t.run(f, False))
    (f.parent / "PAUSE").touch()
    expect(lambda: t.run(f, False))
    (f.parent / "PAUSE").unlink()
    t.store(j.box / "identity.json", "wrong")
    expect(lambda: t.run(f, False))
    t.store(j.box / "identity.json", j.cfg["id"])
    original = t.Job.guard
    calls = []

    def offline(self):
        if not calls:
            calls.append("retry")
            raise t.Offline("test disconnect")
        return original(self)

    with (
        mock.patch.object(t.Job, "guard", offline),
        mock.patch.object(t.time, "sleep", lambda _: None),
    ):
        t.run(f)
    assert calls and t.read(f.parent / "status.json")["phase"] == "Verified"
    assert not part.exists() and (j.dest / "weights").read_bytes() == big.read_bytes()
    assert len((j.home / "manifest.jsonl").read_text().splitlines()) == len(t.scan(src))
    assert os.readlink(j.dest / "rel") == "Nested/item"
    assert t.attrs(j.dest / "tool")[b"org.asterlane.test"] == b"tested"
    t.run(f, False)
    p = j.dest / "Nested/item"
    old = p.stat().st_mtime_ns
    p.write_bytes(b"bad!")
    os.utime(p, ns=(old, old))
    expect(lambda: t.run(f, False))
    assert p.read_bytes() == b"bad!" and (src / "Nested/item").read_bytes() == b"1234"
    assert t.read(j.home / "status.json")["phase"] == "Review"
    os.mkfifo(src / "fifo")
    expect(lambda: t.scan(src))
    print(
        "PASS new copy, 8 MiB+ file, SHA-256, xattr, links, empty directories, low space, overlap, lock, pause, wrong target, partial resume, simulated disconnect, rerun, corruption, conflict and special file checks"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Tests require assertions")
    with (
        tempfile.TemporaryDirectory() as a,
        tempfile.TemporaryDirectory(
            dir=sys.argv[1] if len(sys.argv) > 1 else None, prefix=".asterlane-check-"
        ) as b,
    ):
        test(Path(a).resolve(), Path(b).resolve())

if __name__ == "__main__":
    import check_batch, integration

    check_batch.check()
    integration.check()
