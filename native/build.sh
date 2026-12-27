#!/bin/bash
set -euo pipefail
umask 077
out=${1:?Supply a new absolute output directory}
case "$out" in /*) ;; *) echo "Absolute directory required" >&2; exit 2;; esac
runtime=${ASTERLANE_RUNTIME:-}
wheel=${ASTERLANE_PSUTIL_WHEEL:-}
if [[ -n "$runtime" || -n "$wheel" ]]; then
    [[ "$(uname -m)" == arm64 && -f "$runtime" && -f "$wheel" ]] || {
        echo "A standalone build requires Apple Silicon and both local archives." >&2
        exit 2
    }
    verify() {
        local digest
        digest=$(shasum -a 256 < "$1")
        [[ "${digest%% *}" == "$2" ]] || { echo "Unexpected archive digest." >&2; exit 2; }
    }
    verify "$runtime" 608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255
    verify "$wheel" 1a7b04c10f32cc88ab39cbf606e117fd74721c831c98a27dc04578deb0c16979
fi

mkdir "$out"
app="$out/Asterlane.app"
resources="$app/Contents/Resources"
mkdir -p "$app/Contents/MacOS" "$resources"
if [[ -n "$runtime" ]]; then
    tar -xzf "$runtime" -C "$resources" --exclude 'python/lib/python3.12/site-packages' \
        --exclude 'python/lib/python3.12/ensurepip' --exclude '__pycache__' python/bin/python3.12 python/lib
    unzip -q "$wheel" -d "$resources/client"
fi
cd "$(dirname "$0")"
cp Info.plist "$app/Contents/"
cp Asterlane.icns ../LICENSE "$resources/"
if [[ -n "$runtime" ]]; then
    package="$resources/client/asterlane"
    mkdir -p "$package/static"
    cp collector.py "$resources/client/"
    cp ../asterlane/*.py "$package/"
    cp ../asterlane/static/*.{html,css,js} "$package/static/"
fi
plutil -lint "$app/Contents/Info.plist"
xcrun swiftc -parse-as-library -O -warnings-as-errors -target "$(uname -m)-apple-macosx13.0" Desktop.swift -o "$app/Contents/MacOS/Asterlane"
find "$app" -type f -exec chmod go-rwx {} +
find "$app" -type d -exec chmod go-rwx {} +
codesign --sign - "$app"
codesign --verify --deep --strict "$app"
