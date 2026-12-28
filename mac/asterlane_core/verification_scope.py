"""Owner-selected aliases for an existing signed NAS lane. Never creates a mount."""
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess

from .acquisition import check_owner, read, require

PROFILE = "verification-scope.json"


def profile(directory):
    """An invalid opt-in profile must never silently redirect reads to the default."""
    file = directory / PROFILE
    try:
        file.lstat()
    except FileNotFoundError:
        return {}
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        check_owner(os.fstat(fd))
        row = read(fd, PROFILE, private=True)
    finally:
        os.close(fd)
    require(isinstance(row, dict) and set(row) <= {"mount", "providers"})
    return row


def share_id(mount):
    # Account names are irrelevant to the share and must never enter logs or UI.
    lines = subprocess.check_output(
        ["/sbin/mount", "-t", "smbfs"], timeout=2, text=True,
        stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).splitlines()
    entries = []
    for line in lines:
        source, sep, _ = line.partition(f" on {mount} (smbfs,")
        if sep and source.startswith("//"):
            host, _, share = source[2:].partition("/")
            require(share and host)
            entries.append(host.rsplit("@", 1)[-1].casefold() + "/" + share)
    require(len(entries) == 1)
    return hashlib.sha256(entries[0].encode()).hexdigest()


def checkpoint(root):
    """Validate the public anchor before binding a different Finder mount."""
    key = root / "public.pem"
    require(key.resolve(strict=True) == key)
    fd = os.open(key, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= 4096)
        raw = stream.read(4097)
        require(len(raw) == info.st_size)
        return hashlib.sha256(raw).hexdigest()


def describe(path, support, *, expected_endpoint=None):
    require(path.parent == Path("/Volumes") and path.name.isprintable() and len(path.name) <= 96)
    endpoint = share_id(path)
    if expected_endpoint is not None:
        require(endpoint == expected_endpoint)
    require(path.is_mount() and path.resolve(strict=True) == path)
    key = checkpoint(support / "Integrity86")
    require(key == checkpoint(path / "Verification/Asterlane-86"))
    root = path / "AI/Weights"
    require(root.resolve(strict=True) == root and root.is_dir())
    return {"name": path.name, "endpoint": endpoint, "key": key}


class BoundMount:
    """Path-like mounted share. A failed check disables the NAS lane only."""
    def __init__(self, support, binding):
        self.support = support
        self.binding = binding
        self.name = binding["name"] if binding else None
        self.path = Path("/Volumes") / self.name if self.name else None

    def __truediv__(self, child):
        if self.path is None:
            raise ValueError("No network volume selected")
        return self.path / child

    def is_mount(self):
        if self.binding is None:
            return False
        try:
            return describe(
                self.path, self.support, expected_endpoint=self.binding["endpoint"]
            ) == self.binding
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            return False


# An absent selection never grants access to a volume with a familiar name.
DEFAULT = BoundMount(None, None)


def configured_mount(support):
    try:
        row = profile(support)
        if "mount" not in row:
            return DEFAULT
        item = row["mount"]
        require(isinstance(item, dict) and set(item) == {"name", "endpoint", "key"})
        name = item["name"]
        require(isinstance(name, str) and name.isprintable() and 0 < len(name) <= 96
                and name not in (".", "..") and "/" not in name)
        require(all(re.fullmatch("[0-9a-f]{64}", item[k]) for k in ("endpoint", "key")))
        return BoundMount(support, item)
    except (OSError, ValueError, TypeError, RecursionError):
        return DEFAULT


def integrity_roots(support, home, model_root):
    """Keep historical journal keys stable when a Finder mount has an alias."""
    drive = configured_mount(support)
    roots = {"Downloads": home / "Downloads", "Local weights": model_root / "AI/Weights"}
    if drive.name:
        roots["Drive 1"] = drive / "AI/Weights"
        return roots, drive
    return roots, None


if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description="Print a proposed binding without installing it.")
    parser.add_argument("mount", type=Path)
    args = parser.parse_args()
    support = Path.home() / "Library/Application Support/Asterlane"
    binding = describe(args.mount, support)
    print(json.dumps({"mount": binding}, indent=2))
