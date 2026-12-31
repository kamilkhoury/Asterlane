"""Bounded, read-only Mac platform details for the existing board scan."""

import ctypes as c
import re
import subprocess


# Matching a driver proves registration, never engine count, activity or wattage.
_DRIVERS = {
    "ane": b"H1xANELoadBalancer", "videoDecode": b"AppleAVD", "videoEncode": b"AppleAVE2Driver",
    "proRes": b"AppleProResHW", "jpeg": b"AppleJPEGDriver", "secureEnclave": b"AppleSEPManager",
    "nvme": b"IOEmbeddedNVMeBlockDevice", "thunderbolt": b"IOThunderboltController",
    "usb": b"AppleUSBXHCI", "bluetooth": b"IOBluetoothHCIController",
    "camera": b"AppleH13CamIn", "battery": b"AppleSmartBattery",
}
_KEYS = ["hw.targettype", "hw.packages", "hw.physicalcpu", "hw.logicalcpu",
         "hw.cachelinesize", "hw.nperflevels"]
_LEVEL_KEYS = ("name", "physicalcpu", "logicalcpu", "l1icachesize",
               "l1dcachesize", "l2cachesize", "cpusperl2")
_LIMIT = 8


def _devices():
    api = c.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
    api.IOServiceMatching.argtypes = [c.c_char_p]
    api.IOServiceMatching.restype = c.c_void_p
    api.IOServiceGetMatchingService.argtypes = [c.c_uint, c.c_void_p]
    api.IOServiceGetMatchingService.restype = c.c_uint
    api.IOObjectRelease.argtypes = [c.c_uint]
    api.IOObjectRelease.restype = c.c_int
    found = {}
    for name, driver in _DRIVERS.items():
        query = api.IOServiceMatching(driver)
        # GetMatchingService consumes the matching dictionary. Only the service is ours.
        service = api.IOServiceGetMatchingService(0, query) if query else 0
        if service:
            api.IOObjectRelease(service)
            found[name] = True
    return found


def _layout(text):
    values = {}
    for line in text.splitlines():
        key, _, value = line.partition(": ")
        values[key] = value if key not in values else ""

    def count(key, maximum=4096):
        value = values.get(key, "")
        if re.fullmatch("[0-9]{1,10}", value) and 0 < int(value) <= maximum:
            return int(value)

    target = values.get("hw.targettype", "")
    levels = []
    for i in range(count("hw.nperflevels", _LIMIT) or 0):
        prefix = f"hw.perflevel{i}."
        name = values.get(prefix + "name")
        logical = count(prefix + "logicalcpu")
        physical = count(prefix + "physicalcpu")
        if logical is None or (physical and physical > logical):
            continue
        levels.append(dict(
            name=name if name in ("Performance", "Efficiency", "Super") else None,
            logical=logical, physical=physical, coresPerL2=count(prefix + "cpusperl2", logical),
            l1i=count(prefix + "l1icachesize", 2**30),
            l1d=count(prefix + "l1dcachesize", 2**30),
            l2=count(prefix + "l2cachesize", 2**30),
        ))
    return dict(target=target if re.fullmatch(r"[A-Z][0-9]{2,4}[a-z]{0,2}", target) else None,
                packages=count("hw.packages"), physicalCores=count("hw.physicalcpu"),
                logicalCores=count("hw.logicalcpu"), cacheLine=count("hw.cachelinesize"), levels=levels)


def mac_platform():
    keys = _KEYS + [f"hw.perflevel{i}.{key}" for i in range(_LIMIT) for key in _LEVEL_KEYS]
    try:
        text = subprocess.check_output(
            ["/usr/sbin/sysctl", "-i", *keys], stderr=subprocess.DEVNULL, timeout=1,
            encoding="ascii", errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        text = ""
    result = _layout(text)
    try:
        result["devices"] = _devices()
    except (AttributeError, OSError):
        result["devices"] = {}
    return result
