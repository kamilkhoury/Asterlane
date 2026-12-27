"""Observe Python audit events from a disposable in-process monitoring session."""

import http.client
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path


def exercise():
    violations = []
    loopback = []

    def observe(event, args):
        if event == "open" and args[2] & (
            os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
        ):
            violations.append("write")
        if event in {
            "os.mkdir",
            "os.unlink",
            "os.remove",
            "os.rename",
            "os.kill",
            "os.system",
            "subprocess.Popen",
        }:
            violations.append(event)
        if event in {"socket.bind", "socket.connect"}:
            if args[1][0] != "127.0.0.1":
                violations.append(event)
            else:
                loopback.append(event)

    sys.addaudithook(observe)
    from asterlane.collector import Collector
    from asterlane.monitor import Monitor
    from asterlane.server import Dashboard

    monitor = Monitor(Collector())
    with Dashboard(monitor) as server:
        worker = threading.Thread(target=server.serve_forever, args=(0.05,))
        worker.start()
        try:
            monitor.sample()
            time.sleep(2)
            monitor.sample()
            client = http.client.HTTPConnection(*server.server_address, timeout=3)
            try:
                client.request(
                    "GET", "/api/snapshot", headers={"Authorization": "Bearer " + server.token}
                )
                response = client.getresponse()
                assert response.status == 200
                frame = json.loads(response.read())
                assert (
                    frame["jobs"] == [] and frame["processes"] is False and frame["sequence"] == 2
                )
            finally:
                client.close()
        finally:
            server.shutdown()
            worker.join(2)
            assert not worker.is_alive()
    assert not violations, violations
    assert loopback == ["socket.bind", "socket.connect"], loopback
    print(
        "PASS two actual snapshots, loopback only, default process privacy, no observed Python file writes or process actions"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as home:
        os.environ["HOME"] = home
        exercise()
        assert not list(Path(home).iterdir())
