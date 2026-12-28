"""Build a self-contained WKWebView document without expanding file access."""

import argparse
import plistlib
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT.parent / "index.html"


def render(root=ROOT):
    permissions = root.parent / "permission121.js"
    if permissions.is_symlink():
        raise ValueError("Invalid permission source")
    files = {"permission121.js": permissions}
    for folder, extension in [("views", "html"), ("scripts", "js"), ("styles", "css")]:
        directory = root / folder
        if directory.is_symlink():
            raise ValueError("Invalid source directory")
        for file in directory.glob("*." + extension):
            if file.is_symlink() or not file.is_file():
                raise ValueError("Invalid source file")
            files[file.relative_to(root).as_posix()] = file

    parts = []
    for line in (root / "template.html").read_text(encoding="utf-8").splitlines(keepends=True):
        if not line.startswith("@@"):
            parts.append(line)
            continue
        name = line[2:].strip()
        if name not in files:
            raise ValueError(f"Unknown or repeated component {name}")
        part = files.pop(name).read_text(encoding="utf-8")
        if name.endswith((".js", ".css")) and re.search(
            r"</(?:script|style)\b", part, re.IGNORECASE
        ):
            raise ValueError(f"Embedded closing tag in {name}")
        parts.append(part)
    if files:
        raise ValueError("Unreferenced components " + ", ".join(sorted(files)))
    # The same version is embedded in markup and JavaScript string literals.
    with (root.parent / "Info.plist").open("rb") as source:
        info = plistlib.load(source)
    version = info.get("CFBundleShortVersionString")
    build = info.get("CFBundleVersion")
    if not isinstance(build, str) or not re.fullmatch(r"[0-9]+", build):
        raise ValueError("Expected a numeric build")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,2}", version):
        raise ValueError("Expected a numeric major.minor or major.minor.patch app version")
    release = info.get("AsterlaneVersion", version)
    if not isinstance(release, str) or not re.fullmatch(re.escape(version) + r"(?:rc[1-9][0-9]*)?", release):
        raise ValueError("Release label must match the app version")
    heading = re.search(r"<h3>Build [0-9]+ → ([0-9]+)</h3>", (root / "views/changes.html").read_text(encoding="utf-8"))
    if not heading or heading[1] != build:
        raise ValueError("Update the release comparison for build " + build)
    return "".join(parts).replace("{{APP_VERSION}}", release).replace("{{BUILD}}", build).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    page = render()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_bytes() != page:
            parser.error("Stale index.html. Run python3 presentation13/build.py")
        return
    with tempfile.NamedTemporaryFile(dir=OUTPUT.parent, delete=False) as file:
        file.write(page)
    staging = Path(file.name)
    staging.chmod(0o644)
    staging.replace(OUTPUT)


if __name__ == "__main__":
    main()
