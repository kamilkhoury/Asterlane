"""Read-only source monitor. Only journal and signed checkpoints are written."""

import json
import os
import stat
import time
import threading
import subprocess
import tempfile
import hashlib
import base64
import secrets
from pathlib import Path

from asterlane_core.verification_scope import PRIMARY, nas_lane, catalog_health
from asterlane_core.verification import MIB, SLOW_READ, ReadBudget, ReadWindow
from asterlane_core.pacing_history import PacingHistory
from asterlane_core.resumable_digest import INTERVAL, RestartPoint
from asterlane_core.verification_accounting import Coverage, annotate


def read_reason(old, m, generation, priority, focused, now=None):
    if focused:
        return "Requested recheck"
    if priority == -1:
        return "Checking a possible relocation"
    if old.get("state") == "Missing":
        return "File returned after an absence"
    if old.get("state") == "Unsupported link or type":
        return "Previously unsupported entry became a regular file"
    if generation and old.get("rehash") != generation:
        return "Full recheck requested"
    if now is not None and old.get("at", 0) > now:
        return "Previous record has a future timestamp"
    if old.get("state") == "Changed":
        return "Rechecking a previously changed file"
    if not old.get("hash"):
        return "Creating the first signed fingerprint"
    before = old.get("meta")
    if before and before[:6] == m[:6] and before[6] != m[6]:
        return "File ID changed"
    if before != m:
        return "File metadata changed"
    return "Previous signature outside the requested verification window"


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":")).encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def require(test, msg):
    if not test:
        raise ValueError(msg)


def put(p, data):
    with p.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def replace_record(path, data):
    """Fully write the staged record before replacing a mutable pointer."""
    tmp = path.parent / (secrets.token_hex(16) + ".tmp")
    put(tmp, data)
    tmp.replace(path)
    require(path.read_bytes() == data, "Record publication unconfirmed")


def ssl(*args, data=None):
    return subprocess.run(
        ["/usr/bin/openssl", *args],
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
        timeout=10,
    ).stdout


class Book:
    def __init__(self, folder):
        self.dir = folder
        self.key = folder / "sign.pem"
        self.log = folder / "journal"
        self.pub = folder / "public.pem"
        if not folder.exists():
            folder.mkdir(mode=0o700)
            put(self.key, ssl("ecparam", "-name", "prime256v1", "-genkey", "-noout"))
            self.key.chmod(0o600)
            put(self.pub, ssl("ec", "-in", self.key, "-pubout"))
            put(self.log, b"")
        self.public = self.pub.read_bytes()
        self.pin = sha(self.public)
        require(self.public == ssl("ec", "-in", self.key, "-pubout"), "Signing identity changed")
        self._load_history()

    @classmethod
    def open_witness(cls, folder, journal, keypin):
        """Replay an existing journal using only the pinned public key."""
        book = cls.__new__(cls)
        book.dir = folder
        book.log = journal
        book.pub = folder / "public.pem"
        book.public = book.pub.read_bytes()
        book.pin = sha(book.public)
        require(book.pin == keypin, "Key changed")
        book._load_history()
        return book

    def _load_history(self):
        self.seq = 0
        self.head = "0" * 64
        self.rows = {}
        self.nas_origin = {}
        self.nas_aliases = {}
        self.history = {}
        self.stamp = None
        self.verify()

    def sign(self, message):
        return base64.b64encode(ssl("dgst", "-sha256", "-sign", self.key, data=message)).decode()

    def signature(self, msg, sig):
        with tempfile.NamedTemporaryFile(dir=self.dir) as f:
            f.write(base64.b64decode(sig, validate=True))
            f.flush()
            ssl("dgst", "-sha256", "-verify", self.pub, "-signature", f.name, data=encode(msg))

    def observe_nas(self, path, row, seq):
        # Rebuild from verified records only. SMB can change inode and ctime
        # across mounts. A content or access change ends the original chain.
        old = self.rows.get(path, {})
        before, current = old.get("meta"), row.get("meta")
        origin = self.nas_origin.pop(path, None)
        aliases = self.nas_aliases.pop(path, {})
        if not current or len(current) != 7 or not current[6] or not row.get("hash") or row.get("review105"):
            return
        if row["state"] == "Missing":
            if old.get("state") == "Recorded" and before == current and old["hash"] == row["hash"]:
                self.nas_origin[path] = (current[6], seq)
        elif row["state"] == "Recorded":
            continuous = (
                origin and old.get("state") == "Recorded" and old["hash"] == row["hash"]
                and before[:2] == current[:2] and before[3:6] == current[3:6]
            )
            self.nas_origin[path] = origin if continuous else (current[6], seq)
            # Only actual signed reads can introduce an ID. Never refresh an alias on lookup.
            if continuous and before[:6] == current[:6] and old.get("rehash") == row.get("rehash"):
                aliases.pop(current[6], None)
                if before[6] != current[6]:
                    aliases[before[6]] = old["at"]
                if len(aliases) > 8:
                    aliases.pop(next(iter(aliases)))
                if aliases:
                    self.nas_aliases[path] = aliases

    def observe(self, record):
        msg, changes, sig = record
        require(
            msg["prev"] == self.head
            and msg["seq"] == self.seq + 1
            and msg["pin"] == self.pin
            and msg["digest"] == sha(encode(changes)),
            "Broken history",
        )
        self.signature(msg, sig)
        for path, row in changes.items():
            if nas_lane(path.partition("/")[0]):
                self.observe_nas(path, row, msg["seq"])
                if path.endswith(".html"):
                    from asterlane_core.card_evidence import observe_card
                    observe_card(self, path, row)
            if "review105" in row and self.rows.get(path, {}).get("review105") != row["review105"]:
                if not hasattr(self, "actions105"):
                    self.actions105 = []
                self.actions105.append(
                    [msg["seq"], msg["at"], path, row["review105"]["action"], row["state"]]
                )
        self.rows.update(changes)
        self.seq += 1
        self.head = sha(encode(msg))
        self.history[self.seq] = [msg, sig]

    def mark(self):
        st = self.log.stat()
        return st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns

    def verify(self):
        before = self.mark()
        if self.stamp is not None:
            require(
                self.stamp == before and self.pub.read_bytes() == self.public, "Journal altered"
            )
            return
        with self.log.open("rb") as f:
            for line in f:
                self.observe(json.loads(line))
        require(before == self.mark(), "Journal changed during read")
        self.stamp = before

    def append(self, changes):
        self.verify()
        msg = dict(
            seq=self.seq + 1,
            prev=self.head,
            pin=self.pin,
            at=int(time.time()),
            digest=sha(encode(changes)),
        )
        sig = self.sign(encode(msg))
        record = [msg, changes, sig]
        with self.log.open("ab") as f:
            f.write(encode(record) + b"\n")
            f.flush()
            os.fsync(f.fileno())
        self.observe(record)
        self.stamp = self.mark()

    def anchor(self, folder, frozen=False):
        if not frozen:
            self.verify()
        folder.mkdir(exist_ok=True)
        pub = folder / "public.pem"
        if not pub.exists():
            require(not any(folder.iterdir()), "Missing checkpoint key")
            put(pub, self.public)
        require(pub.read_bytes() == self.public, "Checkpoint identity mismatch")
        latest = folder / "latest.json"
        intent = self.dir / ("pending-" + sha(os.fsencode(folder.absolute())) + ".json")
        old = latest.read_bytes() if latest.exists() else None
        tip = max((int(p.stem) for p in folder.glob("[0-9]*.json") if p.stem.isdigit()), default=0)

        def numbered(seq):
            return folder / ("%012d.json" % seq)

        prior = 0
        if old is not None:
            doc = json.loads(old)
            require(
                isinstance(doc, list) and len(doc) == 2 and isinstance(doc[0], dict)
                and type(doc[0].get("seq")) is int,
                "Invalid checkpoint",
            )
            prior = doc[0]["seq"]
            require(self.history.get(prior) == doc, "Checkpoint mismatch or rollback")
            require(numbered(prior).read_bytes() == old == encode(doc), "Checkpoint file changed")

        # A previous writer may have stopped after the numbered file but before
        # publishing the pointer. A matching, signed local receipt is mandatory.
        if intent.exists():
            plan, sig = json.loads(intent.read_bytes())
            self.signature(plan, sig)
            target = plan["seq"]
            require(
                plan["purpose"] == "checkpoint-publish-v1" and plan["scope"] == intent.name
                and target in self.history and plan["digest"] == sha(encode(self.history[target]))
                and tip in (prior, target) and target >= prior,
                "Conflicting checkpoint intent",
            )
            if prior != target:
                require(plan["before"] == sha(old or b""), "Previous checkpoint changed")
                if tip == target:
                    data = encode(self.history[target])
                    require(numbered(target).read_bytes() == data, "Incomplete checkpoint")
                    replace_record(latest, data)
                    old, prior = data, target
            intent.unlink()
        require(tip == prior, "Checkpoint pointer rolled back")
        if self.seq == prior:
            return
        data = encode(self.history[self.seq])
        plan = dict(purpose="checkpoint-publish-v1", scope=intent.name,
                    seq=self.seq, before=sha(old or b""), digest=sha(data))
        sig = ssl("dgst", "-sha256", "-sign", self.key, data=encode(plan))
        replace_record(intent, encode([plan, base64.b64encode(sig).decode()]))
        path = numbered(self.seq)
        put(path, data)
        require(path.read_bytes() == data, "Checkpoint mismatch")
        require((latest.read_bytes() if latest.exists() else None) == old, "Checkpoint moved")
        replace_record(latest, data)
        intent.unlink()


