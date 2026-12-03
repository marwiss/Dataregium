# This file was generated with the assistance of an AI coding tool.
"""The protocols of the OpenCDE module's stores (ADR 0033): its BCF, Documents and jobs areas, each a repository
with its SQL for PostgreSQL and its Cypher for a graph, as the core's ``opencde.store.protocols`` has its own.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable

    from opencde.bcf.schemas import (
        Coloring,
        CommentGET,
        CommentPOST,
        CommentPUT,
        Component,
        DocumentGET,
        DocumentReferenceGET,
        DocumentReferencePOST,
        DocumentReferencePUT,
        FileRef,
        ProjectFileInformation,
        TopicGET,
        TopicPOST,
        TopicPUT,
        ViewpointPOST,
        Visibility,
    )
    from opencde.documents.schemas import DocumentMetadataEntry
    from opencde.documents.validation import Validation
    from opencde.odata import Compiled
    from opencde.store.bcf.viewpoints import ViewpointRecord
    from opencde.store.documents.sessions import SelectionSession, UploadSession
    from opencde.store.documents.versions import VersionRecord
    from opencde.store.jobs.drafts import ChangeSetDraft


# -- The BCF area ----------------------------------------------------------------------------------------
class TopicStore(Protocol):
    """What ``TopicRepository`` answers for; its own docstring says how."""

    async def count(self, *, user_id: str, project_id: str, compiled: Compiled) -> int: ...
    async def search(self, *, user_id: str, project_id: str, compiled: Compiled) -> list[TopicGET]: ...
    async def get(self, *, user_id: str, project_id: str, guid: str) -> TopicGET | None: ...
    async def exists(self, guid: str) -> bool: ...
    async def create(self, *, project_id: str, author: str, body: TopicPOST) -> TopicGET: ...
    async def update(self, *, project_id: str, guid: str, author: str, body: TopicPUT) -> TopicGET | None: ...
    # The transaction is the store's own: the graph's ``Tx`` or PostgreSQL's.
    async def touch(self, tx: Any, *, guid: str, author: str, now: str | None = None) -> None: ...
    async def delete(self, *, project_id: str, guid: str) -> list[str]: ...
    async def counts_per_project(self) -> dict[str, int]: ...


class CommentStore(Protocol):
    """What ``CommentRepository`` answers for; its own docstring says how."""

    async def count(self, *, user_id: str, project_id: str, topic_guid: str, compiled: Compiled) -> int: ...
    async def search(
        self, *, user_id: str, project_id: str, topic_guid: str, compiled: Compiled
    ) -> list[CommentGET]: ...
    async def get(self, *, user_id: str, project_id: str, topic_guid: str, guid: str) -> CommentGET | None: ...
    async def create(
        self, *, project_id: str, topic_guid: str, author: str, body: CommentPOST, reply_to: str | None = None
    ) -> CommentGET: ...
    async def update(
        self,
        *,
        project_id: str,
        topic_guid: str,
        guid: str,
        author: str,
        body: CommentPUT,
        change_reply: bool = False,
        reply_to: str | None = None,
    ) -> CommentGET | None: ...
    async def delete(self, *, project_id: str, topic_guid: str, guid: str, author: str) -> bool: ...


class ViewpointStore(Protocol):
    """What ``ViewpointRepository`` answers for; its own docstring says how."""

    async def search(self, *, user_id: str, project_id: str, topic_guid: str) -> list[ViewpointRecord]: ...
    async def get(self, *, user_id: str, project_id: str, topic_guid: str, guid: str) -> ViewpointRecord | None: ...
    async def bitmap(
        self, *, user_id: str, project_id: str, topic_guid: str, guid: str, bitmap_guid: str
    ) -> dict[str, Any] | None: ...
    async def components(
        self, *, user_id: str, project_id: str, topic_guid: str, guid: str, role: str
    ) -> list[dict[str, Any]]: ...
    async def selection(self, **scope: str) -> list[Component]: ...
    async def coloring(self, **scope: str) -> list[Coloring]: ...
    async def visibility(self, node: dict[str, Any], **scope: str) -> Visibility: ...
    async def node(self, *, user_id: str, project_id: str, topic_guid: str, guid: str) -> dict[str, Any] | None: ...
    async def create(
        self, *, project_id: str, topic_guid: str, author: str, body: ViewpointPOST
    ) -> ViewpointRecord: ...
    async def delete(self, *, topic_guid: str, guid: str) -> list[str]: ...
    async def component_guids(self, *, project_id: str, viewpoint_guid: str | None = None) -> list[str]: ...
    async def set_gtins(self, *, project_id: str, gtins: dict[str, str], viewpoint_guid: str | None = None) -> None: ...


class TopicLinkStore(Protocol):
    """What ``TopicLinkRepository`` answers for; its own docstring says how."""

    async def related(self, *, user_id: str, project_id: str, topic_guid: str) -> list[str]: ...
    async def set_related(self, *, project_id: str, topic_guid: str, author: str, guids: list[str]) -> list[str]: ...
    async def references(self, *, user_id: str, project_id: str, topic_guid: str) -> list[DocumentReferenceGET]: ...
    async def add_reference(
        self, *, project_id: str, topic_guid: str, author: str, body: DocumentReferencePOST
    ) -> DocumentReferenceGET: ...
    async def update_reference(
        self, *, project_id: str, topic_guid: str, guid: str, author: str, body: DocumentReferencePUT
    ) -> DocumentReferenceGET | None: ...
    async def files(self, *, user_id: str, project_id: str, topic_guid: str) -> list[FileRef]: ...
    async def set_files(
        self, *, project_id: str, topic_guid: str, author: str, files: list[FileRef]
    ) -> list[FileRef]: ...
    async def snippet(self, *, user_id: str, project_id: str, topic_guid: str) -> dict[str, Any] | None: ...
    async def set_snippet(
        self, *, project_id: str, topic_guid: str, author: str, storage_key: str, filename: str | None, size: int
    ) -> str | None: ...


class BcfEventStore(Protocol):
    """What ``BcfEventRepository`` answers for; its own docstring says how."""

    async def count(
        self,
        *,
        user_id: str,
        project_id: str,
        kind: str,
        compiled: Compiled,
        topic_guid: str | None = None,
        comment_guid: str | None = None,
        left_out: frozenset[str] = frozenset(),
    ) -> int: ...
    async def query(
        self,
        *,
        user_id: str,
        project_id: str,
        kind: str,
        compiled: Compiled,
        topic_guid: str | None = None,
        comment_guid: str | None = None,
        left_out: frozenset[str] = frozenset(),
    ) -> list[dict[str, Any]]: ...


class BcfDocumentStore(Protocol):
    """What ``BcfDocumentRepository`` answers for; its own docstring says how."""

    async def search(self, *, user_id: str, project_id: str) -> list[DocumentGET]: ...
    async def get(self, *, user_id: str, project_id: str, guid: str) -> dict[str, Any] | None: ...
    async def exists(self, guid: str) -> bool: ...
    async def create(
        self, *, project_id: str, guid: str, filename: str, author: str, storage_key: str, size: int
    ) -> DocumentGET: ...
    async def files_information(
        self, *, user_id: str, project_id: str, base_url: str
    ) -> list[ProjectFileInformation]: ...
    async def counts_per_project(self) -> dict[str, int]: ...


# -- The Documents area ----------------------------------------------------------------------------------
class CommitHook(Protocol):
    """A version's commit on its project's main (ADR 0030, ``opencde.repos.writer.VersionCommit``), which the store
    asks for inside its transaction, under the project's lock: first the commit on the head it holds, then to move
    main to it; the transaction rolls back if either fails."""

    async def make(
        self, *, head: str | None, document_id: str, version_index: int, version_number: str, created: str
    ) -> str: ...
    async def move(self, *, new: str, old: str | None) -> None: ...


class DocumentStore(Protocol):
    """What ``DocumentRepository`` answers for; its own docstring says how."""

    async def latest(self, *, user_id: str, document_id: str) -> VersionRecord | None: ...
    async def version(self, *, user_id: str, document_id: str, version_index: int) -> VersionRecord | None: ...
    async def versions(self, *, user_id: str, document_id: str) -> list[VersionRecord]: ...
    async def latest_many(self, *, user_id: str, document_ids: list[str]) -> list[VersionRecord]: ...
    async def latest_in_projects(self, *, user_id: str) -> list[VersionRecord]: ...
    async def validation(
        self, *, user_id: str, document_id: str, version_index: int, with_issues: bool = False
    ) -> Validation | None: ...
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
    ) -> VersionRecord: ...
    async def versions_since(
        self, *, user_id: str, document_id: str, since: int, until: int
    ) -> list[dict[str, Any]]: ...
    async def change_set(self, *, user_id: str, document_id: str, version_index: int) -> dict[str, Any] | None: ...
    async def publication(self, *, user_id: str, document_id: str, version_index: int) -> dict[str, Any] | None: ...
    async def publish(
        self,
        *,
        user_id: str,
        document_id: str,
        version_index: int,
        publication: dict[str, Any],
        audit_event: dict[str, Any],
        tags: list[Any] | None = None,
    ) -> bool: ...
    async def head(self, *, project_id: str, document_id: str) -> VersionRecord | None: ...
    async def version_file(self, *, project_id: str, document_id: str, version_index: int) -> dict[str, Any] | None: ...
    async def project_heads(self, *, project_id: str, suffixes: list[str], limit: int) -> list[VersionRecord]: ...
    async def member_heads(
        self, *, user_id: str, project_ids: list[str], suffixes: list[str], limit: int
    ) -> list[VersionRecord]: ...

    async def counts_per_project(self) -> dict[str, int]: ...


class UploadSessionStore(Protocol):
    """What ``UploadSessionRepository`` answers for; its own docstring says how."""

    async def create(
        self,
        *,
        user_id: str,
        username: str,
        callback_url: str,
        callback_expires_in: int,
        server_context: str | None,
        files: list[dict[str, Any]],
    ) -> tuple[str, str]: ...
    async def by_token(self, token: str) -> UploadSession | None: ...
    async def by_id(self, session_id: str) -> UploadSession | None: ...
    async def update(
        self,
        session_id: str,
        *,
        state: str | None = None,
        project_id: str | None = None,
        files: list[dict[str, Any]] | None = None,
        extend: bool = False,
    ) -> None: ...
    async def create_parts(self, session_id: str, file_index: int, ranges: list[tuple[int, int]]) -> list[str]: ...
    async def part(self, part_id: str) -> dict[str, Any] | None: ...
    async def mark_received(self, part_id: str, storage_key: str, size: int) -> None: ...
    async def parts(self, session_id: str, file_index: int) -> list[dict[str, Any]]: ...
    async def delete_parts(self, session_id: str, file_index: int) -> list[str]: ...


class SelectionSessionStore(Protocol):
    """What ``SelectionSessionRepository`` answers for; its own docstring says how."""

    async def create(
        self,
        *,
        user_id: str,
        callback_url: str,
        callback_expires_in: int,
        server_context: str | None,
        extensions: list[str],
    ) -> tuple[str, str]: ...
    async def by_token(self, token: str) -> SelectionSession | None: ...
    async def by_id(self, session_id: str) -> SelectionSession | None: ...
    async def finish(self, session_id: str, *, state: str, selected: list[str]) -> None: ...


# -- The jobs area ---------------------------------------------------------------------------------------
class ConversionStore(Protocol):
    """What ``ConversionRepository`` answers for; its own docstring says how."""

    async def create(
        self,
        *,
        project_id: str,
        model_id: str,
        file_name: str,
        storage_key: str,
        document_id: str | None = None,
        version_index: int | None = None,
        bcf_document_guid: str | None = None,
    ) -> None: ...
    async def claim(self, model_id: str) -> bool: ...
    async def set_state(self, model_id: str, state: str, **fields: Any) -> None: ...
    async def set_fields(self, model_id: str, **fields: Any) -> None: ...
    async def remove_field(self, model_id: str, name: str) -> None: ...
    async def get(self, model_id: str) -> dict[str, Any] | None: ...
    async def of_project(self, project_id: str) -> list[dict[str, Any]]: ...
    async def done_model_ids(self, project_id: str) -> list[str]: ...
    async def latest_of_version(
        self, *, document_id: str, version_index: int, done_only: bool = True
    ) -> dict[str, Any] | None: ...
    async def for_member(
        self,
        *,
        user_id: str,
        document_id: str,
        version_index: int,
        project_id: str | None = None,
        done_only: bool = False,
    ) -> dict[str, Any] | None: ...
    async def interrupted(self, *, given_up: str) -> list[dict[str, Any]]: ...
    async def spatial_interrupted(self, *, given_up: str) -> None: ...
    async def model_ids_of_document(self, document_id: str) -> list[str]: ...
    async def all(self, *, project_id: str | None = None) -> list[dict[str, Any]]: ...
    async def superseded_or_failed(self, *, project_id: str | None = None) -> list[str]: ...
    async def delete(self, model_id: str) -> None: ...
    async def counts_per_project(self) -> dict[str, int]: ...
    async def for_member_versions(
        self, *, user_id: str, versions: list[tuple[str, str, int]]
    ) -> list[dict[str, Any]]: ...


class ProposalStore(Protocol):
    """What ``ProposalRepository`` answers for; its own docstring says how."""

    async def count(self, *, user_id: str, document_id: str, compiled: Compiled) -> int: ...
    async def of_document(self, *, user_id: str, document_id: str, compiled: Compiled) -> list[dict[str, Any]]: ...
    async def create(
        self,
        *,
        proposal_id: str,
        project_id: str,
        topic_guid: str,
        snippet_key: str,
        author: str,
        base_document_id: str | None,
        base_version_index: int | None,
    ) -> tuple[bool, list[str]]: ...
    async def claim(self, proposal_id: str) -> dict[str, Any] | None: ...
    async def set_state(self, proposal_id: str, state: str, **fields: Any) -> None: ...
    async def open_among(self, proposal_ids: list[str]) -> set[str]: ...
    async def of_topic(self, *, user_id: str, project_id: str, topic_guid: str) -> dict[str, Any] | None: ...
    async def interrupted(self, *, given_up: str) -> list[dict[str, Any]]: ...


class ValidationStore(Protocol):
    """What ``ValidationRepository`` answers for; its own docstring says how."""

    async def queue(self, *, validation_id: str, version_id: str, storage_key: str, file_name: str) -> bool: ...
    async def record(self, *, version_id: str, storage_key: str, file_name: str, checked: dict[str, Any]) -> None: ...
    async def claim(self, validation_id: str) -> bool: ...
    async def set_state(self, validation_id: str, state: str, **fields: Any) -> None: ...
    async def project_of(self, validation_id: str) -> str | None: ...
    async def interrupted(self, *, given_up: str) -> list[dict[str, Any]]: ...
    async def open_precheck(
        self, *, precheck_id: str, project_id: str, storage_key: str, file_name: str, author: str
    ) -> bool: ...
    async def keep_precheck(
        self,
        *,
        precheck_id: str,
        project_id: str,
        storage_key: str,
        file_name: str,
        author: str,
        checked: dict[str, Any],
    ) -> None: ...
    async def precheck(self, *, user_id: str, project_id: str, precheck_id: str) -> dict[str, Any] | None: ...


class ClashStore(Protocol):
    """What ``ClashRepository`` answers for; its own docstring says how."""

    async def create(self, *, clash_id: str, project_id: str, author: str, request: str) -> None: ...
    async def claim(self, clash_id: str) -> dict[str, Any] | None: ...
    async def fail(self, clash_id: str, *, error: str) -> None: ...
    async def finish(
        self,
        clash_id: str,
        *,
        count: int,
        set_a: int,
        set_b: int,
        missing: int,
        seconds: float,
        truncated: bool,
        report: str,
    ) -> None: ...
    async def of_project(self, *, user_id: str, project_id: str) -> list[dict[str, Any]]: ...
    async def get(self, *, user_id: str, project_id: str, clash_id: str) -> dict[str, Any] | None: ...
    async def open_count(self, *, user_id: str, author: str) -> int: ...


class MergeStore(Protocol):
    """What ``MergeRepository`` answers for; its own docstring says how."""

    async def create(self, *, merge_id: str, project_id: str, kind: str, author: str, request: str) -> None: ...
    async def claim(self, merge_id: str, *, model_id: str) -> dict[str, Any] | None: ...
    async def set_state(self, merge_id: str, state: str, **fields: Any) -> bool: ...
    async def prepared(self, *, user_id: str, project_id: str, prepare_id: str) -> dict[str, Any] | None: ...
    async def get(self, *, user_id: str, project_id: str, merge_id: str) -> dict[str, Any] | None: ...
    async def expired_preparations(self) -> list[dict[str, Any]]: ...
    async def interrupted(self, *, given_up: str) -> list[dict[str, Any]]: ...


class ChangeSetDraftStore(Protocol):
    """What ``ChangeSetDraftRepository`` answers for; its own docstring says how."""

    async def open(
        self, *, user_id: str, project_id: str, document_id: str, version_index: int
    ) -> ChangeSetDraft | None: ...
    async def get(self, *, user_id: str, changeset_id: str) -> ChangeSetDraft | None: ...
    async def update(
        self, *, user_id: str, changeset_id: str, change: Callable[[ChangeSetDraft], ChangeSetDraft]
    ) -> ChangeSetDraft | None: ...
