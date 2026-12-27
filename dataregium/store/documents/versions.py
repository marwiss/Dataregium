# This file was generated with the assistance of an AI coding tool.
"""Documents and their versions.

A ``Document`` belongs to a project and has one or more ``DocumentVersion``
nodes with increasing ``version_index``. The file bytes live in storage under
``documents/<version id>``; the node keeps name, size, SHA-256 and metadata.
Every read starts at the user and walks ``MEMBER_OF`` to the project, so a
document in a project the caller is not a member of does not exist (404).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, HTTPException
from ifc_db.validation import unpack_report

from dataregium import audit
from dataregium.deps import GraphDep, PostgresDep
from dataregium.documents.links import version_links
from dataregium.documents.schemas import DocumentMetadataEntry, DocumentVersion, FileDescription
from dataregium.documents.step import is_step
from dataregium.documents.validation import Validation, with_graph_findings
from dataregium.errors import CODE_VERSION_CONFLICT, ApiError
from dataregium.graph.graph import Graph, Tx
from dataregium.ids import new_id
from dataregium.store.cde import CommitHook, DocumentStore
from dataregium.store.jobs.conversions import STATE_DONE
from dataregium.timeutil import now_iso


@dataclass(frozen=True)
class VersionRecord:
    document_id: str
    project_id: str
    project_name: str
    version_id: str
    version_index: int
    version_number: str
    creation_date: str
    title: str
    file_name: str
    size_in_bytes: int
    sha256: str
    storage_key: str
    author: str
    metadata: list[dict[str, Any]]
    max_step_id: int | None = None  # the highest STEP id the document has had (UL-48), None while unknown
    commit: str | None = None  # the version's commit on its project's main (ADR 0030), None for a file that has none

    @property
    def extension(self) -> str:
        name = self.file_name.lower()
        return name[name.rfind(".") :] if "." in name else ""

    def to_model(self, base: str) -> DocumentVersion:
        return DocumentVersion(
            links=version_links(base, self.document_id, self.version_index),
            version_number=self.version_number,
            version_index=self.version_index,
            creation_date=self.creation_date,
            title=self.title,
            file_description=FileDescription(name=self.file_name, size_in_bytes=self.size_in_bytes),
            document_id=self.document_id,
        )

    def metadata_entries(self) -> list[DocumentMetadataEntry]:
        """The version's metadata, and for an IFC file the highest STEP id its document has had, as it stands now
        (``ifc_max_step_id``, SA-103), so that a client gives no id a version has deleted."""
        entries = [DocumentMetadataEntry.model_validate(entry) for entry in self.metadata]
        if self.max_step_id is not None and is_step(self.file_name):
            entries = [entry for entry in entries if entry.name != MAX_STEP_ID]
            entries.append(
                DocumentMetadataEntry(name=MAX_STEP_ID, value=[str(self.max_step_id)], data_type="integer64")
            )
        if self.commit is not None:
            entries = [entry for entry in entries if entry.name != GIT_COMMIT]
            entries.append(DocumentMetadataEntry(name=GIT_COMMIT, value=[self.commit], data_type="string"))
        return entries


_RETURN = """
RETURN d.document_id AS document_id, p.project_id AS project_id, p.name AS project_name, properties(v) AS version,
       d.max_step_id AS max_step_id
"""
#: The metadata entry with the highest STEP id a document has had (SA-103).
MAX_STEP_ID = "ifc_max_step_id"
#: The metadata entry with a version's commit on its project's main (ADR 0030).
GIT_COMMIT = "git_commit"


class LatestMoved(ApiError):
    """Another version came while this one was being made; what they changed has not been compared."""


def latest_moved(base: int, latest: Any) -> LatestMoved:
    """The 412 of an upload on a base version that is no longer the document's latest."""
    return LatestMoved(
        412,
        f"The upload builds on version {base}, but the document's latest version is {latest}",
        code=CODE_VERSION_CONFLICT,
    )


