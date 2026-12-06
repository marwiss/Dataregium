# This file was generated with the assistance of an AI coding tool.
"""Run an IFC worker shut in with Landlock to its own files (F225 a, B-85), as the geodata worker is.

    python -m opencde.ifcgraph.confined [--read=PATH]... [--run=FOLDER]... [--write=FOLDER]... -- MODULE ARGUMENT...

The process is confined first (``opencde.confine``) and then runs ``MODULE`` as ``python -m`` would, so that its exit
code and output are the module's own. It reads the system's folders, Python's installation and the packages it
imports, the ``--read`` files, reads and runs programs from the ``--run`` folders, which the server configured
(the gherkin rules' environment), and makes, writes and removes files in the ``--write`` folders, which are the
job's own temporary folders, and nothing else; a program it starts is shut in as it is: a file made to take over IfcOpenShell or IFC-DB cannot open another
project's files, the server's keys or its settings. The temporary files of the module go in the first ``--write``
folder. Where the system has no Landlock the module runs as before, unconfined.
"""

from __future__ import annotations

import os
import runpy
import sys
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

MODULE = "opencde.ifcgraph.confined"
#: The folders the interpreter and its libraries come from, read-only.
SYSTEM = ("/usr", "/lib", "/lib64", "/bin")
#: Of ``/etc``, the loader's cache and the time zone alone, so that no setting or key kept there is readable.
ETC = ("/etc/ld.so.cache", "/etc/localtime")
#: A sink, and the kernel's randomness, which Python reads when it starts.
SINK, RANDOM = Path("/dev/null"), Path("/dev/urandom")


class File(str):
    """A path the server made for a worker, which the worker may open (:func:`wrap`); a client's string never is one."""

    __slots__ = ()

    def __new__(cls, path: Path | str) -> File:
        return super().__new__(cls, str(path))


class Tree(str):
    """A folder the server configured, which a worker may read and run programs from (:func:`wrap`), as the
    environment the gherkin rules run behave in; a client's string never is one."""

    __slots__ = ()

    def __new__(cls, path: Path | str) -> Tree:
        return super().__new__(cls, str(path))


#: The workers that run unconfined, and why. An IfcMCP edit (``--write``) renames the written file in beside the copy, among every
#: project's working copies. The worker that holds a large working copy (``residents.py``) writes it too, and starts
#: without this module.
UNCONFINED: tuple[str, ...] = ()


def confines(command: Sequence[str]) -> bool:
    """Whether :func:`wrap` shuts the worker in."""
    module = command[2] if len(command) > 2 else ""
    return module not in UNCONFINED and not (module == "opencde.ifcgraph.mcp_worker" and "--write" in command)


def wrap(command: Sequence[str], scratch: Path, storage: Path, *, memory_mb: int = 0) -> list[str]:
    """``python -m MODULE ARGUMENT...`` run confined, or as it is where :func:`confines` says no. The files are the
    arguments given as a :class:`File`: one in a job's temporary folder lets the worker write in that folder (where
    its output goes), and any other, such as a stored file, is read and must exist; a :class:`Tree` is a folder
    that is read and run from, and must exist. ``scratch`` is the worker's own
    folder for its temporary files, and ``memory_mb`` an address-space limit for a module that sets none itself."""
    if len(command) < 3 or command[1] != "-m":
        raise ValueError("a worker is run as python -m MODULE")
    if not confines(command):
        return [str(argument) for argument in command]
    temp, storage = Path(tempfile.gettempdir()).resolve(), storage.resolve()
    read: list[Path] = []
    run: list[Path] = []
    write: list[Path] = [scratch]
    for argument in command[3:]:
        if isinstance(argument, Tree):
            if not Path(argument).is_dir():
                raise ValueError("a worker's folder to run from must be a folder that exists")
            run.append(Path(argument).resolve())
            continue
        if not isinstance(argument, File):
            continue
        path = Path(argument).resolve()
        if path.is_relative_to(temp) and path != temp and not path.is_relative_to(storage):
            job = temp / path.relative_to(temp).parts[0]
            if job not in write:
                write.append(job)
        elif path.is_file():  # a file alone: a folder outside the job's, such as the storage, is never given
            read.append(path)
        else:
            raise ValueError("a worker's file outside its temporary folder must be a file that exists")
    return [
        str(command[0]),
        "-m",
        MODULE,
        *(f"--read={path}" for path in read),
        *(f"--run={path}" for path in run),
        *(f"--write={path}" for path in write),
        *([f"--memory-mb={memory_mb}"] if memory_mb else []),
        "--",
        *(str(argument) for argument in command[2:]),
    ]


def installation(paths: Iterable[str] | None = None) -> set[Path]:
    """Python's own folders and the packages it may import, read-only. An entry of ``sys.path`` under Python's
    prefixes is covered by them; another one, such as a checkout the server runs from, gives only its packages (the
    folders with an ``__init__.py``), never the folder itself, since a checkout also holds ``.env`` and ``secrets/``."""
    prefixes = {Path(p).resolve() for p in {sys.prefix, sys.base_prefix, sys.exec_prefix}}
    found = set(prefixes)
    for entry in sys.path if paths is None else paths:
        if not entry:
            continue
        folder = Path(entry).resolve()
        if not folder.is_dir() or any(folder.is_relative_to(prefix) for prefix in prefixes):
            continue
        found.update(child for child in folder.iterdir() if (child / "__init__.py").is_file())
    return {folder for folder in found if folder != Path(folder.anchor)}


@dataclass(frozen=True)
class Options:
    """What the command line gives: the files to read, the folders to write, the limit, the module and its
    arguments."""

    read: list[Path]
    run: list[Path]
    write: list[Path]
    memory_mb: int
    module: str
    arguments: list[str]


def parse(argv: list[str]) -> Options:
    if "--" not in argv:
        raise SystemExit(
            "usage: python -m opencde.ifcgraph.confined [--read=PATH]... [--run=FOLDER]... [--write=FOLDER]... "
            "[--memory-mb=N] -- "
            "MODULE ..."
        )
    split = argv.index("--")
    read: list[Path] = []
    run: list[Path] = []
    write: list[Path] = []
    memory_mb = 0
    for option in argv[:split]:
        name, _, value = option.partition("=")
        if name == "--read" and value:
            read.append(Path(value))
        elif name == "--run" and value:
            run.append(Path(value))
        elif name == "--write" and value:
            write.append(Path(value))
        elif name == "--memory-mb" and value.isdigit():
            memory_mb = int(value)
        else:
            raise SystemExit(f"unknown option {option!r}")
    rest = argv[split + 1 :]
    if not rest:
        raise SystemExit("no module to run")
    return Options(read, run, write, memory_mb, rest[0], rest[1:])


def main(argv: list[str]) -> None:
    given = parse(argv)
    read, write, module, arguments = given.read, given.write, given.module, given.arguments
    if given.memory_mb:
        from ifc_db.worker import limit_memory

        limit_memory(given.memory_mb)
    if write:
        os.environ["TMPDIR"] = str(write[0])  # the module's temporary files, in the job's own folder
    import mimetypes

    from opencde.confine import confine

    mimetypes.init()  # read before: its tables are in /etc/mime.types and its kin, which xmlschema's IDS reading wants
    system = [Path(folder) for folder in SYSTEM]
    confine(execute=[*system, *installation(), *given.run], read=[*read, *map(Path, ETC), RANDOM], write=[*write, SINK])
    sys.argv = [module, *arguments]
    runpy.run_module(module, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main(sys.argv[1:])
