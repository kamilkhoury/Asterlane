"""Asterlane Transfer • macOS • Python stdlib only. Never remove source files."""

from pathlib import Path
import argparse, concurrent.futures as futures, contextlib, ctypes as C, errno, fcntl
import hashlib, json, os, re, shutil, stat, subprocess as sp, sys, tempfile, threading, time, uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bandwidth107, adaptive112 as ar

flow107 = bandwidth107.Client("migration")
BLOCK = 2**20
LARGE = 8 * BLOCK


def state_directory(home):
    base = Path(home) / "Library/Application Support"
    configured = os.environ.get("ASTERLANE_TRANSFER_STATE")
    if configured:
        directory = Path(configured).expanduser()
        if not directory.is_absolute() or directory.is_symlink():
            raise ValueError("Use an absolute transfer state directory")
        return directory
    roots = []
    for directory in base.glob("*-Transfer"):
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            continue
        for item in directory.glob("*/job.json"):
            if item.parent.is_symlink() or not re.fullmatch("[0-9a-f]{32}", item.parent.name):
                continue
            meta = item.lstat()
            if not stat.S_ISREG(meta.st_mode) or meta.st_size > 65536:
                continue
            try:
                job = json.loads(item.read_bytes())
            except (ValueError, OSError, RecursionError):
                continue
            if isinstance(job, dict) and job.get("id") == item.parent.name:
                roots.append(directory)
                break
    if len(roots) > 1:
        raise ValueError("Set ASTERLANE_TRANSFER_STATE to the intended transfer directory")
    return roots[0] if roots else base / "Asterlane-Transfer"


STATE = state_directory(Path.home())
lib = C.CDLL(None, use_errno=True)
os.umask(0o077)


class Review(Exception):
    pass


class Offline(Exception):
    pass


def require(ok, message):
    if not ok:
        raise Review(message)


