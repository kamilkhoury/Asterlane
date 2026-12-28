#!/bin/bash
# Create a private, ad hoc signed Apple Silicon application in a new directory.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
fail() { printf '%s\n' "$1" >&2; exit 1; }
out=${1:?Supply a new absolute output directory}
runtime=${ASTERLANE_RUNTIME:?Supply an absolute path to the pinned CPython archive}
[[ $# == 1 && "$out" == /* && "$runtime" == /* && -f "$runtime" ]] || fail "Expected absolute input and output paths"
[[ $(uname -m) == arm64 ]] || fail "Apple Silicon required"
cd "$(dirname "$0")"
[[ -z "$(find . -type l -print -quit)" ]] || fail "Unexpected source symlink"
[[ -f ../LICENSE && -f ../THIRD_PARTY.md ]] || fail "Missing notices"
[[ -f ../inventory.sha256 ]] || fail "Missing reviewed source inventory"
# Check the generated UI with the pinned toolchain before compiling it into the app.
(cd Transfer107 && shasum -a 256 -c SHA256SUMS >/dev/null)
mkdir "$out"
# Verify the same private copy we extract, including when input is on a network volume.
stage=$(mktemp -d "$out/.build.XXXXXX")
trap 'rm -rf "$stage"' EXIT
cp "$runtime" "$stage/runtime.tar.gz"
(cd "$stage" && echo '608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255  runtime.tar.gz' | shasum -a 256 -c -)
app="$stage/Asterlane.app"
contents="$app/Contents"
resources="$contents/Resources"
helper="$contents/Helpers/Asterlane Sensors.app"
sensor="$helper/Contents/MacOS/Asterlane Sensors"
mkdir -p "$contents/MacOS" "$resources"/{asterlane_core,bin,Transfer107} "$helper/Contents/MacOS"
cp Info.plist "$contents/"
cp Sensors/Info.plist "$helper/Contents/"
for key in CFBundleVersion CFBundleShortVersionString AsterlaneVersion; do
    value=$(plutil -extract "$key" raw Info.plist)
    plutil -replace "$key" -string "$value" "$helper/Contents/Info.plist"
done
plutil -lint "$contents/Info.plist" "$helper/Contents/Info.plist"
cp Identity/Asterlane.icns Identity/Menu*.png ../LICENSE ../THIRD_PARTY.md "$resources/"
cp ../inventory.sha256 "$resources/"
cp asterlane_core/*.py "$resources/asterlane_core/"
cp bin/{blender,llama-server} "$resources/bin/"
cp Transfer107/*.{command,html,py} Transfer107/SHA256SUMS "$resources/Transfer107/"
chmod u+x "$resources"/bin/* "$resources"/Transfer107/*.command
while IFS= read -r name; do
    [[ "$name" =~ ^[a-zA-Z0-9_-]+[.][a-zA-Z0-9]+$ && -f "$name" ]] || fail "Invalid resource name"
    cp "$name" "$resources/"
done < resources.list
tar -xzf "$stage/runtime.tar.gz" -C "$resources" --exclude 'python/lib/python3.12/site-packages' \
    --exclude 'python/lib/python3.12/ensurepip' --exclude '__pycache__' python/bin/python3.12 python/lib
test -s "$resources/python/lib/python3.12/LICENSE.txt"
"$resources/python/bin/python3.12" -IBS -c 'import sqlite3,ctypes,hashlib,ssl'
"$resources/python/bin/python3.12" -IB ../scripts/check_release.py
compile=(xcrun swiftc -swift-version 5 -target arm64-apple-macos14.0 -O)
"${compile[@]}" main.swift Native/*.swift Pin10.swift Radio10.swift Progress90.swift Compositor.swift Alerts.swift RecoveryActions.swift -o "$contents/MacOS/Asterlane"
"${compile[@]}" Sensors/main.swift Sensors/Topology.swift -o "$sensor"
codesign --sign - "$helper"
codesign --verify --strict -R='identifier "local.asterlane.monitor.sensors"' "$helper"
shasum -a 256 "$sensor" | awk '{print $1}' > "$resources/sensors.sha256"
codesign --sign - "$app"
codesign --verify --deep --strict -R='identifier "local.asterlane.monitor"' "$app"
[[ ! -e "$out/Asterlane.app" && ! -L "$out/Asterlane.app" ]] || fail "Output already exists"
"$resources/python/bin/python3.12" -IB ../scripts/check_release.py --app "$app"
mv "$app" "$out/Asterlane.app"
