# This file was generated with the assistance of an AI coding tool.
"""The Documents area in PostgreSQL (ADR 0029): documents with their versions, publications, and the upload and
selection sessions.

The same protocols as the graph's repositories (``dataregium.store.cde``), over the tables of
``dataregium/postgres/migrations/0003_documents.sql``, with the same rules and answers. Every read for a member joins
``memberships`` on the user's id, as the graph's statements start at the user and follow ``MEMBER_OF``; a document
in a project the caller is not a member of does not exist. Every statement is one string literal with numbered
parameters; text is ordered by code point (``COLLATE "C"``), as the graphs order it.

A version's checks are the jobs area's: ``validation`` reads them through the views ``version_validations`` and
``version_graph_checks``, empty until that area's migration defines them. ``publish`` records its audit event in
the logbook's table, in the transaction that stores the publication, as the graph does.

``document_store``, ``upload_session_store`` and ``selection_session_store`` choose between the two: PostgreSQL when
``DATAREGIUM_STORE_URL`` names it, the graph otherwise.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import HTTPException

from dataregium import audit
from dataregium.documents import open_latest, revisions
from dataregium.ids import hash_secret, new_id, new_secret
from dataregium.store.documents.sessions import (
    STATE_NEW,
    SelectionSession,
    SelectionSessionRepository,
    UploadSession,
    UploadSessionRepository,
)
from dataregium.store.documents.versions import (
    DocumentRepository,
    VersionRecord,
    _change,
    _change_set,
    _validation,
    latest_moved,
)
from dataregium.store.jobs.conversions import STATE_DONE
from dataregium.store.logbook.postgres import add_in
from dataregium.timeutil import later_iso, now_iso

if TYPE_CHECKING:
    from dataregium.documents.schemas import DocumentMetadataEntry
    from dataregium.documents.validation import Validation
    from dataregium.graph.graph import Graph
    from dataregium.postgres.database import Postgres, Tx
    from dataregium.settings import Settings
    from dataregium.store.cde import CommitHook, DocumentStore, SelectionSessionStore, UploadSessionStore

MAX_TOKEN_LENGTH = 128  # longer is no token the server gave


def _record(row: dict[str, Any]) -> VersionRecord:
    return VersionRecord(
        document_id=row["document_id"],
        project_id=row["project_id"],
        project_name=row["project_name"],
        version_id=row["id"],
        version_index=int(row["version_index"]),
        version_number=row["version_number"],
        creation_date=row["creation_date"],
        title=row["title"],
        file_name=row["file_name"],
        size_in_bytes=int(row["size_in_bytes"]),
        sha256=row["sha256"],
        storage_key=row["storage_key"],
        author=row["author"],
        metadata=list(row["metadata"] or []),
        max_step_id=None if row.get("max_step_id") is None else int(row["max_step_id"]),
        commit=row.get("commit"),
    )


# -- documents and their versions --------------------------------------------------------------------------------

LATEST = """
SELECT d.document_id, p.project_id, p.name AS project_name, d.max_step_id, v.commit, v.id, v.version_index, v.version_number,
       v.creation_date, v.title, v.file_name, v.size_in_bytes, v.sha256, v.storage_key, v.author, v.metadata
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
JOIN projects p ON p.project_id = d.project_id
JOIN document_versions v ON v.document_id = d.document_id AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
WHERE d.document_id = $2
ORDER BY v.version_index DESC
LIMIT 1
"""
VERSION = """
SELECT d.document_id, p.project_id, p.name AS project_name, d.max_step_id, v.commit, v.id, v.version_index, v.version_number,
       v.creation_date, v.title, v.file_name, v.size_in_bytes, v.sha256, v.storage_key, v.author, v.metadata
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
JOIN projects p ON p.project_id = d.project_id
JOIN document_versions v ON v.document_id = d.document_id AND v.version_index = $3 AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
WHERE d.document_id = $2
"""
VERSIONS = """
SELECT d.document_id, p.project_id, p.name AS project_name, d.max_step_id, v.commit, v.id, v.version_index, v.version_number,
       v.creation_date, v.title, v.file_name, v.size_in_bytes, v.sha256, v.storage_key, v.author, v.metadata
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
JOIN projects p ON p.project_id = d.project_id
JOIN document_versions v ON v.document_id = d.document_id AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
WHERE d.document_id = $2
ORDER BY v.version_index
"""
LATEST_MANY = """
SELECT h.* FROM (
    SELECT DISTINCT ON (d.document_id)
           d.document_id, p.project_id, p.name AS project_name, d.max_step_id, v.commit, v.id, v.version_index, v.version_number,
           v.creation_date, v.title, v.file_name, v.size_in_bytes, v.sha256, v.storage_key, v.author, v.metadata
    FROM documents d
    JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
    JOIN projects p ON p.project_id = d.project_id
    JOIN document_versions v ON v.document_id = d.document_id AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
    WHERE d.document_id = ANY($2::text[])
    ORDER BY d.document_id, v.version_index DESC
) h
ORDER BY h.document_id COLLATE "C"
"""
LATEST_IN_PROJECTS = """
SELECT h.* FROM (
    SELECT DISTINCT ON (d.document_id)
           d.document_id, p.project_id, p.name AS project_name, d.max_step_id, v.commit, v.id, v.version_index, v.version_number,
           v.creation_date, v.title, v.file_name, v.size_in_bytes, v.sha256, v.storage_key, v.author, v.metadata
    FROM documents d
    JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
    JOIN projects p ON p.project_id = d.project_id
    JOIN document_versions v ON v.document_id = d.document_id AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
    ORDER BY d.document_id, v.version_index DESC
) h
ORDER BY h.project_name COLLATE "C", h.project_id COLLATE "C", h.title COLLATE "C", h.document_id COLLATE "C"
"""
VALIDATION = """
SELECT r.state, r.issue_count, r.error_count, r.truncated, r.checked_at, r.ruleset, r.checks,
       (SELECT f.fields ->> 'error' FROM validations f
        WHERE f.version_id = v.id AND f.created_at = r.created_at AND f.state = 'failed' LIMIT 1) AS error,
       CASE WHEN $4::boolean THEN r.report END AS report, CASE WHEN $4::boolean THEN r.rooms END AS rooms,
       g.graph_issue_count, g.graph_error_count, g.graph_ruleset,
       CASE WHEN $4::boolean THEN g.graph_report END AS graph_report
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
JOIN document_versions v ON v.document_id = d.document_id AND v.version_index = $3 AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
JOIN LATERAL (
    SELECT c.state, c.issue_count, c.error_count, c.truncated, c.checked_at, c.ruleset, c.checks, c.report, c.rooms,
           c.created_at
    FROM version_validations c WHERE c.version_id = v.id
    ORDER BY c.created_at DESC LIMIT 1
) r ON true
LEFT JOIN LATERAL (
    SELECT c.graph_issue_count, c.graph_error_count, c.graph_ruleset, c.graph_report
    FROM version_graph_checks c
    WHERE c.project_id = d.project_id AND c.document_id = d.document_id AND c.version_index = v.version_index
      AND c.graph_checked_at IS NOT NULL
    ORDER BY c.created_at DESC LIMIT 1
) g ON true
WHERE d.document_id = $2
"""
#: A new document is a container of the uploader's team when the uploader is in exactly one (ADR 0035, F235 a).
DOCUMENT_INSERT = """
INSERT INTO documents (document_id, project_id, title, created_at, latest_index, team_id)
SELECT $1, p.project_id, $3, $4, 1, (
    SELECT min(t.id) FROM teams t JOIN users u ON u.username = $5
    WHERE t.project_id = p.project_id
      AND (t.responsible_user_id = u.id
           OR EXISTS (SELECT 1 FROM team_members tm WHERE tm.team_id = t.id AND tm.user_id = u.id))
    HAVING count(*) = 1
)
FROM projects p WHERE p.project_id = $2
RETURNING latest_index AS index
"""
DOCUMENT_NEXT = """
UPDATE documents d SET latest_index = d.latest_index + 1, title = $3
WHERE d.project_id = $1 AND d.document_id = $2
RETURNING d.latest_index AS index
"""
#: The next index only while the latest is still $4; the row's lock makes a second upload on the same base wait and
#: then find the latest moved.
DOCUMENT_NEXT_ON = """
UPDATE documents d SET latest_index = d.latest_index + 1, title = $3
WHERE d.project_id = $1 AND d.document_id = $2 AND d.latest_index = $4
RETURNING d.latest_index AS index
"""
#: Whether a member is inside a document's container (ADR 0035, K14): its team or a manager, or anyone without one.
MAY_CHANGE = """
SELECT container_insider(d.team_id, m.role, m.user_id) AS inside
FROM documents d JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
WHERE d.document_id = $2
"""
LOCK_OF_ANOTHER = """
SELECT k.username, k.expires_at
FROM container_locks k JOIN memberships m ON m.project_id = k.project_id AND m.user_id = $1
WHERE k.document_id = $2 AND k.user_id <> $1 AND k.expires_at > $3
"""
DOCUMENT_PROJECT = "SELECT project_id FROM documents WHERE document_id = $1"
DOCUMENT_LATEST = "SELECT latest_index AS index FROM documents WHERE project_id = $1 AND document_id = $2"
#: The project's lock while its main moves (ADR 0030): a transaction-scoped advisory lock on a number from its id.
PROJECT_LOCK = "SELECT pg_advisory_xact_lock(hashtextextended($1, 30))"
PROJECT_HEAD = "SELECT head FROM project_repos WHERE project_id = $1"
PROJECT_HEAD_SET = """
INSERT INTO project_repos (project_id, head, created_at) VALUES ($1, $2, $3)
ON CONFLICT (project_id) DO UPDATE SET head = EXCLUDED.head
"""
#: The highest STEP id the document has had, raised and never lowered (UL-48); GREATEST passes NULL over, so that a
#: version without a value returns the document's as it stands.
DOCUMENT_MAX_STEP_ID = """
UPDATE documents SET max_step_id = GREATEST(max_step_id, $3::bigint)
WHERE project_id = $1 AND document_id = $2
RETURNING max_step_id
"""
VERSION_INSERT = """
WITH made AS (
    INSERT INTO document_versions AS v (
        id, document_id, version_index, version_number, creation_date, title, file_name, size_in_bytes, sha256,
        storage_key, author, uploaded_by, metadata, parent_version_index, approved_by, change_set_id, change_set,
        commit
    )
    SELECT $3, d.document_id, $5::integer, $6, $7, $8, $9, $10::bigint, $11, $12, u.username, u.id, $13::jsonb,
           $14::integer, $15, $16, $17, $18
    FROM documents d JOIN users u ON u.username = $4
    WHERE d.project_id = $1 AND d.document_id = $2
    RETURNING v.*
)
SELECT made.document_id, p.project_id, p.name AS project_name, made.id, made.version_index, made.version_number,
       made.creation_date, made.title, made.file_name, made.size_in_bytes, made.sha256, made.storage_key,
       made.author, made.metadata, made.commit
