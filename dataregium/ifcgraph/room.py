# This file was generated with the assistance of an AI coding tool.
"""How much of the computer a check may take at once, so that a small server is not brought down by it."""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

MOST_AT_ONCE = 4
#: What a process of buildingSMART's rules holds: itself, and the file many times over. 220 MB was measured on 14 MB.
PROCESS_BYTES = 200 * 1024 * 1024
TIMES_THE_FILE = 20
_CGROUP = Path("/sys/fs/cgroup")
_MEMINFO = Path("/proc/meminfo")
_WINDOWS = sys.platform == "win32"


def free_memory() -> int | None:
    """The bytes that are free, by the machine and by the container's own limit; None where the system does not say."""
    if _WINDOWS:
        return _free_on_windows()
    try:
        line = next(line for line in _MEMINFO.read_text("ascii").splitlines() if line.startswith("MemAvailable:"))
        free = int(line.split()[1]) * 1024
    except (OSError, StopIteration, ValueError, IndexError):
        return None
    try:
        limit = (_CGROUP / "memory.max").read_text("ascii").strip()
        if limit != "max":
            free = min(free, int(limit) - int((_CGROUP / "memory.current").read_text("ascii")))
    except (OSError, ValueError):  # no container with a limit of its own
        pass
    return max(free, 0)


def _free_on_windows() -> int | None:
    if sys.platform != "win32":
        return None

    class Status(ctypes.Structure):
        _fields_ = [
            ("length", ctypes.c_ulong),
            ("load", ctypes.c_ulong),
            *((name, ctypes.c_ulonglong) for name in ("total", "free", "a", "b", "c", "d", "e")),
        ]

    status = Status()
    status.length = ctypes.sizeof(Status)
    return int(status.free) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None


def _processors() -> int:
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0))
    return os.cpu_count() or 1


def at_once(source: Path, most: int = MOST_AT_ONCE) -> int:
    """How many processes may read the file at once, at most ``most``: a processor is left for the server, and
    half of the free memory. One at a time where the memory is not known."""
    free = free_memory()
    try:
        size = source.stat().st_size
    except OSError:
        return 1
    if free is None:
        return 1
    fits = free // 2 // (PROCESS_BYTES + TIMES_THE_FILE * size)
    return max(1, min(most, _processors() - 1, fits))
