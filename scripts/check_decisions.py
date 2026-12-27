"""Validate the format of an owner review, without copying it or authorizing publication."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from urllib.parse import urlsplit

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_release import ROOT, VERSION, require


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate decision")
    return result


def check(path):
    require(path.is_absolute() and not path.resolve().is_relative_to(ROOT),
            "Use an absolute path outside the checkout")
    require(os.name == "posix" and hasattr(os, "O_NOFOLLOW"), "POSIX ownership required")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_uid == os.getuid()
                and not (st.st_mode & 0o077) and 0 < st.st_size <= 4096, "Private file required")
        data = json.loads(source.read(4097), object_pairs_hook=unique)
    required = {"version", "license", "report_to", "route_tested", "notices_reviewed",
                "scope_reviewed", "inventory_sha256"}
    require(isinstance(data, dict) and set(data) == required and data["version"] == VERSION,
            "Review fields do not match this candidate")
    require(data["inventory_sha256"] == sha256((ROOT / "inventory.sha256").read_bytes()).hexdigest(),
            "Review does not match inventory")
    require(data["license"] == "MIT",
            "License must match the project")
    address = data["report_to"]
    require(address.isascii() and re.fullmatch(r"[!-~]{1,250}", address), "Invalid route")
    url = urlsplit(address)
    require(not url.query and not url.fragment and not url.username and not url.password and
            ((url.scheme == "https" and url.hostname and "." in url.hostname and not url.port)
             or (url.scheme == "mailto" and not url.netloc and
                 re.fullmatch(r"[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+\.[A-Za-z]+", url.path))),
            "Use an HTTPS or mailto route without credentials")
    for key in ("route_tested", "notices_reviewed", "scope_reviewed"):
        require(data[key] is True, "Incomplete owner review")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        check(args.path)
    except (OSError, ValueError, AttributeError, TypeError, RecursionError):
        parser.exit(2, "Review is missing, invalid, insecure or incomplete. Distribution remains held.\n")
    print("Review format matches this snapshot. No independent clearance or publish authorization.")
