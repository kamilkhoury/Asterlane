"""Check a private source inventory and candidate archives before distribution."""

import argparse
import hashlib
from pathlib import Path
import plistlib
import re
import stat
import tomllib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "inventory.sha256"
VERSION = "1.0.0rc2"
BUILD = "127"
MEDIA = {
    "native/Asterlane.icns": b"icns",
    "docs/Asterlane-Field-Guide.pdf": b"%PDF-",
    **{f"docs/images/{name}.png": b"\x89PNG\r\n\x1a\n"
       for name in ("traffic", "changed", "continuity", "mac-129-overview", "mac-129-compact")},
}
# A secondary check for accidental exports. Independently review inventory changes.
SENSITIVE = re.compile(
    rb"/(?:Users|home|Volumes)/[^/\s]+/|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    rb"\b(?:ghp_|github_pat_|sk-)[A-Za-z0-9_-]{24,}|"
    rb"\b(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+\b"
)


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
            require(not SENSITIVE.search(raw), f"Review sensitive content: {key}")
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
    info = plistlib.loads(files["native/Info.plist"])
    require(project["version"] == info["AsterlaneVersion"] == VERSION, "Release mismatch")
    require(info["CFBundleVersion"] == BUILD and info["CFBundleShortVersionString"] ==
            VERSION.split("rc")[0], "Native version mismatch")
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


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--source", type=Path)
    args.add_argument("--wheel", type=Path)
    args.add_argument("--distribution", choices=("source", "mac"))
    opts = args.parse_args()
    files = inventory(ROOT)
    identity(files)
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
