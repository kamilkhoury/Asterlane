"""Launch only the desktop built for this release. No external collector is injected."""

import os
from pathlib import Path
import plistlib
import stat
import subprocess
import sys

from . import __version__, __build__


def check_identity(info):
    if (info.get("CFBundleIdentifier"), info.get("AsterlaneVersion"),
            info.get("CFBundleVersion")) != ("local.asterlane.monitor", __version__, __build__):
        raise ValueError("Expected a matching Asterlane desktop version and build.")


def executable(bundle):
    if sys.platform != "darwin" or not bundle.is_absolute() or bundle.name != "Asterlane.app":
        raise ValueError("Choose an absolute path to a locally built Asterlane.app on macOS.")
    path = bundle / "Contents/MacOS/Asterlane"
    if path.resolve(strict=True) != path:
        raise ValueError("Use the original application path.")
    for item in (bundle, bundle / "Contents", path.parent, path):
        st = item.lstat()
        if st.st_uid != os.getuid() or st.st_mode & 0o022:
            raise ValueError("Expected a private build owned by this user.")
    if not stat.S_ISREG(path.lstat().st_mode) or not os.access(path, os.X_OK):
        raise ValueError("Missing desktop executable.")
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "--deep",
                    "-R=identifier local.asterlane.monitor", str(bundle)], check=True)
    check_identity(plistlib.loads((bundle / "Contents/Info.plist").read_bytes()))
    return path


def main(args):
    if len(args) != 1 and not (len(args) == 2 and args[1] == "--self-test"):
        raise SystemExit("Usage: python -m asterlane.desktop /path/to/Asterlane.app [--self-test]")
    try:
        app = Path(args[0])
        path = executable(app)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
    if len(args) == 2:
        return subprocess.call([str(path), "--self-test"], stdin=subprocess.DEVNULL)
    # Launch Services reuses an existing instance. Never start a second worker directly.
    return subprocess.call(["/usr/bin/open", str(app)])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
