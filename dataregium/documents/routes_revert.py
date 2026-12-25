# This file was generated with the assistance of an AI coding tool.
"""Going back to an earlier version of a document: an extension of the Documents API (ADR 0037, F248 b).

``POST /documents/1.0/documents/{id}/revert`` makes an earlier version the latest, as a new version with its file as
it was: a revert, not a reset, so the versions after it stay in the history. The earlier version's instances keep
their STEP ids, as they are the same instances there; nothing is moved, and where the file's highest id is below the
document's history the guard of it is written (``dataregium.documents.step``), so that work goes on above the highest id
the document has ever had. It is not merged with what came after: ``base_version_index`` is the latest version the
client knows, and a newer one gives 412. A retry after a lost answer gets 412 too; the client then reads the latest
version, whose ``reverted_from_version_index`` says that the revert is done.
"""

from __future__ import annotations

from typing import Annotated, Any

import anyio
from fastapi import APIRouter, HTTPException, Path, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import ProjectsDep, SettingsDep, StorageDep, UsersDep
from dataregium.documents.links import api_base
from dataregium.documents.locks import not_locked
from dataregium.documents.routes_api import _may_upload, _project
from dataregium.documents.schemas import DocumentMetadataEntry, DocumentVersion
from dataregium.documents.step import protect_stored, stored_history
from dataregium.errors import CODE_VALIDATION, CODE_VERSION_CONFLICT, ApiError
from dataregium.ids import new_id
from dataregium.ifcgraph.service import IfcGraphDep, IfcGraphService
from dataregium.ratelimit import RATE_UPLOAD, limiter
from dataregium.repos.deps import GitDep
from dataregium.repos.git import Git
from dataregium.repos.reading import restore_record
from dataregium.repos.writer import prepare
from dataregium.storage import LocalStorage, make_key
from dataregium.store.cde import DocumentStore
from dataregium.store.documents.versions import DocumentsDep, VersionRecord, default_metadata

TAG = "Document revert (extension)"
router = APIRouter(prefix="/documents/1.0", tags=[TAG])

DocumentId = Annotated[str, Path(alias="document_id", max_length=64)]
REVERTED_FROM = "reverted_from_version_index"
MAX_MESSAGE = 2000


class RevertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    version_index: int = Field(ge=1, le=1_000_000_000, description="The earlier version that becomes the latest.")
    base_version_index: int = Field(
        ge=1,
        le=1_000_000_000,
        description="The latest version the client knows; 412 `version_conflict` when a newer one has come since.",
    )
    message: str | None = Field(
        None, max_length=MAX_MESSAGE, description="The commit's message, where the server keeps repositories."
    )


@router.post(
    "/documents/{document_id}/revert",
    summary="Make an earlier version of a document the latest, as a new version",
    response_model=DocumentVersion,
    response_model_exclude_none=True,
    status_code=201,
)
@limiter.limit(RATE_UPLOAD)
async def revert(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    body: RevertRequest,
    documents: DocumentsDep,
    projects: ProjectsDep,
    users: UsersDep,
    storage: StorageDep,
    settings: SettingsDep,
    ifcgraph: IfcGraphDep,
    git: GitDep,
) -> DocumentVersion:
    """The new version carries `reverted_from_version_index` in its metadata, and for IFC in STEP the document's
    `ifc_max_step_id`, which never drops. For whoever may add the document's versions (its container's team or a
    manager, 403 otherwise); 404 for a document or version the caller cannot see; 412 when `base_version_index` is no
    longer the latest; 423 while someone else holds the container's lock; 422 `validation_error` on `version_index` for the latest version itself."""
    record = await reverted(
        user_id=principal.user_id,
        username=principal.username,
        document_id=document_id,
        version_index=body.version_index,
        base_version_index=body.base_version_index,
        message=body.message,
        documents=documents,
        projects=projects,
        users=users,
        storage=storage,
        ifcgraph=ifcgraph,
        git=git,
    )
    return record.to_model(api_base(settings))


