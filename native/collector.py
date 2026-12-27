"""Run the aggregate monitor while its owning desktop holds the input pipe."""

import contextlib
import os
from pathlib import Path
import select
import stat
import sys


def run():
    owner = os.getppid()
    if owner <= 1 or not all(stat.S_ISFIFO(os.fstat(fd).st_mode) for fd in (0, 1)):
        raise SystemExit("Expected private desktop pipes.")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from asterlane.__main__ import main

    def serve(server):
        if os.getppid() != owner:
            return
        os.write(1, (server.url + "\n").encode("ascii"))
        server.timeout = 0.25
        while os.getppid() == owner:
            ready, _, _ = select.select([0, server], [], [], 1)
            if 0 in ready:
                break
            if server in ready:
                server.handle_request()

    # The command-line banner must never be part of the session handshake.
    with contextlib.redirect_stdout(None):
        main(serve)


if __name__ == "__main__":
    run()
