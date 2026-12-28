"""Run explicitly selected HTTPS downloads with required SHA-256 digests. Never overwrite output."""

import sys, os, re, hashlib, urllib.request, urllib.parse, concurrent.futures as cf, time, tempfile, shutil, ctypes, urllib.error, http.client
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bandwidth107 import Client, ROOT
from receipts14 import Receipt, published
import ssl, fcntl, contextlib, stat
import adaptive112 as ar


def chunks121(response, watch):
    # Watch socket progress independently from disk checkpoint size.
    buf = bytearray()
    read = getattr(response, "read1", None) or response.read
    for piece in watch.blocks(response, iter(lambda: read(65536), b"")):
        buf.extend(piece)
        if len(buf) >= 1048576:
            yield bytes(buf)
            buf.clear()
    if buf:
        yield bytes(buf)


def save113(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        f.write(value)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


@contextlib.contextmanager
def scratch112(url, digest, path):
    # Only reuse durable partials when final verification has a trusted digest.
    if digest or url.startswith("https://"):
        key = hashlib.sha256(
            (path.name + "\0" + url + "\0" + (digest or "web113")).encode()
        ).hexdigest()
        work = path.parent / (".asterlane-download-" + key)
        work.mkdir(mode=0o700, exist_ok=True)
    else:
        work = Path(tempfile.mkdtemp(dir=path.parent, prefix=".asterlane-download-"))
    st = work.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        raise ValueError("Unsafe staging folder")
    part = work / "data.part"
    with os.fdopen(
        os.open(work / "lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "r+b"
    ) as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if os.path.lexists(part):
            st = part.lstat()
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid():
                raise ValueError("Unsafe partial")
        try:
            yield work
        finally:
            if not os.path.lexists(part):
                with contextlib.suppress(OSError):
                    (work / "validator").unlink(missing_ok=True)
                    (work / "prefix").unlink(missing_ok=True)
                    (work / "lock").unlink()
                    work.rmdir()


context = ssl.create_default_context()
if sys.platform == "darwin" and not context.get_ca_certs():
    context.load_verify_locations("/etc/ssl/cert.pem")
flow = Client("http")


class SecureRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, url):
        if (
            urllib.parse.urlsplit(url).scheme != "https"
            or urllib.parse.urlsplit(url).username is not None
        ):
            raise ValueError("HTTPS required")
        return super().redirect_request(req, fp, code, msg, headers, url)


def https_handler(connection):
    if connection is None:
        return urllib.request.HTTPSHandler(context=context)

    class Handler(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(connection, req, context=context)

    return Handler(context=context)


def fetch(item, notify=None, expected=None, *, connection=None, publication=None):
    url, digest, path = item
    if digest is None and not notify:
        raise ValueError("Missing SHA-256")
    validator = None

    def bound():
        st = path.parent.stat()
        return [st.st_dev, st.st_ino]

    if expected is None:
        expected = bound()

    def verify():
        if expected != bound():
            raise ValueError("Destination changed")

    with flow.slot(3):
        verify()
        if os.path.lexists(path):
            raise FileExistsError
        with scratch112(url, digest, path) as scratch:
            verify()
            part = Path(scratch) / "data.part"
            tag = part.parent / "validator"
            receipt = part.parent / "prefix"
            if not digest and part.exists() and part.stat().st_size:
                if tag.is_symlink() or not tag.is_file() or tag.stat().st_size > 1024:
                    raise ValueError("No durable validator")
                validator = tag.read_text()
                if not re.fullmatch(r'"[!#-~]*"', validator):
                    raise ValueError("Missing strong validator")
                if receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size > 128:
                    raise ValueError("No prefix receipt")
                with part.open("rb") as prior:
                    if hashlib.file_digest(prior, "sha256").hexdigest() != receipt.read_text():
                        raise ValueError("Partial changed")
            rolling = hashlib.sha256()
            if not digest and part.exists():
                with part.open("rb") as fp:
                    while chunk := fp.read(1048576):
                        rolling.update(chunk)
            for attempt in range(6):
                n = part.stat().st_size if part.exists() else 0
                if os.path.lexists(path):
                    raise FileExistsError
                if n and digest and attempt == 0:
                    with part.open("rb") as prior:
                        if hashlib.file_digest(prior, "sha256").hexdigest() == digest:
                            break
                if notify:
                    notify(state="Resuming" if n else "Connecting", size=n)
                req = urllib.request.Request(
                    url,
                    headers={
                        "Accept-Encoding": "identity",
                        **({"Range": f"bytes={n}-"} if n else {}),
                    },
                )
                if n and validator:
                    req.add_header("If-Range", validator)
                try:
                    with urllib.request.build_opener(
                        SecureRedirect, https_handler(connection)
                    ).open(req, timeout=ar.limits((), attempt, ar.protected(flow))[1]) as r:
                        if n:
                            if not digest and r.headers.get("ETag") != validator:
                                raise ValueError("Validator changed")
                            match = re.fullmatch(
                                r"bytes (\d+)-(\d+)/(\d+)", r.headers.get("Content-Range", "")
                            )
                            if (
                                r.status != 206
                                or not match
                                or int(match[1]) != n
                                or int(match[2]) + 1 != int(match[3])
                            ):
                                raise ValueError("Range mismatch")
                        elif r.status != 200:
                            raise ValueError("Response status")
                        if not n:
                            validator = r.headers.get("ETag", "")
                            if not re.fullmatch(r'"[!#-~]*"', validator):
                                validator = ""
                            if not digest and validator:
                                save113(tag, validator)
                        length = r.headers.get("Content-Length")
                        total = int(match[3]) if n else int(length) if length else None
                        if not digest and total is None and not r.chunked:
                            raise ValueError("No length or framing")
                        watch = ar.Watch(flow, attempt, notify)
                        verify()
                        with os.fdopen(
                            os.open(
                                part,
                                os.O_WRONLY
                                | os.O_APPEND
                                | os.O_NOFOLLOW
                                | (0 if n else os.O_CREAT),
                                0o600,
                            ),
                            "ab",
                        ) as f:
                            if f.tell() != n or os.fstat(f.fileno()).st_nlink != 1:
                                raise ValueError("Partial changed")
                            for block in chunks121(r, watch):
                                if (
                                    f.tell() == n
                                    or f.tell() // 33554432 != (f.tell() + len(block)) // 33554432
                                ) and shutil.disk_usage(path.parent).free < 1073741824 + len(block):
                                    raise ValueError("Space reserve")
                                start = time.monotonic()
                                if f.write(block) != len(block):
                                    raise OSError("Short write")
                                if not digest and validator:
                                    verify()
                                    rolling.update(block)
                                    if block:
                                        f.flush()
                                        save113(receipt, rolling.hexdigest())
                                flow.account(len(block), time.monotonic() - start)
                                if notify:
                                    notify(state="Receiving", size=f.tell(), total=total)
                            if total is not None and f.tell() != total:
                                raise ConnectionError("Incomplete")
                            f.flush()
                            os.fsync(f.fileno())
                    break
                except (
                    ConnectionError,
                    TimeoutError,
                    urllib.error.URLError,
                    http.client.IncompleteRead,
                ) as exc:
                    if isinstance(exc, urllib.error.HTTPError) and exc.code not in (
                        408,
                        429,
                        500,
                        502,
                        503,
                        504,
                    ):
                        raise
                    if isinstance(getattr(exc, "reason", None), ssl.SSLCertVerificationError):
                        raise
                    if attempt == 5 and not digest and validator and part.exists():
                        with part.open("rb") as prior:
                            save113(receipt, hashlib.file_digest(prior, "sha256").hexdigest())
                    if attempt == 5 or (
                        not digest and not validator and part.exists() and part.stat().st_size
                    ):
                        raise
                    delay = ar.backoff(
                        attempt, protected=ar.protected(flow), headers=getattr(exc, "headers", None)
                    )
                    print(
                        "Retrying in",
                        delay,
                        "seconds",
                        type(exc).__name__,
                        file=sys.stderr,
                        flush=True,
                    )
                    if notify:
                        notify(
                            state="Retry in " + str(delay) + "s", retryAt=int(time.time()) + delay
                        )
                    time.sleep(delay)
            verify()
            with part.open("rb") as f:
                if notify:
                    notify(state="Checking")
                before = os.fstat(f.fileno())
                actual = hashlib.file_digest(f, "sha256").hexdigest()
                after = os.fstat(f.fileno())
                if notify:
                    notify(sha=actual)
                    if sys.platform == "darwin":
                        tag = f"0083;{int(time.time()):x};Asterlane;".encode()
                        libc = ctypes.CDLL(None, use_errno=True)
                        if (
                            libc.setxattr(
                                os.fsencode(part),
                                b"com.apple.quarantine",
                                tag,
                                ctypes.c_size_t(len(tag)),
                                0,
                                0,
                            )
                            != 0
                        ):
                            raise OSError(ctypes.get_errno(), "Quarantine failed")
                if digest and actual != digest:
                    raise ValueError("Digest mismatch")
                verify()
                if sys.platform == "darwin":
                    libc = ctypes.CDLL(None, use_errno=True)
                    if libc.renamex_np(os.fsencode(part), os.fsencode(path), 4) != 0:
                        raise OSError(ctypes.get_errno(), "Exclusive publish failed")
                else:
                    os.link(part, path)
                published(ROOT, path, f, before, after, actual)
                if publication is not None:
                    publication.append((after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns))
            return path.stat().st_size


def tracked(item):
    receipt = Receipt(ROOT)
    publication = []
    try:
        size = fetch(item, notify=receipt, publication=publication)
    except Exception:
        receipt(state="failed")
        raise
    receipt(state="complete", size=size, total=size)
    if publication and receipt.last:
        # Standalone Transfer107 kits may lack the optional desktop history package.
        try:
            from asterlane_core import destinations
            from asterlane_core.transfer_ledger import identity
            uid = identity("Managed CLI", (receipt.key, receipt.started))
            host = urllib.parse.urlsplit(item[0]).hostname or ""
            destinations.record(ROOT, uid, item[2], receipt.last[1], host, expected=publication[0])
        except (ImportError, OSError, ValueError):
            pass
    return size


def main(args):
    if not args or len(args) % 3:
        raise SystemExit(
            "Use download.py HTTPS_URL SHA256 NEW_FILE [HTTPS_URL SHA256 NEW_FILE ...]"
        )
    jobs = []
    for u, d, p in zip(args[::3], args[1::3], args[2::3]):
        a = urllib.parse.urlsplit(u)
        if (
            a.scheme != "https"
            or a.username is not None
            or not a.hostname
            or not re.fullmatch("[a-f0-9]{64}", d)
        ):
            raise SystemExit("Use public HTTPS and lowercase SHA-256")
        path = Path(p).absolute()
        if not path.parent.is_dir() or os.path.lexists(path):
            raise SystemExit("Choose existing directory and new filename")
        jobs.append((u, d, path))
    if len(set(x[2] for x in jobs)) != len(jobs):
        raise SystemExit("Duplicate output")
    with cf.ThreadPoolExecutor(6) as pool:
        for i, n in enumerate(pool.map(tracked, jobs)):
            print("Verified", i + 1, n, "bytes")


if __name__ == "__main__":
    library = Path(__file__).resolve().parents[1]
    if (library / "asterlane_core" / "destinations.py").is_file():
        sys.path.append(str(library))
    main(sys.argv[1:])
