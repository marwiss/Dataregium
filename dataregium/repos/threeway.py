# This file was generated with the assistance of an AI coding tool.
"""IFC Three-Way Merge (``ifc3way``, AGPL-3.0-or-later), the server's merge since it replaced ifcmerge (ADR 0030, F227 b).

The server runs ``python -m ifc3way base ours theirs merged --report report``, where *ours* is the upload and *theirs*
the document's latest version (main), so that main's ids stay and the upload's additions are renumbered (its default).
An upload written anew is aligned to base first (``--align ours``, B-102). The package is a pinned dependency and is
used as it is, never changed here; the worker is shut in with Landlock (``dataregium.ifcgraph.confined``) to the three
files and the merge's folder, with a time and an address-space limit, one merge at a time. Exit 0 is a merge, 1 its
conflicts, 2 a file it cannot read or ids beyond its range; the report's conflicts are put in the form the approval
reads (``repos.conflicts``), and its words, which quote the files, are never passed on. It parses STEP, reports a file
of another schema or one written anew as a conflict on the whole file, and a complex record or a placement both sides
changed as a conflict, never as a silent merge; a byte that was not a character is kept as U+FFFD and counted (F223 c).
"""

from __future__ import annotations

import asyncio
import importlib.metadata
import json
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dataregium import __version__
from dataregium.repos.merge import TIME_STAMP, file_name, write_file_name

#: The kinds of ifc3way's conflicts (its rules 9.1) as the types that ``repos.conflicts`` reads.
KINDS = {
    "attribute": "attribute_conflict",
    "entity": "class_changed",
    "delete-modify": "entity_deleted_and_modified",
    "reference-to-deleted": "required_entity_deleted",
    "duplicate-globalid": "duplicate_global_id",
}
_one_at_a_time: dict[int, asyncio.Semaphore] = {}


def _written_by() -> bytes:
    try:
        tool = f" (IFC Three-Way Merge {importlib.metadata.version('ifc-three-way-merge')})"
    except importlib.metadata.PackageNotFoundError:
        tool = ""
    return f"'Dataregium {__version__}{tool}'".encode("ascii")


#: What a merged file's ``FILE_NAME.preprocessor_version`` says, in the form Dataspatium's own merge writes.
WRITTEN_BY = _written_by()


class ThreeWayError(RuntimeError):
    """A merge that could not run, or whose report could not be read; the message never holds a file's text."""


@dataclass
class Report:
    """What the merge answered: the merged file or the conflicts, the renumbering as ``(old, new)`` pairs of the
    upload's ids that moved, and the encodings read (``stats.encodings``). ``whole`` is the reason when a file cannot
    be merged as it is (another schema, written anew, unreadable, ids beyond the range)."""

    path: Path | None = None
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    renumbered: list[tuple[int, int]] = field(default_factory=list)
    encodings: dict[str, dict[str, Any]] = field(default_factory=dict)
    reencoded: int = 0
    whole: str | None = None
    #: The upload alone was written anew (its rule 9.5), so that aligning it to base may let it merge (B-102).
    written_anew: bool = False
    #: The alignment's counts (its rule 14), when the upload was aligned, and each of its ids as it became.
    aligned: dict[str, Any] | None = None
    align_map: dict[int, int] = field(default_factory=dict)
    #: The conflicts the merge settled by itself for main (owner histories, its rules 5.5 and 9.4).
    resolved: int = 0


def available() -> bool:
    """Whether the package is installed (the ``ifc-db`` extra brings it)."""
    import importlib.util

    return importlib.util.find_spec("ifc3way") is not None


