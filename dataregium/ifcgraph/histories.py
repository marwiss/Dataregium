# This file was generated with the assistance of an AI coding tool.
"""The comparison of every IFC version with the one before it, and an element's history out of them (F300 d).

One task of the server process makes the comparisons that are missing, the newest version's first, each in a worker
behind the queue of the checks; it starts with the server and with every new version, so that versions from before
get theirs too, and a server that stopped goes on where it was. A version that could not be compared is not tried
again until the form changes (``store/jobs/version_diffs.py``).
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from ifc_db.validation import pack_report, unpack_report

from dataregium.ifcgraph.diff import MAX_ENTRIES
from dataregium.ifcgraph.worker_errors import said
from dataregium.logging import get_logger
from dataregium.repos.reading import restore_record
from dataregium.store.jobs import version_diffs

if TYPE_CHECKING:
    from dataregium.ifcgraph.service import IfcGraphService

log = get_logger(__name__)

TASK = "ifc-version-diffs"
LISTS = ("added", "removed", "changed")


def start(service: IfcGraphService) -> None:
    """Make the comparisons that are missing, unless this process is at it already."""
    if service.postgres is None or any(task.get_name() == TASK for task in service._tasks):
        return
    service._spawn(_made(service), TASK)


async def _made(service: IfcGraphService) -> None:
    """``_fill``, whose own failure, such as a database out of reach, waits for the next version or start."""
    try:
        await _fill(service)
    except Exception as exc:
        log.warning("ifc_version_diffs_stopped", error=type(exc).__name__)


async def _fill(service: IfcGraphService) -> None:
    postgres = service.postgres
    while postgres is not None and (row := await version_diffs.missing(postgres)) is not None:
        guids: list[str] = []
        report = error = None
        try:
            found = await _compared(service, row)
            guids = sorted({str(entry["guid"]) for name in LISTS for entry in found[name]})
            report = await asyncio.to_thread(pack_report, [found])
        except Exception as exc:
            error = said(exc)[:300]
            log.warning("ifc_version_diff_failed", version_id=row["id"], error=type(exc).__name__)
        await version_diffs.keep(postgres, row["id"], row["from_index"], guids, report, error)
        log.info("ifc_version_diff_kept", version_id=row["id"], elements=len(guids))


async def _compared(service: IfcGraphService, row: dict[str, Any]) -> dict[str, Any]:
    sides = [(row["storage_key"], row["file_name"], row["commit"])]
    if row["from_index"] is not None:
        sides.insert(0, (row["from_key"], row["from_name"], row["from_commit"]))
    for key, name, commit in sides:  # an old version's file, read back out of git (F94 c)
        held = {"project_id": row["project_id"], "document_id": row["document_id"]}
        record = SimpleNamespace(storage_key=key, file_name=name, commit=commit, **held)
        await restore_record(service.git, service.storage, record)
    before = sides[0][:2] if len(sides) == 2 else None
    return await service.diff(a=before, b=sides[-1][:2], whole=True)


async def kept(service: IfcGraphService, a: Any, b: Any) -> dict[str, Any] | None:
    """The kept comparison of version ``a`` with ``b``, the one after it, its lists cut as an answer's are."""
    if service.postgres is None or a.document_id != b.document_id:
        return None
    packed = await version_diffs.find(service.postgres, b.version_id, a.version_index)
    if packed is None:
        return None
    (report,) = await asyncio.to_thread(unpack_report, packed)
    return cut(report, MAX_ENTRIES)


def cut(report: dict[str, Any], most: int) -> dict[str, Any]:
    """The comparison with at most ``most`` entries in each list, as ``compare_versions`` cuts them."""
    for name in (*LISTS, "unplaced", "shared", "replaced", "replaced_unsure", "nameless", "unread"):
        if len(report.get(name, ())) > most:
            if name not in LISTS:
                report.setdefault(f"{name}_count", len(report[name]))
            report[name], report["truncated"] = report[name][:most], True
    return report


async def of_element(service: IfcGraphService, *, user_id: str, document_id: str, guid: str) -> dict[str, Any]:
    """The steps of an element through the versions the user sees, the oldest first, and the versions that say nothing:
    ``waiting`` to be compared, or ``untold``, which could not be or whose version before the user does not see."""
    if service.postgres is None:
        return {"steps": [], "waiting": [], "untold": []}
    rows = await version_diffs.history(service.postgres, user_id=user_id, document_id=document_id, guid=guid)
    return await asyncio.to_thread(steps_of, rows, guid)


def steps_of(rows: list[dict[str, Any]], guid: str) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    gone = False
    for row in rows:
        if row["report"] is None:
            continue
        (report,) = unpack_report(row["report"])
        for change in LISTS:
            entry = next((entry for entry in report[change] if entry["guid"] == guid), None)
            if entry is None:
                continue
            steps.append(
                {
                    "version_index": row["version_index"],
                    "version_number": row["version_number"],
                    "commit": row["commit"],
                    "date": row["creation_date"],
                    "author": row["author"],
                    "change": "returned" if change == "added" and gone else change,
                    **{name: entry.get(name) for name in ("type", "name", "storey")},
                    "attributes": entry.get("attributes", []),
                    **({"moved": entry["moved"]} if entry.get("moved") else {}),
                }
            )
            gone = change == "removed"
    return {
        "steps": steps,
        "waiting": [row["version_index"] for row in rows if not row["compared"]],
        "untold": [row["version_index"] for row in rows if row["compared"] and row["untold"]],
    }
