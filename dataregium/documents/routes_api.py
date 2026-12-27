# This file was generated with the assistance of an AI coding tool.
"""Documents API 1.0: the endpoints clients call with a bearer token.

The paths the specification leaves to the server ("server-provided-path-…")
are fixed here and handed to clients inside the responses, never guessed:

* ``POST /upload-documents`` → ``upload_ui_url`` (browser), later
  ``upload_documents_url`` = ``POST /upload-sessions/{id}/instructions``,
  ``PUT|POST /upload-part/{part_id}``, ``POST …/files/{n}/complete`` and
  ``…/cancel``.
* ``POST /select-documents`` → ``select_documents_url`` (browser), later
  ``selected_documents_url`` = ``GET /selection-sessions/{id}/documents``.
* ``POST /upload-sessions/{id}/patches/{session_file_id}``: a new version of an IFC document as a STEP patch on one
  of its versions, in place of the instructions, the parts and the completion (an extension, F284 a).
* ``GET /documents/{id}/versions[/{index}[/metadata|/download]]`` and
  ``POST /document-versions`` with ``ETag``/``If-None-Match``.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import pathlib
import shutil
import tempfile
from collections.abc import AsyncIterator, Coroutine
from typing import Annotated, Any

import anyio
from fastapi import APIRouter, HTTPException, Path, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from dataregium import audit
from dataregium.accounts.roles import may_upload
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.bcf.binary import file_response, receive_upload
from dataregium.deps import (
    AuditLogDep,
    ClientsDep,
    PostgresDep,
    ProjectsDep,
    SettingsDep,
    StorageDep,
    UsersDep,
    client_ip,
)
from dataregium.documents import dangling, open_files, patching, three_way
from dataregium.documents.assembly import AssemblyError, assemble
from dataregium.documents.links import api_base, part_ranges, precheck_url, publication_url, validation_report_url
from dataregium.documents.locks import not_locked
from dataregium.documents.schemas import MAX_ID as MAX_SESSION_FILE_ID
from dataregium.documents.schemas import (
    DocumentDiscoverySessionInitialization,
    DocumentMetadata,
    DocumentMetadataEntry,
    DocumentQuery,
    DocumentQueryResult,
    DocumentsToUpload,
    DocumentToUpload,
    DocumentUploadSessionInitialization,
    DocumentVersion,
    DocumentVersions,
    LinkData,
    SelectDocuments,
    SelectedDocuments,
    UploadDocuments,
    UploadFileDetails,
    UploadFilePartInstruction,
)
from dataregium.documents.step import Protection, is_step, protect_stored, stored_history
from dataregium.documents.validation import PUBLISHABLE
from dataregium.documents.validation import metadata_entries as validation_metadata
from dataregium.errors import (
    CODE_IFC_VALIDATION_FAILED,
    CODE_UPLOAD_TOO_LARGE,
    CODE_VALIDATION,
    CODE_VERSION_CONFLICT,
    ApiError,
    error_body,
    wrong_field,
)
from dataregium.etag import etag_for, matches
from dataregium.ids import is_uuid, new_id, normalize_guid
from dataregium.ifcgraph import leftovers
from dataregium.ifcgraph.service import IfcGraphDep, IfcGraphService
from dataregium.ratelimit import RATE_UPLOAD, limiter
from dataregium.repos.deps import GitDep
from dataregium.repos.git import Git
from dataregium.repos.reading import restore_record
from dataregium.repos.writer import close_conflict, keep_conflict, open_conflict, prepare
from dataregium.storage import LocalStorage, make_key
from dataregium.store.documents.sessions import (
    FILE_CANCELLED,
    FILE_DONE,
    FILE_PARTS,
    STATE_CANCELLED,
    STATE_METADATA,
    STATE_NEW,
    STATE_SELECTED,
    STATE_UPLOADING,
    SelectionSessionsDep,
    UploadSession,
    UploadSessionsDep,
)
from dataregium.store.documents.versions import (
    DocumentsDep,
    LatestMoved,
    VersionRecord,
    default_metadata,
    publication_metadata,
)
from dataregium.store.oauth2.tokens import Principal
from dataregium.timeutil import later_iso, now_iso

QUICK_ABOVE = (
    5 * 1024 * 1024
)  # bytes from which a change is tried before the whole file, which takes seconds a megabyte

router = APIRouter(prefix="/documents/1.0", tags=["Documents API"])

SessionId = Annotated[str, Path(alias="session_id", max_length=64)]
PartId = Annotated[str, Path(alias="part_id", max_length=64)]
DocumentId = Annotated[str, Path(alias="document_id", max_length=64)]
VersionIndex = Annotated[int, Path(alias="version_index", ge=1, le=1_000_000_000)]
FileIndex = Annotated[int, Path(alias="file_index", ge=0, le=1000)]
SessionFileId = Annotated[str, Path(alias="session_file_id", min_length=1, max_length=MAX_SESSION_FILE_ID)]

KEEPALIVE_AFTER_SECONDS = 15.0
KEEPALIVE_INTERVAL_SECONDS = 1.0
RACES = 5  # how many times a version is made while others come in between
CONFLICT_SECONDS = 86_400  # how long an upload that did not merge stays on its conflict's branch (F96 b)


# ---------------------------------------------------------------------------- helpers


def _document_id(value: str) -> str:
    if not is_uuid(value):
        raise HTTPException(404, "Document not found")
    return normalize_guid(value)


async def _own_upload_session(sessions: UploadSessionsDep, session_id: str, principal: Principal) -> UploadSession:
    session = await sessions.by_id(session_id) if is_uuid(session_id) else None
    if session is None or session.user_id != principal.user_id:
        raise HTTPException(404, "Upload session not found or expired")
    return session


async def _may_upload(users: UsersDep, user_id: str, project_id: str | None) -> None:
    role = await users.project_role(user_id, project_id) if project_id else None
    if not may_upload(role):
        raise HTTPException(403, "You may not add documents to this project")


async def conflict_is_open(git: Git | None, project_id: str, document_id: str, commit: str) -> None:
    """Refuse an upload that says it settles a conflict the document does not have, or no longer has."""
    if await open_conflict(git, project_id, document_id, commit) is None:
        raise ApiError(
            400,
            "resolves_conflict_commit names no open conflict of the document; it may have expired. Upload without it.",
            code=CODE_VALIDATION,
            details={"field": "resolves_conflict_commit"},
        )


def _versions_payload(records: list[VersionRecord], base: str) -> list[DocumentVersion]:
    return [record.to_model(base) for record in records]


# ---------------------------------------------------------------------------- upload flow


@router.post(
    "/upload-documents",
    summary="Initiate the upload flow",
    response_model=DocumentUploadSessionInitialization,
    response_model_exclude_none=True,
)
async def upload_documents(
    request: Request,
    principal: DocumentsPrincipal,
    body: UploadDocuments,
    sessions: UploadSessionsDep,
    documents: DocumentsDep,
    settings: SettingsDep,
    users: UsersDep,
    clients: ClientsDep,
    audit_log: AuditLogDep,
    git: GitDep,
) -> DocumentUploadSessionInitialization:
    """The client names the files and its callback; the user continues in the browser at ``upload_ui_url``.

    With `project_id` (an extension) a confidential client an administrator approved for headless uploads names
    the project and the titles itself: the page is skipped, the session is ready for the instructions, and the
    upload is in the audit log. 403 for any other client.
    """
    headless = body.project_id is not None
    if headless:
        await _may_upload_headless(clients, users, principal, body)
    ids = [item.session_file_id for item in body.files]
    if len(set(ids)) != len(ids):
        raise wrong_field("session_file_id values must be unique", "session_file_id")
    files: list[dict[str, Any]] = []
    for item in body.files:
        entry: dict[str, Any] = {
            "session_file_id": item.session_file_id,
            "file_name": item.file_name,
            "document_id": None,
            "existing_title": None,
            "title": item.file_name,
            "version_number": "1",
            "size_in_bytes": None,
            "state": "pending",
            "version_index": None,
            "base_version_index": item.base_version_index,
            "message": item.message,
        }
        if headless:
            entry.update(
                title=item.title or item.file_name,
                version_number=item.version_number or "1",
                project_id=body.project_id,
            )
        if item.base_version_index is not None and not item.document_id:
            raise wrong_field(
                f"base_version_index of '{item.session_file_id}' needs a document_id", "base_version_index"
            )
        if item.resolves_conflict_commit is not None and item.base_version_index is None:
            raise wrong_field(
                f"resolves_conflict_commit of '{item.session_file_id}' needs base_version_index",
                "resolves_conflict_commit",
            )
        if item.document_id:
            latest = await documents.latest(user_id=principal.user_id, document_id=_document_id(item.document_id))
            if latest is None:
                raise wrong_field(
                    f"document_id of '{item.session_file_id}' is not a document you can see", "document_id"
                )
            if not await documents.may_change(user_id=principal.user_id, document_id=latest.document_id):
                raise HTTPException(403, f"Only the team of '{item.session_file_id}' or a manager adds its versions")
            entry.update(
                document_id=latest.document_id,
                existing_title=latest.title,
                title=latest.title,
                version_number=str(latest.version_index + 1),
                project_id=latest.project_id,
            )
            if headless and latest.project_id != body.project_id:
                raise wrong_field(f"document_id of '{item.session_file_id}' belongs to another project", "document_id")
            if item.resolves_conflict_commit is not None:
                await conflict_is_open(git, latest.project_id, latest.document_id, item.resolves_conflict_commit)
                entry.update(resolves_conflict_commit=item.resolves_conflict_commit)
        files.append(entry)
    session_id, token = await sessions.create(
        user_id=principal.user_id,
        username=principal.username,
        callback_url=body.callback.url,
        callback_expires_in=body.callback.expires_in,
        server_context=body.server_context,
        files=files,
    )
    if headless:
        await sessions.update(session_id, state=STATE_METADATA, project_id=body.project_id, files=files)
        await audit.record(
            audit_log,
            "documents.headless_upload",
            actor=principal.user_id,
            client_id=principal.client_id,
            ip=client_ip(request),
            details={"project_id": body.project_id, "files": [item.file_name for item in body.files]},
        )
    return DocumentUploadSessionInitialization(
        upload_ui_url=f"{api_base(settings)}/upload-ui/{token}",
        expires_in=settings.documents_session_ttl_seconds,
        max_size_in_bytes=settings.max_upload_bytes,
    )


@router.post(
    "/upload-sessions/{session_id}/instructions",
    summary="Upload instructions (the server-provided upload_documents_url)",
    response_model=DocumentsToUpload,
    response_model_exclude_none=True,
)
async def upload_instructions(
    principal: DocumentsPrincipal,
    session_id: SessionId,
    body: UploadFileDetails,
    sessions: UploadSessionsDep,
    storage: StorageDep,
    settings: SettingsDep,
) -> DocumentsToUpload:
    """Given the file sizes, how to upload each file in parts, and where to complete or cancel it."""
    session = await _own_upload_session(sessions, session_id, principal)
    if session.state == STATE_NEW:
        raise HTTPException(400, "The document metadata has not been saved in the browser yet")
    if session.state == STATE_CANCELLED:
        raise HTTPException(400, "The upload was cancelled")
    return await plan_upload(session, body, sessions, storage, settings)


async def plan_upload(
    session: UploadSession, body: UploadFileDetails, sessions: UploadSessionsDep, storage: StorageDep, settings: Any
) -> DocumentsToUpload:
    """The parts of each named file of a session ready for them, as the instructions answer them; also what an
    information container's own upload answers (ADR 0035, F237 b)."""
    base = api_base(settings)
    files = list(session.files)
    by_id = {item["session_file_id"]: index for index, item in enumerate(files)}
    result: list[DocumentToUpload] = []
    for detail in body.files:
        index = by_id.get(detail.session_file_id)
        if index is None:
            raise wrong_field(f"'{detail.session_file_id}' is not a file of this upload", "session_file_id")
        if detail.size_in_bytes > settings.max_upload_bytes:
            raise ApiError(
                413,
                f"'{detail.session_file_id}' exceeds the maximum of {settings.max_upload_bytes} bytes",
                code=CODE_UPLOAD_TOO_LARGE,
            )
        if detail.size_in_bytes == 0:
            raise HTTPException(400, f"'{detail.session_file_id}' is empty")
        if files[index]["state"] == FILE_DONE:
            raise HTTPException(400, f"'{detail.session_file_id}' has already been uploaded")
        ranges = part_ranges(detail.size_in_bytes, settings.upload_part_bytes)
        for key in await sessions.delete_parts(session.id, index):  # instructions asked for again: start over
            storage.delete(key)
        part_ids = await sessions.create_parts(session.id, index, ranges)
        files[index].update(size_in_bytes=detail.size_in_bytes, state=FILE_PARTS)
        result.append(
            DocumentToUpload(
                session_file_id=detail.session_file_id,
                upload_file_parts=[
                    UploadFilePartInstruction(
                        url=f"{base}/upload-part/{part_id}",
                        http_method="PUT",
                        include_authorization=True,
                        content_range_start=start,
                        content_range_end=end,
                    )
                    for part_id, (start, end) in zip(part_ids, ranges, strict=True)
                ],
                upload_completion=LinkData(url=f"{base}/upload-sessions/{session.id}/files/{index}/complete"),
                upload_cancellation=LinkData(url=f"{base}/upload-sessions/{session.id}/files/{index}/cancel"),
            )
        )
    await sessions.update(session.id, state=STATE_UPLOADING, files=files, extend=True)
    return DocumentsToUpload(server_context=session.server_context, documents_to_upload=result)


