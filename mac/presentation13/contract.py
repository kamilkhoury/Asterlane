"""Validate the generated page against the dashboard's Swift dispatch switch."""

import json
import re
from collections import Counter
from html import unescape
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def check(document, native, expected):
    document = unescape(document).replace("\\'", "'").replace('\\"', '"')
    # A variable, concatenation or injected operation name cannot be audited as a literal.
    calls = re.findall(r"\bsend\s*\(", document)
    names = re.findall(r"""\bsend\s*\(\s*['"]([\w-]+)['"]\s*(?=[,)])""", document)
    if len(calls) != len(names):
        raise ValueError("Use explicit command names in dashboard sends")
    actions = set(names)
    switch = re.search(r"^    switch op \{\n(.*?)^    default:", native, re.M | re.S)
    if not switch:
        raise ValueError("Missing dashboard command switch")
    cases = {
        name
        for case in re.findall(r"^    case\s+([^:]+):", switch[1], re.M)
        for name in re.findall(r'"(\w+)"', case)
    }
    static = re.sub(r"<script.*?</script>", "", document, flags=re.S)
    ids = Counter(re.findall(r'\bid="([\w-]+)"', static))
    pages = re.search(r"\bpages\s*=\s*\{([^}]+)", document)[1]
    views = re.findall(r"""(\w+):\s*['"][^'"]+['"]""", pages)
    declared = set(expected["commands"])
    reserved = set(expected["native_only"])
    errors = {
        "missing commands": declared - actions,
        "undeclared commands": actions - declared,
        "unhandled commands": (actions | reserved) - cases,
        "unclassified cases": cases - declared - reserved,
        "reserved cases in UI": actions & reserved,
        "duplicate commands": {k for k, n in Counter(expected["commands"]).items() if n > 1},
        "duplicate IDs": {key for key, count in ids.items() if count > 1},
        "view mismatch": set(expected["views"]) ^ set(views),
        "missing panels": set(views) - ids.keys(),
    }
    for reason, keys in errors.items():
        if keys:
            raise ValueError(f"{reason} {sorted(keys)}")
    return len(views), len(actions), len(cases), len(ids)


def inspect():
    views, actions, handlers, ids = check(
        (ROOT / "index.html").read_text(),
        (ROOT / "Native" / "DashboardBridge.swift").read_text(),
        json.loads((HERE / "contract.json").read_text()),
    )
    print(f"Verified {views} views, {actions} literal commands, {handlers} cases and {ids} static IDs")


if __name__ == "__main__":
    inspect()
