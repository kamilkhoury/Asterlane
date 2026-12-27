"""Read local printer advertisements without contacting or controlling printers."""

import ipaddress
import os
import re
import select
import subprocess
import sys
import time
import uuid
from urllib.parse import parse_qs, unquote, urlsplit

_MAX_BYTES = 65536
_MAX_PRINTERS = 32
_HOST = re.compile(
    r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.local\.?", re.IGNORECASE | re.ASCII
)


def _run(args, deadline):
    """Bound runtime and output while reading untrusted service metadata."""
    if time.monotonic() >= deadline:
        raise TimeoutError()
    with subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"},
    ) as child:
        try:
            result = bytearray()
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([child.stdout], [], [], remaining)[0]:
                    raise TimeoutError()
                chunk = os.read(child.stdout.fileno(), 4096)
                if not chunk:
                    break
                result.extend(chunk)
                if len(result) > _MAX_BYTES:
                    raise OSError("Printer inventory exceeds limit")
            status = child.wait(timeout=max(0, deadline - time.monotonic()))
            if status and not (status == 1 and args[0] == "/usr/bin/ippfind"):
                raise OSError("Printer metadata unavailable")
            return result.decode(errors="replace")
        except subprocess.TimeoutExpired as error:
            raise TimeoutError() from error
        finally:
            if child.poll() is None:
                child.kill()


def _identifier(value):
    try:
        parsed = uuid.UUID(value)
        return parsed.hex if parsed.int else ""
    except ValueError:
        return ""


def _queues(output):
    queues = {}
    for line in output.splitlines():
        match = re.fullmatch(r"device for ([\w.-]{1,127}): (dnssd://\S+)", line)
        if not match:
            continue
        try:
            uri = urlsplit(match[2])
            service = re.fullmatch(
                r"(.+)\._ipps?\._tcp\.local\.?", unquote(uri.netloc), re.IGNORECASE
            )
            ids = parse_qs(uri.query, max_num_fields=16).get("uuid", [])
        except ValueError:
            continue
        if service and len(ids) == 1 and (identifier := _identifier(ids[0])):
            queues.setdefault(identifier, set()).add((service[1].casefold(), match[1]))
    return {key: next(iter(names)) for key, names in queues.items() if len(names) == 1}


def _addresses(output):
    addresses = set()
    for text in re.findall(r"^ip_address:\s*([0-9.]+)\s*$", output, re.MULTILINE):
        try:
            addr = ipaddress.IPv4Address(text)
        except ValueError:
            continue
        if addr.is_private and not (addr.is_loopback or addr.is_unspecified or addr.is_reserved):
            addresses.add(str(addr))
    return addresses


def _advertisements(output):
    parts = output.split("\0")
    for index in range(0, min(len(parts) - 4, _MAX_PRINTERS * 4), 4):
        title, host, port, token = parts[index : index + 4]
        if not _HOST.fullmatch(host) or not re.fullmatch("[0-9]{1,5}", port):
            continue
        if not (0 < int(port) <= 65535 and title.isprintable() and title.strip()):
            continue
        yield title.strip()[:96], host.rstrip(".").lower(), int(port), _identifier(token)


def discover(stop=None, wireless=None):
    """Return one advertisement per unambiguous local IPv4 address on macOS.

    Queue UUIDs are only joined in memory. A service name is a device claim,
    never evidence of wireless band, physical ownership or readiness to print.
    """
    if sys.platform != "darwin":
        raise NotImplementedError("Printer discovery requires macOS")
    start = int(time.time())
    deadline = time.monotonic() + 15
    try:
        queues = _queues(_run(["/usr/bin/lpstat", "-h", "localhost", "-v"], time.monotonic() + 2))
    except OSError:
        queues = {}
    hosts, rows, identities = {}, {}, {}
    observed, endpoints = {}, {}
    answered = False
    for kind in ("ipps", "ipp"):
        if stop and stop.is_set():
            return []
        # The format is fixed. NUL separators keep service text out of field boundaries.
        args = [
            "/usr/bin/ippfind",
            "-T",
            "3",
            f"_{kind}._tcp",
            "--exec",
            "/usr/bin/printf",
            r"%s\0%s\0%s\0%s\0",
            "{service_name}",
            "{service_hostname}",
            "{service_port}",
            "{txt_uuid}",
            ";",
        ]
        try:
            output = _run(args, min(deadline, time.monotonic() + 4))
            answered = True
        except OSError:
            continue
        for title, host, port, identifier in _advertisements(output):
            if stop and stop.is_set():
                return []
            if identifier:
                observed.setdefault(identifier, set()).add((host, title.casefold()))
            if host not in hosts:
                try:
                    addresses = _run(
                        ["/usr/bin/dscacheutil", "-q", "host", "-a", "name", host],
                        min(deadline, time.monotonic() + 1),
                    )
                    hosts[host] = _addresses(addresses)
                except OSError:
                    hosts[host] = set()
            if len(hosts[host]) != 1:
                continue
            ip = next(iter(hosts[host]))
            if identifier:
                endpoints.setdefault(identifier, set()).add(ip)
            identities.setdefault(ip, set()).add((host, identifier, title.casefold()))
            expected, queue = queues.get(identifier, ("", ""))
            row = rows.setdefault(
                ip,
                {
                    "ip": ip,
                    "title": title,
                    "host": host,
                    "port": port,
                    "queue": queue if expected == title.casefold() else "",
                    "wireless": (wireless or {}).get(identifier)
                    if queue and expected == title.casefold()
                    else None,
                    "services": [],
                    "ts": start,
                },
            )
            if kind not in row["services"]:
                row["services"].append(kind)
    if not answered:
        raise OSError("Printer discovery unavailable")
    ambiguous = {
        key
        for key, claims in observed.items()
        if len(claims) > 1 or len(endpoints.get(key, ())) > 1
    }
    return [
        row
        for ip, row in rows.items()
        if len(identities[ip]) == 1 and not any(key in ambiguous for _, key, _ in identities[ip])
    ][:_MAX_PRINTERS]