def meta(st):
    return [st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_mode, st.st_uid, st.st_gid, st.st_ino]


def partial(name):
    return name.lower().endswith(
        (
            ".part",
            ".download",
            ".crdownload",
            ".tmp",
            ".partial",
            ".incomplete",
            ".opdownload",
            ".aria2",
        )
    )


def digest(p, identity, wait, speed, *, restart=None, restored=None, slow_read=None):
    with open(
        p, "rb", opener=lambda path, flags: os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK)
    ) as f:
        require(meta(os.fstat(f.fileno())) == identity, "Unstable input")
        h, pos = restart.begin() if restart else (hashlib.sha256(), 0)
        if pos:
            f.seek(pos)
            if restored:
                restored(pos)
        while True:
            size = getattr(wait, "block_size", MIB)
            if slow_read is not None:
                started = time.monotonic()
            data = f.read(size)
            if not data:
                break
            if slow_read is not None:
                # File setup, hashing, checkpoint signing and fsync still count
                # toward pacing, but only read latency can trigger a NAS hold.
                now = time.monotonic()
                if now - started >= SLOW_READ:
                    slow_read(now, now - started)
            h.update(data)
            pos += len(data)
            if restart:
                restart.save(h, pos)
            if wait(len(data) / speed):
                raise InterruptedError
        require(meta(os.fstat(f.fileno())) == identity, "Input changed during reading")
    require(meta(p.lstat()) == identity, "Unstable input")
    return h.hexdigest()


class Monitor:
    def __init__(self, d, roots, stop, drive=None, fast=False):
        self.d = d
        self.roots = roots
        self.lock = threading.RLock()
        self.stop = stop
        self.drive = drive
        self.shares = dict(getattr(roots, "bindings", {}))
        if drive:
            self.shares[PRIMARY] = drive
        self.fast = fast
        self.view = {"state": "Starting"}
        self.wake = threading.Event()
        self.stable = {}
        self.book = None
        self.fail = False
        self.nextAnchor = 0
        self.anchorAt = 0
        self.force = 0
        self.low = False
        self.pendingMetadata = 0

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()
        threading.Thread(target=self.fastcheck, daemon=True).start()
        return self

    def available(self, name):
        if name not in self.roots:
            return False
        if not nas_lane(name):
            return True
        bound = self.shares.get(name)
        return bool(bound and bound.is_mount() and self.roots[name] == bound / "AI/Weights")

    def fastcheck(self):
        # Keep change detection responsive while the main worker hashes a large model.
        while not self.stop.wait(60):
            if self.book is None or self.fail:
                continue
            try:
                flagged = 0
                online = {name for name in self.roots if self.available(name)}
                for k, row in list(self.book.rows.items()):
                    if self.stop.is_set():
                        return
                    if row["state"] != "Recorded":
                        continue
                    name, rel = k.split("/", 1)
                    if name not in online or name in self.view.get("off", []):
                        continue
                    try:
                        changed = meta((self.roots[name] / rel).lstat()) != row["meta"]
                    except OSError:
                        changed = True
                    if changed:
                        flagged += 1
                self.pendingMetadata = flagged
                if flagged:
                    self.wake.set()
            except Exception:
                self.pendingMetadata = None

    def loop(self):
        while not self.stop.is_set():
            try:
                if self.book is None:
                    self.book = Book(self.d / "Integrity86")
                self.scan()
            except InterruptedError:
                return
            except Exception as e:
                self.fail = True
                self.view = dict(
                    state="Record check failed", error=type(e).__name__, ts=int(time.time())
                )
                return
            self.wake.wait(45)
            self.wake.clear()

    def gate(self, p):
        for name, root in self.roots.items():
            if not p.is_relative_to(root):
                continue
            require(
                self.available(name) and not self.fail and self.book is not None,
                "Integrity service unavailable",
            )
            identity = meta(p.lstat())
            # A stalled SMB metadata request cannot block other signed commits.
            with self.lock:
                require(0 <= time.time() - self.view.get("ts", 0) < 300
                        and not self.fail and name not in self.view.get("off", ()),
                        "Integrity service unavailable")
                self.book.verify()
                row = self.book.rows.get(name + "/" + str(p.relative_to(root)))
                require(
                    row and row["state"] == "Recorded" and row["meta"] == identity,
                    "Integrity hold · see Downloads",
                )
                return row["hash"]

    def scan(self):
        b = self.book
        b.verify()
        now = int(time.time())
        seen = {}
        off = []
        pending = 0
        excluded = 0
        changes = {}
        todo = []
        count = 0
        if not b.seq:
            b.append({})
        if self.drive and now >= self.nextAnchor:
            self.nextAnchor = now + 300
            if self.drive.is_mount() and (self.drive / "Verification").is_dir():
                try:
                    b.anchor(self.drive / "Verification/Asterlane-86")
                    self.anchorAt = now
                except FileNotFoundError:
                    raise ValueError("Checkpoint removed")
                except OSError:
                    self.anchorAt = 0
            else:
                self.anchorAt = 0

        def flag(key, state, identity=None, value=None):
            old = b.rows.get(key, {})
            if (
                old.get("state") == state
                and old.get("observed") == value
                and old.get("observedMeta") == identity
            ):
                return
            changes[key] = dict(
                hash=old.get("hash"),
                meta=old.get("meta"),
                state=state,
                at=now,
                observed=value,
                observedMeta=identity,
            )

        for name, root in self.roots.items():
            if self.stop.is_set():
                raise InterruptedError
            if (
                not self.available(name)
                or not root.is_dir()
                or root.is_symlink()
            ):
                off.append(name)
                continue
            errors = []
            for folder, dirs, files in os.walk(root, onerror=errors.append):
                if self.stop.is_set():
                    raise InterruptedError
                for n in dirs[:]:
                    path = Path(folder) / n
                    if partial(n) or path.is_symlink():
                        dirs.remove(n)
                        excluded += 1
                        if path.is_symlink():
                            files.append(n)
                files = set(files)
                for n in files:
                    if partial(n) or n == ".DS_Store" or n.startswith("._"):
                        excluded += 1
                        continue
                    path = Path(folder) / n
                    k = name + "/" + str(path.relative_to(root))
                    old = b.rows.get(k, {})
                    try:
                        st = path.lstat()
                    except OSError:
                        errors.append(True)
                        continue
                    m = meta(st)
                    seen[k] = m
                    if not stat.S_ISREG(st.st_mode):
                        flag(k, "Unsupported link or type", m)
                        continue
                    if (
                        old.get("state") == "Recorded"
                        and old.get("meta") == m
                        and self.force < old["at"] <= now
                    ):
                        continue
                    if (
                        old.get("state") == "Changed"
                        and old.get("observedMeta") == m
                        and self.force < old["at"] <= now
                    ):
                        continue
                    if not self.fast and (
                        self.stable.get(k) != m or now - st.st_mtime < 90 or n + ".aria2" in files
                    ):
                        pending += 1
                        continue
                    todo.append(
                        (
                            0 if old.get("hash") and old.get("meta") != m else 1,
                            old.get("at", 0),
                            st.st_size,
                            k,
                            path,
                            m,
                        )
                    )
            if errors:
                off.append(name)
        for name in self.shares:
            if name not in off and not self.available(name):
                off.append(name)
        changes = {k: v for k, v in changes.items() if k.partition("/")[0] not in off}
        self.stable = seen
        online = self.roots.keys() - set(off)
        for k, row in b.rows.items():
            if k not in seen and k.partition("/")[0] in online:
                flag(k, "Missing")

        def report(state):
            alerts = [(k, r) for k, r in b.rows.items() if r["state"] != "Recorded"]
            self.view = dict(
                ts=int(time.time()),
                state=state,
                total=len(seen),
                recorded=len(b.rows) - len(alerts),
                pending=pending + len(todo) - count,
                excluded=excluded,
                off=off,
                pin=b.pin,
                head=b.head,
                seq=b.seq,
                anchor=self.anchorAt,
                issues=len(alerts),
                rows=[
                    [k, r["state"], r["at"]]
                    for k, r in sorted(alerts, key=lambda item: -item[1]["at"])[:60]
                ],
            )

        if changes:
            b.append(changes)
            changes = {}
        report("Checking" if todo else "Watching")
        start = time.monotonic()
        for _, _, size, k, path, m in sorted(todo):
            scope = k.partition("/")[0]
            if scope in off or not self.available(scope):
                continue
            if self.low:
                break
            if not self.fast and (time.monotonic() - start > 24 or count >= 4000):
                break
            if self.stop.is_set():
                raise InterruptedError

            def pause(dt):
                if time.time() - self.view.get("ts", 0) > 12:
                    self.view = dict(self.view, ts=int(time.time()))
                if self.low:
                    raise ValueError("Deferred")
                return self.stop.wait(dt)

            try:
                value = digest(
                    path,
                    m,
                    pause,
                    1e12 if self.fast else (8 if nas_lane(scope) else 48) * 2**20,
                )
            except InterruptedError:
                raise
            except (OSError, ValueError):
                continue
            if not self.available(scope):
                continue
            old = b.rows.get(k, {})
            if old.get("hash") and old["hash"] != value:
                flag(k, "Changed", m, value)
            else:
                changes[k] = dict(hash=value, meta=m, state="Recorded", at=now)
            count += 1
        if changes:
            b.append(changes)
        report("Watching" if count == len(todo) else "Deferred" if self.low else "Checking")


