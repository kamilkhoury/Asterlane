"""Check a private source inventory and candidate archives before distribution."""

import argparse
import json
import subprocess
import sys
import hashlib
from pathlib import Path
import plistlib
import re
import stat
import tomllib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "inventory.sha256"
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())
VERSION = PROJECT["project"]["version"]
RELEASE = PROJECT["tool"]["asterlane"]
BUILD = RELEASE["build"]
MEDIA = {
    "mac/Identity/Asterlane.icns": b"icns",
    **{f"mac/Identity/Menu{name}.png": b"\x89PNG" for name in ("Live", "Stale")},
    **{f"docs/images/{name}.png": b"\x89PNG" for name in ("desktop", "compact")},
}
# A secondary check for accidental exports. Independently review inventory changes.
SENSITIVE = re.compile(
    rb"/(?:Users|home|Volumes)/[^/\s]+/|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    rb"\b(?:ghp_|github_pat_|sk-)[A-Za-z0-9_-]{24,}|"
    rb"\b(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+\b"
)


# Protocol constants, OS paths and disposable test addresses, scoped by source.
RANGES = (b"10.0.0.0", b"172.16.0.0", b"192.168.0.0")
EXAMPLES = {
    "mac/iot96.py": RANGES,
    "mac/node10.py": RANGES,
    "mac/observatory.py": RANGES,
    "mac/inventory46.py": (b"/Users/Shared/",),
    "mac/starlink91.py": (b"192.168.100.1",),
    "mac/topology94-example.json": (b"10.8.0.0", b"10.8.0.1", b"10.8.0.9"),
    "mac/tests/test_volume_scope.py": (b"/Volumes/Studio/",),
}


EXAMPLES["scripts/check_release.py"] = frozenset(value for group in EXAMPLES.values() for value in group)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def inventory(root):
    manifest = root / MANIFEST
    require(not manifest.is_symlink() and manifest.is_file(), "Missing release inventory")
    expected = {}
    for line in manifest.read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1)
        require(name not in expected and re.fullmatch("[0-9a-f]{64}", digest), "Malformed inventory")
        expected[name] = digest
    found = {}
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if rel.parts[0] == ".git":
            continue
        require(not path.is_symlink(), "Links are excluded from the release")
        if path.is_dir() or path == manifest:
            continue
        key = rel.as_posix()
        require(key in expected and path.is_file(), "Unexpected file in release tree")
        raw = path.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == expected[key], f"Changed file: {key}")
        if key in MEDIA:
            require(raw.startswith(MEDIA[key]), f"Invalid artifact: {key}")
        else:
            raw.decode("utf-8")
            for match in SENSITIVE.finditer(raw):
                require(match.group() in EXAMPLES.get(key, ()), f"Review sensitive content: {key}")
        found[key] = raw
    require(found.keys() == expected.keys(), "Incomplete inventory")
    found[MANIFEST] = manifest.read_bytes()
    return found


def identity(files):
    project = tomllib.loads(files["pyproject.toml"].decode())["project"]
    require(MEDIA.keys() <= files.keys(), "Incomplete guide or icon")
    require(project.get("license") == "MIT" and project.get("license-files") == ["LICENSE"],
            "Project license mismatch")
    require(files["LICENSE"].startswith(b"MIT License\n\nCopyright (c) 2026 Kamil Khoury\n"),
            "Incorrect project notice")
    info = plistlib.loads(files["mac/Info.plist"])
    require(project["version"] == info["AsterlaneVersion"] == VERSION, "Release mismatch")
    require(info["CFBundleVersion"] == BUILD and info["CFBundleShortVersionString"] ==
            VERSION.split("rc")[0], "Native version mismatch")
    require(info["CFBundleIdentifier"] == RELEASE["bundle"], "Unexpected desktop identifier")
    require(f'__build__ = "{BUILD}"'.encode() in files["asterlane/__init__.py"].splitlines(),
            "Companion build mismatch")
    require("native/Desktop.swift" not in files, "Obsolete desktop entry point")
    heading = f"{VERSION} · build {BUILD}".encode()
    for name in ("README.md", ".github/README.md", "mac/README.md"):
        require(heading in files[name], f"Stale release label in {name}")
    routes = json.loads(files["mac/presentation13/contract.json"])["views"]
    groups = files["asterlane/static/dashboard.js"].split(b"const groups = {", 1)[1].split(b"}", 1)[0]
    require(len(routes) == 16 and sorted(routes) == sorted(re.findall(r'"(\w+)"', groups.decode())),
            "Desktop and companion destinations diverge")
    for command in (["build.py", "--check"], ["contract.py"]):
        subprocess.run([sys.executable, "-IB", *command], cwd=ROOT/"mac/presentation13", check=True)
    expected = f'__version__ = "{VERSION}"'.encode()
    require(expected in files["asterlane/__init__.py"].splitlines(), "Runtime mismatch")


