#!/bin/sh
set -eu
base="$(cd "$(dirname "$0")" && pwd)"
exec /usr/bin/caffeinate -i /bin/bash "$base/Asterlane.command" transfer "$@"
