"""Local process identity and optional provider availability."""

from functools import lru_cache
from pathlib import Path
import plistlib
import subprocess
import sys


def births(data):
    from .macos import usage

    result = {}
    missing = []
    for _, pid in data:
        if pid == 0:
            result[pid] = "kernel"
            continue
        token = usage(pid)
        if token and token[0]:
            result[pid] = str(token[0])
        else:
            missing.append(str(pid))
    # System helpers may deny rusage. ps birth has only second resolution.
    if missing:
        try:
            output = subprocess.check_output(
                ["/bin/ps", "-p", ",".join(missing), "-o", "pid=,lstart="],
                env={"LC_ALL": "C"}, timeout=2, text=True, stderr=subprocess.DEVNULL,
            )
            for line in output.splitlines():
                parts = line.split(None, 1)
                if len(parts) == 2 and parts[0].isdigit():
                    result[int(parts[0])] = "ps-" + parts[1].strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return result


@lru_cache(maxsize=1)
def extension_status():
    """Installed capability is separate from a live provider heartbeat."""
    bundle = next((p for p in Path(__file__).resolve().parents if p.suffix == ".app"), None)
    found = set()
    if bundle:
        for plugin in (bundle / "Contents/Library/SystemExtensions").glob("*.systemextension"):
            if plugin.is_symlink():
                continue
            try:
                raw = subprocess.check_output(
                    ["/usr/bin/codesign", "-d", "--entitlements", "-", str(plugin)],
                    timeout=2, stderr=subprocess.DEVNULL,
                )
                entitlements = plistlib.loads(raw)
                if entitlements.get("com.apple.developer.endpoint-security.client") is True:
                    found.add("Endpoint Security")
                if "content-filter-provider-systemextension" in entitlements.get(
                    "com.apple.developer.networking.networkextension", []
                ):
                    found.add("Network Extension")
            except (OSError, subprocess.SubprocessError, ValueError, plistlib.InvalidFileException):
                continue
    return found


def providers(ts):
    if sys.platform != "darwin":
        return []
    present = extension_status()
    return [
        dict(name=label, state="Unavailable", ts=ts,
             detail=("No live provider. " if label in present else "No entitled extension installed. ") + detail)
        for label, detail in (
            ("Network Extension", "Shared connections may lack a requesting app."),
            ("Endpoint Security", "File writer attribution is limited."),
        )
    ]
