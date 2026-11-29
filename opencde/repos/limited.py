# This file was generated with the assistance of an AI coding tool.
"""Run a program under an address-space limit (POSIX), as the IFC workers run under theirs (ADR 0030).

    python -I -m opencde.repos.limited MEGABYTES [--within=FOLDER] PROGRAM ARGUMENT...

The limit is set, and the process becomes the program (``os.execv``), so that its exit code and its output are the
program's own. With ``--within`` it is first shut in with Landlock (``opencde.confine``): the program reads the
system's folders and its own, writes in ``FOLDER`` alone, and opens nothing else, so that a file made to take over
ifcmerge cannot read another project's files or a key.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

#: The folders a program and its interpreter's libraries come from, read-only; ``/etc`` for the loader's cache.
SYSTEM = ("/usr", "/lib", "/lib64", "/bin", "/etc")
#: The devices a program may open: a sink and the kernel's randomness.
DEVICES = ("/dev/null", "/dev/urandom")


def installations(program: str, script: str | None) -> set[Path]:
    """The folders the program and its script come from, read-only: the program's installation (the folder above
    its ``bin``, as written and as its links lead, so that an interpreter outside the system's folders finds its
    libraries) and the script's folder; never the file system's root."""
    found = {Path(program).parent.parent, Path(program).resolve().parent.parent}
    if script is not None and os.sep in script:
        found.add(Path(script).resolve().parent)
    return {folder for folder in found if folder != Path(folder.anchor)}


def main(argv: list[str]) -> None:
    from ifc_db.worker import limit_memory

    limit_memory(int(argv[0]))
    rest = argv[1:]
    within = Path(rest.pop(0).partition("=")[2]) if rest and rest[0].startswith("--within=") else None
    program = rest[0]
    if os.sep not in program:
        found = [os.path.join(folder, program) for folder in os.environ.get("PATH", "").split(os.pathsep)]
        program = next((path for path in found if os.access(path, os.X_OK)), program)
    if within is not None:
        from opencde.confine import confine

        own = installations(program, rest[1] if len(rest) > 1 else None)  # perl and ifcmerge
        system = [Path(folder) for folder in SYSTEM]
        confine(execute=[*system, *own], write=[within, Path(DEVICES[0])], read=[Path(DEVICES[1])])
    # The server's own command line, perl and ifcmerge with its own files: no shell, and nothing a client sent.
    os.execv(program, rest)  # noqa: S606  # nosec B606


if __name__ == "__main__":
    main(sys.argv[1:])
