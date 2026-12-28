"""Read local aggregate counters from a verified Mac bundle without starting services."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time

root = Path(sys.executable).resolve().parents[2]
if not sys.flags.isolated or not sys.dont_write_bytecode or not (root / 'pulse.py').is_file():
    sys.exit('Run with the verified embedded interpreter and -IBS.')
sys.path.insert(0, str(root))
blocked = []


def restrict(event, args):
    if event == 'open' and args[0] != os.devnull and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
        blocked.append(event)
        raise PermissionError(event)
    if event == 'subprocess.Popen' and args[0] in ('/usr/bin/vm_stat', '/usr/sbin/ioreg',
                                                  '/usr/sbin/netstat', '/usr/sbin/sysctl'):
        return
    if event in {'os.system', 'os.kill', 'os.mkdir', 'os.remove', 'os.rename',
                 'subprocess.Popen', 'socket.connect', 'socket.bind'}:
        blocked.append(event)
        raise PermissionError(event)


sys.addaudithook(restrict)
import pulse
from asterlane_core import macos as mac

start = mac.ticks()
time.sleep(1)
delta = [b - a for a, b in zip(start, mac.ticks())]
if min(delta) < 0 or sum(delta) <= 0:
    sys.exit('CPU counters unavailable or reset')
print('CPU ticks advanced', sum(delta))
memory = mac.memory()
expected = int(subprocess.check_output(['/usr/sbin/sysctl', '-n', 'hw.memsize']))
if not expected or memory['ram'] != expected:
    sys.exit('Memory total mismatch')
print('Physical memory confirmed', expected, 'bytes. Pressure', memory['pressure'])
print('Storage capacity readable', shutil.disk_usage('/').total > 0)
print('Network counters available', bool(mac.network()))
try:
    gpu = mac.gpu().get('gpu')
    print('GPU sample available', gpu is not None and 0 <= gpu <= 100)
except (KeyError, ValueError, OSError, subprocess.SubprocessError):
    print('GPU unavailable')
try:
    level = mac.power({}).get('level')
    print('Battery sample available', level is not None and 0 <= level <= 100)
except (KeyError, ValueError, OSError, subprocess.SubprocessError):
    print('Battery unavailable')
if blocked or threading.active_count() != 1:
    sys.exit('Unexpected side effect')
print('Import and aggregate sampling passed. No worker was started.')