def store(path, obj):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        json.dump(obj, f, ensure_ascii=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def read(path):
    require(not path.is_symlink(), "Unexpected link " + str(path))
    return json.loads(path.read_text())


def mount(path):
    for line in sp.check_output(["/sbin/mount"], text=True).splitlines():
        if " on " not in line:
            continue
        host, _, tail = line.partition(" on ")
        where, _, options = tail.rpartition(" (")
        if where == str(path) and options.startswith("smbfs,"):
            require(
                ":" not in host.split("@")[0] and host.startswith("//"), "Unsupported SMB identity"
            )
            return "smb:" + host
    return ""


def reconnect(url):
    """Use macOS NetFS and saved credentials. Do not supply or log a password."""
    cf = C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    net = C.CDLL("/System/Library/Frameworks/NetFS.framework/NetFS")
    ptr = C.c_void_p
    make = cf.CFStringCreateWithCString
    make.restype = ptr
    strings = [ptr(make(None, x, 0x08000100)) for x in [url.encode(), b"UIOption", b"NoUI"]]
    cf.CFURLCreateWithString.restype = ptr
    cf.CFDictionaryCreateMutable.restype = ptr
    u = ptr(cf.CFURLCreateWithString(None, strings[0], None))
    opts = ptr(cf.CFDictionaryCreateMutable(None, 0, None, None))
    require(u.value and opts.value, "Invalid SMB URL")
    cf.CFDictionarySetValue(opts, strings[1], strings[2])
    return net.NetFSMountURLSync(u, None, None, None, opts, None, None)


def volume(p):
    for q in [p, *p.parents]:
        if q.is_mount():
            return q
    raise Offline("Missing volume")


def scan(root):
    entries = {}

    def visit(base, prefix):
        with os.scandir(base) as it:
            for e in it:
                name = prefix + e.name
                s = e.stat(follow_symlinks=False)
                kind = stat.S_IFMT(s.st_mode)
                require(
                    kind in (stat.S_IFDIR, stat.S_IFREG, stat.S_IFLNK),
                    "Stop live services or use a snapshot. Unsupported entry " + name,
                )
                require(
                    not getattr(s, "st_flags", 0) & 0x40000000,
                    "Download cloud placeholder first " + name,
                )
                entries[name] = (s.st_mode, s.st_size, s.st_mtime_ns, s.st_ino)
                if kind == stat.S_IFDIR:
                    require(s.st_dev == device, "Nested mount " + name)
                    visit(e.path, name + "/")

    device = root.stat().st_dev
    visit(root, "")
    return entries


def fingerprint(path):
    s = path.lstat()
    return (s.st_mode, s.st_size, s.st_mtime_ns, s.st_ino)


def digest(p):
    h = hashlib.sha256()
    with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
        for chunk in iter(lambda: f.read(2 * BLOCK), b""):
            h.update(chunk)
    return h.hexdigest()


def attrs(path):
    raw = os.fsencode(path)

    def get(fn, *args):
        n = fn(*args, None, 0, *([0] if fn == lib.listxattr else [0, 0]))
        if n < 0:
            if C.get_errno() == errno.ENOTSUP and fn == lib.listxattr:
                return b""
            raise OSError(C.get_errno(), str(path))
        buf = C.create_string_buffer(n)
        if fn(*args, buf, n, *([0] if fn == lib.listxattr else [0, 0])) != n:
            raise Review("Attributes changed " + str(path))
        return buf.raw

    return {
        k: get(lib.getxattr, raw, k)
        for k in get(lib.listxattr, raw).split(b"\0")
        if k and k not in (b"com.apple.provenance", b"com.apple.lastuseddate#PS")
    }


def metadata(src, dst, s, write, smb):
    a = attrs(src)
    if write:
        if not smb:
            os.chmod(dst, stat.S_IMODE(s[0]) & 0o777)
        for k, v in a.items():
            if lib.setxattr(os.fsencode(dst), k, v, len(v), 0, 0):
                raise OSError(
                    C.get_errno(), "Cannot preserve " + os.fsdecode(k) + " on " + str(dst)
                )
        os.utime(dst, ns=(s[2], s[2]))
    else:
        require(
            all(
                attrs_dst.get(k) == v
                for attrs_dst in [attrs(dst) if a else {}]
                for k, v in a.items()
            ),
            "Extended attribute mismatch " + str(dst),
        )
        if not smb:
            require(dst.stat().st_mode & 0o777 == s[0] & 0o777, "Permissions differ " + str(dst))
        if stat.S_ISREG(s[0]):
            require(
                abs(dst.stat().st_mtime_ns - s[2]) < 10**9,
                "Timestamp mismatch " + str(dst) + " delta " + str(dst.stat().st_mtime_ns - s[2]),
            )


def batch(fn, items, n):
    it = iter(items)
    with futures.ThreadPoolExecutor(n) as pool:
        while True:
            group = [x for _, x in zip(range(256), it)]
            if not group:
                break
            for _ in pool.map(fn, group):
                pass


class Job:
    def __init__(self, file):
        self.file = Path(file)
        self.cfg = read(self.file)
        self.home = self.file.parent
        self.source = Path(self.cfg["source"])
        self.dest = Path(self.cfg["dest"])
        self.vol = Path(self.cfg["volume"])
        self.smb = self.cfg["smb"]
        self.box = self.dest.parent / (".ow-" + self.cfg["id"])
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.small = threading.Event()
        self.delay = 0
        self.total = self.count = self.nbytes = 0
        self.phase = "Starting"
        self.then = self.last = time.monotonic()

    def guard(self):
        if self.stop.is_set():
            raise Offline("Stopped")
        if (self.home / "PAUSE").exists():
            raise Review("Paused")
        if not self.vol.is_mount():
            raise Offline("Volume offline")
        if self.smb and mount(self.vol) != self.smb:
            raise Review("SMB identity differs")
        for p in (self.dest, self.box):
            require(p.resolve() == p and p.is_dir(), "Missing or redirected folder " + str(p))
        require(read(self.box / "identity.json") == self.cfg["id"], "Destination marker differs")
        require(
            self.source.resolve() == self.source
            and self.source.is_dir()
            and self.source.stat().st_ino == self.cfg["inode"],
            "Source changed or unavailable",
        )

    def progress(self, n=0, files=0, force=False):
        with self.lock:
            self.nbytes += n
            self.count += files
            now = time.monotonic()
            if force or now - self.last >= 5:
                self.guard()
                self.last = now
                msg = dict(
                    phase=self.phase,
                    entries=self.count,
                    total=self.total,
                    bytes=self.nbytes,
                    MBps=round(self.nbytes / 1e6 / max(now - self.then, 0.001), 2),
                    time=time.strftime("%F %T"),
                )
                store(self.home / "status.json", msg)
                print(msg, flush=True)

    def copy(self, p, q, s):
        with flow107.slot(8):
            return self.copy107(p, q, s)

    def copy107(self, p, q, s):
        # Only resume a private temporary file after reading its entire prefix.
        tmp = self.box / (
            hashlib.sha256(os.fsencode(p.relative_to(self.source))).hexdigest() + ".part"
        )
        require(not tmp.is_symlink(), "Unexpected temporary link")
        with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW), "rb") as src:
            if tmp.exists():
                require(tmp.is_file() and tmp.stat().st_nlink == 1, "Unsafe partial")
                with tmp.open("rb") as prev:
                    for b in iter(lambda: prev.read(BLOCK), b""):
                        if b != src.read(len(b)):
                            raise Review(
                                "Partial differs. Preserve it and start a fresh job for " + str(p)
                            )
                        self.progress()
            with os.fdopen(
                os.open(tmp, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600),
                "ab",
                buffering=0,
            ) as out:
                require(out.tell() == src.tell(), "Partial changed")
                for block in iter(lambda: src.read(BLOCK), b""):
                    if self.stop.is_set():
                        raise Offline("Interrupted")
                    start = time.monotonic()
                    view = memoryview(block)
                    while view:
                        n = out.write(view)
                        if not n:
                            raise OSError(errno.EIO, "Short write")
                        view = view[n:]
                    flow107.account(len(block), time.monotonic() - start)
                    self.progress(len(block))
                    if s[1] >= LARGE and self.small.is_set():
                        # Bound the queue to one writer. Back off when small-file latency climbs.
                        rate = 40 if self.delay > 0.20 else 72 if self.delay > 0.06 else 90
                        time.sleep(max(0, len(block) / (rate * 1e6) - (time.monotonic() - start)))
                if s[1] >= LARGE:
                    os.fsync(out.fileno())
        require(fingerprint(p) == s and tmp.stat().st_size == s[1], "Changed source " + str(p))
        metadata(p, tmp, s, True, self.smb)
        if self.smb:
            # SMB may reject RENAME_EXCL. Reserve the vacant name exclusively first.
            with q.open("xb") as slot:
                own = os.fstat(slot.fileno())
            now = q.lstat()
            require(
                now.st_ino == own.st_ino and now.st_size == 0 and stat.S_ISREG(now.st_mode),
                "Reservation changed " + str(q),
            )
            os.replace(tmp, q)
            os.utime(q, ns=(s[2], s[2]))
        elif lib.renamex_np(os.fsencode(tmp), os.fsencode(q), 4) != 0:
            raise OSError(C.get_errno(), "Exclusive rename failed " + str(q))

    def item(self, name):
        start = time.monotonic()
        p = self.source / name
        q = self.dest / name
        s = self.index[name]
        kind = stat.S_IFMT(s[0])
        if self.stop.is_set():
            raise Offline("Interrupted")
        require(fingerprint(p) == s, "Source changed " + name)
        if not self.verify and not os.path.lexists(q):
            if kind == stat.S_IFDIR:
                q.mkdir()
            elif kind == stat.S_IFLNK:
                q.symlink_to(os.readlink(p))
            else:
                self.copy(p, q, s)
        require(stat.S_IFMT(q.lstat().st_mode) == kind, "Destination type differs " + name)
        value = ""
        if kind == stat.S_IFLNK:
            value = os.readlink(p)
            require(value == os.readlink(q), "Link mismatch " + name)
        elif self.verify:
            metadata(p, q, s, False, self.smb)
            if kind == stat.S_IFREG:
                before = fingerprint(q)
                require(before[1] == s[1], "Size mismatch " + name)
                value = digest(p)
                require(value == digest(q) and before == fingerprint(q), "SHA-256 mismatch " + name)
                self.progress(s[1])
        if self.verify:
            require(fingerprint(p) == s, "Source changed " + name)
            with self.lock:
                print(json.dumps([name, *s, value]), file=self.out)
        if kind == stat.S_IFREG and s[1] < LARGE:
            self.delay = 0.9 * self.delay + 0.1 * (time.monotonic() - start)
        self.progress(files=1)

    def stage(self, verify):
        self.verify = verify
        self.phase = "Verifying" if verify else "Copying"
        self.then = time.monotonic()
        self.nbytes = self.count = 0
        self.progress(force=True)
        dirs = {}
        small = []
        large = []
        for name, s in self.index.items():
            if verify and name in self.hashes:
                print(json.dumps([name, *s, self.hashes[name]]), file=self.out)
                self.count += 1
                self.nbytes += s[1]
                continue
            if not verify and name in getattr(self, "packed", set()):
                self.count += 1
                self.nbytes += s[1]
                continue
            if stat.S_ISDIR(s[0]):
                dirs.setdefault(name.count("/"), []).append(name)
            elif stat.S_ISREG(s[0]) and s[1] >= LARGE:
                large.append(name)
            else:
                small.append(name)
        for depth in sorted(dirs):
            batch(self.item, dirs[depth], 8)

        def short():
            try:
                batch(self.item, small, 8)
            except BaseException:
                self.stop.set()
                raise
            finally:
                self.small.clear()

        self.small.set()
        with futures.ThreadPoolExecutor(1) as ex:
            f = ex.submit(short)
            try:
                for name in large:
                    if f.done():
                        f.result()
                    self.item(name)
            except BaseException:
                self.stop.set()
                if f.done():
                    f.result()
                raise
            f.result()
        if not verify:

            def finish(name):
                p, q = self.source / name, self.dest / name
                require(q.is_dir() and not q.is_symlink(), "Directory redirected " + name)
                metadata(p, q, self.index[name], True, self.smb)
                self.progress()

            for depth in sorted(dirs, reverse=True):
                batch(finish, dirs[depth], 8)
        self.progress(force=True)

    def execute(self):
        self.guard()
        self.index = scan(self.source)
        self.total = len(self.index)
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import batchclient

        self.packed = batchclient.accelerate(sys.modules[__name__], self)
        self.stage(False)
        batchclient.verify_batches(sys.modules[__name__], self)
        with (self.home / "pending.jsonl").open("w") as self.out:
            self.stage(True)
        self.guard()
        require(
            scan(self.source) == self.index,
            "Source changed during transfer. Review before rerunning.",
        )
        require(
            set(scan(self.dest)) == set(self.index),
            "Destination contains unexpected or missing paths",
        )
        os.replace(self.home / "pending.jsonl", self.home / "manifest.jsonl")
        self.phase = "Verified"
        self.progress(force=True)


