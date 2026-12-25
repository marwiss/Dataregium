# This file was generated with the assistance of an AI coding tool.
"""The geometry and the elements of a version on a server without a graph (tier 2, PLAN 18).

The first question about a version queues its extraction, one at a time with the checks: ``ifcgraph.facts`` writes the
file its elements are looked up in, which answer as soon as it is there, and then IFC-DB's geometry worker the records
the glTF is built from. Each has its own outcome, so that a file whose shapes cannot be built still answers about its
elements. What was taken out is kept by the
content in the project (``store/jobs/extracts.py``), so that every later question is a lookup; what came from a version
that is no longer its document's latest goes within a day (F802 a), and is taken out again when it is asked for.

:func:`wanted` gives the row, starting the work when nobody has; :func:`ready` refuses until it is over: 409 with
``Retry-After`` while it runs, 404 with ``reason`` ``final`` when it could not be done.
"""

from __future__ import annotations

import asyncio
import contextlib
import importlib.metadata
import json
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import HTTPException

from dataregium import __version__
from dataregium.errors import CODE_CONFLICT, CODE_NOT_FOUND, ApiError
from dataregium.ids import is_uuid
from dataregium.ifcgraph import facts
from dataregium.ifcgraph.confined import File
from dataregium.ifcgraph.worker_errors import said
from dataregium.logging import get_logger
from dataregium.repos.reading import restore_record
from dataregium.storage import delete_geometry, make_key
from dataregium.store.documents.postgres import older_contents
from dataregium.store.jobs import extracts
from dataregium.store.jobs.check_results import content_key
from dataregium.timeutil import later_iso

if TYPE_CHECKING:
    from dataregium.ifcgraph.service import IfcGraphService
    from dataregium.postgres.database import Postgres
    from dataregium.store.documents.versions import VersionRecord

log = get_logger(__name__)

RETRY_SECONDS = 5
GEOMETRY, FACTS = "geometry", "facts"
_WHAT = {GEOMETRY: "geometry", FACTS: "elements"}


def serves(service: IfcGraphService | None) -> bool:
    """Whether the files answer: in tier 2, with the server's own data in PostgreSQL."""
    return service is not None and service.graph is None and service.postgres is not None


def _database(service: IfcGraphService) -> Postgres:
    if service.postgres is None:
        raise HTTPException(404, "The server's own data is not in PostgreSQL")
    return service.postgres


async def version_of(service: IfcGraphService, *, user_id: str, document_id: str, version_index: int) -> VersionRecord:
    """The IFC version for a member of its project; 404 otherwise."""
    record = (
        await service.documents.version(user_id=user_id, document_id=document_id, version_index=version_index)
        if is_uuid(document_id)
        else None
    )
    if record is None:
        raise HTTPException(404, "Document version not found")
    if not service.wants(record.file_name):
        raise HTTPException(404, "This version is not an IFC file")
    return record


