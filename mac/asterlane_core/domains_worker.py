"""Unprivileged, pipe-only reader. Isolate private framework changes from the monitor."""
import ctypes as c
from contextlib import ExitStack
import json
import os
import select
import sys
import time


def _bind(library, name, result, *arguments):
    fn = getattr(library, name)
    fn.argtypes, fn.restype = arguments, result
    return fn


def _required(value):
    if not value:
        raise ValueError("Missing counter")
    return value


def _subscribe(resources):
    cf = c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    io = c.CDLL("/usr/lib/libIOReport.dylib")
    ptr, index = c.c_void_p, c.c_long
    utf8 = 0x08000100
    release = _bind(cf, "CFRelease", None, ptr)
    string = _bind(cf, "CFStringCreateWithCString", ptr, ptr, c.c_char_p, c.c_uint32)
    encode = _bind(cf, "CFStringGetCString", c.c_bool, ptr, c.c_char_p, index, c.c_uint32)
    clone = _bind(cf, "CFDictionaryCreateMutableCopy", ptr, ptr, index, ptr)
    find = _bind(cf, "CFDictionaryGetValue", ptr, ptr, ptr)
    count = _bind(cf, "CFArrayGetCount", index, ptr)
    item = _bind(cf, "CFArrayGetValueAtIndex", ptr, ptr, index)
    copy = _bind(io, "IOReportCopyChannelsInGroup", ptr, ptr, ptr, c.c_uint64, c.c_uint64, c.c_uint64)
    subscribe = _bind(io, "IOReportCreateSubscription", ptr, ptr, ptr, c.POINTER(ptr), c.c_uint64, ptr)
    sample = _bind(io, "IOReportCreateSamples", ptr, ptr, ptr, ptr)
    name = _bind(io, "IOReportChannelGetChannelName", ptr, ptr)
    unit = _bind(io, "IOReportChannelGetUnitLabel", ptr, ptr)
    value = _bind(io, "IOReportSimpleGetIntegerValue", c.c_int64, ptr, c.c_int)

    def hold(obj):
        resources.callback(release, _required(obj))
        return obj

    def text(s):
        return buffer.value if s and encode(s, buffer, len(buffer), utf8) else b""

    buffer = c.create_string_buffer(64)
    group = hold(string(None, b"Energy Model", utf8))
    key = hold(string(None, b"IOReportChannels", utf8))
    channels = hold(clone(None, 0, hold(copy(group, None, 0, 0, 0))))
    registered = ptr()
    subscription = hold(subscribe(None, channels, c.byref(registered), 0, None))
    if registered.value:
        hold(registered.value)
    devices = {b"CPU Energy": "cpu", b"GPU Energy": "gpu", b"ANE0": "ane"}

    def capture():
        start = time.monotonic()
        data = _required(sample(subscription, channels, None))
        elapsed = time.monotonic() - start
        at = time.time() - elapsed / 2
        counters = {}
        try:
            array = _required(find(data, key))
            size = count(array)
            if elapsed > .25 or not 0 < size <= 1024:
                raise ValueError("Unsupported sample")
            for i in range(size):
                channel = _required(item(array, i))
                label = text(name(channel))
                device = devices.get(label)
                if label.startswith(b"ANE") and label[3:].isdigit() and label != b"ANE0":
                    counters["ane"] = None
                if device:
                    # Never add aliases or guess a combined value across repeated chips.
                    counters[device] = None if device in counters else [
                        value(channel, 0), text(unit(channel)).decode("utf-8")]
            return [at, start + elapsed / 2, counters]
        finally:
            release(data)

    return capture


def main():
    if (sys.platform != "darwin" or os.geteuid() == 0 or not sys.flags.isolated
            or len(sys.argv) != 2 or sys.argv[1] != str(os.getppid())):
        return 1
    with ExitStack() as resources:
        capture = _subscribe(resources)
        # A closed input means the monitor exited. A quiet one expires its lease.
        expires = time.monotonic() + 15
        while str(os.getppid()) == sys.argv[1]:
            print(json.dumps(capture(), separators=(",", ":")), flush=True)
            next_read = time.monotonic() + 4
            while time.monotonic() < next_read:
                timeout = max(0, next_read - time.monotonic())
                if select.select([0], [], [], timeout)[0]:
                    if not os.read(0, 64):
                        return 0
                    expires = time.monotonic() + 15
                if time.monotonic() >= expires:
                    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ArithmeticError, AttributeError, OSError, ValueError, c.ArgumentError):
        sys.exit(1)