def _record(row: dict[str, Any]) -> VersionRecord:
    version = row["version"]
    return VersionRecord(
        document_id=row["document_id"],
        project_id=row["project_id"],
        project_name=row["project_name"],
        version_id=version["id"],
        version_index=int(version["version_index"]),
        version_number=version["version_number"],
        creation_date=version["creation_date"],
        title=version["title"],
        file_name=version["file_name"],
        size_in_bytes=int(version["size_in_bytes"]),
        sha256=version["sha256"],
        storage_key=version["storage_key"],
        author=version["author"],
        metadata=json.loads(version.get("metadata") or "[]"),
        max_step_id=None if row.get("max_step_id") is None else int(row["max_step_id"]),
    )


def _validation(row: dict[str, Any]) -> Validation:
    """A version's check as both stores read it: the ``Validation``'s fields, and the graph check's as ``graph_*``."""
    validation = Validation(
        state=str(row["state"]),
        issue_count=None if row["issue_count"] is None else int(row["issue_count"]),
        error_count=None if row["error_count"] is None else int(row["error_count"]),
        truncated=bool(row["truncated"]),
        checked_at=row["checked_at"],
        ruleset=row["ruleset"],
        issues=unpack_report(row["report"]),
        checks=json.loads(row["checks"]) if row["checks"] else [],
        rooms=json.loads(row["rooms"]) if row["rooms"] else None,
        error=row.get("error"),
    )
    return with_graph_findings(
        validation,
        issue_count=row["graph_issue_count"],
        error_count=row["graph_error_count"],
        ruleset=row["graph_ruleset"],
        issues=unpack_report(row["graph_report"]),
    )


def _change(row: dict[str, Any]) -> dict[str, Any]:
    """A version of ``versions_since``: who made it, and its change set unpacked, or none for a whole file."""
    return {
        "version_index": int(row["version_index"]),
        "author": row["author"],
        "approved_by": row["approved_by"],
        "change_set_id": row["change_set_id"],
        "changes": unpack_report(row["change_set"]) if row["change_set"] else None,
    }


def _change_set(row: dict[str, Any], document_id: str) -> dict[str, Any] | None:
    """The change set a version was approved from, unpacked, with the version it was built on; None without one."""
    if not row["change_set"]:
        return None
    return {
        "change_set_id": row["change_set_id"],
        "base": {"document_id": document_id, "version_index": int(row["parent"])},
        "proposed_by": row["author"],
        "approved_by": row["approved_by"],
        "changes": unpack_report(row["change_set"]),
    }


