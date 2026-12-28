"""Owner-selected, independently checked NAS roots. Never creates mounts or anchors."""
import hashlib
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import stat
import subprocess
import unicodedata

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
    def __init__(self, support, binding, lane=None):
        self.support = support
        self.binding = binding
        self.lane = lane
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
            if self.lane and selected(self.support)[0].get(self.lane) != self.binding:
                return False
            return describe(
                self.path, self.support, expected_endpoint=self.binding["endpoint"]
            ) == self.binding
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            return False


# An absent selection never grants access to a volume with a familiar name.
DEFAULT = BoundMount(None, None)


def validate_binding(item):
    require(isinstance(item, dict) and set(item) == {"name", "endpoint", "key"})
    name = item["name"]
    require(isinstance(name, str) and name.isprintable() and 0 < len(name) <= 96
            and name not in (".", "..") and "/" not in name)
    require(all(isinstance(item[k], str) and re.fullmatch("[0-9a-f]{64}", item[k])
                for k in ("endpoint", "key")))
    return item


def configured_mount(support):
    try:
        row = profile(support)
        if "mount" not in row:
            return DEFAULT
        return BoundMount(support, validate_binding(row["mount"]))
    except (OSError, ValueError, TypeError, RecursionError):
        return DEFAULT


PRIMARY = "Drive 1"
EXTRA = "verification-share-"
MAX_EXTRA = 7


def nas_lane(name):
    return name == PRIMARY or bool(re.fullmatch(r"NAS [0-9a-f]{64}", name))


def binding_file(item):
    return EXTRA + validate_binding(item)["endpoint"] + ".json"


class IntegrityRoots(dict):
    """The legacy primary alone publishes checkpoints and supplies sensor feeds."""

    def __init__(self, home, model_root):
        super().__init__({"Downloads": home / "Downloads", "Local weights": model_root / "AI/Weights"})
        self.bindings = {}
        self.rejected = 0


def canonical_name(value):
    return unicodedata.normalize("NFC", value).casefold()


def selected(support):
    """Read only private local opt-ins, never enumerate mounted network shares."""
    accepted = {}
    rejected = 0
    try:
        row = profile(support)
        if "mount" in row:
            accepted[PRIMARY] = validate_binding(row["mount"])
    except (OSError, ValueError, TypeError, RecursionError):
        rejected += 1
    try:
        fd = os.open(support, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return accepted, rejected
    except OSError:
        return {}, rejected + 1
    try:
        check_owner(os.fstat(fd))
        names = [n for n in os.listdir(fd) if n.startswith(EXTRA) and n.endswith(".json")]
        if len(names) > MAX_EXTRA:
            return accepted, rejected + len(names)
        pending = {}
        for name in names:
            try:
                item = validate_binding(read(fd, name, private=True))
                require(binding_file(item) == name)
                pending[item["endpoint"]] = item
            except (OSError, ValueError, TypeError, RecursionError):
                rejected += 1
        primary = accepted.get(PRIMARY, {})
        for digest, item in pending.items():
            alias = canonical_name(item["name"])
            if (digest == primary.get("endpoint") or alias == canonical_name(primary.get("name", ""))
                    or sum(canonical_name(b["name"]) == alias for b in pending.values()) != 1):
                rejected += 1
                continue
            accepted["NAS " + digest] = item
    except (ValueError, OSError):
        return {}, rejected + 1
    finally:
        os.close(fd)
    return accepted, rejected


def integrity_roots(support, home, model_root):
    """Endpoint digests keep new journal keys stable across Finder alias changes."""
    roots = IntegrityRoots(home, model_root)
    bindings, roots.rejected = selected(support)
    for lane, item in sorted(bindings.items()):
        drive = BoundMount(support, item, lane)
        roots[lane] = drive / "AI/Weights"
        roots.bindings[lane] = drive
    return roots, roots.bindings.get(PRIMARY)


def catalog_health(support):
    """Only expose a bounded status summary from the local companion's private state."""
    directory = support.parent / "Model Library/state"
    try:
        for path in (directory.parent, directory):
            info = path.lstat()
            check_owner(info)
            require(stat.S_ISDIR(info.st_mode) and not info.st_mode & 0o077)
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            check_owner(os.fstat(fd))
            require(os.stat("health.json", dir_fd=fd, follow_symlinks=False).st_size <= 65536)
            data = read(fd, "health.json", private=True)
        finally:
            os.close(fd)
        state = data["state"]
        require(state in ("ok", "review", "partial", "retry", "running", "slow write",
                          "waiting for drives"))
        def stamp(value):
            dt = datetime.fromisoformat(value)
            require(dt.tzinfo is not None)
            return int(dt.timestamp())

        updated = stamp(data.get("finished") or data["updated"])
        now = int(datetime.now(timezone.utc).timestamp())
        require(0 < updated <= now + 2)
        last = data.get("last_ok") or (data.get("finished") if state == "ok" else None)
        last = stamp(last) if last else None
        require(last is None or 0 < last <= updated)
        return dict(state="stale" if now - updated > 360 else state,
                    updated=updated, last=last)
    except FileNotFoundError:
        return {"state": "unavailable"}
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RuntimeError, RecursionError):
        return {"state": "invalid"}


if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description="Print a proposed binding without installing it.")
    parser.add_argument("mount", type=Path)
    args = parser.parse_args()
    support = Path.home() / "Library/Application Support/Asterlane"
    binding = describe(args.mount, support)
    print(json.dumps({"mount": binding}, indent=2))
