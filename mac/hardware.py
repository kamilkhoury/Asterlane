import ctypes as C

lib = C.CDLL(None)


def core_load():
    n = C.c_uint()
    length = C.c_uint()
    buf = C.POINTER(C.c_uint32)()
    if lib.host_processor_info(lib.mach_host_self(), 2, C.byref(n), C.byref(buf), C.byref(length)):
        return []
    try:
        now = [list(buf[i : i + 4]) for i in range(0, length.value, 4)]
    finally:
        lib.vm_deallocate(
            C.c_uint.in_dll(lib, "mach_task_self_"),
            C.cast(buf, C.c_void_p),
            C.c_size_t(length.value * 4),
        )
    prev = getattr(core_load, "last", [])
    core_load.last = now
    result = []
    for a, b in zip(now, prev):
        dx = [(x - y) % 2**32 for x, y in zip(a, b)]
        result.append(round(100 * (1 - dx[2] / sum(dx))) if sum(dx) else None)
    return result
