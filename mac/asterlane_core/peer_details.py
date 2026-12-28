"""On-demand public network registration. The caller owns consent and observation checks."""
import ipaddress
import json
import re
import subprocess

# Accept only exact IANA bootstrap URLs, never an endpoint supplied by a peer.
_REGISTRIES = {
    "https://rdap.afrinic.net/rdap/": "AFRINIC",
    "https://rdap.apnic.net/": "APNIC",
    "https://rdap.arin.net/registry/": "ARIN",
    "https://rdap.db.ripe.net/": "RIPE NCC",
    "https://rdap.lacnic.net/rdap/": "LACNIC",
}
_LIMIT = 256 * 1024
_SPECIAL = tuple(map(ipaddress.ip_network, (
    "192.0.0.0/24", "192.88.99.0/24", "2001::/23", "2002::/16", "3fff::/20",
)))
_FIELDS = ("ptr", "name", "handle", "org", "country", "start", "end", "registry")
_ERRORS = (OSError, subprocess.SubprocessError, ValueError, TypeError, RecursionError)


def public_ip(text: str) -> str:
    """Reject aliases, scoped, translated, transition and non-unicast addresses."""
    if not isinstance(text, str) or not re.fullmatch(r"[0-9A-Fa-f:.]{2,39}", text):
        return ""
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return ""
    if not address.is_global or address.is_multicast or address.is_reserved:
        return ""
    if address.version == 6 and address not in ipaddress.ip_network("2000::/3"):
        return ""
    return "" if any(address in subnet for subnet in _SPECIAL) else str(address)


def _run(args, timeout):
    return subprocess.check_output(
        args, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=timeout, env={"LC_ALL": "C"}, cwd="/",
    )


def _ptr(ip):
    raw = _run(["/usr/bin/dscacheutil", "-q", "host", "-a", "ip_address", ip], 1.5)
    for line in raw.decode("ascii").splitlines():
        key, _, value = line.partition(":")
        name = value.strip().removesuffix(".")
        if (key == "name" and 0 < len(name) <= 253 and "." in name
                and all(re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", part)
                        for part in name.split("."))):
            return name.lower()
    return ""


def _fetch(url):
    # Use macOS trust roots. Disable curl configuration, proxies and redirects.
    raw = _run([
        "/usr/bin/curl", "-q", "--silent", "--fail", "--proto", "=https",
        "--noproxy", "*", "--max-filesize", str(_LIMIT), "--connect-timeout", "3",
        "--max-time", "5", "--header", "Accept: application/rdap+json, application/json",
        "--write-out", "\\n%{response_code}", "--url", url,
    ], 6)
    body, _, code = raw.rpartition(b"\n")
    if code != b"200" or len(body) > _LIMIT:
        raise ValueError("Registry response rejected")
    data = json.loads(body.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Unexpected registry document")
    return data


def _registry(address):
    root = _fetch(f"https://data.iana.org/rdap/ipv{address.version}.json")
    # Longest match must itself be trusted. Do not fall back to another registry.
    match, base = -1, ""
    for prefixes, urls in root.get("services", []):
        if not isinstance(prefixes, list) or not isinstance(urls, list):
            raise ValueError("Invalid bootstrap entry")
        for prefix in prefixes:
            network = ipaddress.ip_network(prefix)
            if address in network and network.prefixlen > match:
                match = network.prefixlen
                base = next((u for u in urls if u in _REGISTRIES), "")
    if not base:
        raise ValueError("No supported registry")
    return base


def _label(value):
    if (isinstance(value, str) and value.isprintable()
            and re.fullmatch(r"[\w .,&'()/+:-]{1,120}", value)):
        return value.strip()
    return ""


def _organization(entities):
    # Only the registrant organization, never contact names, handles or addresses.
    if not isinstance(entities, list):
        return ""
    for entity in entities[:32]:
        if not isinstance(entity, dict) or not isinstance(entity.get("roles"), list):
            continue
        if "registrant" not in entity["roles"]:
            continue
        card = entity.get("vcardArray")
        if not (isinstance(card, list) and len(card) == 2 and card[0] == "vcard" and isinstance(card[1], list)):
            continue
        org = ""
        kind = ""
        full = ""
        for row in card[1][:64]:
            if not isinstance(row, list) or len(row) != 4:
                continue
            if row[0] == "org":
                org = _label(row[3])
            elif row[0] == "kind":
                kind = row[3]
            elif row[0] == "fn":
                full = _label(row[3])
        if org or (kind == "org" and full):
            return org or full
    return ""


def _registration(address):
    base = _registry(address)
    data = _fetch(f"{base}ip/{address}")
    if data.get("objectClassName") != "ip network" or data.get("ipVersion") != f"v{address.version}":
        raise ValueError("Wrong network class")
    bounds = data.get("startAddress"), data.get("endAddress")
    if not all(isinstance(x, str) and "%" not in x for x in bounds):
        raise ValueError("Invalid allocation bounds")
    start, end = map(ipaddress.ip_address, bounds)
    if not start <= address <= end:
        raise ValueError("Mismatched allocation")
    country = _label(data.get("country")).upper()
    return dict(
        registry=_REGISTRIES[base], start=str(start), end=str(end),
        name=_label(data.get("name")), handle=_label(data.get("handle")),
        country=country if re.fullmatch("[A-Z]{2}", country) else "",
        org=_organization(data.get("entities")),
    )


def lookup(ip: str) -> dict:
    """Blocking, bounded lookup for one approved public peer. Never contacts the peer."""
    result = dict.fromkeys(_FIELDS, "")
    canonical = public_ip(ip)
    if not canonical:
        return dict(result, status="invalid", detail="A public unicast address is required.")
    try:
        result["ptr"] = _ptr(canonical)
    except _ERRORS:
        pass
    try:
        result.update(_registration(ipaddress.ip_address(canonical)))
    except _ERRORS:
        pass
    if not result["registry"] and not result["ptr"]:
        return dict(result, status="unavailable", detail="No verified allocation or reverse DNS result.")
    missing = "" if result["registry"] else "Allocation unavailable. "
    if not result["ptr"]:
        missing = "Reverse DNS unavailable. "
    return dict(result, status="partial" if missing else "ok",
                detail=missing + "Registration and DNS do not establish service identity or location.")
