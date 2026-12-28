"""Local observations only. A write, a rename and a publisher are not transfer receipts."""

import os
import stat
from pathlib import Path

import adaptive112

from . import destinations
from .transfer_ledger import identity as transfer_id


PARTIAL = {
    ".part": "Firefox or another client",
    ".download": "Safari",
    ".crdownload": "Chromium browser",
}
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW if os.name == "posix" else 0


def label(name):
    return "".join(c if c.isprintable() else "�" for c in name)[:255]


def identity(info):
    return ((info.st_dev, info.st_ino), getattr(info, "st_birthtime", 0))


def safari_payload(parent, name):
    # Open relative to the verified directory. Do not follow a substituted link.
    fd = os.open(name, DIRECTORY, dir_fd=parent)
    try:
        content = []
        with os.scandir(fd) as entries:
            for i, entry in enumerate(entries):
                if i >= 128:
                    raise OSError("Bundle too large")
                if not entry.name.endswith(".plist") and entry.is_file(follow_symlinks=False):
                    content.append(entry.stat(follow_symlinks=False))
        if len(content) > 1:
            raise OSError("Ambiguous bundle")
        return content[0] if content else None
    finally:
        os.close(fd)


class Discovery:
    def __init__(self, root=None):
        self.root = root
        self.known = {}
        self.recent = {}
        self.rates = {}

    def partial(self, entry, info, key, now, owner, counter, ambiguous, rates, location):
        amount, total, fraction = (None,) * 3 if ambiguous else counter
        current = info.st_size if amount is None else amount
        source = (owner, amount is not None, total)
        last = self.rates.get(key)
        changed, gaps, speed = now, [], None
        if last and 0 < now - last[0] <= 30 and source == last[1] and current >= last[2]:
            stamp, _, previous, changed, gaps = last
            if current > previous:
                gaps = (gaps + [min(now - changed, 30)])[-10:]
                changed = now
            speed = (current - previous) / (now - stamp)
        rates[key] = (now, source, current, changed, gaps)
        return dict(
            id113=str(key), location=location, publisherID=owner, ambiguous=ambiguous,
            quiet112=int(now - changed), threshold112=adaptive112.limits(gaps)[1],
            name=label(entry.name), app=PARTIAL[Path(entry.name).suffix.lower()],
            fraction=fraction, total=total, received=amount, size=info.st_size,
            seen=int(info.st_mtime), speed=speed,
        )

    def scan(self, home, now, native, counts):
        # Scope folder events to this pass. Failed roots must not resurrect old
        # names or infer deletions when monitoring is later restored.
        folders = [(home / "Downloads", None)]
        for path, device, inode in native.get("folders", [])[:4]:
            folders.append((Path(path), (device, inode)))
        publishers = {}
        for row in native.get("publishers", []):
            publishers.setdefault((int(row[0]), row[1]), []).append(row)
        ambiguous = sum(1 for rows in publishers.values() for r in rows if r[5])
        missing = native.get("missing", 0)
        skipped = checked = 0
        truncated = native.get("publisherCount", 0) > 1024
        partials, rates, known, recent = [], {}, {}, {}
        locations = []
        remember = destinations.enabled(self.root)
        for index, (folder, expected) in enumerate(folders):
            location = f"Folder {index}" if index else "Downloads"
            try:
                fd = os.open(folder, DIRECTORY) if os.name == "posix" else folder
                try:
                    root = os.fstat(fd) if isinstance(fd, int) else folder.lstat()
                    if not stat.S_ISDIR(root.st_mode):
                        raise OSError("Folder unavailable")
                    if expected and (root.st_dev, root.st_ino) != expected:
                        raise OSError("Folder replaced")
                    scope = (index, root.st_dev, root.st_ino)
                    before = self.known.get(scope)
                    found = {}
                    complete = True
                    with os.scandir(fd) as entries:
                        for i, entry in enumerate(entries):
                            if i >= 20000:
                                truncated, complete = True, False
                                break
                            checked += 1
                            suffix = Path(entry.name).suffix.lower()
                            try:
                                info = entry.stat(follow_symlinks=False)
                                if isinstance(fd, int) and suffix == ".download" and stat.S_ISDIR(info.st_mode):
                                    info = safari_payload(fd, entry.name)
                                    if not info:
                                        continue
                                if not stat.S_ISREG(info.st_mode):
                                    continue
                                if info.st_nlink > 1 or info.st_dev != root.st_dev:
                                    skipped += 1
                                    complete = False
                                    continue
                            except OSError:
                                skipped += 1
                                complete = False
                                continue
                            key = identity(info)
                            found[key] = (entry.name, info.st_size, info.st_mtime_ns, suffix in PARTIAL)
                            group = publishers.get((index, entry.name), [])
                            conflict = len(group) > 1 or bool(group and group[0][5])
                            if suffix in PARTIAL:
                                if len(partials) >= 1024:
                                    truncated = True
                                    continue
                                owner = group[0][2] if group and not conflict else None
                                counter = counts(entry.name, info, now, group[0][3:5] if owner else None,
                                                 index == 0 and not group)
                                partials.append(self.partial(entry, info, key, now, owner, counter,
                                                             conflict, rates, location))
                                if owner:
                                    publishers.pop((index, entry.name))
                finally:
                    if isinstance(fd, int):
                        os.close(fd)
            except OSError:
                missing += 1
                continue

            known[scope] = found
            events = {k: v for k, v in self.recent.get(scope, {}).items() if 0 <= now - v["ts"] < 120}
            if before is not None:
                for key, (name, size, mtime, partial) in found.items():
                    old = before.get(key)
                    if partial:
                        events.pop(key, None)
                        continue
                    if old and old[:3] == (name, size, mtime):
                        continue
                    phase = "created" if not old else "renamed" if old[0] != name else "modified"
                    if (remember and phase in ("created", "renamed") and not name.startswith(".")
                            and len(locations) < destinations.LIMIT):
                        expected = (*key[0], size, mtime)
                        locations.append((transfer_id("File observation", str(key)),
                                          folder / name, int(now), expected))
                    events[key] = dict(id=str(key), location=location, name=label(name),
                                       size=size, ts=int(now), phase=phase, ambiguous=False)
                if complete:
                    for key in before.keys() - found.keys():
                        if before[key][3] or key in events:
                            events[key] = dict(id=str(key), location=location, name=label(before[key][0]),
                                               size=None, ts=int(now), phase="removed", ambiguous=False)
            if len(events) > 512:
                truncated = True
                events = dict(sorted(events.items(), key=lambda kv: -kv[1]["ts"])[:512])
            recent[scope] = events
        if locations:
            destinations.observed(self.root, locations)
        self.known, self.recent, self.rates = known, recent, rates
        rows = [row for events in recent.values() for row in events.values()]
        for (idx, name), owners in publishers.items():
            for _, _, uid, _, _, conflict, paused in owners:
                rows.append(dict(id="publisher:" + uid, publisherID=uid, location=f"Folder {idx}" if idx else "Downloads",
                                 name=label(name), size=None, ts=int(now), phase="paused" if paused else "published",
                                 ambiguous=conflict or len(owners) > 1))
        return partials, dict(rows=rows, roots=len(folders) + native.get("missing", 0), offline=missing,
                              checked=checked, skipped=skipped, truncated=truncated, ts=int(now),
                              ambiguous=ambiguous, publishers=native.get("publisherCount", 0))