class DocumentRepository:
    def __init__(self, graph: Graph) -> None:
        self.graph = graph

    async def latest(self, *, user_id: str, document_id: str) -> VersionRecord | None:
        row = await self.graph.one(
            """
            MATCH (:User {id: $user_id})-[:MEMBER_OF]->(p:Project)-[:HAS_DOCUMENT]->(d:Document {document_id: $document_id})
                  -[:HAS_VERSION]->(v:DocumentVersion)
            WITH p, d, v ORDER BY v.version_index DESC LIMIT 1
            """
            + _RETURN,
            user_id=user_id,
            document_id=document_id,
        )
        return _record(row) if row else None

    async def version(self, *, user_id: str, document_id: str, version_index: int) -> VersionRecord | None:
        row = await self.graph.one(
            """
            MATCH (:User {id: $user_id})-[:MEMBER_OF]->(p:Project)-[:HAS_DOCUMENT]->(d:Document {document_id: $document_id})
                  -[:HAS_VERSION]->(v:DocumentVersion {version_index: $version_index})
            """
            + _RETURN,
            user_id=user_id,
            document_id=document_id,
            version_index=version_index,
        )
        return _record(row) if row else None

    async def versions(self, *, user_id: str, document_id: str) -> list[VersionRecord]:
        rows = await self.graph.run(
            """
            MATCH (:User {id: $user_id})-[:MEMBER_OF]->(p:Project)-[:HAS_DOCUMENT]->(d:Document {document_id: $document_id})
                  -[:HAS_VERSION]->(v:DocumentVersion)
            WITH p, d, v ORDER BY v.version_index
            """
            + _RETURN,
            user_id=user_id,
            document_id=document_id,
        )
        return [_record(row) for row in rows]

    async def latest_many(self, *, user_id: str, document_ids: list[str]) -> list[VersionRecord]:
        """The latest version of each listed document the user may see, in document id order."""
        rows = await self.graph.run(
            """
            MATCH (:User {id: $user_id})-[:MEMBER_OF]->(p:Project)-[:HAS_DOCUMENT]->(d:Document)
            WHERE d.document_id IN $document_ids
            MATCH (d)-[:HAS_VERSION]->(v:DocumentVersion)
            WITH p, d, v ORDER BY v.version_index DESC
            WITH p, d, collect(v)[0] AS v
            ORDER BY d.document_id
            """
            + _RETURN,
            user_id=user_id,
            document_ids=document_ids,
        )
        return [_record(row) for row in rows]

    async def latest_in_projects(self, *, user_id: str) -> list[VersionRecord]:
        """The latest version of every document in the user's projects (the selection page)."""
        rows = await self.graph.run(
            """
            MATCH (:User {id: $user_id})-[:MEMBER_OF]->(p:Project)-[:HAS_DOCUMENT]->(d:Document)-[:HAS_VERSION]->(v:DocumentVersion)
            WITH p, d, v ORDER BY v.version_index DESC
            WITH p, d, collect(v)[0] AS v
            ORDER BY p.name, p.project_id, v.title, d.document_id
            """
            + _RETURN,
            user_id=user_id,
        )
        return [_record(row) for row in rows]

    async def validation(
        self, *, user_id: str, document_id: str, version_index: int, with_issues: bool = False
    ) -> Validation | None:
        """The check of a version against the IFC schema, if it has one (``documents/validation.py``), with what the
        graph of its model shows once it is converted: the check ``graph``, with the instances no GlobalId reaches
        and the shapes the geometry pass could not build."""
        row = await self.graph.one(
            """
            MATCH (:User {id: $user_id})-[:MEMBER_OF]->(p:Project)-[:HAS_DOCUMENT]->(:Document {document_id: $document_id})
                  -[:HAS_VERSION]->(:DocumentVersion {version_index: $version_index})-[:HAS_VALIDATION]->(r:Validation)
            WITH p, r ORDER BY r.created_at DESC LIMIT 1
            OPTIONAL MATCH (p)-[:HAS_CONVERSION]->(m:Conversion {document_id: $document_id, version_index: $version_index})
            WHERE m.graph_checked_at IS NOT NULL
            WITH r, m ORDER BY m.created_at DESC LIMIT 1
            RETURN r.state AS state, r.error AS error, r.issue_count AS issue_count, r.error_count AS error_count,
                   r.truncated AS truncated, r.checked_at AS checked_at, r.ruleset AS ruleset, r.checks AS checks,
                   CASE WHEN $with_issues THEN r.report ELSE null END AS report,
                   CASE WHEN $with_issues THEN r.rooms ELSE null END AS rooms,
                   m.graph_issue_count AS graph_issue_count, m.graph_error_count AS graph_error_count,
                   m.graph_ruleset AS graph_ruleset, CASE WHEN $with_issues THEN m.graph_report ELSE null END AS graph_report
            """,
            user_id=user_id,
            document_id=document_id,
            version_index=version_index,
            with_issues=with_issues,
        )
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
        """A new document (``document_id`` None) or a new version of an existing one, in one transaction.

        ``requested_document_id`` gives a new document a known id (the seed uses it); it is ignored when
        ``document_id`` names an existing document. A version built on another names it in
        ``parent_version_index`` and is linked to it (``DERIVED_FROM``); one approved from a change set carries
        ``approved_by``, ``change_set_id`` (the topic's guid) and ``change_set`` (the changes, packed) (ADR 0021).
        With ``on_latest`` the version is made only while the document's latest version is still that one, as an
        upload on a base version asks (412 otherwise); the document's write lock is taken before its index is read.
        ``max_step_id`` raises the highest STEP id the document has had (``dataregium.documents.step``), never lowers it.
        A graph store keeps no repositories (ADR 0030, F99 a), so ``commit`` is refused here.
        """
        if commit is not None:
            raise ValueError("a server whose own data is in the graph keeps no repositories (ADR 0030)")
        now = now_iso()
        version_id = new_id()
        new_document_id = document_id or requested_document_id or new_id()
        metadata_json = json.dumps([entry.model_dump() for entry in metadata])

        async def work(tx: Tx) -> dict[str, Any]:
            if document_id is None:
                head = await tx.one(
                    """
                    MATCH (p:Project {project_id: $project_id})
                    CREATE (p)-[:HAS_DOCUMENT]->(d:Document {
                        document_id: $document_id, title: $title, created_at: $now, latest_index: 1
                    })
                    RETURN d.latest_index AS index
                    """,
                    project_id=project_id,
                    document_id=new_document_id,
                    title=title,
                    now=now,
                )
            elif on_latest is None:
                head = await tx.one(
                    """
                    MATCH (:Project {project_id: $project_id})-[:HAS_DOCUMENT]->(d:Document {document_id: $document_id})
                    SET d.latest_index = coalesce(d.latest_index, 0) + 1, d.title = $title
                    RETURN d.latest_index AS index
                    """,
                    project_id=project_id,
                    document_id=document_id,
                    title=title,
                )
            else:
                # Written first, so that the document's lock is held before its latest index is read.
                now_latest = await tx.one(
                    """
                    MATCH (:Project {project_id: $project_id})-[:HAS_DOCUMENT]->(d:Document {document_id: $document_id})
                    SET d.title = $title
                    RETURN coalesce(d.latest_index, 0) AS index
                    """,
                    project_id=project_id,
                    document_id=document_id,
                    title=title,
                )
                if now_latest is not None and int(now_latest["index"]) != on_latest:
                    raise latest_moved(on_latest, now_latest["index"])
                head = await tx.one(
                    """
                    MATCH (:Project {project_id: $project_id})-[:HAS_DOCUMENT]->(d:Document {document_id: $document_id})
                    SET d.latest_index = coalesce(d.latest_index, 0) + 1
                    RETURN d.latest_index AS index
                    """,
                    project_id=project_id,
                    document_id=document_id,
                )
            if head is None:
                raise HTTPException(404, "Document not found")
            index = int(head["index"])
            row = await tx.one(
                """
                MATCH (p:Project {project_id: $project_id})-[:HAS_DOCUMENT]->(d:Document {document_id: $document_id}),
                      (u:User {username: $author})
                CREATE (d)-[:HAS_VERSION]->(v:DocumentVersion {
                    id: $id, version_index: $index, version_number: $version_number, creation_date: $now,
                    title: $title, file_name: $file_name, size_in_bytes: $size, sha256: $sha256,
                    storage_key: $storage_key, author: $author, metadata: $metadata
                })
                CREATE (v)-[:UPLOADED_BY]->(u)
                """
                + _RETURN,
                project_id=project_id,
                document_id=new_document_id,
                author=author,
                id=version_id,
                index=index,
                version_number=version_number or str(index),
                now=now,
                title=title,
                file_name=file_name,
                size=size_in_bytes,
                sha256=sha256,
                storage_key=storage_key,
                metadata=metadata_json,
            )
            if row is None:
                raise HTTPException(404, "Project not found")
            if max_step_id is not None:
                raised = await tx.one(
                    """
                    MATCH (:Project {project_id: $project_id})-[:HAS_DOCUMENT]->(d:Document {document_id: $document_id})
                    SET d.max_step_id = CASE WHEN coalesce(d.max_step_id, 0) > $high THEN d.max_step_id ELSE $high END
                    RETURN d.max_step_id AS max_step_id
                    """,
                    project_id=project_id,
                    document_id=new_document_id,
                    high=max_step_id,
                )
                row = {**row, "max_step_id": raised["max_step_id"] if raised else None}
            if parent_version_index is not None:
                await tx.run(
                    """
                    MATCH (d:Document {document_id: $document_id})-[:HAS_VERSION]->(v:DocumentVersion {id: $id})
                    SET v += $lineage
                    WITH d, v
                    MATCH (d)-[:HAS_VERSION]->(parent:DocumentVersion {version_index: $parent_index})
                    CREATE (v)-[:DERIVED_FROM]->(parent)
                    """,
                    document_id=new_document_id,
                    id=version_id,
                    parent_index=parent_version_index,
                    lineage={
                        key: value
                        for key, value in {
                            "parent_version_index": parent_version_index,
                            "approved_by": approved_by,
                            "change_set_id": change_set_id,
                            "change_set": change_set,
                        }.items()
                        if value is not None
                    },
                )
            return row

        return _record(await self.graph.write(work))

    async def versions_since(self, *, user_id: str, document_id: str, since: int, until: int) -> list[dict[str, Any]]:
        """The versions after `since` up to `until`, each with its change set unpacked, or none for a whole file."""
        rows = await self.graph.run(
            """
            MATCH (:User {id: $user_id})-[:MEMBER_OF]->(:Project)-[:HAS_DOCUMENT]->(:Document {document_id: $document_id})
                  -[:HAS_VERSION]->(v:DocumentVersion)
            WHERE v.version_index > $since AND v.version_index <= $until
            RETURN v.version_index AS version_index, v.author AS author, v.approved_by AS approved_by,
                   v.change_set_id AS change_set_id, v.change_set AS change_set
            ORDER BY v.version_index
            """,
            user_id=user_id,
            document_id=document_id,
            since=since,
            until=until,
        )
        return [_change(row) for row in rows]

    async def may_change(self, *, user_id: str, document_id: str) -> bool:
        """Whether the user is inside the document's container; the graph keeps no containers (F232 a)."""
        return True

    async def lock_of_another(self, *, user_id: str, document_id: str) -> dict[str, Any] | None:
        """The lock someone else holds on the document's container; the graph keeps no containers (F232 a)."""
        return None

    async def change_set(self, *, user_id: str, document_id: str, version_index: int) -> dict[str, Any] | None:
        """The change set a version was approved from (ADR 0021), unpacked; None when it has none."""
        row = await self.graph.one(
            """
            MATCH (:User {id: $user_id})-[:MEMBER_OF]->(:Project)-[:HAS_DOCUMENT]->(:Document {document_id: $document_id})
                  -[:HAS_VERSION]->(v:DocumentVersion {version_index: $version_index})
            RETURN v.change_set AS change_set, v.change_set_id AS change_set_id, v.parent_version_index AS parent,
                   v.approved_by AS approved_by, v.author AS author
            """,
            user_id=user_id,
            document_id=document_id,
            version_index=version_index,
        )
        return _change_set(row, document_id) if row else None

    async def publication(self, *, user_id: str, document_id: str, version_index: int) -> dict[str, Any] | None:
        """The publication of a version (F9 a), or None while it is not published."""
        row = await self.graph.one(
            """
            MATCH (:User {id: $user_id})-[:MEMBER_OF]->(:Project)-[:HAS_DOCUMENT]->(:Document {document_id: $document_id})
                  -[:HAS_VERSION]->(:DocumentVersion {version_index: $version_index})-[:HAS_PUBLICATION]->(pub:Publication)
            WITH pub ORDER BY pub.published_at LIMIT 1
            RETURN properties(pub) AS publication
            """,
            user_id=user_id,
            document_id=document_id,
            version_index=version_index,
        )
        return dict(row["publication"]) if row else None

    async def publish(
        self,
        *,
        user_id: str,
        document_id: str,
        version_index: int,
        publication: dict[str, Any],
        audit_event: dict[str, Any],
        tags: list[Any] | None = None,
    ) -> bool:
        """Mark a version published with its stored archive (``id``, ``storage_key``, ``file_name``,
        ``size_in_bytes``, ``sha256``, ``published_at``, ``published_by``), and the audit event with it in the same
        transaction; False when it already was. The graph keeps no containers' revisions (F232 a): ``tags`` stays
        as it is."""

        async def work(tx: Tx) -> bool:
            rows = await tx.run(
                """
                MATCH (:User {id: $user_id})-[:MEMBER_OF]->(:Project)-[:HAS_DOCUMENT]->(:Document {document_id: $document_id})
                      -[:HAS_VERSION]->(v:DocumentVersion {version_index: $version_index})
                OPTIONAL MATCH (v)-[:HAS_PUBLICATION]->(old:Publication)
                WITH v, old WHERE old IS NULL
                CREATE (v)-[:HAS_PUBLICATION]->(:Publication {
                    id: $id, storage_key: $storage_key, file_name: $file_name, size_in_bytes: $size_in_bytes,
                    sha256: $sha256, published_at: $published_at, published_by: $published_by,
                    decision_case: $decision_case, decision_date: $decision_date
                })
                RETURN v.id AS id
                """,
                user_id=user_id,
                document_id=document_id,
                version_index=version_index,
                **{"decision_case": None, "decision_date": None, **publication},
            )
            if not rows:
                return False
            await audit.record_in(tx, **audit_event)
            return True

        return await self.graph.write(work)

    # -- what the server's own jobs read of a project, not for a member ---------------------------------------

    async def head(self, *, project_id: str, document_id: str) -> VersionRecord | None:
        """The latest version of a document of the project, as the server's jobs read it (a trial on the latest
        version, a merge): by the project they were started in, not by a member."""
        row = await self.graph.one(
            """
            MATCH (p:Project {project_id: $project_id})-[:HAS_DOCUMENT]->(d:Document {document_id: $document_id})
                  -[:HAS_VERSION]->(v:DocumentVersion)
            WITH p, d, v ORDER BY v.version_index DESC LIMIT 1
            RETURN d.document_id AS document_id, p.project_id AS project_id, p.name AS project_name,
                   properties(v) AS version, d.max_step_id AS max_step_id
            """,
            project_id=project_id,
            document_id=document_id,
        )
        return _record(row) if row else None

    async def version_file(self, *, project_id: str, document_id: str, version_index: int) -> dict[str, Any] | None:
        """A version of a document of the project as the server's jobs read it (a trial's base, a side of a clash
        check): its ``storage_key`` and ``file_name``, and the packed ``report`` and the ``checks`` of its newest
        finished check, None without one. None when the project has no such version."""
        return await self.graph.one(
            """
            MATCH (:Project {project_id: $project_id})-[:HAS_DOCUMENT]->(:Document {document_id: $document_id})
                  -[:HAS_VERSION]->(v:DocumentVersion {version_index: $version_index})
            OPTIONAL MATCH (v)-[:HAS_VALIDATION]->(r:Validation {state: $done})
            WITH v, r ORDER BY r.created_at DESC
            RETURN v.storage_key AS storage_key, v.file_name AS file_name, r.report AS report, r.checks AS checks
            LIMIT 1
            """,
            project_id=project_id,
            document_id=document_id,
            version_index=version_index,
            done=STATE_DONE,
        )

    async def project_heads(self, *, project_id: str, suffixes: list[str], limit: int) -> list[VersionRecord]:
        """The latest version of each document of the project whose file name ends, in lower case, with one of the
        ``suffixes``, by document id, at most ``limit``: what the server's checks read of a project (its IDS
        documents, its IFC documents to check again)."""
        rows = await self.graph.run(
            """
            MATCH (p:Project {project_id: $project_id})-[:HAS_DOCUMENT]->(d:Document)-[:HAS_VERSION]->(v:DocumentVersion)
            WITH p, d, v ORDER BY v.version_index DESC
            WITH p, d, collect(v)[0] AS v
            WHERE any(suffix IN $suffixes WHERE toLower(v.file_name) ENDS WITH suffix)
            RETURN d.document_id AS document_id, p.project_id AS project_id, p.name AS project_name,
                   properties(v) AS version, d.max_step_id AS max_step_id
            ORDER BY document_id
            LIMIT $limit
            """,
            project_id=project_id,
            suffixes=list(suffixes),
            limit=limit,
        )
        return [_record(row) for row in rows]

    async def member_heads(
        self, *, user_id: str, project_ids: list[str], suffixes: list[str], limit: int
    ) -> list[VersionRecord]:
        """The latest version of each document of the listed projects of the user whose file name ends, in lower
        case, with one of the ``suffixes``, in the order of :meth:`latest_in_projects`, at most ``limit`` (the
        MCP tool ``list_models``)."""
        rows = await self.graph.run(
            """
            MATCH (:User {id: $user_id})-[:MEMBER_OF]->(p:Project)
            WHERE p.project_id IN $project_ids
            MATCH (p)-[:HAS_DOCUMENT]->(d:Document)-[:HAS_VERSION]->(v:DocumentVersion)
            WITH p, d, v ORDER BY v.version_index DESC
            WITH p, d, collect(v)[0] AS v
            WHERE any(suffix IN $suffixes WHERE toLower(v.file_name) ENDS WITH suffix)
            WITH p, d, v ORDER BY p.name, p.project_id, v.title, d.document_id
            LIMIT $limit
            RETURN d.document_id AS document_id, p.project_id AS project_id, p.name AS project_name,
                   properties(v) AS version, d.max_step_id AS max_step_id
            """,
            user_id=user_id,
            project_ids=list(project_ids),
            suffixes=list(suffixes),
            limit=limit,
        )
        return [_record(row) for row in rows]

    async def counts_per_project(self) -> dict[str, int]:
        """The documents of each project, for the administrators; one that no project holds counts under ``""``."""
        rows = await self.graph.run(
            """
            MATCH (d:Document) OPTIONAL MATCH (p:Project)-[:HAS_DOCUMENT]->(d)
            RETURN p.project_id AS project_id, count(d) AS n
            """
        )
        return {str(row["project_id"] or ""): int(row["n"]) for row in rows}