def server_conflict(conflict: dict[str, Any]) -> dict[str, Any] | None:
    """One of the report's data conflicts in the approval's form, or None for one on the header or the whole file."""
    kind = str(conflict.get("kind") or "")
    if conflict.get("section") != "data" or kind not in KINDS:
        return None
    if kind == "reference-to-deleted":
        # The row is the deleted instance's (SA-279): its class and its own lines are read from the files
        # (``conflicts.details``), not the referring instance's that the report gives.
        return {"type": KINDS[kind], "entity_id": int(conflict.get("ref") or 0), "attribute_index": 0}
    found: dict[str, Any] = {
        "type": KINDS[kind],
        "entity_id": int(conflict.get("id") or 0),
        "attribute_index": int(conflict.get("attribute") or 0),
        "entity_class": str(conflict.get("entity") or ""),
        "base_value": conflict.get("base"),
        "local_value": conflict.get("theirs"),
        "remote_value": conflict.get("ours"),
    }
    if isinstance(conflict.get("attributeName"), str):
        found["attribute_name"] = conflict["attributeName"]
    if isinstance(conflict.get("duplicateIfKept"), list):  # F415 a: what keeping the changed record would double
        found["duplicate_if_kept"] = [
            {"step_id": int(item.get("id") or 0), "side": str(item.get("side") or ""), "guid": item.get("globalId")}
            for item in conflict["duplicateIfKept"]
            if isinstance(item, dict)
        ]
    return found


def read_report(answer: dict[str, Any], merged: Path, code: int) -> Report:
    """The report of the command line, as the server takes it."""
    if code not in (0, 1, 2):
        raise ThreeWayError(f"the merge ended with exit code {code}")
    if code == 2:
        error = answer.get("error") or {}
        if error.get("code") == "IFC3WAY_IO":  # a file the worker could not read or write: the server's fault
            raise ThreeWayError("the merge could not read or write its files")
        reason = {
            "IFC3WAY_PARSE": "a file could not be read as STEP",
            "IFC3WAY_RANGE": "the new ids would pass the largest id the merge allows",
        }.get(str(error.get("code") or ""), "the merge could not read the files")
        return Report(whole=reason)
    conflicts = [c for c in answer.get("conflicts") or [] if isinstance(c, dict)]
    whole = [c for c in conflicts if c.get("kind") == "file"]
    if whole:
        written_anew = any("rewritten" in (c.get("ours"), c.get("theirs")) for c in whole)
        upload_alone = all(c.get("ours") == "rewritten" and c.get("theirs") is None for c in whole)
        return Report(
            whole="a file is a re-export, whose GlobalIds have other STEP ids than its base's"
            if written_anew
            else "the files are not of one IFC schema",
            written_anew=upload_alone,
        )
    given = answer.get("stats")
    stats: dict[str, Any] = given if isinstance(given, dict) else {}
    read = stats.get("encodings")
    encodings: dict[str, Any] = read if isinstance(read, dict) else {}
    pairs = [(int(old), int(new)) for old, new in answer.get("renumbered") or [] if int(old) != int(new)]
    report = Report(
        renumbered=pairs,  # the pairs whose id stays the same are left out (its rules 13, corpus case 29)
        encodings={side: dict(found) for side, found in encodings.items() if isinstance(found, dict)},
        reencoded=int(stats.get("reencoded") or 0),
        resolved=len([c for c in answer.get("resolved") or [] if isinstance(c, dict)]),
    )
    aligned = answer.get("align")
    if isinstance(aligned, dict):
        report.aligned = {name: aligned.get(name) for name in ("pairs", "unpaired", "blocked")}
    if code == 0 and answer.get("ok") and merged.is_file():
        report.path = merged
        return report
    found = [converted for c in conflicts if (converted := server_conflict(c)) is not None]
    if code == 0:
        raise ThreeWayError("the merge said it merged, and wrote no file")
    if conflicts and not found:  # conflicts on the header alone: the whole file
        report.whole = "both sides changed the file's header"
    report.conflicts = found
    return report


def command(
    base: Path,
    ours: Path,
    theirs: Path,
    folder: Path,
    storage: Path,
    scratch: Path,
    memory_mb: int,
    *,
    align: bool = False,
    id_floor: int = 0,
) -> list[str]:
    """The confined worker's command line: the stored files read, the merged file and the report in ``folder``; with
    ``align`` the upload aligned to base first, and the map of its ids in ``folder`` too."""
    from dataregium.ifcgraph.confined import File, wrap

    run = [sys.executable, "-m", "ifc3way", File(base), File(ours), File(theirs), File(folder / "merged.ifc")]
    run += ["--report", File(folder / "report.json")]
    if id_floor > 0:  # no new id is one a version before base had (its rule 4.2, UL-48)
        run += ["--id-floor", str(id_floor)]
    if align:
        run += ["--align", "ours", "--align-map", File(folder / "align-map.json")]
    return wrap(run, scratch, storage, memory_mb=memory_mb)