FROM made JOIN projects p ON p.project_id = $1
"""
VERSIONS_SINCE = """
SELECT v.version_index, v.author, v.approved_by, v.change_set_id, v.change_set
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
JOIN document_versions v ON v.document_id = d.document_id AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
WHERE d.document_id = $2 AND v.version_index > $3 AND v.version_index <= $4
ORDER BY v.version_index
"""
CHANGE_SET = """
SELECT v.change_set, v.change_set_id, v.parent_version_index AS parent, v.approved_by, v.author
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
JOIN document_versions v ON v.document_id = d.document_id AND v.version_index = $3 AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
WHERE d.document_id = $2
"""
PUBLICATION = """
SELECT pub.id, pub.storage_key, pub.file_name, pub.size_in_bytes, pub.sha256, pub.published_at, pub.published_by,
       pub.decision_case, pub.decision_date
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
JOIN document_versions v ON v.document_id = d.document_id AND v.version_index = $3 AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
JOIN publications pub ON pub.version_id = v.id
WHERE d.document_id = $2
"""
PUBLISH = """
INSERT INTO publications (
    id, version_id, storage_key, file_name, size_in_bytes, sha256, published_at, published_by, decision_case,
    decision_date
)
SELECT $4, v.id, $5, $6, $7::bigint, $8, $9, $10, $11, $12
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
JOIN document_versions v ON v.document_id = d.document_id AND v.version_index = $3 AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
WHERE d.document_id = $2
ON CONFLICT (version_id) DO NOTHING
RETURNING version_id
"""
# What the server's own jobs read of a project, by the project they were started in, not for a member.
HEAD = """
SELECT d.document_id, p.project_id, p.name AS project_name, d.max_step_id, v.commit, v.id, v.version_index, v.version_number,
       v.creation_date, v.title, v.file_name, v.size_in_bytes, v.sha256, v.storage_key, v.author, v.metadata
