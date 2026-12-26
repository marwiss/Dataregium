# This file was generated with the assistance of an AI coding tool.
"""What a merge left behind: the quantities and room boundaries of each version the server merged that do not follow its
forms, as when one side raised a wall and the other measured it on the form it had.

One task of the server process reads the merged versions that are not read, the newest first, each in a worker
(``stale.py``) behind the queue of the checks, as ``histories.py`` makes the comparisons. The version stands meanwhile, and
its metadata gets the answer when there is one. A version that could not be read is not tried again.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from dataregium.documents.schemas import DocumentMetadataEntry
from dataregium.ifcgraph.stale import LIMITS, untold
from dataregium.ifcgraph.worker_errors import TimedOut
from dataregium.logging import get_logger
from dataregium.repos.reading import restore_record
from dataregium.store.jobs import stale_values

if TYPE_CHECKING:
    from dataregium.ifcgraph.service import IfcGraphService

log = get_logger(__name__)

TASK = "ifc-stale-values"


def start(service: IfcGraphService) -> None:
    """Read the merged versions that are not read, where the server merges, unless this process is at it already."""
    if not service.settings.merge_on or any(task.get_name() == TASK for task in service._tasks):
        return
    service._spawn(_made(service), TASK)


async def _made(service: IfcGraphService) -> None:
    """``_fill``, whose own failure, such as a database out of reach, waits for the next version or start."""
    try:
        await _fill(service)
    except Exception as exc:
        log.warning("ifc_stale_values_stopped", error=type(exc).__name__)


async def _fill(service: IfcGraphService) -> None:
    postgres = service.postgres
    while postgres is not None and (row := await stale_values.missing(postgres)) is not None:
        try:
            found = await _read(service, row)
        except Exception as exc:
            log.warning("ifc_stale_values_failed", version_id=row["id"], error=type(exc).__name__)
            # a worker the system ended for its memory leaves an exit code and no words of its own
            cut = isinstance(exc, TimedOut) or "exit code" in str(exc)
            found = untold(LIMITS if cut else "unread")
        await stale_values.keep(postgres, row["id"], **found)
        log.info("ifc_stale_values_kept", version_id=row["id"], count=found["count"], untried=found["untried"])


async def _read(service: IfcGraphService, row: dict[str, Any]) -> dict[str, Any]:
    sides = [
        (row["from_key"], row["from_name"], row["from_commit"]),
        (row["storage_key"], row["file_name"], row["commit"]),
    ]
    for key, name, commit in sides:  # an old version's file, read back out of git (F94 c)
        held = {"project_id": row["project_id"], "document_id": row["document_id"]}
        record = SimpleNamespace(storage_key=key, file_name=name, commit=commit, **held)
        await restore_record(service.git, service.storage, record)
    return await service.stale(before=sides[0][:2], merged=sides[1][:2])


async def metadata(service: IfcGraphService | None, version_id: str) -> list[DocumentMetadataEntry]:
    """The entries ``ifc_stale_*`` of a version's metadata, and none before it is read or when it is not a merge."""
    if service is None or service.postgres is None:
        return []
    found = await stale_values.find(service.postgres, version_id)
    if found is None:
        return []
    entries: list[tuple[str, list[str], Any]] = []
    if found["count"] is None:
        entries.append(("ifc_stale_untried", [str(found["untried"])], "string"))
    else:
        entries.append(("ifc_stale_values", [str(found["count"])], "integer32"))
        if found["elements"]:
            entries.append(("ifc_stale_elements", list(found["elements"]), "string"))
    if found["untried_count"]:
        entries.append(("ifc_stale_untried_count", [str(found["untried_count"])], "integer32"))
    return [DocumentMetadataEntry(name=name, value=value, data_type=kind) for name, value, kind in entries]
