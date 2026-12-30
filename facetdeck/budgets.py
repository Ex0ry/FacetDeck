"""Conservative limits for reusable meshes. The visible model always stays available."""

import os

MIB = 1024**2


def available_memory():
    if os.name == "nt":
        import ctypes

        # MEMORYSTATUSEX starts with DWORD length/load then total/available physical.
        status = (ctypes.c_ulonglong * 8)()
        status[0] = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return int(status[2])
    return 4 * 1024 * MIB


def cpu_budget():
    """Grow on well provisioned machines, leaving headroom for imports and undo."""
    return max(96 * MIB, min(1024 * MIB, available_memory() // 8))


def gpu_budget(gl):
    """Use driver-reported free VRAM when exposed, or a small shared-memory budget."""
    try:
        # Query only advertised extensions. Unsupported enums would poison GL state.
        extensions = {
            gl.glGetStringi(gl.GL_EXTENSIONS, i)
            for i in range(int(gl.glGetIntegerv(gl.GL_NUM_EXTENSIONS)))
        }
        import ctypes

        if b"GL_NVX_gpu_memory_info" in extensions or b"GL_ATI_meminfo" in extensions:
            free = (ctypes.c_int * 4)()
            key = 0x9049 if b"GL_NVX_gpu_memory_info" in extensions else 0x87FB
            gl.glGetIntegerv(key, free)
            if free[0] > 0:
                return max(32 * MIB, min(512 * MIB, free[0] * 1024 // 6))
    except Exception:  # noqa: BLE001, S110 - drivers and PyOpenGL wrappers vary
        pass
    return min(192 * MIB, available_memory() // 24)