FROM documents d
JOIN projects p ON p.project_id = d.project_id
JOIN document_versions v ON v.document_id = d.document_id
WHERE d.project_id = $1 AND d.document_id = $2
ORDER BY v.version_index DESC
LIMIT 1
"""
VERSION_FILE = """
SELECT v.storage_key, v.file_name, v.commit, r.report, r.checks
FROM documents d
JOIN document_versions v ON v.document_id = d.document_id AND v.version_index = $3
LEFT JOIN LATERAL (
    SELECT c.report, c.checks FROM version_validations c
    WHERE c.version_id = v.id AND c.state = $4
    ORDER BY c.created_at COLLATE "C" DESC LIMIT 1
) r ON true
WHERE d.project_id = $1 AND d.document_id = $2
"""
#: The versions whose files the cleaner's round may take out of the storage (F94 c, ADR 0030): with a commit, not
#: the latest of their document, and not published; the oldest first.
PRUNABLE = """
SELECT d.project_id, v.document_id, v.file_name, v.storage_key, v.commit
FROM document_versions v JOIN documents d ON d.document_id = v.document_id
WHERE v.commit IS NOT NULL
  AND v.version_index < (SELECT max(o.version_index) FROM document_versions o WHERE o.document_id = v.document_id)
  AND NOT EXISTS (SELECT 1 FROM publications p WHERE p.version_id = v.id)
  AND NOT EXISTS (SELECT 1 FROM open_files o WHERE o.version_id = v.id)
