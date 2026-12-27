"""Pass a single private session to a user-selected, locally built Mac app."""

import os
import stat
import subprocess
import sys
from pathlib import Path

from .__main__ import main


def executable(bundle):
    if sys.platform != "darwin" or not bundle.is_absolute() or bundle.name != "Asterlane.app":
        raise ValueError("Select an absolute path to the locally built Asterlane.app on macOS.")
    path = bundle / "Contents/MacOS/Asterlane"
    if path.resolve(strict=True) != path:
        raise ValueError("Use the original application path.")
    for component in (bundle, bundle / "Contents", path.parent, path):
        info = component.lstat()
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise ValueError("Expected a user-owned private build.")
    if not stat.S_ISREG(info.st_mode) or not os.access(path, os.X_OK):
        raise ValueError("Missing desktop executable.")
    # Ad-hoc integrity checks cannot attest to authorship. Use only a trusted build.
    subprocess.run(
        [
            "/usr/bin/codesign",
            "--verify",
            "--strict",
            "-R=identifier org.asterlane.desktop",
            str(bundle),
        ],
        check=True,
        env={"PATH": "/usr/bin:/bin"},
    )
    return str(path)


def run(server, args):
    # No session credentials in arguments, environment, logs or on disk.
    env = {k: os.environ[k] for k in ("HOME", "USER", "TMPDIR", "LANG") if k in os.environ}
    child = subprocess.Popen(args, stdin=subprocess.PIPE, start_new_session=True, env=env)
    try:
        with child.stdin:
            child.stdin.write((server.url + "\n").encode("ascii"))
        server.timeout = 0.4
        while child.poll() is None:
            server.handle_request()
        if child.returncode:
            raise SystemExit("Desktop stopped unexpectedly.")
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    if len(sys.argv) < 2 or "--no-browser" in sys.argv:
        raise SystemExit("Usage: python -m asterlane.desktop APP [--self-test] [monitor flags]")
    try:
        arguments = [executable(Path(sys.argv.pop(1)))]
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from None
    if sys.argv[1:2] == ["--self-test"]:
        arguments.append(sys.argv.pop(1))
    main(lambda server: run(server, arguments))
