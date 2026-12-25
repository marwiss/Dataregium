# This file was generated with the assistance of an AI coding tool.
"""Housekeeping of imported models for the ``dataregium ifcgraph`` commands.

Every upload of an IFC file adds a ``Conversion`` and a model with its entities, so a project
that receives new versions (or a test suite that uploads the same file again
and again) accumulates graphs nobody queries. ``prune_models`` removes the
models that failed and the finished models superseded by a newer finished one
of the same document; queued and running models are never touched, and the
documents and their files stay. ``everything`` empties a whole project.
``deleting_project`` is the OpenCDE module's part when a project is deleted (ADR
0033): its models in the IFC graph, and after the project its stored files, its
models' geometry and its repository (ADR 0027, ADR 0030). The conversions are the
store's: in PostgreSQL when a ``postgres`` is given (ADR 0029), else in the graph.
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING, Any

from ifc_db.importer import delete_model

from dataregium.graph.graph import FREE_MEMORY_INTERVAL, DatabaseFull, Graph
from dataregium.ids import is_uuid
from dataregium.logging import get_logger
from dataregium.repos.git import remove_repository
from dataregium.storage import LocalStorage, delete_geometry
from dataregium.store.jobs import extracts

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from dataregium.postgres.database import Postgres
    from dataregium.store.cde import ConversionStore
    from dataregium.store.protocols import ProjectStore

log = get_logger(__name__)

DROP_ROUNDS = 5  # rounds of deleting a failed import's part from a full database, each after it gave memory back


async def drop_partial(graph: Graph, model_id: str, *, keep_model: bool = False) -> bool:
    """Remove what a failed import or merge wrote; True when it is gone. A full database refuses the deletes too,
    until it has given back the memory of those before, which each refusal asks of it (``Graph.free_memory``): so a
    few rounds, each after a pause and a step further. Any other failure is logged and left, as the import's own
    error is what counts."""
    for round in range(DROP_ROUNDS):
        if round:
            await asyncio.sleep(FREE_MEMORY_INTERVAL)
        try:
            await delete_model(graph, model_id, keep_model=keep_model)
            return True
        except DatabaseFull:
            continue
        except Exception as exc:
            log.warning("ifcgraph_partial_left", model_id=model_id, error_type=type(exc).__name__)
            return False
    log.warning("ifcgraph_partial_left", model_id=model_id, error_type=DatabaseFull.__name__)
    return False


def _conversions(graph: Graph, postgres: Postgres | None) -> ConversionStore:
    from dataregium.store.jobs.postgres import conversion_store  # it imports what imports this module

    return conversion_store(graph, postgres)


async def list_models(
    graph: Graph, *, project_id: str | None = None, postgres: Postgres | None = None
) -> list[dict[str, Any]]:
    return await _conversions(graph, postgres).all(project_id=project_id)


async def superseded_or_failed(
    graph: Graph, *, project_id: str | None = None, postgres: Postgres | None = None
) -> list[str]:
    """Ids of the models to drop: every failed one, and every finished one that a newer finished conversion of the
    same document (Documents API ``document_id`` or BCF ``bcf_document_guid``) has replaced."""
    return await _conversions(graph, postgres).superseded_or_failed(project_id=project_id)


async def prune_models(
    graph: Graph,
    *,
    store: Graph | None = None,
    project_id: str | None = None,
    everything: bool = False,
    storage: LocalStorage | None = None,
    postgres: Postgres | None = None,
) -> dict[str, int]:
    """Delete models from the IFC graph ``graph``, their conversions from the ``store`` (the IFC graph itself when
    none is given, PostgreSQL when ``postgres`` is) and their geometry files; returns ``{"models": n, "entities": n}``."""
    store = store or graph
    conversions = _conversions(store, postgres)
    if everything:
        if project_id is None:
            raise ValueError("deleting every model needs a project")
        ids = [model["id"] for model in await conversions.all(project_id=project_id)]
    else:
        ids = await conversions.superseded_or_failed(project_id=project_id)
    entities = 0
    for model_id in ids:
        entities += await delete_model(graph, model_id)
        await conversions.delete(model_id)
        if storage is not None:
            delete_geometry(storage, model_id)
    return {"models": len(ids), "entities": entities}


async def deleting_project(state: Any, projects: ProjectStore, project_id: str) -> Callable[[bool], Awaitable[None]]:
    """The OpenCDE module's part when a project is deleted (ADR 0033): what to do before its row goes, returning
    what to do after. Its models leave the IFC graph in batches of their own (the entities of a model reach far beyond
    what the store's deletion follows, and they live in the other graph); a server that uses no graph (tiers 1 and 2,
    F58 a) has none there, and its records of models made before go with the project.

    The models are taken out once more after the project: a job still running may import between the two, and
    once the records are gone the job takes out what it imports itself (``IfcGraphService._gone``,
    ``merging._prepare``). A model already gone is nothing to delete. Then the stored files the project owned, its
    models' geometry and its repository go, so that deleting it frees the disk too."""
    graph: Graph | None = state.graph if state.settings.uses_graph else None
    storage: LocalStorage = state.storage
    keys = await projects.storage_keys(project_id)
    model_ids = await projects.model_ids(project_id)
    if graph is not None:
        for model_id in model_ids:
            await delete_model(graph, model_id)
    postgres = getattr(state, "postgres", None)
    if postgres is not None:  # what was taken out of its files in tier 2 has its files beside the geometry
        extracted = await extracts.of_project(postgres, project_id)
    else:
        extracted = []

    async def afterwards(deleted: bool) -> None:
        if graph is not None:
            for model_id in model_ids:
                await delete_model(graph, model_id)
        for model_id in (*model_ids, *extracted):
            with contextlib.suppress(OSError):
                delete_geometry(storage, model_id)
        for key in keys:
            try:
                storage.delete(key)
            except (ValueError, OSError) as exc:
                # A key the storage refuses was never one it wrote, and a file a worker holds open (Windows) stays.
                # The project is gone by now, so the others still go, and the log names what stays.
                log.warning("project_file_left", project_id=project_id, storage_key=key, error_type=type(exc).__name__)
        if deleted and is_uuid(project_id) and not remove_repository(storage.root / "git", project_id):
            log.warning("project_repo_left", project_id=project_id)

    return afterwards