ORDER BY v.creation_date COLLATE "C", v.id COLLATE "C"
OFFSET $1 LIMIT $2
"""


async def prunable_versions(postgres: Postgres, offset: int, limit: int) -> list[dict[str, Any]]:
    """A page of the versions whose files the round may take away (``PRUNABLE``)."""
    return await postgres.run(PRUNABLE, offset, limit)


OLDER_CONTENTS = """
SELECT DISTINCT v.sha256, v.file_name
FROM document_versions v JOIN documents d ON d.document_id = v.document_id
WHERE d.project_id = $1 AND d.document_id = $2 AND v.version_index < $3
  AND v.sha256 NOT IN (SELECT n.sha256 FROM document_versions n WHERE n.document_id = $2 AND n.version_index = $3)
"""


async def older_contents(
    postgres: Postgres, project_id: str, document_id: str, version_index: int
) -> list[dict[str, Any]]:
    """The sum and file name of every version before this one whose content it does not have itself."""
    return await postgres.run(OLDER_CONTENTS, project_id, document_id, version_index)


PROJECT_HEADS = """
SELECT h.* FROM (
    SELECT DISTINCT ON (d.document_id)
           d.document_id, p.project_id, p.name AS project_name, d.max_step_id, v.commit, v.id, v.version_index, v.version_number,
           v.creation_date, v.title, v.file_name, v.size_in_bytes, v.sha256, v.storage_key, v.author, v.metadata
    FROM documents d
    JOIN projects p ON p.project_id = d.project_id
    JOIN document_versions v ON v.document_id = d.document_id
    WHERE d.project_id = $1
    ORDER BY d.document_id, v.version_index DESC
) h
WHERE EXISTS (
    SELECT 1 FROM unnest($2::text[]) s (suffix) WHERE right(lower(h.file_name), length(s.suffix)) = s.suffix
)
ORDER BY h.document_id COLLATE "C"
LIMIT $3
"""
MEMBER_HEADS = """
SELECT h.* FROM (
    SELECT DISTINCT ON (d.document_id)
           d.document_id, p.project_id, p.name AS project_name, d.max_step_id, v.commit, v.id, v.version_index, v.version_number,
           v.creation_date, v.title, v.file_name, v.size_in_bytes, v.sha256, v.storage_key, v.author, v.metadata
    FROM documents d
    JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
    JOIN projects p ON p.project_id = d.project_id
    JOIN document_versions v ON v.document_id = d.document_id AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
    WHERE d.project_id = ANY($2::text[])
    ORDER BY d.document_id, v.version_index DESC
) h
WHERE EXISTS (
    SELECT 1 FROM unnest($3::text[]) s (suffix) WHERE right(lower(h.file_name), length(s.suffix)) = s.suffix
)
ORDER BY h.project_name COLLATE "C", h.project_id COLLATE "C", h.title COLLATE "C", h.document_id COLLATE "C"
LIMIT $4
"""


class PostgresDocumentRepository:
    def __init__(self, postgres: Postgres) -> None:
        self.postgres = postgres

    async def latest(self, *, user_id: str, document_id: str) -> VersionRecord | None:
        row = await self.postgres.one(LATEST, user_id, document_id)
        return _record(row) if row else None

    async def version(self, *, user_id: str, document_id: str, version_index: int) -> VersionRecord | None:
        row = await self.postgres.one(VERSION, user_id, document_id, version_index)
        return _record(row) if row else None

    async def versions(self, *, user_id: str, document_id: str) -> list[VersionRecord]:
        return [_record(row) for row in await self.postgres.run(VERSIONS, user_id, document_id)]

    async def latest_many(self, *, user_id: str, document_ids: list[str]) -> list[VersionRecord]:
        """The latest version of each listed document the user may see, in document id order."""
        return [_record(row) for row in await self.postgres.run(LATEST_MANY, user_id, list(document_ids))]

    async def latest_in_projects(self, *, user_id: str) -> list[VersionRecord]:
        """The latest version of every document in the user's projects (the selection page)."""
        return [_record(row) for row in await self.postgres.run(LATEST_IN_PROJECTS, user_id)]

    async def validation(
        self, *, user_id: str, document_id: str, version_index: int, with_issues: bool = False
    ) -> Validation | None:
        """The latest check of a version, with what the graph of its converted model showed (the jobs area's views
        ``version_validations`` and ``version_graph_checks``)."""
        row = await self.postgres.one(VALIDATION, user_id, document_id, version_index, with_issues)
        return _validation(row) if row else None

    async def create_version(
        self,
        *,
        project_id: str,
        document_id: str | None,
        title: str,
        version_number: str,
        file_name: str,
        size_in_bytes: int,
        sha256: str,
        storage_key: str,
        author: str,
        metadata: list[DocumentMetadataEntry],
        requested_document_id: str | None = None,
        parent_version_index: int | None = None,
        approved_by: str | None = None,
        change_set_id: str | None = None,
        change_set: str | None = None,
        on_latest: int | None = None,
        max_step_id: int | None = None,
        commit: CommitHook | None = None,
    ) -> VersionRecord:
        """A new document (``document_id`` None) or a new version of an existing one, in one transaction: the
        document's row is locked while its next index is taken, and with ``on_latest`` only while its latest version
        is still that one (412 otherwise). With ``commit`` (ADR 0030) the project's lock is taken first, the
        commit is made on the project's head, and the version's row, the head and main change in the transaction.
        The rest as the graph's ``create_version``."""
        now = now_iso()
        version_id = new_id()
        new_document_id = document_id or requested_document_id or new_id()
        entries = [entry.model_dump() for entry in metadata]
        derived = parent_version_index is not None  # the lineage is kept for a version built on another only

        async def work(tx: Tx) -> dict[str, Any]:
            head = None
            if commit is not None:
                await tx.execute(PROJECT_LOCK, project_id)
                held = await tx.one(PROJECT_HEAD, project_id)
                head = held["head"] if held else None
            if document_id is None:
                taken = await tx.one(DOCUMENT_INSERT, new_document_id, project_id, title, now, author)
            elif on_latest is None:
                taken = await tx.one(DOCUMENT_NEXT, project_id, document_id, title)
            else:
                taken = await tx.one(DOCUMENT_NEXT_ON, project_id, document_id, title, on_latest)
                if taken is None and (now_latest := await tx.one(DOCUMENT_LATEST, project_id, document_id)):
                    raise latest_moved(on_latest, now_latest["index"])
            if taken is None:
                raise HTTPException(404, "Document not found")
            index = int(taken["index"])
            made = None
            if commit is not None:
                made = await commit.make(
                    head=head,
                    document_id=new_document_id,
                    version_index=index,
                    version_number=version_number or str(index),
                    created=now,
                )
            row = await tx.one(
                VERSION_INSERT,
                project_id,
                new_document_id,
                version_id,
                author,
                index,
                version_number or str(index),
                now,
                title,
                file_name,
                size_in_bytes,
                sha256,
                storage_key,
                entries,
                parent_version_index,
                approved_by if derived else None,
                change_set_id if derived else None,
                change_set if derived else None,
                made,
            )
            if row is None:
                raise HTTPException(404, "Project not found")
            raised = await tx.one(DOCUMENT_MAX_STEP_ID, project_id, new_document_id, max_step_id)
            await revisions.attach(tx, new_document_id, version_id, author)  # its container's revision (ADR 0035)
            # opened as the one before where every version is, by the fixed address's decision (F331 b)
            if document_id is not None and (by := await open_latest.follow_document(tx, document_id, version_id)):
                await revisions.journal(tx, new_document_id, by, "made_open", version_index=index)
            if commit is not None and made is not None:
                await tx.execute(PROJECT_HEAD_SET, project_id, made, now)
                await commit.move(new=made, old=head)
            return {**row, "max_step_id": raised["max_step_id"] if raised else None}

        return _record(await self.postgres.write(work))

    async def versions_since(self, *, user_id: str, document_id: str, since: int, until: int) -> list[dict[str, Any]]:
        """The versions after `since` up to `until`, each with its change set unpacked, or none for a whole file."""
        return [_change(row) for row in await self.postgres.run(VERSIONS_SINCE, user_id, document_id, since, until)]

    async def may_change(self, *, user_id: str, document_id: str) -> bool:
        """Whether the user adds versions to the document: inside its container's team, or a manager (K14)."""
        row = await self.postgres.one(MAY_CHANGE, user_id, document_id)
        return bool(row and row["inside"])

    async def lock_of_another(self, *, user_id: str, document_id: str) -> dict[str, Any] | None:
        """The lock someone else holds on the document's container now (F257 a), or None."""
        return await self.postgres.one(LOCK_OF_ANOTHER, user_id, document_id, now_iso())

    async def change_set(self, *, user_id: str, document_id: str, version_index: int) -> dict[str, Any] | None:
        """The change set a version was approved from (ADR 0021), unpacked; None when it has none."""
        row = await self.postgres.one(CHANGE_SET, user_id, document_id, version_index)
        return _change_set(row, document_id) if row else None

    async def publication(self, *, user_id: str, document_id: str, version_index: int) -> dict[str, Any] | None:
        """The publication of a version (F9 a), or None while it is not published."""
        return await self.postgres.one(PUBLICATION, user_id, document_id, version_index)

    async def publish(
        self,
        *,
        user_id: str,
        document_id: str,
        version_index: int,
        publication: dict[str, Any],
        audit_event: dict[str, Any],
        tags: list[revisions.Tagging] | None = None,
    ) -> bool:
        """Mark a version published with its stored archive, as the graph's ``publish``, and the audit event with it
        in the same transaction; False when it already was, also when two publish at once. Its container's latest
        revision moves to published with it (ADR 0035); the tags to set then are added to ``tags``."""

        async def work(tx: Tx) -> bool:
            row = await tx.one(
                PUBLISH,
                user_id,
                document_id,
                version_index,
                publication["id"],
                publication["storage_key"],
                publication["file_name"],
                publication["size_in_bytes"],
                publication["sha256"],
                publication["published_at"],
                publication["published_by"],
                publication.get("decision_case"),
                publication.get("decision_date"),
            )
            if row is None:
                return False
            await add_in(tx, audit.event(**audit_event))
            project = await tx.one(DOCUMENT_PROJECT, document_id)
            if project is not None:
                made = await revisions.published(
                    tx,
                    project_id=project["project_id"],
                    document_id=document_id,
                    version_index=version_index,
                    username=publication["published_by"],
                    git_on=tags is not None,
                )
                if tags is not None:
                    tags.extend(made)
            return True

        return await self.postgres.write(work)

    # -- what the server's own jobs read of a project, not for a member ---------------------------------------

    async def head(self, *, project_id: str, document_id: str) -> VersionRecord | None:
        """The latest version of a document of the project, as the graph's ``head``."""
        row = await self.postgres.one(HEAD, project_id, document_id)
        return _record(row) if row else None

    async def version_file(self, *, project_id: str, document_id: str, version_index: int) -> dict[str, Any] | None:
        """A version's file with the report and checks of its newest finished check, as the graph's
        ``version_file``, and its commit (ADR 0030); the checks are the jobs area's, read through the view
        ``version_validations``."""
        return await self.postgres.one(VERSION_FILE, project_id, document_id, version_index, STATE_DONE)

    async def project_heads(self, *, project_id: str, suffixes: list[str], limit: int) -> list[VersionRecord]:
        """The latest version of each document of the project with one of the suffixes, as the graph's."""
        return [_record(row) for row in await self.postgres.run(PROJECT_HEADS, project_id, list(suffixes), limit)]

    async def member_heads(
        self, *, user_id: str, project_ids: list[str], suffixes: list[str], limit: int
    ) -> list[VersionRecord]:
        """The latest version of each document of the user's listed projects with one of the suffixes, as the
        graph's ``member_heads``."""
        rows = await self.postgres.run(MEMBER_HEADS, user_id, list(project_ids), list(suffixes), limit)
        return [_record(row) for row in rows]

    async def counts_per_project(self) -> dict[str, int]:
        """The documents of each project, for the administrators."""
        rows = await self.postgres.run("SELECT project_id, count(*) AS n FROM documents GROUP BY project_id")
        return {row["project_id"]: int(row["n"]) for row in rows}


