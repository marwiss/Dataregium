# This file was generated with the assistance of an AI coding tool.
"""A worker shut in with Landlock (Linux 5.13 and later) to the files it needs, before it reads what a user sent.

A reader of a user's file is the server's attack surface: should a file be made to take over the reader, the process
that runs it can open only what :func:`confine` allows, so not another project's files nor a key, and it can bind or
connect no TCP socket (ABI 4) or reach no abstract Unix socket or process outside it (ABI 6). The rules hold for the
process and every program it becomes or starts. Landlock needs no privilege and no dependency; the calls go through
``ctypes``. Where the system has none (Windows, macOS, an older kernel, a container's seccomp that refuses the call)
nothing is confined, and :func:`confine` says so by returning 0.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path

#: The system calls, the same number on every architecture, and the rights on files that the rules give.
_CREATE_RULESET, _ADD_RULE, _RESTRICT_SELF = 444, 445, 446
_RULE_PATH_BENEATH = 1
_NO_NEW_PRIVS = 38
EXECUTE, WRITE_FILE, READ_FILE, READ_DIR = 1 << 0, 1 << 1, 1 << 2, 1 << 3
REMOVE_DIR, REMOVE_FILE, MAKE_DIR, MAKE_REG, TRUNCATE = 1 << 4, 1 << 5, 1 << 7, 1 << 8, 1 << 14
#: The rights a rule on a file (rather than a folder) may give.
_ON_A_FILE = EXECUTE | WRITE_FILE | READ_FILE | TRUNCATE | (1 << 15)


def landlock_abi() -> int:
    """Landlock's ABI version on this system, 0 where it has none."""
    if sys.platform != "linux":
        return 0
    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    return max(int(libc.syscall(_CREATE_RULESET, None, ctypes.c_size_t(0), ctypes.c_uint32(1))), 0)


def confine(*, read: Iterable[Path] = (), execute: Iterable[Path] = (), write: Iterable[Path] = ()) -> int:
    """Shut this process in: it may read the files and folders in ``read``, also run programs from those in
    ``execute``, and also make, write and remove files and folders in the folders (or write the files) in ``write``;
    nothing else
    on any file system. A path that does not exist is passed over. Returns Landlock's ABI version, or 0 where the
    system has none and nothing was confined."""
    abi = landlock_abi()
    if sys.platform != "linux" or abi < 1:
        return 0
    import ctypes
    import os
    import struct

    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    handled = (1 << {1: 13, 2: 14, 3: 15, 4: 15}.get(abi, 16)) - 1  # every right on files this ABI knows
    fields = [handled]
    if abi >= 4:
        fields.append(0b11)  # binding and connecting TCP, with no rule that allows either
    if abi >= 6:
        fields.append(0b11)  # abstract Unix sockets and signals outside the process
    packed = struct.pack(f"={len(fields)}Q", *fields)  # struct landlock_ruleset_attr, as far as this ABI knows it
    attributes = ctypes.create_string_buffer(packed, len(packed))
    ruleset = int(libc.syscall(_CREATE_RULESET, attributes, ctypes.c_size_t(len(packed)), ctypes.c_uint32(0)))
    if ruleset < 0:
        raise OSError(ctypes.get_errno(), "Landlock refused the rules")
    reading = READ_FILE | READ_DIR
    rules = [
        *((path, reading) for path in read),
        *((path, reading | EXECUTE) for path in execute),
        *((path, reading | WRITE_FILE | MAKE_REG | REMOVE_FILE | MAKE_DIR | REMOVE_DIR | TRUNCATE) for path in write),
    ]
    try:
        for path, rights in rules:
            try:
                handle = os.open(path, os.O_PATH | os.O_CLOEXEC)
            except FileNotFoundError:
                continue
            try:
                allowed = rights & handled & (_ON_A_FILE if not os.path.isdir(path) else handled)
                packed = struct.pack("=Qi", allowed, handle)  # struct landlock_path_beneath_attr, packed
                rule = ctypes.create_string_buffer(packed, len(packed))
                if libc.syscall(_ADD_RULE, ruleset, _RULE_PATH_BENEATH, rule, ctypes.c_uint32(0)) != 0:
                    raise OSError(ctypes.get_errno(), "Landlock refused a rule")
            finally:
                os.close(handle)
        if libc.prctl(_NO_NEW_PRIVS, 1, 0, 0, 0) != 0 or libc.syscall(_RESTRICT_SELF, ruleset, ctypes.c_uint32(0)):
            raise OSError(ctypes.get_errno(), "the process could not be confined")
    finally:
        os.close(ruleset)
    return abi
