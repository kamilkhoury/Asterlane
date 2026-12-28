"""Darwin interface byte counters. The caller owns freshness and continuity."""

import ctypes as C
from functools import cache, lru_cache
import re
import socket
import struct
import sys

_INTERFACE = re.compile(r"en[0-9]+")


class Counters(tuple):
    # Retain identity in memory without adding it to the byte pair or exported rows.
    def __new__(cls, totals, index):
        pair = super().__new__(cls, totals)
        pair.ifindex = index
        return pair


@cache
def _sysctl():
    query = C.CDLL(None).sysctl
    query.argtypes = [C.POINTER(C.c_int), C.c_uint, C.c_void_p,
                      C.POINTER(C.c_size_t), C.c_void_p, C.c_size_t]
    query.restype = C.c_int
    return query


def _selected(include_loopback):
    # Enumerate on both sides of every read. Only reuse validation of identical inventories.
    return _inventory(tuple(socket.if_nameindex()), include_loopback)


@lru_cache(maxsize=4)
def _inventory(names, include_loopback):
    selected = {}
    indices = set()
    for index, name in names:
        if not (_INTERFACE.fullmatch(name) or include_loopback and name == "lo0"):
            continue
        if name in selected or index in indices or not 0 < index <= 0x7FFFFFFF:
            return None
        selected[name] = index
        indices.add(index)
    if include_loopback and "lo0" not in selected:
        return None
    return tuple(sorted(selected.items())) or None


def read_links(include_loopback=False):
    """Return complete name-to-(received, sent) byte totals, or None if uncertain."""
    if sys.platform != "darwin" or type(include_loopback) is not bool:
        return None
    try:
        links = _selected(include_loopback)
        if not links:
            return None
        query = _sysctl()
        # CTL_NET / PF_LINK / NETLINK_GENERIC / IFMIB_IFDATA / index / IFDATA_GENERAL.
        mib = (C.c_int * 6)(4, 18, 0, 2, 0, 1)
        buf = C.create_string_buffer(180)
        size = C.c_size_t()
        totals = {}
        for name, index in links:
            mib[4] = index
            # Darwin ifmibdata embeds a 4-byte aligned if_data64. Reject ABI changes.
            size.value = len(buf)
            if query(mib, 6, buf, C.byref(size), None, 0) or size.value != len(buf):
                return None
            raw = buf.raw
            if raw[:16].partition(b"\0")[0] != name.encode() or not raw[52]:
                return None
            if not struct.unpack_from("=I", raw, 60)[0]:  # ifi_mtu
                return None
            totals[name] = Counters(struct.unpack_from("=QQ", raw, 116), index)
        # Interface indices may be reassigned while the snapshot is being collected.
        return totals if links == _selected(include_loopback) else None
    except (AttributeError, OSError, ValueError, OverflowError):
        return None