# -- the upload and selection sessions ---------------------------------------------------------------------------

UPLOAD_INSERT = """
INSERT INTO upload_sessions (
    id, token_hash, user_id, username, callback_url, callback_expires_at, created_at, expires_at, server_context,
    project_id, state, files
)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, NULL, $10, $11::jsonb)
"""
UPLOAD_BY_HASH = """
SELECT s.id, s.user_id, s.username, s.callback_url, s.callback_expires_at, s.expires_at, s.server_context,
       s.project_id, s.state, s.files
FROM upload_sessions s WHERE s.token_hash = $1 AND s.expires_at > $2
"""
UPLOAD_BY_ID = """
SELECT s.id, s.user_id, s.username, s.callback_url, s.callback_expires_at, s.expires_at, s.server_context,
       s.project_id, s.state, s.files
FROM upload_sessions s WHERE s.id = $1 AND s.expires_at > $2
"""
UPLOAD_UPDATE = """
UPDATE upload_sessions s
SET state = coalesce($2::text, s.state), project_id = coalesce($3::text, s.project_id),
    files = coalesce($4::jsonb, s.files), expires_at = CASE WHEN $5::boolean THEN $6::text ELSE s.expires_at END
WHERE s.id = $1
"""
PARTS_INSERT = """
INSERT INTO upload_parts (id, session_id, file_index, part_index, range_start, range_end, received, expires_at)
SELECT r.id, s.id, $2::integer, r.part_index, r.range_start, r.range_end, false, $3
FROM upload_sessions s,
     unnest($4::text[], $5::integer[], $6::bigint[], $7::bigint[]) AS r (id, part_index, range_start, range_end)
WHERE s.id = $1
"""
PART = """
SELECT p.id, p.file_index, p.part_index, p.range_start, p.range_end, p.received, p.storage_key, p.size, p.expires_at,
       s.user_id, s.id AS session_id
FROM upload_parts p JOIN upload_sessions s ON s.id = p.session_id
WHERE p.id = $1 AND p.expires_at > $2
"""
PART_RECEIVED = "UPDATE upload_parts SET received = true, storage_key = $2, size = $3 WHERE id = $1"
PARTS = """
SELECT p.id, p.file_index, p.part_index, p.range_start, p.range_end, p.received, p.storage_key, p.size, p.expires_at
FROM upload_parts p WHERE p.session_id = $1 AND p.file_index = $2
ORDER BY p.part_index
"""
PARTS_DELETE = "DELETE FROM upload_parts WHERE session_id = $1 AND file_index = $2 RETURNING storage_key"