def version_of_package(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _keys(extract_id: str) -> dict[str, str]:
    return {GEOMETRY: make_key("geometry", extract_id, "jsonl"), FACTS: make_key("geometry", extract_id, "db")}


def _key(project_id: str, sha256: str, file_name: str) -> str:
    return content_key(
        project_id,
        {
            "file": sha256,
            "archive": file_name.lower().endswith(".ifczip"),
            "read by": [__version__, version_of_package("ifc-db"), version_of_package("ifcopenshell")],
        },
    )


async def replaced(service: IfcGraphService, *, project_id: str, document_id: str, version_index: int) -> None:
    """What was taken out of the versions before this new one is kept a day more, not a month."""
    database = _database(service)
    older = await older_contents(database, project_id, document_id, version_index)
    await extracts.sooner(database, [_key(project_id, row["sha256"], row["file_name"]) for row in older])


async def wanted(service: IfcGraphService, record: VersionRecord) -> dict[str, Any]:
    """The extract of the version's content, its work started when no process has it."""
    database = _database(service)
    head = await service.documents.head(project_id=record.project_id, document_id=record.document_id)
    latest = head is None or head.version_index == record.version_index
    kept = extracts.KEPT_SECONDS if latest else extracts.OLD_SECONDS
    key = _key(record.project_id, record.sha256, record.file_name)
    row = await extracts.find(database, record.project_id, key, kept)
    if row["state"] == extracts.DONE:
        keys = _keys(row["extract_id"])
        whole = all(row[f"{part}_error"] or service.storage.exists(keys[part]) for part in keys)
        if whole:
            return row
        await extracts.again(database, row["extract_id"])  # as after a restore: the row came back without its files
        row["state"] = extracts.QUEUED
    name = f"extract-{row['extract_id']}"
    if name not in {task.get_name() for task in service._tasks}:
        service._spawn(_extract(service, record, str(row["extract_id"]), kept), name)
    return row


def ready(service: IfcGraphService, row: dict[str, Any], part: str) -> str:
    """The storage key of a part of the extract; refuses while it is being made and when it could not be."""
    key = _keys(row["extract_id"])[part]
    if row["state"] != extracts.DONE:
        if service.storage.exists(key):  # made, while the other part still is
            return key
        raise ApiError(
            409,
            f"The {_WHAT[part]} of this version are being read from its file; try again shortly",
            code=CODE_CONFLICT,
            headers={"Retry-After": str(RETRY_SECONDS)},
            details={"reason": "not_ready"},
        )
    if row[f"{part}_error"]:
        raise ApiError(
            404,
            f"The {_WHAT[part]} of this version could not be read from its file: {row[f'{part}_error']}",
            code=CODE_NOT_FOUND,
            details={"reason": "final"},
        )
    return key


async def geometry(
    service: IfcGraphService, record: VersionRecord, *, lod: str, classes: tuple[str, ...], storey: str | None
) -> tuple[Path, str, str]:
    """The ``.glb`` of the version for the filters, its tag and the extract it was built from."""
    row = await wanted(service, record)
    key, named = ready(service, row, GEOMETRY), _keys(row["extract_id"])[FACTS]
    names = service.storage.path(named) if service.storage.exists(named) else None
    path, tag = await service.glb(str(row["extract_id"]), key, lod=lod, classes=classes, storey=storey, names=names)
    return path, tag, str(row["extract_id"])


async def ask(service: IfcGraphService, record: VersionRecord, name: str, values: dict[str, Any]) -> dict[str, Any]:
    """One of ``facts.FROM_THE_FILE`` of the version."""
    key = ready(service, await wanted(service, record), FACTS)
    return await asyncio.to_thread(facts.answer, service.storage.path(key), name, values)


def state_of(service: IfcGraphService, row: dict[str, Any]) -> str:
    """How far the elements have come, in the words of a conversion's state."""
    if service.storage.exists(_keys(row["extract_id"])[FACTS]):
        return extracts.DONE
    return "failed" if row["state"] == extracts.DONE and row["facts_error"] else str(row["state"])


async def _extract(service: IfcGraphService, record: VersionRecord, extract_id: str, kept: int) -> None:
    database, settings = _database(service), service.settings
    async with service._lock:
        given_up = later_iso(-2 * settings.ifcgraph_timeout_seconds - 60)  # two workers, each with the time limit
        if not await extracts.claim(database, extract_id, given_up):
            return
        limits = [
            "--memory-mb",
            str(settings.ifcgraph_memory_mb),
            "--max-entities",
            str(settings.ifcgraph_max_entities),
        ]
        threads = ["--threads", str(settings.ifcgraph_geometry_threads)]
        errors: dict[str, str | None] = {}
        with tempfile.TemporaryDirectory(prefix="ifcextract-") as folder:
            workdir = Path(folder)
            source: Path | None = None
            unread = None
            try:
                await restore_record(service.git, service.storage, record)
                source = await asyncio.to_thread(service._prepare_input, record.storage_key, record.file_name, workdir)
            except Exception as exc:
                unread = said(exc)[:300]
            for part, module, more in ((FACTS, "dataregium.ifcgraph.facts", []), (GEOMETRY, "ifc_db.spatial", threads)):
                errors[part] = unread
                if source is None:
                    continue
                made = workdir / part
                try:
                    said_ = await service._in_a_process(
                        [sys.executable, "-m", module, File(source), File(made), *limits, *more], f"the {part}"
                    )
                    await asyncio.to_thread(service.storage.copy_in, made, _keys(extract_id)[part])
                    log.info("ifc_extracted", extract_id=extract_id, part=part, **_counts(said_))
                except Exception as exc:
                    errors[part] = said(exc)[:300]
                    log.warning("ifc_extract_failed", extract_id=extract_id, part=part, error=errors[part])
        if not await extracts.finish(database, extract_id, errors[GEOMETRY], errors[FACTS], kept):
            with contextlib.suppress(OSError):  # the project went while the workers ran
                await asyncio.to_thread(delete_geometry, service.storage, extract_id)


def _counts(answer: str) -> dict[str, int]:
    """The whole numbers a worker answered with, for the log."""
    found = json.loads(answer.strip().splitlines()[-1])
    return {name: value for name, value in found.items() if isinstance(value, int) and name.isalpha()}