def comparison(old, identity, digest_value, expected, at):
    """Advisory download hashes never replace a prior signed baseline."""
    baseline = old.get("hash")
    prior = old.get("expected") if old.get("state") == "Changed" else None
    reference = prior or (expected[1] if expected else None)
    length = expected[0] if expected else old.get("expectedSize")
    conflict = reference and (digest_value != reference or length is not None and length != identity[0])
    if (baseline != digest_value if baseline else conflict):
        row = dict(hash=baseline, meta=old.get("meta"), state="Changed", at=at,
                   observed=digest_value, observedMeta=identity)
        if not baseline:
            row["expected"] = reference
            if length is not None:
                row["expectedSize"] = length
    else:
        row = dict(hash=digest_value, meta=identity, state="Recorded", at=at)
    if expected:
        row["acquisition"] = "match" if expected == (identity[0], digest_value) else "conflict"
    return row


class Live(Monitor):
    """A metadata watcher and a streaming checker per root. Only the journal writer is shared."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.writing = threading.Lock()
        self.publishing = threading.Lock()
        self.acquired = {}
        self.scan_file = self.d / "rehash86.json"
        self.generation = None
        if self.scan_file.exists():
            try:
                saved = json.loads(self.scan_file.read_bytes())
                require(type(saved["at"]) is int and isinstance(saved["id"], str)
                        and len(saved["id"]) == 32, "Invalid scan request")
                self.force, self.generation = saved["at"], saved["id"]
            except (OSError, ValueError, KeyError, TypeError):
                # A damaged request must never silently downgrade to a cached scan.
                self.generation = secrets.token_hex(16)
                self.force = int(time.time()) - 1
        self.lanes = {}
        mounts = tuple(share.name for share in self.shares.values())
        self.read_budget = ReadBudget(mounts or None)
        self.health = {"state": "unavailable"}
        self.health_next = 0
        self.pace_history = PacingHistory(self.d / "verification-pacing.json", time.time())
        self._pace_stage = None
        self.alerts = []
        self.bump = {}
        self.tip = 0
        self.reviewed = {}
        self.disposition = {}
        self.reviewUntil106 = time.monotonic() + 30
        self.noticeKeys = set()
        self.noticeProof = None
        self.noticeClean = 0
        self.moves86 = {}
        self.after86 = 0
        self.completed86 = 0
        self.clean86 = 0
        self.at86 = 0
        self.requested86 = 0
        self.follow86 = 0
        self.focus86 = set()
        self.closed105 = {}
        self.links105 = {}
        self.until105 = 0
        self.busy105 = threading.Lock()
        self.status105 = ""
        for name in self.roots:
            self.lanes[name] = dict(
                name=name,
                state="Discovering",
                total=None,
                bytes=None,
                done=0,
                checked=0,
                reading=0,
                speed=None,
                excluded=0,
                at=0,
            )
            self.bump[name] = threading.Event()

    def start(self):
        threading.Thread(target=self.begin, daemon=True).start()
        return self

    def finish_writes(self, timeout=12):
        """Stop admission and drain a signed publication without waiting for a file scan."""
        self.stop.set()
        deadline = time.monotonic() + timeout
        for lock in (self.writing, self.publishing):
            if not lock.acquire(timeout=max(0, deadline - time.monotonic())):
                return False
            lock.release()
        return True

    def publish(self, operation, *args, **kwargs):
        with self.writing:
            if self.stop.is_set():
                raise InterruptedError
            return operation(*args, **kwargs)

    def abort(self, e):
        self.fail = True
        self.view = dict(error=type(e).__name__, state="Record check failed", ts=int(time.time()))

    def begin(self):
        try:
            self.book = self.publish(Book, self.d / "Integrity86")
            if not self.book.seq:
                self.publish(self.book.append, {})
            self.issues()
            if self.drive:
                self.checkpoint()
            threading.Thread(target=self.review_loop, daemon=True).start()
            for name, root in self.roots.items():
                threading.Thread(target=self.catalog, args=(name, root), daemon=True).start()
                threading.Thread(target=self.stream, args=(name,), daemon=True).start()
            while not self.stop.is_set() and not self.fail:
                if self.drive and time.time() >= self.nextAnchor:
                    self.checkpoint()
                with self.lock:
                    self.issues()
                self.pace_history.flush(time.monotonic())
                self.wake.wait(4)
                self.wake.clear()
        except Exception as e:
            self.abort(e)

    def checkpoint(self):
        self.nextAnchor = time.time() + 180
        if not self.drive.is_mount() or not (self.drive / "Verification").is_dir():
            self.anchorAt = 0
            return
        try:
            import copy

            with self.lock:
                self.book.verify()
                snapshot = copy.copy(self.book)
                snapshot.history = self.book.history.copy()
            # A blocked share must not stall local commits or the telemetry lock.
            with self.publishing:
                if self.stop.is_set():
                    return
                snapshot.anchor(self.drive / "Verification/Asterlane-86", frozen=True)
            self.anchorAt = int(time.time())
            self.tip = snapshot.seq
        except FileNotFoundError:
            raise ValueError("Checkpoint removed")
        except OSError:
            self.anchorAt = 0

    def reconcile(self, cache):
        # A receipt is local, signed, scoped to a journal head and an exact observation.
        # It never changes the journal, copy gate or the source files.
        path = self.book.dir / "review103.json"
        if not path.exists():
            return {}
        doc, sig = json.loads(path.read_bytes())
        self.book.signature(doc, sig)
        with self.lock:
            require(
                doc["purpose"] == "integrity-review-v1"
                and self.book.history[doc["seq"]][0]["pin"] == self.book.pin
                and sha(encode(self.book.history[doc["seq"]][0])) == doc["head"],
                "Wrong history",
            )
            rows = self.book.rows.copy()
        accepted = {}
        for k, item in doc["items"].items():
            if self.stop.is_set() or self.fail:
                raise InterruptedError
            r = rows.get(k)
            if not r or sha(encode(r)) != item["id"]:
                continue
            try:
                name, rel = k.split("/", 1)
                if not self.available(name):
                    continue
                root = self.roots[name]
                p = root / rel
                if root.is_symlink() or not root.is_dir():
                    continue
                if p.parent.resolve() != p.parent:
                    continue
                if r["state"] == "Unsupported link or type" and not r.get("hash"):
                    if not p.is_symlink() or os.readlink(p) != item["link"]:
                        continue
                    if not item.get("fixture"):
                        target = Path(item["target"])
                        if not target.is_relative_to(root) or p.resolve(strict=True) != target:
                            continue
                        st = target.lstat()
                        if item["directory"]:
                            if not stat.S_ISDIR(st.st_mode):
                                continue
                        elif not stat.S_ISREG(st.st_mode) or st.st_size != item["size"]:
                            continue
                        other = rows.get(name + "/" + str(target.relative_to(root)))
                        if other and other["state"] != "Recorded":
                            continue
                elif r["state"] == "Missing" and r.get("hash"):
                    try:
                        p.lstat()
                        continue
                    except FileNotFoundError:
                        pass
                    if item.get("decision") == "intentional-deletion":
                        if (
                            item.get("original") == r["hash"]
                            and item.get("confirmedAt", 0) >= r["at"]
                        ):
                            accepted[k] = (item["id"], "Intentional deletions", time.monotonic())
                        continue
                    dest = Path(item["copy"])
                    mount = Path(item["volume"])
                    if (
                        not mount.is_mount()
                        or not dest.is_relative_to(mount)
                        or dest.resolve(strict=True) != dest
                    ):
                        continue
                    st = dest.lstat()
                    identity = meta(st)
                    if not stat.S_ISREG(st.st_mode) or st.st_size != r["meta"][0]:
                        continue
                    key = (dest, r["hash"])
                    stamp, prev = cache.get(key, (0, None))
                    if prev != (st.st_dev, identity) or stamp <= max(
                        self.force, time.time() - 86400
                    ):
                        if self.low:
                            continue

                        def delay(dt):
                            if self.low:
                                raise ValueError("Deferred")
                            return self.stop.wait(dt)

                        if digest(dest, identity, delay, 8 * 2**20) != r["hash"]:
                            continue
                        cache[key] = (time.time(), (st.st_dev, identity))
                else:
                    continue
                accepted[k] = (item["id"], item["label"], time.monotonic())
            except (ValueError, OSError, RuntimeError, KeyError):
                continue
        return accepted

    def review_loop(self):
        cache = {}
        while not self.stop.is_set() and not self.fail:
            try:
                result = self.reconcile(cache)
            except InterruptedError:
                return
            except Exception:
                result = {}
            try:
                from asterlane_core.card_evidence import reconcile_cards
                reconcile_cards(self, cache)
            except InterruptedError:
                return
            except Exception:
                # Card receipts are supplementary. Keep unresolved notices open.
                self.cardError124 = True
            else:
                self.cardError124 = False
            with self.lock:
                self.reviewed = result
                self.issues()
                self.reviewUntil106 = 0
            self.stop.wait(30)

    def choices105(self):
        # Only opaque tokens are accepted back from the renderer.
        for k, r in self.book.rows.items():
            if r["state"] == "Recorded":
                continue
            closed = self.closed105.get(k)
            if r.get("card124"):
                r = dict(r, reference=r["card124"]["summary"])
            if r["state"] == "Unsupported link or type" and k in self.links105:
                ref, m = self.links105[k]
                r = dict(r, reference=ref, linkMeta=m)
            if closed == "Verified relocations" and k in self.moves86:
                r = dict(r, reference=self.moves86[k][0])
            token = sha(encode([k, r, closed]))
            yield token, k, r, closed

    def desk105(self):
        if time.monotonic() > self.until105 or not self.book:
            return None
        with self.lock:
            rows = [
                [
                    token,
                    k,
                    r["state"],
                    r["at"],
                    closed,
                    r.get("hash"),
                    r.get("observed"),
                    r.get("reference"),
                ]
                for token, k, r, closed in self.choices105()
            ]
            return dict(
                rows=rows,
                history=list(reversed(getattr(self.book, "actions105", [])[-500:])),
                status=self.status105,
            )

    def submit105(self, value):
        if not self.busy105.acquire(False):
            return
        self.status105 = "Checking the selection…"

        def run():
            try:
                self.decide105(json.loads(value))
            except Exception as e:
                self.status105 = (
                    "Review failed. Check journal health and refresh the selection."
                    if not isinstance(e, ValueError)
                    else "Review stopped. " + str(e)[:120]
                )
            finally:
                self.busy105.release()

        threading.Thread(target=run, daemon=True).start()

    def decide105(self, request):
        action = request["action"]
        ids = request["ids"]
        require(
            action in ("deleteConfirmed", "acknowledge", "reopen")
            and isinstance(ids, list)
            and 1 <= len(ids) <= 500
            and len(set(ids)) == len(ids),
            "Invalid selection.",
        )
        wanted = set(ids)

        def selected():
            require(
                self.book and not self.fail and not self.stop.is_set(),
                "Integrity service unavailable.",
            )
            self.book.verify()
            found = [entry for entry in self.choices105() if entry[0] in wanted]
            require(len(found) == len(wanted), "A finding changed. Review the current list.")
            return found

        with self.lock:
            entries = selected()
        changes = {}
        now = int(time.time())

        def check(token, k, r, closed):
            require(not self.stop.is_set(), "Monitor stopping.")
            state = r["state"]
            require(
                action
                == (
                    "reopen"
                    if closed
                    else "deleteConfirmed"
                    if state == "Missing"
                    else "acknowledge"
                ),
                "Select one type of decision.",
            )
            if not closed:
                name, rel = k.split("/", 1)
                require(self.available(name),
                        "Source is not configured or unavailable.")
                root = self.roots[name]
                p = root / rel
                require(
                    not self.lanes[name].get("off")
                    and root.is_dir()
                    and root.resolve() == root
                    and p.parent.resolve() == p.parent
                    and p.is_relative_to(root)
                    and ".." not in p.parts,
                    "Source unavailable or redirected.",
                )
                try:
                    st = p.lstat()
                except FileNotFoundError:
                    st = None
                if state == "Missing":
                    require(st is None, "A file returned. Wait for its next check.")
                elif state == "Changed":
                    require(
                        st
                        and stat.S_ISREG(st.st_mode)
                        and meta(st) == r.get("observedMeta")
                        and r.get("observed"),
                        "File changed again. Wait for its next check.",
                    )
                else:
                    require(
                        state == "Unsupported link or type"
                        and st
                        and stat.S_ISLNK(st.st_mode)
                        and r.get("reference") == os.readlink(p)
                        and r.get("linkMeta") == meta(st),
                        "Link unavailable or changed. Wait for its next check.",
                    )

        for token, k, r, closed in entries:
            check(token, k, r, closed)
            changes[k] = dict(r, review105=dict(action=action, at=now, prior=token))
        for entry in reversed(entries):
            check(*entry)
        with self.lock:
            selected()
            self.commit(changes)
            self.nextAnchor = 0
            self.wake.set()
            self.status105 = (
                ("Reopened " if action == "reopen" else "Resolved ")
                + str(len(changes))
                + " · signed journal entry "
                + str(self.book.seq)
            )
            for name in {k.split("/", 1)[0] for k in changes}:
                if name in self.lanes:
                    self.lanes[name]["requested"] = True
        # Disk and journal are separate stores. Reopen evidence that moved during signing.
        if action != "reopen":
            moved = {}
            for entry in entries:
                try:
                    check(*entry)
                except (OSError, ValueError):
                    k = entry[1]
                    moved[k] = changes[k]
            if moved:
                with self.lock:
                    reopened = {
                        k: dict(
                            r,
                            review105=dict(
                                action="reopen",
                                at=int(time.time()),
                                prior=sha(encode(r)),
                                reason="Evidence changed during review",
                            ),
                        )
                        for k, r in moved.items()
                        if self.book.rows.get(k) == r
                    }
                    self.commit(reopened)
                    self.status105 = (
                        "Evidence changed during review. Inspect " + str(len(moved)) + " findings."
                    )
                    self.nextAnchor = 0
                    self.wake.set()

    def issues(self):
        alerts = []
        counts = {}
        closed = {}
        expiry = time.monotonic() - 120
        for k, r in self.book.rows.items():
            if r["state"] == "Recorded":
                continue
            decision = r.get("review105", {}).get("action")
            if decision in ("deleteConfirmed", "acknowledge") or (
                decision == "generated" and r.get("card124")
            ):
                label = {"deleteConfirmed": "Intentional deletions", "acknowledge": "Acknowledged",
                         "generated": "Verified publication"}[decision]
                closed[k] = label
                counts[label] = counts.get(label, 0) + 1
                continue
            move = self.moves86.get(k)
            if move and not decision and r["state"] == "Missing":
                target, source, other, until = move
                if r == source and self.book.rows.get(target) == other and time.monotonic() < until:
                    label = "Verified relocations"
                    closed[k] = label
                    counts[label] = counts.get(label, 0) + 1
                    continue
            a = self.reviewed.get(k)
            if a and a[2] > expiry and a[0] == sha(encode(r)):
                closed[k] = a[1]
                counts[a[1]] = counts.get(a[1], 0) + 1
                continue
            alerts.append([k, r["state"], r["at"]])
        self.closed105 = closed
        self.disposition = counts
        self.alerts = sorted(alerts, key=lambda x: -x[2])
        if alerts:
            self.clean86 = self.noticeClean = 0
            self.noticeKeys.update(k for k, _, _ in alerts)
            self.noticeProof = None

    def commit(self, changes):
        if not changes:
            return
        with self.lock:
            if self.fail:
                raise InterruptedError
            self.publish(self.book.append, changes)
            self.issues()

    def verifyNotice86(self):
        # Refresh catalogs and revisit changed files without expiring healthy baselines.
        with self.lock:
            if self.fail or not self.book:
                return
            self.requested86 += 1
            if self.follow86 and time.monotonic() - self.after86 < 30:
                return
            self.clean86 = self.noticeClean = 0
            self.after86 = time.monotonic()
            self.follow86 = 2
            self.focus86.update(k for k, state, _ in self.alerts if state == "Changed")
            for lane in self.lanes.values():
                lane["requested"] = True
            self.wake.set()

    def catalog86(self, name, seen, started, ok, ambiguous=()):
        # A relocation is derived evidence only. It cannot authorize a copy or erase history.
        prefix = name + "/"
        rows = self.book.rows
        self.moves86 = {k: v for k, v in self.moves86.items() if not k.startswith(prefix)}
        lane = self.lanes[name]
        lane["scanStart"] = started if ok else 0
        if not ok:
            self.clean86 = self.noticeClean = 0
            self.issues()
            return
        nas = nas_lane(name)
        cutoff = max(time.time() - 604800, self.force)
        old = {}
        new = {}
        for key, row in rows.items():
            m = row.get("meta")
            if (
                not key.startswith(prefix)
                or not row.get("hash")
                or not m
                or len(m) != 7
                or not m[6]
                or key in ambiguous
            ):
                continue
            signature = (row["hash"], m[0], m[1])
            if not nas:
                signature += (m[6],)
            if key not in seen and row["state"] == "Missing":
                # An excluded ancestor cannot prove its child disappeared.
                parts = key.split("/")
                if any(
                    "/".join(parts[:i]) in ambiguous or partial(parts[i - 1])
                    for i in range(2, len(parts))
                ):
                    continue
                old.setdefault(signature, []).append(key)
            elif row["state"] == "Recorded" and seen.get(key) == m:
                new.setdefault(signature, []).append(key)
        now = time.monotonic()
        # A second path with the same dimensions may still be waiting for its digest.
        pending = set()
        if nas and old:
            for path, m in seen.items():
                current = rows.get(path, {})
                if (current.get("state") != "Recorded" or current.get("meta") != m
                        or not self.reusable(current) or current["at"] <= cutoff):
                    pending.add((m[0], m[1]))
        for signature, origins in old.items():
            if signature[1:3] in pending:
                continue
            matches = new.get(signature, [])
            if len(origins) != 1 or len(matches) != 1:
                continue
            source, target = origins[0], matches[0]
            if rows[source].get("review105"):
                continue
            if nas:
                missing = self.book.nas_origin.get(source)
                first = self.book.nas_origin.get(target)
                current = rows[target]
                if (
                    not missing or not first or first[0] != missing[0] or first[1] < missing[1]
                    or rows[source]["meta"][3:6] != current["meta"][3:6]
                    or not self.reusable(current) or current["at"] <= cutoff
                ):
                    continue
            self.moves86[source] = (target, rows[source], rows[target], started + 300)
        self.issues()
        if lane["done"] != lane["total"]:
            self.clean86 = 0
        if any(
            x.get("off")
            or x.get("scanStart", 0) <= self.after86
            or now - x.get("scanStart", 0) > 300
            for x in self.lanes.values()
        ):
            return
        if self.generation and all(x.get("rehashDone") for x in self.lanes.values()):
            self.scan_file.unlink(missing_ok=True)
            self.generation = None
        self.completed86 += 1
        self.after86 = now
        self.at86 = int(time.time())
        ok = (
            not self.alerts
            and not self.low
            and all(x["done"] == x["total"] for x in self.lanes.values())
        )
        self.clean86 = min(2, self.clean86 + 1) if ok else 0
        # Notice closure is narrower than a clean volume. Unrelated first baselines
        # never authorize a copy and need not keep an independently proven move open.
        proof = []
        if not self.alerts and not self.low:
            for k in sorted(self.noticeKeys):
                row = rows.get(k, {})
                if k in self.closed105:
                    move = self.moves86.get(k)
                    proof.append((k, row, self.closed105[k], move[:3] if move else None))
                elif row.get("state") == "Recorded" and row.get("hash"):
                    proof.append((k, row))
                else:
                    break
        if (
            proof
            and len(proof) == len(self.noticeKeys)
            and all(not x.get("priorPending", True) for x in self.lanes.values())
        ):
            self.noticeClean = min(2, self.noticeClean + 1) if proof == self.noticeProof else 1
            self.noticeProof = proof
        else:
            self.noticeClean = 0
        if self.follow86:
            self.follow86 -= 1
        if self.follow86 or self.clean86 == 1 and self.requested86:
            for item in self.lanes.values():
                item["requested"] = True

    def recheck86(self, off):
        with self.lock:
            clean = (
                self.clean86
                if not off
                and not self.alerts
                and not self.low
                and 0 <= time.time() - self.at86 <= 300
                and all(x["done"] == x["total"] for x in self.lanes.values())
                else 0
            )
            confirmed = (
                self.noticeClean
                if not off
                and not self.alerts
                and not self.low
                and 0 <= time.time() - self.at86 <= 300
                else 0
            )
            if off:
                status = "Waiting for complete access to all monitored folders"
            elif self.low:
                status = "Deferred by resource protection"
            elif self.follow86:
                status = "Refreshing monitored folders"
            elif self.alerts:
                status = str(len(self.alerts)) + " findings remain · review evidence"
            elif clean == 2:
                status = "Two clear catalog checks"
            elif confirmed == 2:
                status = "Findings resolved · background checks continue"
            elif clean:
                status = "First clear check · waiting for confirmation"
            else:
                status = "Waiting for catalog and file checks"
            return dict(
                status=status,
                requested=self.requested86,
                completed=self.completed86,
                clean=clean,
                noticeClean=confirmed,
                at=self.at86,
            )

    def pacing(self, frame):
        for item in frame.get("lanes", ()):
            item.pop("paceMiB", None)
            item.pop("paceReason", None)
        policy = self._pacing(frame)
        applied = next((x["paceMiB"] for x in frame.get("lanes", ()) if "paceMiB" in x), None)
        policy["history"] = self.pace_history.observe(time.time(), policy, applied)
        return policy

    def _pacing(self, frame):
        """Join this host decision to an applied block on the same active read."""
        now = time.monotonic()
        policy = self.read_budget.explain(now)
        self._pace_stage = policy["stage"] if policy["fresh"] else None
        if (self._pace_stage is None or self.low or self.fail
                or not 0 <= time.time() - frame["ts"] < 5):
            return policy
        for item in frame["lanes"]:
            if not nas_lane(item["name"]) or not item.get("accounting", {}).get("live"):
                continue
            lane = self.lanes[item["name"]].copy()
            applied = lane.get("_pace")
            if (not applied or lane["state"] != "Reading" or lane.get("off")
                    or not 0 <= now - lane["_advanced"] < 5
                    or not 0 < item["reading"] <= lane["reading"] < item["size"]
                    or item["readID"] != lane["readID"]):
                continue
            stage, requested, target, reason = applied
            if stage == self._pace_stage and requested == (policy["target"], policy["reason"]):
                item.update(paceMiB=target, paceReason=reason)
        return policy

    def snapshot(self):
        if self.fail:
            return self.view
        samples = [lane.copy() for lane in self.lanes.values()]
        now = int(time.time())
        lanes = []
        for raw in samples:
            item = {k: v for k, v in raw.items() if k != "todo" and not k.startswith("_")}
            annotate(item, raw, now, time.monotonic(), self.low)
            if nas_lane(item["name"]):
                share = self.shares.get(item["name"])
                item["mount126"] = share.name if share else None
                item["remote130"] = True
                item["primary130"] = item["name"] == PRIMARY
                if item["primary130"]:
                    item["providers126"] = getattr(self.acquired, "providers", {})
            lanes.append(item)
            if (self.low or item.get("off") or item.get("state") != "Reading"
                    or not 0 <= now - (item.get("tick") or item.get("readAt", 0)) < 10):
                item.pop("leaf", None)
                item.pop("reason", None)
        active = any(x["state"] == "Reading" for x in lanes)
        total = sum(x["total"] or 0 for x in lanes)
        done = sum(x["done"] for x in lanes)
        pending = sum(x.get("accounting", {}).get("remaining", 0) for x in lanes)
        off = [x["name"] for x in lanes if x.get("off") or not x["at"]
               or not 0 <= now - x["at"] < 120]
        if time.monotonic() >= self.health_next:
            self.health = catalog_health(self.d)
            self.health_next = time.monotonic() + 15
        state = (
            "Deferred"
            if self.low
            else "Hashing"
            if active
            else "Discovering"
            if any(x["total"] is None for x in lanes)
            else "Checking"
            if pending
            else "Watching"
        )
        b = self.book
        self.view = dict(
            state=state,
            ts=now,
            recheck86=self.recheck86(off),
            lanes=lanes,
            library130=self.health,
            rejected130=getattr(self.roots, "rejected", 0),
            total=None if off else total,
            recorded=None if off else done,
            pending=None if off else pending,
            off=off,
            excluded=None if off else sum(x["excluded"] for x in lanes),
            rehash=bool(self.generation),
            initialReview=time.monotonic() < self.reviewUntil106,
            issues=len(self.alerts),
            rows=self.alerts[:500],
            reviewed=self.disposition,
            desk105=self.desk105(),
            anchor=self.anchorAt,
            tip=self.tip,
            pin=b.pin if b else None,
            seq=b.seq if b else None,
            head=b.head if b else None,
        )
        try:
            from asterlane_core.card_evidence import card_counts
            if not getattr(self, "cardError124", False):
                self.view["cards124"] = card_counts(self)
        except Exception:
            self.view["cards124"] = None
        return self.view

    def request(self):
        with self.lock:
            generation, at = secrets.token_hex(16), int(time.time()) - 1
            replace_record(self.scan_file, encode(dict(id=generation, at=at)))
            self.generation, self.force = generation, at
            self.clean86 = self.noticeClean = 0
            for lane in self.lanes.values():
                lane["requested"] = True
                lane["rehashDone"] = False
        self.wake.set()

    def reusable(self, row):
        return not self.generation or row.get("rehash") == self.generation

    def catalog(self, name, root):
        lane = self.lanes[name]
        stable = {}
        nas = nas_lane(name)
        try:
            while not self.stop.is_set() and not self.fail:
                if not self.available(name) or not root.is_dir() or root.is_symlink():
                    lane.update(off=True, todo=[], state="Offline")
                    with self.lock:
                        self.catalog86(name, {}, 0, False)
                    self.stop.wait(15)
                    continue
                lane["requested"] = False
                lane["discovering"] = True
                if name == PRIMARY and self.d == Path.home() / "Library/Application Support/Asterlane":
                    from asterlane_core import acquisition
                    self.acquired = acquisition.load(Path.home())
                started = time.monotonic()
                seen = {}
                invalid = set()
                links = {}
                errors = []
                excluded = 0
                todo = []
                now = int(time.time())
                ambiguous = set()
                for folder, dirs, files in os.walk(root, onerror=errors.append):
                    if self.stop.is_set() or self.fail:
                        return
                    for n in dirs[:]:
                        if partial(n):
                            dirs.remove(n)
                            excluded += 1
                        elif (Path(folder) / n).is_symlink():
                            dirs.remove(n)
                            files.append(n)
                    files = set(files)
                    for n in files:
                        if n + ".aria2" in files:
                            ambiguous.add(name + "/" + str((Path(folder) / n).relative_to(root)))
                            excluded += 1
                            continue
                        if partial(n) or n == ".DS_Store" or n.startswith("._"):
                            excluded += 1
                            continue
                        path = Path(folder) / n
                        k = name + "/" + str(path.relative_to(root))
                        try:
                            st = path.lstat()
                        except OSError:
                            errors.append(1)
                            continue
                        if not stat.S_ISREG(st.st_mode):
                            invalid.add(k)
                            if stat.S_ISLNK(st.st_mode):
                                try:
                                    links[k] = (os.readlink(path), meta(st))
                                except OSError:
                                    errors.append(1)
                            continue
                        if st.st_nlink != 1:
                            ambiguous.add(k)
                        seen[k] = meta(st)
                        if len(seen) % 100 == 0:
                            lane["discovered"] = len(seen)
                if nas and not self.available(name):
                    lane.update(off=True, todo=[], state="Offline")
                    with self.lock:
                        self.catalog86(name, {}, 0, False)
                    continue
                with self.lock:
                    self.book.verify()
                    rows = self.book.rows
                    changes = {}
                    coverage = Coverage()

                    def issue(k, state):
                        old = rows.get(k, {})
                        if old.get("state") != state:
                            changes[k] = dict(
                                state=state, hash=old.get("hash"), meta=old.get("meta"), at=now
                            )

                    self.links105 = {
                        k: v for k, v in self.links105.items() if not k.startswith(name + "/")
                    }
                    self.links105.update(links)
                    for k in invalid:
                        issue(k, "Unsupported link or type")
                        old = rows.get(k, {})
                        if (
                            old.get("state") == "Unsupported link or type"
                            and old.get("review105")
                            and links.get(k) != (old.get("reference"), old.get("linkMeta"))
                        ):
                            changes[k] = dict(
                                state=old["state"],
                                hash=old.get("hash"),
                                meta=old.get("meta"),
                                at=now,
                            )
                    missing86 = set()
                    if not errors:
                        for k, r in rows.items():
                            if (
                                k.startswith(name + "/")
                                and k not in seen
                                and k not in invalid
                                and k not in ambiguous
                            ):
                                issue(k, "Missing")
                                identity = r.get("meta")
                                if (
                                    identity
                                    and len(identity) == 7
                                    and identity[6]
                                    and r.get("hash")
                                    and not r.get("review105")
                                ):
                                    missing86.add((identity[6], identity[0], identity[1]))
                    # A signed batch can finish during the walk. Judge its time under lock.
                    observed_at = int(time.time())
                    missing_shapes = {(size, stamp) for _, size, stamp in missing86}
                    priorPending = False
                    remaining = 0
                    for k, m in seen.items():
                        old = rows.get(k, {})
                        receipt = self.acquired.get(k)
                        cutoff = self.force  # Only a requested audit expires unchanged catalog entries.
                        # Alias reuse is for catalog coverage only. Moves and copies need the exact ID.
                        alias = (
                            nas and not errors and not self.generation and k not in ambiguous
                            and k not in self.focus86 and k not in self.noticeKeys
                            and (m[0], m[1]) not in missing_shapes
                            and cutoff < self.book.nas_aliases.get(k, {}).get(m[6], 0) <= observed_at
                            and old["meta"][:6] == m[:6]
                        )
                        if (
                            old.get("state") == "Recorded"
                            and (old.get("meta") == m or alias)
                            and self.reusable(old)
                            and cutoff < old["at"] <= observed_at
                        ):
                            coverage.add(k, m, "verified", receipt, old["hash"], alias=alias)
                            continue
                        if (
                            k not in self.focus86
                            and old.get("state") == "Changed"
                            and old.get("observedMeta") == m
                            and not (not old.get("hash") and old.get("expectedSize") is not None
                                     and old["expectedSize"] != m[0] and old.get("expected") == old.get("observed")
                                     and receipt == (m[0], old["observed"]))
                            and self.reusable(old)
                            and self.force < old["at"] <= observed_at
                        ):
                            decision = old.get("review105", {}).get("action")
                            resolved = decision == "acknowledge" or bool(decision == "generated" and old.get("card124"))
                            coverage.add(k, m, "review", receipt, old.get("observed"), resolved=resolved)
                            continue
                        remaining += 1
                        origin = self.book.nas_origin.get(k) if nas else None
                        candidate = origin and (origin[0], m[0], m[1]) in missing86
                        # Unrelated NAS renewals count against coverage, never a move verdict.
                        renewal = (
                            origin and not candidate and k not in self.noticeKeys
                            and old["state"] == "Recorded" and old["meta"][:6] == m[:6]
                            and old["meta"][6] != m[6] and cutoff < old["at"] <= observed_at
                            and not self.generation and k not in ambiguous and not errors
                            and (m[0], m[1]) not in missing_shapes
                        )
                        if old and not renewal:
                            priorPending = True
                        group = "renew" if renewal else "other" if old.get("hash") else "first"
                        # Metadata promotes a likely move. Only matching signed digests can clear it.
                        priority = 2 if renewal else 0 if old.get("hash") else 1
                        if k in self.focus86 or candidate or (m[6], m[0], m[1]) in missing86:
                            priority = -1
                        reason = read_reason(old, m, self.generation, priority, k in self.focus86, observed_at)
                        coverage.add(k, m, group, receipt, reason=reason)
                        if not self.fast and (stable.get(k) != m or now - m[1] / 1e9 < 90):
                            continue
                        todo.append((priority, m[0], k, m))
                    self.commit(changes)
                    stable = seen
                    todo.sort(reverse=True)
                    lane.update(
                        _coverage=coverage,
                        _summary=coverage.publish(),
                        done=coverage.root["verified"],
                        checked=coverage.root["verifiedBytes"],
                        bytes=coverage.root["bytes"],
                        total=len(seen),
                        todo=todo,
                        at=int(time.time()),
                        excluded=excluded,
                        off=bool(errors),
                        discovering=False,
                        discovered=len(seen),
                        rehashDone=remaining == 0 and not errors,
                        historical=coverage.root["receipts"], matched=coverage.root["matched"],
                    )
                    lane["priorPending"] = priorPending or bool(
                        ambiguous.intersection(self.noticeKeys)
                    )
                    if lane["priorPending"]:
                        self.noticeClean = 0
                    self.catalog86(name, seen, started, not errors, ambiguous.union(invalid))
                    self.bump[name].set()
                for _ in range(25 if nas else 12):
                    if lane.get("requested") or self.stop.wait(1):
                        break
        except InterruptedError:
            return
        except Exception as e:
            self.abort(e)

    def stream(self, name):
        lane = self.lanes[name]
        nas = nas_lane(name)
        limit = (8 if nas else 24) * 2**20
        try:
            while not self.stop.is_set() and not self.fail:
                if self.low or not lane.get("todo") or lane.get("off") and not lane["at"]:
                    lane.update(
                        state="Deferred"
                        if self.low
                        else "Offline"
                        if lane.get("off")
                        else "Watching"
                        if lane["at"]
                        else "Discovering",
                        reading=0,
                    )
                    self.bump[name].wait(2)
                    self.bump[name].clear()
                    continue
                start = time.monotonic()
                last = start
                batch = {}
                checkpoints = []
                read = settled = 0
                while not self.low and len(batch) < 2000 and time.monotonic() - start < 8:
                    with self.lock:
                        if not lane.get("todo") or self.fail:
                            break
                        priority, size, k, m = lane["todo"].pop()
                        # Another catalog can enqueue the open file again before
                        # commit. Only the current identity may start a new read.
                        pending = lane["_coverage"].pending.get(k)
                        if k in batch or not pending or pending[0] != m:
                            continue
                        old = self.book.rows.get(k, {})
                        if (
                            old.get("state") == "Recorded"
                            and old.get("meta") == m
                            and self.reusable(old)
                            and self.force < old["at"] <= time.time()
                        ):
                            continue
                        generation = self.generation
                    if nas and not self.available(name):
                        lane.update(off=True, state="Offline", todo=[], requested=True, reading=0)
                        break
                    path = self.roots[name] / k.split("/", 1)[1]
                    from Transfer107 import receipts14
                    expected = self.acquired.get(k) or receipts14.expected(self.d, path, m)
                    display = path.name
                    if (nas or name == "Local weights") and k.count("/") >= 2:
                        display = k.split("/", 2)[1][:100] + " / " + display
                    file_start = time.monotonic()
                    last = file_start
                    previous = 0
                    rate = None
                    lane.update(
                        _active=(k, m),
                        _advanced=-5,
                        _pace=None,
                        _rate=None,
                        _history=(),
                        leaf="".join(c if c.isprintable() else "�" for c in display)[:358],
                        reason=read_reason(old, m, generation, priority, k in self.focus86, time.time()),
                        comparing=bool(old.get("hash")),
                        downloadCheck=bool(expected),
                        readID=lane.get("readID", 0) + 1,
                        readSeconds=0,
                        readAt=int(time.time()),
                        tick=0,
                        speed=0,
                        focused=k in self.focus86,
                        state="Reading",
                        size=size,
                        reading=0,
                        checkingMove=bool(priority == -1 and not old.get("hash")),
                    )

                    resumed = 0

                    def restored(pos):
                        nonlocal resumed, previous
                        resumed = previous = pos
                        lane.update(reading=pos, reason="Resuming from a signed checkpoint")

                    block_start = file_start
                    window = ReadWindow(file_start)

                    def budget():
                        # Keep the open digest while a saturated link has no capacity.
                        deadline = None
                        while True:
                            now = time.monotonic()
                            if self.low:
                                if deadline is None:
                                    deadline = now + 30
                                elif now >= deadline:
                                    raise ValueError("Power hold expired")
                            else:
                                deadline = None
                            requested = self.read_budget.current(now)
                            if requested[0] > 0 and deadline is None:
                                pause.block_size = max(4096, min(MIB, int(requested[0] * MIB / 4))) // 64 * 64
                                return requested
                            lane.update(_pace=None, _rate=None, _advanced=-5)
                            if self.fail or self.stop.wait(.25):
                                raise InterruptedError

                    def pause(dt):
                        nonlocal read, last, block_start, previous, rate, window
                        if self.fail or self.stop.is_set():
                            raise InterruptedError
                        if self.low:
                            # Preserve the open hash over brief power transitions.
                            # A prolonged hold must release the descriptor.
                            deadline = time.monotonic() + 30
                            while self.low:
                                if self.fail or self.stop.wait(.25):
                                    raise InterruptedError
                                if time.monotonic() >= deadline:
                                    raise ValueError("Power hold expired")
                            last = block_start = time.monotonic()
                            previous = lane["reading"]
                            window = ReadWindow(last)
                            rate = None
                            lane.update(_rate=None, tick=0, _pace=None)
                        n = round(dt * limit)
                        read += n
                        t = time.monotonic()
                        busy = t - block_start
                        window.sample(t, int(time.time()), n, busy)
                        elapsed = t - file_start
                        amount = lane["reading"] + n
                        lane.update(reading=amount, readSeconds=round(elapsed, 2),
                                    _advanced=t, _history=window.history)
                        if t - last >= 1:
                            measured = (amount - previous) / (t - last)
                            rate = measured if rate is None or t - last >= 5 else .7 * rate + .3 * measured
                            previous = amount
                            lane.update(speed=round((amount - resumed) / elapsed), tick=int(time.time()), _rate=round(rate))
                            last = t
                        # Count this block’s I/O and hashing once. Never bank idle time.
                        delay = dt
                        if nas:
                            requested = budget()
                            target, reason = requested
                            readers = sum(self.lanes[key]["state"] == "Reading"
                                          for key in self.shares if key in self.lanes)
                            if readers > 1:
                                target, reason = target / readers, "Shared NAS read budget"
                            if window.cap and target > window.cap:
                                target, reason = window.cap, "Measured NAS service time"
                            lane["_pace"] = (self._pace_stage, requested, target, reason)
                            delay = window.delay(n, busy, target)
                        stopped = self.stop.wait(delay)
                        block_start = time.monotonic()
                        return stopped

                    try:
                        if nas:
                            budget()
                        checkpoint = None
                        if size > INTERVAL and priority != -1 and m[6]:
                            binding = self.shares[name].binding if nas else str(self.roots[name])
                            checkpoint = RestartPoint(
                                self.book, name, size, [binding, k, m, generation, expected, old]
                            )
                        value = digest(path, m, pause, limit, restart=checkpoint, restored=restored,
                                       slow_read=self.read_budget.slow_read if nas else None)
                        if checkpoint:
                            checkpoints.append(checkpoint)
                    except InterruptedError:
                        return
                    except (OSError, ValueError):
                        lane.update(reading=0, state="Waiting")
                        continue
                    settled += size - resumed
                    at = int(time.time())
                    batch[k] = comparison(old, m, value, expected, at)
                    if generation:
                        batch[k]["rehash"] = generation
                    lane.update(state="Recording", reading=0)
                if batch and nas and not self.available(name):
                    # A detached or replaced share cannot sign a pending batch.
                    lane.update(off=True, state="Offline", todo=[], requested=True, reading=0)
                    continue
                if batch:
                    with self.lock:
                        # A concurrent recheck must preserve an acknowledgement of the same bytes.
                        for key, value in list(batch.items()):
                            active = self.book.rows.get(key, {})
                            if (
                                active.get("review105")
                                and active["state"] == value["state"] == "Changed"
                                and active.get("observedMeta") == value["observedMeta"]
                                and active.get("observed") == value["observed"]
                            ):
                                batch[key] = dict(active, at=value["at"], rehash=value.get("rehash"))
                        self.focus86.difference_update(batch)
                        self.commit(batch)
                        for checkpoint in checkpoints:
                            checkpoint.clear()
                        coverage = lane["_coverage"]
                        coverage.committed(batch, self.generation)
                        lane["_commits"] = (*lane.get("_commits", ())[-11:], (time.monotonic(), settled))
                        lane.update(
                            _summary=coverage.publish(),
                            checked=coverage.root["verifiedBytes"],
                            done=coverage.root["verified"],
                            matched=coverage.root["matched"],
                            speed=round(read / max(0.001, time.monotonic() - start)),
                            tick=int(time.time()),
                            reading=0,
                        )
                        if self.tip <= 2 or (nas and not lane.get("anchored")):
                            lane["anchored"] = True
                            self.nextAnchor = 0
                            self.wake.set()
        except InterruptedError:
            return
        except Exception as e:
            self.abort(e)