def create(src, parent):
    src, parent = (
        Path(src).expanduser().resolve(strict=True),
        Path(parent).expanduser().resolve(strict=True),
    )
    require(src.is_dir() and parent.is_dir() and src.name, "Select two existing folders")
    require(
        not parent.is_relative_to(src) and not STATE.resolve().is_relative_to(src),
        "Choose a separate destination and a source outside the job state",
    )
    vol = volume(parent)
    require(
        not str(parent).startswith("/Volumes/") or vol != Path("/"), "Destination is not mounted"
    )
    smb = mount(vol)
    rows = scan(src)
    needed = sum(s[1] for s in rows.values() if stat.S_ISREG(s[0]))
    require(
        shutil.disk_usage(parent).free > needed + max(128 * BLOCK, len(rows) * 8192),
        "Insufficient free destination space",
    )
    key = uuid.uuid4().hex
    home = STATE / key
    dest = parent / (src.name + " - " + key[:12])
    box = parent / (".ow-" + key)
    home.mkdir(parents=True)
    box.mkdir()
    store(box / "identity.json", key)
    dest.mkdir()
    store(
        home / "job.json",
        dict(
            source=str(src),
            dest=str(dest),
            id=key,
            inode=src.stat().st_ino,
            volume=str(vol),
            smb=smb,
        ),
    )
    print("Job", key, "|", len(rows), "entries |", needed, "bytes |", dest, flush=True)
    return home / "job.json"