def _upload(row: dict[str, Any]) -> UploadSession:
    return UploadSession(
        id=row["id"],
        user_id=row["user_id"],
        username=row["username"],
        callback_url=row["callback_url"],
        callback_expires_at=row["callback_expires_at"],
        expires_at=row["expires_at"],
        server_context=row["server_context"],
        project_id=row["project_id"],
        state=row["state"],
        files=list(row["files"] or []),
    )


class PostgresUploadSessionRepository:
    def __init__(self, postgres: Postgres, *, ui_ttl_seconds: int, upload_ttl_seconds: int) -> None:
        self.postgres = postgres
        self.ui_ttl_seconds = ui_ttl_seconds
        self.upload_ttl_seconds = upload_ttl_seconds

    async def create(
        self,
        *,
        user_id: str,
        username: str,
        callback_url: str,
        callback_expires_in: int,
        server_context: str | None,
        files: list[dict[str, Any]],
    ) -> tuple[str, str]:
        """Returns ``(session id, UI token)``; only the token's hash is stored."""
        token = new_secret()
        session_id = new_id()
        await self.postgres.execute(
            UPLOAD_INSERT,
            session_id,
            hash_secret(token),
            user_id,
            username,
            callback_url,
            later_iso(callback_expires_in),
            now_iso(),
            later_iso(self.ui_ttl_seconds),
            server_context,
            STATE_NEW,
            files,
        )
        return session_id, token

    async def by_token(self, token: str) -> UploadSession | None:
        if not token or len(token) > MAX_TOKEN_LENGTH:
            return None
        row = await self.postgres.one(UPLOAD_BY_HASH, hash_secret(token), now_iso())
        return _upload(row) if row else None

    async def by_id(self, session_id: str) -> UploadSession | None:
        row = await self.postgres.one(UPLOAD_BY_ID, session_id, now_iso())
        return _upload(row) if row else None

    async def update(
        self,
        session_id: str,
        *,
        state: str | None = None,
        project_id: str | None = None,
        files: list[dict[str, Any]] | None = None,
        extend: bool = False,
    ) -> None:
        await self.postgres.execute(
            UPLOAD_UPDATE, session_id, state, project_id, files, extend, later_iso(self.upload_ttl_seconds)
        )

    # -- parts ---------------------------------------------------------------------------------

    async def create_parts(self, session_id: str, file_index: int, ranges: list[tuple[int, int]]) -> list[str]:
        """One part per range for the file, as the graph's ``create_parts``. Returns the part ids in range order."""
        ids = [new_id() for _ in ranges]
        await self.postgres.execute(
            PARTS_INSERT,
            session_id,
            file_index,
            later_iso(self.upload_ttl_seconds),
            ids,
            list(range(len(ranges))),
            [start for start, _ in ranges],
            [end for _, end in ranges],
        )
        return ids

    async def part(self, part_id: str) -> dict[str, Any] | None:
        """The part with its session's user and id, or None when unknown or expired."""
        return await self.postgres.one(PART, part_id, now_iso())

    async def mark_received(self, part_id: str, storage_key: str, size: int) -> None:
        await self.postgres.execute(PART_RECEIVED, part_id, storage_key, size)

    async def parts(self, session_id: str, file_index: int) -> list[dict[str, Any]]:
        return await self.postgres.run(PARTS, session_id, file_index)

    async def delete_parts(self, session_id: str, file_index: int) -> list[str]:
        """Delete the file's parts; returns the storage keys of parts that were received."""
        rows = await self.postgres.run(PARTS_DELETE, session_id, file_index)
        return [row["storage_key"] for row in rows if row["storage_key"]]