@limiter.limit(RATE_UPLOAD)
async def upload_part(
    request: Request,
    principal: DocumentsPrincipal,
    part_id: PartId,
    sessions: UploadSessionsDep,
    storage: StorageDep,
) -> Response:
    """The body is the bytes of exactly the announced range; parts may arrive in any order."""
    part = await sessions.part(part_id) if is_uuid(part_id) else None
    if part is None or part["user_id"] != principal.user_id:
        raise HTTPException(404, "Upload part not found or expired")
    expected = int(part["range_end"]) - int(part["range_start"]) + 1
    key = make_key("parts", part_id)
    size = await receive_upload(request, storage, key, expected)
    if size != expected:
        storage.delete(key)
        raise HTTPException(400, f"The part has {size} bytes; {expected} were announced")
    await sessions.mark_received(part_id, key, size)
    return Response(status_code=200)


# The specification lets the server choose PUT or POST per part; both are served by the same handler.
for _method in ("PUT", "POST"):
    router.add_api_route(
        "/upload-part/{part_id}",
        upload_part,
        methods=[_method],
        summary=f"Upload a single file part ({_method})",
        status_code=200,
        response_class=Response,
        operation_id=f"upload_part_{_method.lower()}",
    )


async def _protect(
    documents: DocumentsDep,
    user_id: str,
    item: dict[str, Any],
    base_version: Any,
    storage: StorageDep,
    target: str,
    git: Git | None = None,
) -> Protection:
    """The safety net of an IFC upload (UL-48, LD-61, F98 a): the ids it reuses moved above the document's history,
    and the guard of that history added when the file's highest instance is below it. The parent is the base version
    the upload names, or else the document's latest; a new document's file is kept as it came."""
    if not is_step(str(item["file_name"])):
        return Protection()
    parent = None
    if item.get("document_id"):
        document_id = str(item["document_id"])
        if base_version is not None:
            parent = await documents.version(user_id=user_id, document_id=document_id, version_index=int(base_version))
        else:
            parent = await documents.latest(user_id=user_id, document_id=document_id)
        if parent is not None and git is not None:
            await restore_record(git, storage, parent)
    return await anyio.to_thread.run_sync(
        protect_stored,
        storage,
        target,
        parent.storage_key if parent else None,
        parent.file_name if parent else None,
        parent.max_step_id if parent else None,
    )