def read_map(path: Path) -> dict[int, int]:
    """The alignment's map, ``[[side id, new id], ...]``, as the ids that moved."""
    pairs = json.loads(path.read_text(encoding="utf-8"))
    return {int(old): int(new) for old, new in pairs if int(old) != int(new)}


async def merge(
    *,
    base: Path,
    ours: Path,
    theirs: Path,
    folder: Path,
    storage: Path,
    seconds: float,
    memory_mb: int,
    id_floor: int = 0,
) -> Report:
    """Merge ``ours`` (the upload) and ``theirs`` (main) from ``base`` in ``folder``, a temporary folder of its own,
    one merge at a time. An upload written anew with new ids is aligned to base and merged again (B-102); main is
    never aligned, as its ids are the document's."""
    loop = id(asyncio.get_running_loop())
    lock = _one_at_a_time.setdefault(loop, asyncio.Semaphore(1))
    async with lock:
        ours = await asyncio.to_thread(_written_by_one, base, ours, theirs, folder)
        report = await _run(base, ours, theirs, folder, storage, seconds, memory_mb, align=False, id_floor=id_floor)
        if report.written_anew:
            report = await _run(base, ours, theirs, folder, storage, seconds, memory_mb, align=True, id_floor=id_floor)
            if report.aligned is None:
                raise ThreeWayError("the merge aligned the upload and gave no counts")
            try:
                report.align_map = await asyncio.to_thread(read_map, folder / "align-map.json")
            except (OSError, ValueError, TypeError):
                raise ThreeWayError("the alignment's map could not be read") from None
    return report


def _written_by_one(base: Path, ours: Path, theirs: Path, folder: Path) -> Path:
    """The upload to merge: with main's value of each attribute of ``FILE_NAME`` that both sides changed (the file's
    name, its author, the program), which say nothing of the model, and which the package would take for a conflict
    on the whole file. The package settles the time stamp itself, and the merged file says the server wrote it
    (``documents.three_way``)."""
    before, mine, mains = (file_name(path) for path in (base, ours, theirs))
    if before is None or mine is None or mains is None:
        return ours
    both = {
        place: main
        for place, (was, own, main) in enumerate(zip(before, mine, mains, strict=True))
        if place != TIME_STAMP and own not in (was, main) and main != was
    }
    copy = folder / "ours.ifc"
    return copy if both and write_file_name(ours, copy, both) else ours


async def _run(
    base: Path,
    ours: Path,
    theirs: Path,
    folder: Path,
    storage: Path,
    seconds: float,
    memory_mb: int,
    *,
    align: bool,
    id_floor: int = 0,
) -> Report:
    from ifc_db.files import worker_environment

    report_path = folder / "report.json"
    report_path.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(prefix="ifcworker-") as scratch:
        try:
            process = await asyncio.create_subprocess_exec(
                *command(base, ours, theirs, folder, storage, Path(scratch), memory_mb, align=align, id_floor=id_floor),
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,  # its words may quote the files: never kept
                env=worker_environment(),
            )
        except OSError as exc:
            raise ThreeWayError(f"the merge could not start: {type(exc).__name__}") from None
        try:
            await asyncio.wait_for(process.wait(), timeout=seconds)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise ThreeWayError(f"the merge exceeded {seconds} s") from None
    try:
        answer = json.loads(await asyncio.to_thread(report_path.read_text, encoding="utf-8"))
    except (OSError, ValueError):
        raise ThreeWayError(f"the merge's report could not be read (exit code {process.returncode})") from None
    if not isinstance(answer, dict):
        raise ThreeWayError("the merge's report could not be read")
    return read_report(answer, folder / "merged.ifc", int(process.returncode or 0))