SELECTION_INSERT = """
INSERT INTO selection_sessions (
    id, token_hash, user_id, callback_url, callback_expires_at, created_at, expires_at, server_context, extensions,
    state
)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9::text[], $10)
"""
SELECTION_BY_HASH = """
SELECT s.id, s.user_id, s.callback_url, s.callback_expires_at, s.expires_at, s.server_context, s.extensions, s.state,
       s.selected
FROM selection_sessions s WHERE s.token_hash = $1 AND s.expires_at > $2
"""
SELECTION_BY_ID = """
SELECT s.id, s.user_id, s.callback_url, s.callback_expires_at, s.expires_at, s.server_context, s.extensions, s.state,
       s.selected
FROM selection_sessions s WHERE s.id = $1 AND s.expires_at > $2
"""
SELECTION_FINISH = "UPDATE selection_sessions SET state = $2, selected = $3::text[] WHERE id = $1"


def _selection(row: dict[str, Any]) -> SelectionSession:
    return SelectionSession(
        id=row["id"],
        user_id=row["user_id"],
        callback_url=row["callback_url"],
        callback_expires_at=row["callback_expires_at"],
        expires_at=row["expires_at"],
        server_context=row["server_context"],
        extensions=list(row["extensions"] or []),
        state=row["state"],
        selected=list(row["selected"] or []),
    )