async def _dangling(
    documents: DocumentsDep,
    user_id: str,
    item: dict[str, Any],
    base_version: Any,
    storage: StorageDep,
    target: str,
    git: Git | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """The references of an IFC upload to instances it does not have (F287 a, SA-281), as the client sent it, with
    whether its base version (the one it names, or else the latest) and the document's latest have them."""
    if not is_step(str(item["file_name"])):
        return [], 0
    based = latest = None
    if item.get("document_id"):
        document_id = str(item["document_id"])
        latest = await documents.latest(user_id=user_id, document_id=document_id)
        based = latest
        if base_version is not None:
            based = await documents.version(user_id=user_id, document_id=document_id, version_index=int(base_version))
    keys: list[str | None] = []
    for record in (based, latest):
        if record is None or not is_step(record.file_name):
            keys.append(None)
            continue
        if git is not None:
            await restore_record(git, storage, record)
        keys.append(record.storage_key)
    paths = [storage.path(key) if key is not None else None for key in keys]
    return await anyio.to_thread.run_sync(dangling.checked, storage.path(target), paths[0], paths[1])


def _renumbered(protection: Protection) -> list[DocumentMetadataEntry]:
    """The ids an upload's safety net moved, as ``old>new``: the client fetches the version again (SA-103)."""
    return three_way.renumbered_metadata(protection.renumbered, protection.renumbered_count)


def _merges(git: Git | None, ifcgraph: IfcGraphService | None, item: dict[str, Any], latest: VersionRecord) -> bool:
    """Whether an upload on an older base is merged rather than refused: an IFC file in STEP, on a server with the
    repositories, the BIM functions and IFC Three-Way Merge (ADR 0030)."""
    return (
        git is not None
        and ifcgraph is not None
        and ifcgraph.settings.merge_on
        and is_step(str(item["file_name"]))
        and is_step(latest.file_name)
    )


async def _merge_upload(
    git: Git,
    ifcgraph: IfcGraphService,
    storage: LocalStorage,
    project_id: str,
    target: str,
    item: dict[str, Any],
    merging: tuple[VersionRecord, VersionRecord],
    session: UploadSession,
    conflict: tuple[str, str] | None = None,
) -> tuple[str, int, str, list[DocumentMetadataEntry]]:
    """Merge the upload at ``target`` (its ids already above the document's history) with the versions since its
    base, in its place (``three_way.merged``); ``conflict`` is the branch and commit of the one it settles: the upload's own blob for the side commit, and the merged file's size
    and SHA-256. An upload that does not merge is kept a day on a conflict's branch (F96 b), named in the 412."""
    based, latest = merging
    repository = await git.ensure(project_id)
    side_blob = await git.blob(repository, storage.path(target))
    with tempfile.TemporaryDirectory(prefix="ifcmerge-") as folder:
        try:
            done = await three_way.merged(
                ifcgraph=ifcgraph,
                storage=storage,
                what="The upload",
                project_id=project_id,
                based=based,
                latest=latest,
                ours=(target, str(item["file_name"])),
                folder=pathlib.Path(folder),
            )
        except ApiError as exc:
            expires_at = later_iso(CONFLICT_SECONDS)
            commit = await keep_conflict(
                git,
                repository=repository,
                blob=side_blob,
                document_id=based.document_id,
                file_name=str(item["file_name"]),
                title=str(item["title"]),
                base=based.version_index,
                base_commit=based.commit,
                latest=latest.version_index,
                author=session.username,
                author_id=session.user_id,
                created=now_iso(),
                expires_at=expires_at,
                message=item.get("message"),
                resolves=conflict[1] if conflict else None,
            )
            if commit is not None and conflict is not None:
                await close_conflict(git, project_id, *conflict)
            if commit is not None and exc.details is not None:
                exc.details.update(conflict_commit=commit, conflict_expires_at=expires_at)
            raise
        await anyio.to_thread.run_sync(shutil.copyfile, done.path, storage.path(target))
    after = await anyio.to_thread.run_sync(
        protect_stored, storage, target, latest.storage_key, latest.file_name, latest.max_step_id
    )
    if after.size is not None and after.sha256 is not None:
        return side_blob, after.size, after.sha256, three_way.encodings_metadata(done)
    size, sha256 = await anyio.to_thread.run_sync(_measured, storage.path(target))
    return side_blob, size, sha256, three_way.encodings_metadata(done)


def _measured(path: pathlib.Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1 << 20):
            digest.update(block)
    return path.stat().st_size, digest.hexdigest()


async def _drop_parts(sessions: UploadSessionsDep, storage: LocalStorage, session_id: str, file_index: int) -> None:
    for key in await sessions.delete_parts(session_id, file_index):
        storage.delete(key)


async def _complete(
    session: UploadSession,
    file_index: int,
    *,
    sessions: UploadSessionsDep,
    documents: DocumentsDep,
    projects: ProjectsDep,
    storage: StorageDep,
    base: str,
    ifcgraph: IfcGraphService | None = None,
    git: Git | None = None,
) -> DocumentVersion:
    """The version of an upload whose parts are there. When another version comes while this one is made, it is made
    anew on that one, ``RACES`` times at most: the parts are kept until then. After that the 412 says ``retry``, since
    nothing has collided and the same completion may be asked for again."""
    tried = 0
    while True:
        try:
            return await _completed(
                session,
                file_index,
                sessions=sessions,
                documents=documents,
                projects=projects,
                storage=storage,
                base=base,
                ifcgraph=ifcgraph,
                git=git,
            )
        except LatestMoved as exc:
            tried += 1
            if tried == RACES:
                exc.details = {"retry": True}
                raise


async def _completed(
    session: UploadSession,
    file_index: int,
    *,
    sessions: UploadSessionsDep,
    documents: DocumentsDep,
    projects: ProjectsDep,
    storage: StorageDep,
    base: str,
    ifcgraph: IfcGraphService | None = None,
    git: Git | None = None,
) -> DocumentVersion:
    files = list(session.files)
    item = files[file_index]
    parts = await sessions.parts(session.id, file_index)
    missing = [str(part["part_index"]) for part in parts if not part.get("received")]
    if not parts or missing:
        raise HTTPException(
            400, "Not every part has been uploaded" + (f" (missing: {', '.join(missing)})" if missing else "")
        )
    project_id = session.project_id or item.get("project_id")
    if not project_id:
        raise HTTPException(400, "No project was chosen for this upload")
    if item.get("document_id") and not await documents.may_change(
        user_id=session.user_id, document_id=str(item["document_id"])
    ):
        raise HTTPException(403, "Only the container's team or a manager adds its versions")
    base_version = item.get("base_version_index")
    merging: tuple[VersionRecord, VersionRecord] | None = None  # the base and the latest, for the merge
    if base_version is not None:
        # The upload builds on a version: when someone else has added one since, an IFC file is merged with it where
        # the server merges (ADR 0030), and anything else is refused (412).
        latest = await documents.latest(user_id=session.user_id, document_id=str(item["document_id"]))
        if latest is not None and latest.version_index > int(base_version) and _merges(git, ifcgraph, item, latest):
            based = await documents.version(
                user_id=session.user_id, document_id=str(item["document_id"]), version_index=int(base_version)
            )
            if based is not None and is_step(based.file_name):
                merging = (based, latest)
        if merging is None and (latest is None or latest.version_index != int(base_version)):
            raise ApiError(
                412,
                f"The upload builds on version {base_version}, but the document's latest version is "
                f"{latest.version_index if latest else 'unknown'}",
                code=CODE_VERSION_CONFLICT,
            )
    conflict: tuple[str, str] | None = None  # the branch and commit of the conflict this upload settles
    if (settles := item.get("resolves_conflict_commit")) and item.get("document_id"):
        # One whose day passed since the upload began is gone, and the version is kept without it.
        branch = await open_conflict(git, project_id, str(item["document_id"]), str(settles))
        conflict = (branch, str(settles)) if branch is not None else None
    version_id = new_id()
    target = make_key("documents", version_id)
    try:
        sha256 = await anyio.to_thread.run_sync(
            assemble, storage, [part["storage_key"] for part in parts], target, int(item["size_in_bytes"])
        )
    except AssemblyError as exc:
        raise HTTPException(400, str(exc)) from None
    size = int(item["size_in_bytes"])
    try:
        items, count = await _dangling(documents, session.user_id, item, base_version, storage, target, git)
    except BaseException:
        storage.delete(target)
        raise
    if count:
        # F287 a: a file that refers to instances it lacks is refused in every project. The parts are gone; the file
        # stays a day as a precheck where the module is on, so that the client can read what to correct.
        await _drop_parts(sessions, storage, session.id, file_index)
        item.update(state=FILE_CANCELLED)
        await sessions.update(session.id, files=files)
        report: dict[str, str] = {}
        if ifcgraph is not None and ifcgraph.wants(str(item["file_name"])):
            precheck_id = new_id()
            await ifcgraph.schedule_precheck(
                precheck_id=precheck_id,
                project_id=project_id,
                storage_key=target,
                file_name=str(item["file_name"]),
                author=session.username,
            )
            report["report"] = precheck_url(base, project_id, precheck_id)
        else:
            storage.delete(target)
        raise dangling.refused(items, count, "upload", **report)
    try:
        protection = await _protect(documents, session.user_id, item, base_version, storage, target, git)
    except BaseException:
        storage.delete(target)
        raise
    if protection.size is not None and protection.sha256 is not None:
        size, sha256 = protection.size, protection.sha256  # the file kept, with the ids moved or the guard added
    side_blob = None
    merge_entries: list[DocumentMetadataEntry] = []
    if merging is not None and git is not None and ifcgraph is not None:
        try:
            side_blob, size, sha256, merge_entries = await _merge_upload(
                git, ifcgraph, storage, project_id, target, item, merging, session, conflict
            )
        except BaseException:
            storage.delete(target)
            raise
    try:
        project = await _project(projects, project_id)
        checked = None
        if not project["block"] or not await _quickly_clear(ifcgraph, documents, session.user_id, item, target, size):
            checked = await _check_first(ifcgraph, project, project_id, target, item["file_name"])
    except BaseException:
        storage.delete(target)
        raise
    if ifcgraph is not None and checked is not None and checked.get("error_count"):
        # The project refuses a file with errors (ADR 0021). The parts are gone; the file stays a day as a
        # precheck, so that the report can be read at the address the error gives.
        await _drop_parts(sessions, storage, session.id, file_index)
        item.update(state=FILE_CANCELLED)
        await sessions.update(session.id, files=files)
        precheck_id = await ifcgraph.keep_as_precheck(
            project_id=project_id,
            storage_key=target,
            file_name=item["file_name"],
            author=session.username,
            checked=checked,
        )
        raise ApiError(
            422,
            f"The file has {checked['error_count']} errors against the IFC schema or the project's rules, and the "
            "project does not accept such a file",
            code=CODE_IFC_VALIDATION_FAILED,
            details={"report": precheck_url(base, project_id, precheck_id)},
        )
    try:
        commit = await prepare(
            git,
            project_id=project_id,
            path=storage.path(target),
            file_name=item["file_name"],
            title=item["title"],
            author=session.username,
            author_id=session.user_id,
            message=item.get("message"),
            base=None if base_version is None else int(base_version),
        )
        if commit is not None and merging is not None:
            commit.side_blob, commit.side_parent = side_blob, merging[0].commit
            commit.merged_with = merging[1].version_index
        merged_with = merging[1].version_index if merging is not None else None
        if commit is None:
            conflict = None
        elif conflict is not None and base_version is not None:
            commit.resolves = conflict[1]
            if merged_with is None:  # the client merged with the version it then built on
                merged_with = commit.merged_with = int(base_version)
        record = await documents.create_version(
            project_id=project_id,
            document_id=item.get("document_id"),
            title=item["title"],
            version_number=item["version_number"],
            file_name=item["file_name"],
            size_in_bytes=size,
            sha256=sha256,
            storage_key=target,
            author=session.username,
            metadata=default_metadata(
                file_name=item["file_name"],
                size_in_bytes=size,
                sha256=sha256,
                author=session.username,
                project_name=project["name"],
            )
            + (
                [DocumentMetadataEntry(name="base_version_index", value=[str(base_version)], data_type="integer32")]
                if base_version is not None
                else []
            )
            + _renumbered(protection)
            + merge_entries
            + [
                DocumentMetadataEntry(name=name, value=[str(item[name])], data_type="string")
                for name in ("ai_model", "tool_call")
                if item.get(name)
            ]
            + (
                [
                    DocumentMetadataEntry(
                        name="merged_with_version_index", value=[str(merged_with)], data_type="integer32"
                    )
                ]
                if merged_with is not None
                else []
            )
            + (
                [DocumentMetadataEntry(name="resolves_conflict", value=["true"], data_type="boolean")]
                if conflict is not None
                else []
            ),
            parent_version_index=None if base_version is None else int(base_version),
            # A second upload on the same base gets 412, and a merge holds while the latest it merged is the latest.
            on_latest=merging[1].version_index if merging else (None if base_version is None else int(base_version)),
            max_step_id=await anyio.to_thread.run_sync(stored_history, storage, target, item["file_name"]),
            commit=commit,
        )
    except BaseException:
        storage.delete(target)
        raise
    if git is not None and conflict is not None:
        await close_conflict(git, project_id, *conflict)
    await _drop_parts(sessions, storage, session.id, file_index)
    item.update(state=FILE_DONE, document_id=record.document_id, version_index=record.version_index)
    await sessions.update(session.id, files=files)
    if ifcgraph is not None:
        await ifcgraph.schedule(
            project_id=project_id,
            storage_key=target,
            file_name=record.file_name,
            document_id=record.document_id,
            version_index=record.version_index,
            version_id=record.version_id,
            checked=checked,
        )
    return record.to_model(base)


async def _may_upload_headless(clients: Any, users: Any, principal: Principal, body: UploadDocuments) -> None:
    """Only a confidential client an administrator approved, for a member who may add documents (OB-39)."""
    client = await clients.get(principal.client_id)
    if client is None or client.is_public or not client.headless_uploads:
        raise HTTPException(403, "This client may not upload without the browser page")
    if not is_uuid(body.project_id or ""):
        raise wrong_field("project_id must be a UUID", "project_id")
    body.project_id = normalize_guid(body.project_id or "")
    await _may_upload(users, principal.user_id, body.project_id)


async def _project(projects: ProjectsDep, project_id: str) -> dict[str, Any]:
    project = await projects.get(project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    return {"name": project.name, "block": project.block_on_validation_errors}


async def _quickly_clear(
    ifcgraph: IfcGraphService | None,
    documents: DocumentsDep,
    user_id: str,
    item: dict[str, Any],
    storage_key: str,
    size: int,
) -> bool:
    """Whether a large file is a change of a version the whole check found no errors in, and the change itself broke
    nothing (F802 a). It then becomes a version at once, as pending, and the whole check follows in the background;
    every other file waits for the whole check, as does one the quick check cannot tell about."""
    if ifcgraph is None or not item.get("document_id") or size < QUICK_ABOVE:
        return False
    before = await documents.latest(user_id=user_id, document_id=str(item["document_id"]))
    if before is None:
        return False
    found = await documents.validation(
        user_id=user_id, document_id=before.document_id, version_index=before.version_index
    )
    if found is None or found.status not in PUBLISHABLE:
        return False
    return await ifcgraph.change_is_clear(before, storage_key=storage_key, file_name=str(item["file_name"]))


async def _check_first(
    ifcgraph: IfcGraphService | None, project: dict[str, Any], project_id: str, storage_key: str, file_name: str
) -> dict[str, Any] | None:
    """The checks before the version exists, for a project that refuses uploads with errors (ADR 0021)."""
    if ifcgraph is None or not project["block"]:
        return None
    return await ifcgraph.check_now(project_id=project_id, storage_key=storage_key, file_name=file_name)


@router.post(
    "/upload-sessions/{session_id}/files/{file_index}/complete",
    summary="Complete a file upload after all the parts have been uploaded",
    response_model=DocumentVersion,
    response_model_exclude_none=True,
)
async def upload_completion(
    principal: DocumentsPrincipal,
    session_id: SessionId,
    file_index: FileIndex,
    sessions: UploadSessionsDep,
    documents: DocumentsDep,
    projects: ProjectsDep,
    users: UsersDep,
    storage: StorageDep,
    settings: SettingsDep,
    ifcgraph: IfcGraphDep,
    git: GitDep,
) -> Response:
    """Assemble the parts, verify the size, store the file and create the version.

    Large files take a while; after a few seconds the response starts with whitespace to keep the connection
    alive and ends with the JSON (a JSON parser skips leading whitespace).
    """
    session = await _own_upload_session(sessions, session_id, principal)
    if file_index >= len(session.files):
        raise HTTPException(404, "No such file in this upload")
    item = session.files[file_index]
    base = api_base(settings)
    if item["state"] == FILE_DONE and item.get("document_id") and item.get("version_index"):
        existing = await documents.version(
            user_id=principal.user_id, document_id=item["document_id"], version_index=int(item["version_index"])
        )
        if existing is not None:
            return JSONResponse(existing.to_model(base).model_dump(exclude_none=True))
    if item["state"] != FILE_PARTS:
        raise HTTPException(400, "This file is not being uploaded")
    await _may_upload(users, principal.user_id, session.project_id or item.get("project_id"))

    return await _answered(
        _complete(
            session,
            file_index,
            sessions=sessions,
            documents=documents,
            projects=projects,
            storage=storage,
            base=base,
            ifcgraph=ifcgraph,
            git=git,
        )
    )


async def _answered(completion: Coroutine[Any, Any, DocumentVersion]) -> Response:
    """The new version's answer; after a few seconds it starts with whitespace to keep the connection alive and ends
    with the JSON, the error's body included (a JSON parser skips leading whitespace)."""
    task = asyncio.ensure_future(completion)
    done, _ = await asyncio.wait({task}, timeout=KEEPALIVE_AFTER_SECONDS)
    if done:
        return JSONResponse(task.result().model_dump(exclude_none=True))

    async def keep_alive() -> AsyncIterator[bytes]:
        while True:
            finished, _ = await asyncio.wait({task}, timeout=KEEPALIVE_INTERVAL_SECONDS)
            if finished:
                break
            yield b" "
        try:
            yield json.dumps(task.result().model_dump(exclude_none=True)).encode("utf-8")
        except HTTPException as exc:
            body = error_body(
                exc.status_code, str(exc.detail), getattr(exc, "code", None), getattr(exc, "details", None)
            )
            yield json.dumps(body).encode("utf-8")

    return StreamingResponse(keep_alive(), media_type="application/json")


@router.post(
    "/upload-sessions/{session_id}/files/{file_index}/cancel",
    summary="Cancel the upload of a single file",
    status_code=204,
)
async def upload_cancellation(
    principal: DocumentsPrincipal,
    session_id: SessionId,
    file_index: FileIndex,
    sessions: UploadSessionsDep,
    storage: StorageDep,
) -> Response:
    session = await _own_upload_session(sessions, session_id, principal)
    if file_index >= len(session.files):
        raise HTTPException(404, "No such file in this upload")
    for key in await sessions.delete_parts(session.id, file_index):
        storage.delete(key)
    files = list(session.files)
    if files[file_index]["state"] != FILE_DONE:
        files[file_index]["state"] = FILE_CANCELLED
    await sessions.update(session.id, files=files)
    return Response(status_code=204)


@router.post(
    "/upload-sessions/{session_id}/patches/{session_file_id}",
    summary="Upload a new version of an IFC document as a STEP patch on one of its versions (extension)",
    response_model=DocumentVersion,
    response_model_exclude_none=True,
)
@limiter.limit(RATE_UPLOAD)
async def upload_patch(
    request: Request,
    principal: DocumentsPrincipal,
    session_id: SessionId,
    session_file_id: SessionFileId,
    sessions: UploadSessionsDep,
    documents: DocumentsDep,
    projects: ProjectsDep,
    users: UsersDep,
    storage: StorageDep,
    settings: SettingsDep,
    ifcgraph: IfcGraphDep,
    git: GitDep,
) -> Response:
    """The body is a `DataregiumIfcPatch` (`GET /documents/1.0/ifc-patch/schema`) on a version of the document the
    session's file names, in place of the instructions, the parts and the completion (F284 a). The server applies it
    to that version's bytes and completes the file as an upload built on that version: the answer is the completion's.

    409 `base_changed`, 422 `invalid_patch` with `field`, 422 `patch_mismatch` and 413 leave the file as it was: the
    client then asks for the instructions and uploads the whole file in the same session. 423 `locked` while someone
    else holds the container's lock.
    """
    session = await _own_upload_session(sessions, session_id, principal)
    if session.state == STATE_NEW:
        raise HTTPException(400, "The document metadata has not been saved in the browser yet")
    if session.state == STATE_CANCELLED:
        raise HTTPException(400, "The upload was cancelled")
    files = list(session.files)
    file_index = next((n for n, entry in enumerate(files) if entry["session_file_id"] == session_file_id), None)
    if file_index is None:
        raise HTTPException(404, "No such file in this upload")
    item = files[file_index]
    base = api_base(settings)
    if item["state"] == FILE_DONE and item.get("document_id") and item.get("version_index"):
        existing = await documents.version(
            user_id=principal.user_id, document_id=item["document_id"], version_index=int(item["version_index"])
        )
        if existing is not None:  # the answer to a patch sent again after its answer was lost
            return JSONResponse(existing.to_model(base).model_dump(exclude_none=True))
    if item["state"] == FILE_DONE:
        raise HTTPException(400, f"'{session_file_id}' has already been uploaded")
    if not item.get("document_id") or not is_step(str(item["file_name"])):
        raise HTTPException(400, "Only a new version of an IFC document in STEP goes as a patch")
    project_id = session.project_id or item.get("project_id")
    await _may_upload(users, principal.user_id, project_id)
    await not_locked(documents, principal.user_id, str(item["document_id"]))
    received = make_key("parts", new_id())
    result = make_key("parts", new_id())
    try:
        await receive_upload(request, storage, received, settings.max_upload_bytes)
        patch = await patching.read_received(storage, received)
        if normalize_guid(patch.base.document_id) != item["document_id"]:
            raise HTTPException(400, "The patch's base is not a version of the document this file adds a version to")
        named = item.get("base_version_index")
        if named is not None and int(named) != patch.base.version_index:
            raise HTTPException(400, f"The upload builds on version {named}, the patch on another")
        record = await patching.base_of(documents, principal.user_id, patch, str(project_id))
        await patching.apply_to(storage, git, record, patch, result, settings.max_upload_bytes)
    except BaseException:
        storage.delete(result)
        raise
    finally:
        storage.delete(received)
    size = storage.path(result).stat().st_size
    try:
        for key in await sessions.delete_parts(session.id, file_index):  # the parts of a whole file begun: gone
            storage.delete(key)
        (part_id,) = await sessions.create_parts(session.id, file_index, [(0, size - 1)])
        await sessions.mark_received(part_id, result, size)
    except BaseException:
        storage.delete(result)
        raise
    item.update(size_in_bytes=size, state=FILE_PARTS, base_version_index=patch.base.version_index)
    item.update(patching.provenance(patch))
    await sessions.update(session.id, files=files, extend=True)
    session = await _own_upload_session(sessions, session_id, principal)
    return await _answered(
        _complete(
            session,
            file_index,
            sessions=sessions,
            documents=documents,
            projects=projects,
            storage=storage,
            base=base,
            ifcgraph=ifcgraph,
            git=git,
        )
    )


# ---------------------------------------------------------------------------- download flow


@router.post(
    "/select-documents",
    summary="Initiate document selection and download flow",
    response_model=DocumentDiscoverySessionInitialization,
    response_model_exclude_none=True,
)
async def select_documents(
    principal: DocumentsPrincipal, body: SelectDocuments, sessions: SelectionSessionsDep, settings: SettingsDep
) -> DocumentDiscoverySessionInitialization:
    _, token = await sessions.create(
        user_id=principal.user_id,
        callback_url=body.callback.url,
        callback_expires_in=body.callback.expires_in,
        server_context=body.server_context,
        extensions=body.supported_file_extensions or [],
    )
    return DocumentDiscoverySessionInitialization(
        select_documents_url=f"{api_base(settings)}/select-ui/{token}",
        expires_in=settings.documents_session_ttl_seconds,
    )


@router.get(
    "/selection-sessions/{session_id}/documents",
    summary="Retrieve the user's selection (the server-provided selected_documents_url)",
    response_model=SelectedDocuments,
    response_model_exclude_none=True,
)
async def selected_documents(
    principal: DocumentsPrincipal,
    session_id: SessionId,
    sessions: SelectionSessionsDep,
    documents: DocumentsDep,
    settings: SettingsDep,
) -> SelectedDocuments:
    session = await sessions.by_id(session_id) if is_uuid(session_id) else None
    if session is None or session.user_id != principal.user_id:
        raise HTTPException(404, "Selection session not found or expired")
    if session.state != STATE_SELECTED:
        raise HTTPException(400, "The selection has not been completed in the browser")
    base = api_base(settings)
    records: list[VersionRecord] = []
    for entry in session.selected:
        document_id, _, index = entry.partition(":")
        record = await documents.version(user_id=principal.user_id, document_id=document_id, version_index=int(index))
        if record is not None:
            records.append(record)
    return SelectedDocuments(server_context=session.server_context, documents=_versions_payload(records, base))


@router.get(
    "/documents/{document_id}/versions",
    summary="Get the versions of a single document",
    response_model=DocumentVersions,
    response_model_exclude_none=True,
)
async def document_versions(
    principal: DocumentsPrincipal, document_id: DocumentId, documents: DocumentsDep, settings: SettingsDep
) -> DocumentVersions:
    records = await documents.versions(user_id=principal.user_id, document_id=_document_id(document_id))
    if not records:
        raise HTTPException(404, "Document not found")
    return DocumentVersions(documents=_versions_payload(records, api_base(settings)))


async def _version(
    principal: Principal, documents: DocumentsDep, document_id: str, version_index: int
) -> VersionRecord:
    record = await documents.version(
        user_id=principal.user_id, document_id=_document_id(document_id), version_index=version_index
    )
    if record is None:
        raise HTTPException(404, "Document version not found")
    return record


@router.get(
    "/documents/{document_id}/versions/{version_index}",
    summary="Get the information for a single document version",
    response_model=DocumentVersion,
    response_model_exclude_none=True,
)
async def document_version(
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    version_index: VersionIndex,
    documents: DocumentsDep,
    settings: SettingsDep,
) -> DocumentVersion:
    record = await _version(principal, documents, document_id, version_index)
    return record.to_model(api_base(settings))


@router.get(
    "/documents/{document_id}/versions/{version_index}/metadata",
    summary="Get document metadata for a single document version",
    response_model=DocumentMetadata,
    response_model_exclude_none=True,
)
async def document_metadata(
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    version_index: VersionIndex,
    documents: DocumentsDep,
    settings: SettingsDep,
    ifcgraph: IfcGraphDep,
    postgres: PostgresDep,
) -> DocumentMetadata:
    """The metadata given at upload, for an IFC file the result of checking it (``ifc_validation_*``), for one the
    server merged what does not follow its forms (``ifc_stale_*``), for one anyone may fetch its address (``open_url``), and for a published version when and by whom
    (``published_*``, ``publication``)."""
    record = await _version(principal, documents, document_id, version_index)
    entries = record.metadata_entries()
    validation = await documents.validation(
        user_id=principal.user_id, document_id=record.document_id, version_index=record.version_index
    )
    if validation is not None:
        url = validation_report_url(api_base(settings), record.document_id, record.version_index)
        entries += validation_metadata(validation, url)
    entries += await leftovers.metadata(ifcgraph, record.version_id)
    published = await documents.publication(
        user_id=principal.user_id, document_id=record.document_id, version_index=record.version_index
    )
    if published is not None:
        url = publication_url(api_base(settings), record.document_id, record.version_index)
        entries += publication_metadata(published, url)
    entries += await open_files.metadata(postgres, settings, record.version_id)
    return DocumentMetadata(metadata=entries)


@router.get(
    "/documents/{document_id}/versions/{version_index}/download",
    summary="Download the document",
    response_class=StreamingResponse,
)
async def document_download(
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    version_index: VersionIndex,
    documents: DocumentsDep,
    storage: StorageDep,
    git: GitDep,
) -> StreamingResponse:
    record = await _version(principal, documents, document_id, version_index)
    await restore_record(git, storage, record)  # an old version's file, read back out of git (F94 c)
    return file_response(storage, record.storage_key, media_type="application/octet-stream", filename=record.file_name)


# ---------------------------------------------------------------------------- query


@router.post(
    "/document-versions",
    summary="Query for the latest versions of multiple documents",
    response_model=DocumentQueryResult,
    response_model_exclude_none=True,
)
async def query_document_versions(
    request: Request,
    principal: DocumentsPrincipal,
    body: DocumentQuery,
    documents: DocumentsDep,
    settings: SettingsDep,
) -> Response:
    """Latest version of each listed document the caller may see. ``ETag`` and ``If-None-Match`` give 304."""
    ids = sorted({normalize_guid(value) for value in body.document_ids if is_uuid(value)})
    records = await documents.latest_many(user_id=principal.user_id, document_ids=ids)
    payload = DocumentQueryResult(versions=_versions_payload(records, api_base(settings))).model_dump(exclude_none=True)
    body_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    etag = etag_for(body_bytes)
    if matches(request.headers.get("if-none-match"), etag):
        return Response(status_code=304, headers={"ETag": etag})
    return Response(body_bytes, media_type="application/json", headers={"ETag": etag})
