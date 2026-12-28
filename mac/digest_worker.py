"""A cooperative worker. One credit permits one read. No signals or PID targeting."""

import hashlib
import os
import stat
import subprocess
import sys
import re
from pathlib import Path


def serve(fd):
    h = hashlib.sha256()
    with os.fdopen(fd, "rb", buffering=0) as src:
        for request in sys.stdin:
            if request != "next\n":
                return 2
            block = src.read(1048576)
            if block:
                h.update(block)
                print(len(block), flush=True)
            else:
                src.close()
                print("done " + h.hexdigest(), flush=True)
                return 0 if sys.stdin.readline() == "retire\n" else 2
    return 2


def chunks(path, job, on_exit):
    with path.open("rb", buffering=0) as f:
        a = os.fstat(f.fileno())
        if not stat.S_ISREG(a.st_mode):
            raise ValueError("Regular files only")
        fd = f.fileno()
        worker = subprocess.Popen(
            [sys.executable, "-IB", str(Path(__file__).resolve()), str(fd)],
            pass_fds=(fd,),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        job["worker"] = worker.pid
        try:
            while True:
                worker.stdin.write("next\n")
                worker.stdin.flush()
                reply = worker.stdout.readline(100).strip()
                if re.fullmatch(r"done [a-f0-9]{64}", reply):
                    z = path.stat()
                    if (a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns, a.st_ctime_ns) != (
                        z.st_dev,
                        z.st_ino,
                        z.st_size,
                        z.st_mtime_ns,
                        z.st_ctime_ns,
                    ) or z.st_size != job["size"]:
                        raise ValueError("Input changed during digest")
                    worker.stdin.write("retire\n")
                    worker.stdin.flush()
                    if worker.wait(timeout=5) != 0:
                        raise ValueError("Missing clean exit")
                    job.update(digest=reply[5:], count=1)
                    on_exit(worker.pid)
                    return
                if not reply.isdecimal() or not 0 < int(reply) <= 1048576:
                    raise ValueError("Incomplete worker response")
                job["size"] += int(reply)
                yield
        finally:
            job.pop("worker", None)
            try:
                worker.stdin.close()
            except BrokenPipeError:
                pass
            worker.stdout.close()
            if worker.poll() is None:
                import threading

                threading.Thread(target=worker.wait, daemon=True).start()


if __name__ == "__main__":
    sys.exit(serve(int(sys.argv[1])))
