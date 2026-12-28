"""Check an existing integrity volume. Store a new, private binding only on explicit request."""

import argparse
import json
import os
from pathlib import Path
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from asterlane_core.acquisition import check_owner
from asterlane_core.verification_scope import PROFILE, describe


def bind(mount, support, save=False):
    proposed = describe(mount, support)
    fd = os.open(support, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        check_owner(os.fstat(fd))
        try:
            os.stat(PROFILE, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError("An existing profile needs review. No settings changed.")
        if not save:
            return
        # Link a complete file only if another instance has not already published one.
        temp = ".mount-" + secrets.token_hex(16)
        out = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        try:
            with os.fdopen(out, "w") as f:
                json.dump({"mount": proposed}, f)
                f.flush()
                os.fsync(f.fileno())
            if describe(mount, support) != proposed:
                raise ValueError("The share changed during validation.")
            os.link(temp, PROFILE, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        finally:
            os.unlink(temp, dir_fd=fd)
    finally:
        os.close(fd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mount", type=Path)
    parser.add_argument("--save", action="store_true", help="Create a new binding while the app is closed")
    args = parser.parse_args()
    if args.save:
        import subprocess
        if subprocess.run(["/usr/bin/pgrep", "-x", "Asterlane"], stdout=subprocess.DEVNULL).returncode != 1:
            sys.exit("Close the desktop after active work finishes before creating a binding.")
    try:
        bind(args.mount, Path.home() / "Library/Application Support/Asterlane", args.save)
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit("Could not create a new binding. Check the existing profile, mount and anchors. "
                 + type(error).__name__)
    print("New binding created." if args.save else "Matching share and public anchors. No changes made.")