def verify_zip(path, expected, wheel=False):
    with ZipFile(path) as stream:
        names = stream.namelist()
        require(len(set(name.casefold() for name in names)) == len(names), "Name collision")
        prefix = f"asterlane-{VERSION}.dist-info/"
        for entry in stream.infolist():
            key = entry.filename
            require(not ((entry.external_attr >> 16) & 0o022), "Writable archive member")
            require(not stat.S_ISLNK(entry.external_attr >> 16), "Archive link")
            raw = stream.read(entry)
            if wheel and key.startswith(prefix):
                if key == prefix + "licenses/LICENSE":
                    require(raw == (ROOT / "LICENSE").read_bytes(), "Wheel notice mismatch")
                    continue
                require(key[len(prefix):] in {"METADATA", "entry_points.txt", "top_level.txt",
                                              "RECORD", "WHEEL"}, "Unexpected wheel metadata")
                require(not SENSITIVE.search(raw), "Review wheel metadata")
                continue
            require(key in expected and raw == expected[key], "Archive differs from inventory")
        require(expected.keys() <= set(names), "Missing archive entries")
        if wheel:
            require(f"Version: {VERSION}".encode() in stream.read(prefix + "METADATA").splitlines(),
                    "Wrong wheel version")
            metadata = stream.read(prefix + "METADATA").splitlines()
            require(b"License-Expression: MIT" in metadata and b"License-File: LICENSE" in metadata
                    and prefix + "licenses/LICENSE" in names, "Missing wheel license")
            require(prefix + "RECORD" in names, "Missing wheel record")


def verify_app(app, files):
    """Verify a built bundle against the source snapshot, independent of build output."""
    mac = ROOT / "mac"
    contents = app / "Contents"
    resources = contents / "Resources"
    helper = contents / "Helpers/Asterlane Sensors.app/Contents"
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "--deep",
                    "-R=identifier " + RELEASE["bundle"], str(app)], check=True)
    info = plistlib.loads(files["mac/Info.plist"])
    require(plistlib.loads((contents / "Info.plist").read_bytes()) == info, "Desktop info mismatch")
    sensor = plistlib.loads((helper / "Info.plist").read_bytes())
    for field in ("CFBundleVersion", "CFBundleShortVersionString", "AsterlaneVersion"):
        require(sensor[field] == info[field], f"Helper mismatch: {field}")
    digest = hashlib.sha256((helper / "MacOS/Asterlane Sensors").read_bytes()).hexdigest()
    require((resources / "sensors.sha256").read_text().strip() == digest, "Sensor pin mismatch")
    mapping = {n: "mac/" + n for n in (mac / "resources.list").read_text().splitlines()}
    for key in files:
        if key.startswith(("mac/asterlane_core/", "mac/Transfer107/", "mac/bin/")):
            mapping[key[4:]] = key
        if key.startswith("mac/Identity/"):
            mapping[Path(key).name] = key
    for name in (MANIFEST, "LICENSE", "THIRD_PARTY.md"):
        mapping[name] = name
    found = {p.relative_to(resources).as_posix() for p in resources.rglob("*")
             if p.is_file() and "python" != p.relative_to(resources).parts[0]}
    require(found == set(mapping) | {"sensors.sha256"}, "Unexpected desktop resource list")
    for name, key in mapping.items():
        item = resources / name
        require(not item.is_symlink() and item.read_bytes() == files[key],
                f"Resource mismatch: {name}")
    print(f"Matched {len(mapping)} desktop resources, helper pin and version fields")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--source", type=Path)
    args.add_argument("--wheel", type=Path)
    args.add_argument("--app", type=Path)
    args.add_argument("--distribution", choices=("source", "mac"))
    opts = args.parse_args()
    files = inventory(ROOT)
    identity(files)
    if opts.app:
        verify_app(opts.app, files)
    if opts.source:
        verify_zip(opts.source, {f"Asterlane-{VERSION}/{n}": v for n, v in files.items()})
    if opts.wheel:
        verify_zip(opts.wheel, {n: v for n, v in files.items() if n.startswith("asterlane/")}, True)
    print(f"Checked {len(files)} files for {VERSION}, build {BUILD}")
    if opts.distribution:
        # Clearance needs a separately reviewed release revision.
        blockers = ["tested private reporting route", "release scope acceptance"]
        if opts.distribution == "mac":
            blockers += ["dependency review", "distribution signing", "notarization",
                         "clean-machine update test"]
        args.exit(2, "Distribution held for " + ", ".join(blockers) + "\n")


if __name__ == "__main__":
    main()
