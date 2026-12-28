"""Start a single fixed local server on demand after a consented login."""

from pathlib import Path
import socket
import stat
import time
import setup122 as setup
import inference121


def ensure():
    home = Path.home()
    args = setup.expected(home)
    settings = inference121._settings(inference121.CONFIG)
    if not settings or not settings[2] or settings[0] != 11439:
        return False
    if inference121._peer(11439):
        return True
    root, _ = setup.installation(home)
    for path in (
        home,
        root,
        root / "AI",
        root / "AI/Weights",
        Path(args[0]).parent,
        Path(args[6]).parent,
    ):
        setup.owned(path, directory=True)
    setup.require(setup.owned(Path(args[0])).st_mode & stat.S_IXUSR, "Unavailable")
    setup.require(0 < setup.owned(Path(args[6]), private=True).st_size <= 4096, "Unavailable")
    setup.require(setup.owned(Path(args[8])).st_size > 0, "Unavailable")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 11439))
    # launchd rejects a duplicate label. Never unload or replace another job.
    setup.command(
        "/bin/launchctl",
        "submit",
        "-l",
        setup.SESSION,
        "-o",
        "/dev/null",
        "-e",
        "/dev/null",
        "--",
        *args,
    )
    for _ in range(90):
        time.sleep(1)
        if inference121._peer(11439):
            return True
    return False