class PostgresSelectionSessionRepository:
    def __init__(self, postgres: Postgres, *, ui_ttl_seconds: int) -> None:
        self.postgres = postgres
        self.ui_ttl_seconds = ui_ttl_seconds

    async def create(
        self,
        *,
        user_id: str,
        callback_url: str,
        callback_expires_in: int,
        server_context: str | None,
        extensions: list[str],
    ) -> tuple[str, str]:
        token = new_secret()
        session_id = new_id()
        await self.postgres.execute(
            SELECTION_INSERT,
            session_id,
            hash_secret(token),
            user_id,
            callback_url,
            later_iso(callback_expires_in),
            now_iso(),
            later_iso(self.ui_ttl_seconds),
            server_context,
            list(extensions),
            STATE_NEW,
        )
        return session_id, token

    async def by_token(self, token: str) -> SelectionSession | None:
        if not token or len(token) > MAX_TOKEN_LENGTH:
            return None
        row = await self.postgres.one(SELECTION_BY_HASH, hash_secret(token), now_iso())
        return _selection(row) if row else None

    async def by_id(self, session_id: str) -> SelectionSession | None:
        row = await self.postgres.one(SELECTION_BY_ID, session_id, now_iso())
        return _selection(row) if row else None

    async def finish(self, session_id: str, *, state: str, selected: list[str]) -> None:
        await self.postgres.execute(SELECTION_FINISH, session_id, state, list(selected))


# -- where the documents are -------------------------------------------------------------------------------------


def document_store(graph: Graph, postgres: Postgres | None) -> DocumentStore:
    return PostgresDocumentRepository(postgres) if postgres is not None else DocumentRepository(graph)


def upload_session_store(graph: Graph, postgres: Postgres | None, settings: Settings) -> UploadSessionStore:
    ui, upload = settings.documents_session_ttl_seconds, settings.upload_session_ttl_seconds
    if postgres is not None:
        return PostgresUploadSessionRepository(postgres, ui_ttl_seconds=ui, upload_ttl_seconds=upload)
    return UploadSessionRepository(graph, ui_ttl_seconds=ui, upload_ttl_seconds=upload)


def selection_session_store(graph: Graph, postgres: Postgres | None, settings: Settings) -> SelectionSessionStore:
    if postgres is not None:
        return PostgresSelectionSessionRepository(postgres, ui_ttl_seconds=settings.documents_session_ttl_seconds)
    return SelectionSessionRepository(graph, ui_ttl_seconds=settings.documents_session_ttl_seconds)