async def reverted(
    *,
    user_id: str,
    username: str,
    document_id: str,
    version_index: int,
    base_version_index: int,
    message: str | None,
    documents: DocumentStore,
    projects: Any,
    users: Any,
    storage: LocalStorage,
    ifcgraph: IfcGraphService | None,
    git: Git | None,
) -> VersionRecord:
    """The revert, for the API and the version's page alike: the new version, or the HTTP error the API answers."""
    latest = await documents.latest(user_id=user_id, document_id=document_id)
    earlier = await documents.version(user_id=user_id, document_id=document_id, version_index=version_index)
    if latest is None or earlier is None:
        raise HTTPException(404, "Document version not found")
    await _may_upload(users, user_id, latest.project_id)
    if not await documents.may_change(user_id=user_id, document_id=latest.document_id):
        raise HTTPException(403, "Only the container's team or a manager adds its versions")
    await not_locked(documents, user_id, latest.document_id)
    if latest.version_index != base_version_index:
        raise ApiError(
            412,
            f"The revert builds on version {base_version_index}, but the document's latest version is "
            f"{latest.version_index}",
            code=CODE_VERSION_CONFLICT,
        )
    if earlier.version_index == latest.version_index:
        raise ApiError(
            422, "The version is already the latest", code=CODE_VALIDATION, details={"field": "version_index"}
        )
    await restore_record(git, storage, earlier)
    if not storage.path(earlier.storage_key).is_file():
        raise HTTPException(404, "The version's file is no longer kept")
    target = make_key("documents", new_id())
    try:
        await anyio.to_thread.run_sync(storage.copy_in, storage.path(earlier.storage_key), target)
        # The earlier file against itself: no id moves, and the guard of the history is written where it is lower.
        protection = await anyio.to_thread.run_sync(
            protect_stored, storage, target, earlier.storage_key, earlier.file_name, latest.max_step_id
        )
        size, sha256 = earlier.size_in_bytes, earlier.sha256
        if protection.size is not None and protection.sha256 is not None:
            size, sha256 = protection.size, protection.sha256
        project = await _project(projects, latest.project_id)
        commit = await prepare(
            git,
            project_id=latest.project_id,
            path=storage.path(target),
            file_name=earlier.file_name,
            title=earlier.title,
            author=username,
            author_id=user_id,
            message=message or f"Revert to version {earlier.version_index}",
            base=latest.version_index,
        )
        record = await documents.create_version(
            project_id=latest.project_id,
            document_id=latest.document_id,
            title=earlier.title,
            version_number=str(latest.version_index + 1),  # its own, as an upload's: the earlier one is in the metadata
            file_name=earlier.file_name,
            size_in_bytes=size,
            sha256=sha256,
            storage_key=target,
            author=username,
            metadata=[
                *default_metadata(
                    file_name=earlier.file_name,
                    size_in_bytes=size,
                    sha256=sha256,
                    author=username,
                    project_name=project["name"],
                ),
                DocumentMetadataEntry(
                    name="base_version_index", value=[str(latest.version_index)], data_type="integer32"
                ),
                DocumentMetadataEntry(name=REVERTED_FROM, value=[str(earlier.version_index)], data_type="integer32"),
            ],
            parent_version_index=latest.version_index,
            on_latest=latest.version_index,  # a revert that races another version gets 412
            max_step_id=await anyio.to_thread.run_sync(stored_history, storage, target, earlier.file_name),
            commit=commit,
        )
    except BaseException:
        storage.delete(target)
        raise
    if ifcgraph is not None:
        await ifcgraph.schedule(
            project_id=record.project_id,
            storage_key=target,
            file_name=record.file_name,
            document_id=record.document_id,
            version_index=record.version_index,
            version_id=record.version_id,
            checked=None,
        )
    return record