def default_metadata(
    *, file_name: str, size_in_bytes: int, sha256: str, author: str, project_name: str
) -> list[DocumentMetadataEntry]:
    """The metadata every version carries (Documents API ``DocumentMetadata``)."""
    return [
        DocumentMetadataEntry(name="file_name", value=[file_name], data_type="string"),
        DocumentMetadataEntry(name="size_in_bytes", value=[str(size_in_bytes)], data_type="integer64"),
        DocumentMetadataEntry(name="sha256", value=[sha256], data_type="string"),
        DocumentMetadataEntry(name="uploaded_by", value=[author], data_type="string"),
        DocumentMetadataEntry(name="project", value=[project_name], data_type="string"),
    ]


def publication_metadata(publication: dict[str, Any], url: str) -> list[DocumentMetadataEntry]:
    """The entries a published version adds to its metadata (F9 a): when, by whom, and where the publication is."""
    return [
        DocumentMetadataEntry(name="published_at", value=[str(publication["published_at"])], data_type="date-time"),
        DocumentMetadataEntry(name="published_by", value=[str(publication["published_by"])], data_type="string"),
        DocumentMetadataEntry(name="publication", value=[url], data_type="url"),
        *(
            [DocumentMetadataEntry(name="decision_case", value=[str(publication["decision_case"])], data_type="string")]
            if publication.get("decision_case")
            else []
        ),
        *(
            [DocumentMetadataEntry(name="decision_date", value=[str(publication["decision_date"])], data_type="date")]
            if publication.get("decision_date")
            else []
        ),
    ]


def document_repository(graph: GraphDep, postgres: PostgresDep) -> DocumentStore:
    from dataregium.store.documents.postgres import document_store  # it imports this module

    return document_store(graph, postgres)


DocumentsDep = Annotated[DocumentStore, Depends(document_repository)]
