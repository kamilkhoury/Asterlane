"""Owner-only state shared by local launchers and the monitor."""

import os
import stat


def _check(path, info):
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or (hasattr(os, "getuid") and info.st_uid != os.getuid())
    ):
        raise PermissionError(f"Expected a private regular file for {path.name}")


def private_file(path, *, create=True):
    """Keep the same inode and its locks when upgrading a preexisting file."""
    flags = os.O_RDWR | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    if create:
        flags |= os.O_CREAT
    fd = os.open(path, flags, 0o600)
    try:
        info = os.fstat(fd)
        _check(path, info)
        if hasattr(os, "fchmod") and stat.S_IMODE(info.st_mode) != 0o600:
            os.fchmod(fd, 0o600)
        return os.fdopen(fd, "a+b")
    except BaseException:
        os.close(fd)
        raise


def prepare_database(path, *, create=False):
    """Ensure SQLite inherits private permissions when it creates journals."""
    for suffix in ("", "-wal", "-shm", "-journal"):
        part = path.with_name(path.name + suffix)
        try:
            info = part.lstat()
            _check(part, info)
            if stat.S_IMODE(info.st_mode) == 0o600:
                continue
        except FileNotFoundError:
            if suffix or not create:
                continue
        try:
            private_file(part, create=create and not suffix).close()
        except FileNotFoundError:
            # SQLite may remove a journal during a checkpoint.
            if not suffix:
                raise
