"""Offline integrity archive. Only the journal and public key are portable."""

import argparse
import errno
import hashlib
import getpass
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check86 import verify
from sentinel86 import require

FILES = ("journal", "public.pem")


def crypt(src, dst, password, decrypt=False):
    gpg = shutil.which("gpg")
    require(gpg, "Install GnuPG 2.2 or newer")
    require(
        len(password) >= 16 and not any(c in password for c in "\r\n\x00"),
        "Use at least 16 characters on one line",
    )
    with tempfile.TemporaryDirectory(dir="/tmp") as home:
        cmd = [
            gpg,
            "--no-options",
            "--homedir",
            home,
            "--batch",
            "--no-symkey-cache",
            "--pinentry-mode",
            "loopback",
            "--passphrase-fd",
            "0",
            "--output",
            str(dst),
        ]
        mode = ["--decrypt"] if decrypt else ["--cipher-algo", "AES256", "--symmetric"]
        subprocess.run(cmd + mode + ["--", str(src)], input=(password + "\n").encode(), check=True)


def archive(mode, source, dest, checkpoint, keypin, seal, password):
    require(not dest.exists() and not dest.is_symlink(), "Choose a new destination")
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        work = Path(tmp)
        raw = work / "records.tar"
        data = work / "verified"
        data.mkdir(mode=0o700)
        if mode == "backup":
            with tarfile.open(raw, "w") as bundle:
                for name in FILES:
                    p = source / name
                    require(
                        p.is_file() and not p.is_symlink() and p.stat().st_nlink == 1,
                        "Expected a regular journal and public key",
                    )
                    bundle.add(p, arcname="v1/" + name, recursive=False)
        else:
            require(mode == "restore", "Invalid mode")
            crypt(source, raw, password, True)
        with tarfile.open(raw, "r:") as bundle:
            for name in FILES:
                item = bundle.next()
                require(
                    item and item.name == "v1/" + name and item.isreg(),
                    "Unexpected archive content",
                )
                with bundle.extractfile(item) as src, (data / name).open("xb") as dst:
                    shutil.copyfileobj(src, dst)
            require(bundle.next() is None, "Unexpected archive member")
        pinned, total = verify(data / "journal", data / "public.pem", checkpoint, keypin, seal)
        if mode == "backup":
            sealed = work / "sealed.gpg"
            crypt(raw, sealed, password)
            # Plaintext never enters a remote archive directory.
            with tempfile.TemporaryDirectory(dir=dest.parent) as stage:
                candidate = Path(stage) / "encrypted"
                shutil.copyfile(sealed, candidate)
                candidate.chmod(0o600)
                try:
                    os.link(candidate, dest)
                except OSError as exc:
                    if exc.errno not in (errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS):
                        raise
                    # SMB may lack hard links. Never replace an existing archive.
                    fd = os.open(dest, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                    with os.fdopen(fd, "wb") as dst, sealed.open("rb") as src:
                        shutil.copyfileobj(src, dst)
                        dst.flush()
                        os.fsync(dst.fileno())
                with sealed.open("rb") as src, dest.open("rb") as dst:
                    require(
                        hashlib.file_digest(src, "sha256").digest()
                        == hashlib.file_digest(dst, "sha256").digest(),
                        "Encrypted archive readback failed. Retain the original journal.",
                    )
        else:
            dest.mkdir(mode=0o700)
            try:
                for name in FILES:
                    with (data / name).open("rb") as src, (dest / name).open("xb") as dst:
                        shutil.copyfileobj(src, dst)
                verify(dest / "journal", dest / "public.pem", checkpoint, keypin, seal)
            except Exception:
                for name in FILES:
                    (dest / name).unlink(missing_ok=True)
                dest.rmdir()
                raise
        return pinned, total


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(
        description="Use an independently retained checkpoint and fingerprints. Never restore into an active journal."
    )
    parser.add_argument("mode", choices=["backup", "restore"])
    for key in ("source", "destination", "checkpoint"):
        parser.add_argument(key, type=Path)
    parser.add_argument("public_key_sha256")
    parser.add_argument("checkpoint_sha256")
    a = parser.parse_args()
    secret = getpass.getpass("Archive passphrase: ")
    if a.mode == "backup" and getpass.getpass("Repeat passphrase: ") != secret:
        sys.exit("Passphrases differ")
    try:
        pinned, total = archive(
            a.mode,
            a.source,
            a.destination,
            a.checkpoint,
            a.public_key_sha256,
            a.checkpoint_sha256,
            secret,
        )
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        tarfile.TarError,
        subprocess.SubprocessError,
    ) as e:
        sys.exit(
            "Archive incomplete. Check the passphrase, signed journal and independent witness. "
            + type(e).__name__
        )
    print(
        "Witnessed through", pinned, "· signed through", total, "· unwitnessed tail", total - pinned
    )