def run(file, retry=True):
    file = Path(file)
    with (file.parent / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Review("This job is already running")
        attempts = 0
        while True:
            j = Job(file)
            try:
                store(j.home / "status.json", {"phase": "Checking destination"})
                j.execute()
                return
            except (OSError, Offline, Review, KeyboardInterrupt) as e:
                transient = isinstance(e, Offline) or ar.transient(e)
                if j.smb and not j.vol.is_mount() and isinstance(e, FileNotFoundError):
                    transient = True
                again = (
                    retry
                    and transient
                    and not (j.home / "PAUSE").exists()
                    and not isinstance(e, KeyboardInterrupt)
                )
                status = dict(
                    phase="Reconnecting" if again else "Review",
                    detail=str(e) or "Interrupted",
                    time=time.strftime("%F %T"),
                )
                delay = ar.backoff(attempts, j.delay, ar.protected(flow107))
                if again:
                    status.update(retryAt=int(time.time()) + delay, attempt=attempts + 1)
                store(j.home / "status.json", status)
                if not again:
                    raise
                attempts += 1
                print(status, flush=True)
                for _ in range(delay):
                    if (j.home / "PAUSE").exists():
                        return
                    time.sleep(1)
                if (j.home / "PAUSE").exists():
                    return
                if j.smb and not j.vol.is_mount():
                    with contextlib.suppress(sp.TimeoutExpired):
                        sp.run([sys.executable, "-IB", __file__, "_connect", str(file)], timeout=40)


def pick(text):
    r = sp.run(
        ["/usr/bin/osascript", "-e", 'POSIX path of (choose folder with prompt "' + text + '")'],
        capture_output=True,
        text=True,
    )
    require(not r.returncode and r.stdout.strip(), "Selection cancelled")
    return r.stdout.rstrip("\n")


def main():
    if sys.argv[1:2] == ["pair"]:
        require(len(sys.argv) == 5, "pair MOUNT USER@HOST NAS_SHARE_ROOT")
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import batchclient

        return batchclient.pair(sys.modules[__name__], *sys.argv[2:])
    if sys.argv[1:2] == ["_connect"]:
        job = Job(sys.argv[2])
        require(
            job.smb.startswith("smb://") and not job.vol.is_mount(), "Unexpected reconnect request"
        )
        return reconnect(job.smb)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "action",
        choices=["start", "resume", "status", "pause", "list", "choose"],
        nargs="?",
        default="choose",
    )
    cli.add_argument("params", nargs="*")
    args = cli.parse_args()
    if args.action == "list":
        for f in STATE.glob("*/job.json"):
            print(
                f.parent.name,
                read(f)["dest"],
                read(f.parent / "status.json") if (f.parent / "status.json").exists() else "New",
            )
        return
    if args.action == "choose":
        args.params = [
            pick("Choose the source folder"),
            pick("Choose a different destination folder on the mounted drive"),
        ]
        args.action = "start"
    if args.action == "start":
        require(len(args.params) == 2, "Provide source and destination parent")
        file = create(*args.params)
    else:
        require(
            len(args.params) == 1 and re.fullmatch("[0-9a-f]{32}", args.params[0]),
            "Enter the job ID from list",
        )
        file = STATE / args.params[0] / "job.json"
        require(file.is_file(), "Unknown job")
        if args.action == "status":
            print(read(file), read(file.parent / "status.json"))
            return
        if args.action == "pause":
            (file.parent / "PAUSE").touch()
            return
        (file.parent / "PAUSE").unlink(missing_ok=True)
    run(file)
    print("SHA-256 verification complete. Originals preserved. Report folder", file.parent)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Review, OSError, ValueError, RuntimeError, sp.TimeoutExpired) as e:
        print("Stopped for review —", e, file=sys.stderr)
        sys.exit(1)
