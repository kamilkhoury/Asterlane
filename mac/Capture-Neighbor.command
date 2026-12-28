#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [ ! -x ./python/bin/python3.12 ]; then echo "Use this utility inside the installed app's Contents/Resources directory.";exit 1;fi
echo "Observe LLDP and CDP for up to 70 seconds per active Ethernet interface. No packet files are kept."
/usr/bin/sudo -v
exec ./python/bin/python3.12 -E -s -B adjacency94.py
