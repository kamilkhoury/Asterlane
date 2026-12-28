#!/bin/bash
set -eu
base="$(cd "$(dirname "$0")" && pwd)"
for py in "$base/../python/bin/python3.12" python3; do
 if "$py" -IB -c 'import sys;assert sys.version_info>=(3,11)' 2>/dev/null;then exec "$py" -IB "$base/managed.py" "$@";fi
done
echo 'Python 3.11 or newer required' >&2;exit 1
