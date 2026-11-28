# This file was generated with the assistance of an AI coding tool.
"""The worker that reads one geodata file (F213 a): ``python -m opencde.geo.worker <file> <records> --memory-mb N``.

It runs in a process of its own with a memory limit and the server's time limit, so that a file made to hurt the
reader hurts the worker alone. It writes the records as JSON lines, a layer and then its objects, ``{"layer": {...}}``
and ``{"f": [fid, properties, wkb_hex]}`` (a GeoPackage's) or ``{"g": [fid, properties, geojson]}`` (a GeoJSON
file's, F219 d), and answers on its last line of standard output: ``{"ok": true, ...}`` or
``{"error": "..."}`` with exit code 2. It never touches the server's database. With ``--confine``, which the server
always gives, it shuts itself in with Landlock to the one file it reads before it reads it, and says in ``confined``
which ABI did it, 0 where the system has none.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from typing import IO, Any

from opencde.geo import geojson, gpkg


def limit_memory(megabytes: int) -> None:
    """The worker's address space (POSIX), as IFC-DB's workers limit theirs, without the module needing IFC-DB;
    nothing on Windows, where the tests run it."""
    try:
        resource: Any = importlib.import_module("resource")  # POSIX only
    except ImportError:  # Windows
        return
    limit = megabytes * 1024 * 1024
    _soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    if hard != resource.RLIM_INFINITY:
        limit = min(limit, hard)
    resource.setrlimit(resource.RLIMIT_AS, (limit, hard))


#: Landlock (Linux 5.13 and later): the system calls, the same number on every architecture, and the rights.
_CREATE_RULESET, _ADD_RULE, _RESTRICT_SELF = 444, 445, 446
_RULE_PATH_BENEATH = 1
_READ_FILE = 1 << 2
_NO_NEW_PRIVS = 38


def landlock_abi() -> int:
    """Landlock's ABI version on this system, 0 where it has none (not Linux, an older kernel, a container's seccomp
    that refuses the call)."""
    if sys.platform != "linux":
        return 0
    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    return max(int(libc.syscall(_CREATE_RULESET, None, ctypes.c_size_t(0), ctypes.c_uint32(1))), 0)


def confine(source: Path) -> int:
    """Shut the worker in before it reads a byte of the file, so that a reader taken over can open nothing but the
    file it was given: no other project's files, no key and no TCP connection (the security review's M3). The records'
    file is open already, and the modules are imported. Returns Landlock's ABI version, or 0 where the system has no
    Landlock (Windows, macOS, an older kernel), when the worker reads unconfined as before."""
    abi = landlock_abi()
    if sys.platform != "linux" or abi < 1:
        return 0
    import ctypes
    import os
    import struct

    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    rights = (1 << {1: 13, 2: 14, 3: 15, 4: 15}.get(abi, 16)) - 1  # every right on files this ABI knows
    fields = [rights]
    if abi >= 4:
        fields.append(0b11)  # binding and connecting TCP, with no rule that allows either
    if abi >= 6:
        fields.append(0b11)  # abstract Unix sockets and signals outside the worker
    packed = struct.pack(f"={len(fields)}Q", *fields)  # struct landlock_ruleset_attr, as far as this ABI knows it
    attributes = ctypes.create_string_buffer(packed, len(packed))
    ruleset = int(libc.syscall(_CREATE_RULESET, attributes, ctypes.c_size_t(len(packed)), ctypes.c_uint32(0)))
    if ruleset < 0:
        raise OSError(ctypes.get_errno(), "Landlock refused the worker's rules")
    handle = os.open(source, os.O_PATH | os.O_CLOEXEC)
    try:
        packed = struct.pack("=Qi", _READ_FILE, handle)  # struct landlock_path_beneath_attr, packed
        rule = ctypes.create_string_buffer(packed, len(packed))
        if libc.syscall(_ADD_RULE, ruleset, _RULE_PATH_BENEATH, rule, ctypes.c_uint32(0)) != 0:
            raise OSError(ctypes.get_errno(), "Landlock refused the file's rule")
        if libc.prctl(_NO_NEW_PRIVS, 1, 0, 0, 0) != 0 or libc.syscall(_RESTRICT_SELF, ruleset, ctypes.c_uint32(0)):
            raise OSError(ctypes.get_errno(), "the worker could not be confined")
    finally:
        os.close(handle)
        os.close(ruleset)
    return abi


def read_geojson(source: Path, out: IO[str], max_features: int, name: str) -> dict[str, int]:
    """Write a GeoJSON file's one layer and its objects to ``out``; returns how many of each."""
    layer, rows = geojson.read(source, name)
    counted = {"layers": 1, "features": 0}
    out.write(json.dumps({"layer": layer.__dict__}, ensure_ascii=False) + "\n")
    for fid, properties, geometry in rows:
        counted["features"] += 1
        if counted["features"] > max_features:
            raise gpkg.NotAGeoPackage(f"the file has more than {max_features} objects")
        out.write(json.dumps({"g": [fid, properties, geometry]}, ensure_ascii=False, default=str) + "\n")
    return counted


def read(source: Path, out: IO[str], max_features: int) -> dict[str, int]:
    """Write the GeoPackage's layers and objects to ``out``; returns how many of each."""
    connection = gpkg.connect(source)
    counted = {"layers": 0, "features": 0}
    try:
        for layer in gpkg.layers(connection):
            counted["layers"] += 1
            out.write(json.dumps({"layer": layer.__dict__}, ensure_ascii=False) + "\n")
            for fid, properties, wkb in gpkg.features(connection, layer):
                counted["features"] += 1
                if counted["features"] > max_features:
                    raise gpkg.NotAGeoPackage(f"the file has more than {max_features} objects")
                row = [fid, properties, wkb.hex() if wkb is not None else None]
                out.write(json.dumps({"f": row}, ensure_ascii=False, default=str) + "\n")
    finally:
        connection.close()
    return counted


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="opencde.geo.worker")
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--memory-mb", type=int, default=0)
    parser.add_argument("--max-features", type=int, default=1_000_000)
    parser.add_argument("--format", choices=("gpkg", "geojson"), default="gpkg")
    parser.add_argument("--name", default="features", help="A GeoJSON file's layer: the name of its file")
    parser.add_argument("--confine", action="store_true", help="Shut the process in with Landlock where it can be")
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    confined = 0
    try:
        with args.target.open("w", encoding="utf-8") as out:
            if args.confine:
                confined = confine(args.source)
            if args.format == "geojson":
                counted = read_geojson(args.source, out, args.max_features, args.name)
            else:
                counted = read(args.source, out, args.max_features)
    except (gpkg.NotAGeoPackage, gpkg.sqlite3.DatabaseError, OSError) as exc:
        print(json.dumps({"error": str(exc)[:500]}))  # noqa: T201  # the answer to the server
        return 2
    print(json.dumps({"ok": True, **counted, "confined": confined}))  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
