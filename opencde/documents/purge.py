# This file was generated with the assistance of an AI coding tool.
"""A document in the trash removed for good, by an administrator (F312 a, ADR 0045): its rows and what hangs on them,
its files, its models, the jobs that name it, and its part of the project's repository (``repos/forget.py``). Copies
already taken, such as backups and clones, are beyond the server's reach.
"""

from __future__ import annotations

import asyncio
import contextlib
from typing import Any

from ifc_db.importer import delete_model

from opencde.logging import get_logger
from opencde.postgres.database import Postgres, Tx
from opencde.repos.forget import forget, settle, waits
from opencde.repos.git import Git, GitError
from opencde.storage import LocalStorage, delete_geometry
from opencde.store.documents.postgres import PROJECT_HEAD, PROJECT_LOCK
from opencde.store.jobs import extracts

log = get_logger(__name__)

HELD = """
SELECT d.document_id, d.title, v.file_name, v.sha256, d.latest_index AS versions, d.trashed_at, d.trashed_by
FROM document_rows d
LEFT JOIN document_versions v ON v.document_id = d.document_id AND v.version_index = d.latest_index
WHERE d.project_id = $1 AND d.document_id = $2 AND d.trashed_at IS NOT NULL
FOR UPDATE OF d
"""
#: Work under way in the project may still read the document or build on a commit of the old history.
BUSY = """
SELECT EXISTS (SELECT 1 FROM conversions WHERE project_id = $1 AND state IN ('queued', 'running'))
    OR EXISTS (SELECT 1 FROM validations WHERE project_id = $1 AND state IN ('queued', 'running'))
    OR EXISTS (SELECT 1 FROM proposals WHERE project_id = $1 AND state IN ('queued', 'running'))
    OR EXISTS (SELECT 1 FROM merges WHERE project_id = $1 AND state IN ('queued', 'running'))
    OR EXISTS (SELECT 1 FROM clashes WHERE project_id = $1 AND state IN ('queued', 'running'))
    OR EXISTS (SELECT 1 FROM ifc_runs WHERE project_id = $1 AND state IN ('queued', 'running')) AS busy
"""
FILES = "SELECT DISTINCT storage_key FROM project_files WHERE project_id = $1 AND storage_key IS NOT NULL"
MODELS = "SELECT id FROM conversions WHERE project_id = $1 AND document_id = $2"
JOBS = (
    "DELETE FROM conversions WHERE project_id = $1 AND document_id = $2",
    "DELETE FROM proposals WHERE project_id = $1 AND base_document_id = $2",
    "DELETE FROM clashes WHERE project_id = $1 AND strpos(request, $2) > 0",
    "DELETE FROM merges WHERE project_id = $1 AND strpos(request, $2) > 0",
)
#: What was read out of the project's files is kept by content, and made anew when it is asked for.
KEPT = ("DELETE FROM model_extracts WHERE project_id = $1", "DELETE FROM check_results WHERE project_id = $1")
GONE = "DELETE FROM document_rows WHERE project_id = $1 AND document_id = $2"
COMMITS = (
    "UPDATE document_versions v SET commit = m.new FROM unnest($1::text[], $2::text[]) AS m (old, new) "
    "WHERE v.commit = m.old AND v.document_id IN (SELECT document_id FROM document_rows WHERE project_id = $3)",
    "UPDATE container_journal j SET commit = m.new FROM unnest($1::text[], $2::text[]) AS m (old, new) "
    "WHERE j.commit = m.old AND j.document_id IN (SELECT document_id FROM document_rows WHERE project_id = $3)",
    "UPDATE proposals p SET fields = jsonb_set(p.fields, '{commit}', to_jsonb(m.new)) "
    "FROM unnest($1::text[], $2::text[]) AS m (old, new) WHERE p.fields ->> 'commit' = m.old AND p.project_id = $3",
    "UPDATE project_repos r SET head = m.new FROM unnest($1::text[], $2::text[]) AS m (old, new) "
    "WHERE r.head = m.old AND r.project_id = $3",
)


class Busy(ValueError):
    """The project has work under way."""


async def purge(state: Any, project_id: str, document_id: str) -> dict[str, Any] | None:
    """Remove the document for good and return what it was, for the log; None when it is not in the trash."""
    postgres: Postgres = state.postgres
    storage: LocalStorage = state.storage
    git = getattr(state, "git", None)
    repository = git.repository(project_id) if git is not None else None
    if repository is not None and not repository.is_dir():
        repository = None
    models: list[str] = []
    extracted: list[str] = []
    files: set[str] = set()

    async def work(tx: Tx) -> dict[str, Any] | None:
        await tx.execute(PROJECT_LOCK, project_id)
        held = await tx.one(HELD, project_id, document_id)
        if held is None:
            return None
        busy = await tx.one(BUSY, project_id)
        if busy is not None and busy["busy"]:
            raise Busy("The project has work under way; try again in a while")
        before = {row["storage_key"] for row in await tx.run(FILES, project_id)}
        models[:] = [row["id"] for row in await tx.run(MODELS, project_id, document_id)]
        extracted[:] = [row["extract_id"] for row in await tx.run(extracts.OF_PROJECT, project_id)]
        for statement in JOBS:
            await tx.execute(statement, project_id, document_id)
        for statement in KEPT:
            await tx.execute(statement, project_id)
        await tx.execute(GONE, project_id, document_id)
        files.clear()
        files.update(before - {row["storage_key"] for row in await tx.run(FILES, project_id)})
        if repository is not None and git is not None:
            changed = await forget(git, repository, document_id)
            if changed:
                for statement in COMMITS:
                    await tx.execute(statement, list(changed), list(changed.values()), project_id)
        return dict(held)

    held = await postgres.write(work)
    if held is None:
        return None
    if repository is not None and git is not None:
        await settled(postgres, git, project_id)
    graph = state.graph if state.settings.uses_graph else None
    if graph is not None:
        for model_id in models:
            await delete_model(graph, model_id)
    await asyncio.to_thread(_remove, storage, files, [*models, *extracted], project_id)
    return held


async def settled(postgres: Postgres, git: Git, project_id: str) -> None:
    """Finish what a purge began in the project's repository, by the store's word and under the project's lock."""

    async def work(tx: Tx) -> None:
        await tx.execute(PROJECT_LOCK, project_id)
        row = await tx.one(PROJECT_HEAD, project_id)
        await settle(git, git.repository(project_id), row["head"] if row is not None else None)

    await postgres.write(work)


async def settle_all(postgres: Postgres, git: Git) -> None:
    """The cleaner's round: a purge whose process stopped before its repository was done."""
    for project_id in git.projects():
        try:
            if await waits(git, git.repository(project_id)):
                await settled(postgres, git, project_id)
        except GitError as exc:
            log.warning("project_repo_forget_left", project_id=project_id, error=str(exc)[:200])


def _remove(storage: LocalStorage, files: set[str], models: list[str], project_id: str) -> None:
    for model_id in models:
        with contextlib.suppress(OSError):
            delete_geometry(storage, model_id)
    for key in files:
        try:
            storage.delete(key)
        except (ValueError, OSError) as exc:  # the row is gone, so the others still go, and the log names what stays
            log.warning("document_file_left", project_id=project_id, storage_key=key, error_type=type(exc).__name__)
