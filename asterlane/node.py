"""Paired sensor readings and explicit, conditional indicator changes."""

import argparse
import http.client
import ipaddress
import json
import os
import re
import ssl
import stat
import sys
import time
from pathlib import Path

from .operations import number, text


def name(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", value)


def link(path):
    if os.name != "posix":
        raise ValueError("Private profiles require POSIX permissions")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(fd)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_uid != os.getuid()
            or before.st_mode & 0o077
            or before.st_size > 16384
        ):
            raise ValueError("Unsafe pairing profile")
        data = stream.read(16385)
        if (
            len(data) != before.st_size
            or os.fstat(fd).st_mtime_ns != before.st_mtime_ns
            or not os.path.samestat(before, Path(path).lstat())
        ):
            raise ValueError("Pairing profile changed")
    profile = json.loads(data)
    if not isinstance(profile, dict) or profile.get("kind") != "node":
        raise ValueError("Expected a node profile")
    return Node(profile)


class Node:
    def __init__(self, profile):
        self.identity = profile.get("id")
        self.port = profile.get("port")
        self.control = profile.get("control") is True
        self.token = profile.get("token")
        address = ipaddress.IPv4Address(str(profile.get("ip")))
        first, second = address.packed[:2]
        if not (
            address.is_loopback
            or first == 10
            or (first, second) == (192, 168)
            or first == 172
            and 16 <= second <= 31
        ):
            raise ValueError("Expected a private controller")
        self.ip = str(address)
        if (
            not name(self.identity)
            or type(self.port) is not int
            or not 1024 <= self.port <= 65535
            or not isinstance(self.token, str)
            or not re.fullmatch("[a-f0-9]{64}", self.token)
        ):
            raise ValueError("Invalid node identity")
        pem = profile.get("cert")
        if not isinstance(pem, str) or not pem.strip():
            raise ValueError("Missing certificate")
        self.certificate = ssl.PEM_cert_to_DER_cert(pem)
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.context.load_verify_locations(cadata=pem)
        self.latest = 0

    def _request(self, expected=None):
        conn = http.client.HTTPSConnection(self.ip, self.port, context=self.context, timeout=4)
        try:
            conn.connect()
            conn.auto_open = False
            if conn.sock.getpeercert(binary_form=True) != self.certificate:
                raise ValueError("Controller certificate changed")
            body = None if expected is None else json.dumps({"old": expected})
            conn.request(
                "GET" if body is None else "POST",
                "/state",
                body,
                {"Authorization": "Bearer " + self.token, "Content-Type": "application/json"},
            )
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError("Controller declined request")
            raw = response.read(131073)
            if len(raw) > 131072:
                raise ValueError("Controller response too large")
            state = json.loads(raw)
        finally:
            conn.close()
        if not isinstance(state, dict) or state.get("id") != self.identity:
            raise ValueError("Unexpected controller")
        stamp = state.get("ts")
        rows = state.get("rows")
        value = state.get("indicator")
        if (
            not number(stamp)
            or not 0 <= time.time() - stamp <= 60
            or stamp < self.latest
            or not isinstance(rows, list)
            or len(rows) > 128
            or value is not None
            and (type(value) is not int or value not in (0, 1))
        ):
            raise ValueError("Stale or invalid controller evidence")
        seen = set()
        for row in rows:
            if (
                not isinstance(row, dict)
                or not name(row.get("id"))
                or row["id"] in seen
                or not number(row.get("value"))
                or type(row.get("ttl", 60)) is not int
                or not 1 <= row.get("ttl", 60) <= 86400
            ):
                raise ValueError("Invalid sensor record")
            seen.add(row["id"])
        self.latest = stamp
        return state

    def read(self):
        return self._request()

    def report(self):
        state = self.read()
        sensors = [
            {
                "name": row["id"],
                "source": self.identity,
                "unit": text(row.get("unit")),
                "value": row["value"],
            }
            for row in state["rows"]
            if time.time() - state["ts"] <= row.get("ttl", 60)
        ]
        if state.get("indicator") is not None:
            sensors.append(
                {
                    "name": "Indicator",
                    "source": self.identity,
                    "unit": "binary",
                    "value": state["indicator"],
                }
            )
        return {"sensors": sensors, "ts": state["ts"]}

    def set_indicator(self, expected, desired):
        if (
            not self.control
            or type(expected) is not int
            or type(desired) is not int
            or {expected, desired} != {0, 1}
        ):
            raise ValueError("Not an authorized transition")
        if self.read().get("indicator") != expected:
            raise ValueError("Indicator changed")
        # One conditional change. A lost reply must never cause a second toggle.
        if self._request(expected).get("indicator") != desired:
            raise ValueError("Indicator change unconfirmed")
        result = self.read()
        if result.get("indicator") != desired:
            raise ValueError("Independent readback failed")
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--indicator", type=int, choices=[0, 1])
    args = parser.parse_args()
    try:
        controller = link(args.profile)
        if args.indicator is None:
            print(json.dumps(controller.report()))
            return
        if not sys.stdin.isatty() or not controller.control:
            raise ValueError
        old = controller.read().get("indicator")
        if old == args.indicator:
            print("Already in requested state.")
            return
        if (
            old is None
            or input(
                f"Change {controller.identity} indicator from {old} to {args.indicator}? Type yes: "
            )
            != "yes"
        ):
            return
        controller.set_indicator(old, args.indicator)
        print("Indicator verified.")
    except (ValueError, OSError, EOFError, RecursionError, http.client.HTTPException):
        parser.error(
            "State unconfirmed. Check profile, connectivity and current state before retrying."
        )


if __name__ == "__main__":
    main()
