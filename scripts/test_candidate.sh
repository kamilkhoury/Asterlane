#!/bin/bash
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/.." && pwd -P)
cache=$(cd "$1" && pwd -P)
output=$2
python=python3.12
case "$output" in /*) ;; *) exit 2;; esac
parent=$(cd "$(dirname "$output")" && pwd -P)
case "$parent/" in "$root/"*) echo "Scratch must be outside the source tree." >&2; exit 2;; esac
"$python" -IB "$root/scripts/check_release.py"
mkdir "$output"
cd "$output"
export HOME="$PWD/home" TMPDIR="$PWD/tmp" SOURCE_DATE_EPOCH=1704067200
mkdir "$HOME" "$TMPDIR"
export PIP_NO_INDEX=1 PIP_CONFIG_FILE=/dev/null PIP_DISABLE_PIP_VERSION_CHECK=1
export PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH
"$python" -IB -m venv venv
py="$PWD/venv/bin/python"
"$py" -IB -m pip install --no-index --find-links="$cache" --require-hashes -r "$root/scripts/arm64-build.txt"
"$python" -IB - "$root" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, str(Path(sys.argv[1]) / "scripts"))
from check_release import ROOT, inventory
for name, data in inventory(ROOT).items():
    target = Path("source") / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
PY
"$python" -IB source/scripts/check_release.py
"$py" -IB -m pip wheel --no-deps --no-build-isolation --wheel-dir dist ./source
version=$("$python" -IB -c 'import tomllib;print(tomllib.load(open("source/pyproject.toml","rb"))["project"]["version"])')
wheel="dist/asterlane-$version-py3-none-any.whl"
# Some builders emit a group-writable RECORD despite the private umask.
"$python" -IB - "$wheel" <<'PYTHON'
from pathlib import Path
import sys
from zipfile import ZipFile

wheel = Path(sys.argv[1])
temporary = wheel.with_suffix(".tmp")
with ZipFile(wheel) as original, ZipFile(temporary, "x") as cleaned:
    for entry in original.infolist():
        payload = original.read(entry)
        entry.external_attr &= ~(0o022 << 16)
        cleaned.writestr(entry, payload)
with ZipFile(wheel) as original, ZipFile(temporary) as cleaned:
    if original.namelist() != cleaned.namelist() or any(
        original.read(n) != cleaned.read(n) for n in original.namelist()
    ):
        raise SystemExit("Wheel content changed")
temporary.replace(wheel)
PYTHON
"$python" -IB "$root/scripts/check_release.py" --wheel "$wheel"
"$py" -IB -m pip install --no-index --no-deps "$wheel"
"$py" -IB -m pip check
"$py" -IB "$root/scripts/check_defaults.py"
"$py" -IB -m unittest discover -s "$root/tests" -v
"$python" -IB "$root/scripts/check_release.py" --wheel "$wheel"
