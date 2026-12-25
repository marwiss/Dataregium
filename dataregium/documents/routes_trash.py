# This file was generated with the assistance of an AI coding tool.
"""The trash for documents (F312 a, ADR 0045), an extension of the Documents API under
``/documents/1.0/projects/{project_id}``: ``POST …/containers/{document_id}/trash`` puts a document there, ``GET …/trash``
lists what is there and ``POST …/trash/{document_id}/restore`` takes one back, all by the project's managers. Its final
removal is the administrator's (``admin/api.py``)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from dataregium import audit
from dataregium.accounts.roles import Role
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, UsersDep, client_ip
from dataregium.documents import trash
from dataregium.documents.routes_containers import (
    TAG,
    DocumentId,
    ProjectId,
    _base,
    _database,
    _did,
    _etag,
    _held,
    _one,
    _role,
)
from dataregium.errors import CODE_CONFLICT, ApiError
from dataregium.store.protocols import UserStore

router = APIRouter(prefix="/documents/1.0", tags=[TAG])


class TrashPOST(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    reason: str | None = Field(None, max_length=trash.REASON, pattern=r"^[^\x00]*$", description="Why, for the others.")


class TrashedDocument(BaseModel):
    document_id: str
    title: str
    information_id: str | None
    file_name: str | None = Field(description="The latest version's file.")
    versions: int
    size_in_bytes: int = Field(description="Of all its versions.")
    trashed_at: str
    trashed_by: str
    reason: str | None


async def _manager(users: UserStore, principal: Any, project_id: str) -> tuple[str, Role]:
    pid, role = await _role(users, principal, project_id)
    if role is not Role.MANAGER:
        raise HTTPException(403, "Only a manager of the project sees and uses its trash")
    return pid, role


@router.post(
    "/projects/{project_id}/containers/{document_id}/trash",
    summary="Information containers (extension): put one in the trash",
    status_code=204,
)
async def container_trash(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    body: TrashPOST,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> Response:
    """A manager puts a document that ended up in the wrong place in the trash, under ``If-Match`` (428 and 412): nobody
    finds it any longer, in any API, until a manager takes it back. 409 with ``reason`` ``published``, ``decided``,
    ``handed_over``, ``open`` or ``in_use`` for one that stays."""
    database = _database(postgres)
    pid, role = await _manager(users, principal, project_id)
    current = await _held(database, principal, pid, document_id, role, _base(settings), if_match)
    did = current["document_id"]
    try:
        put = await trash.put(
            database, pid, did, user_id=principal.user_id, username=principal.username, reason=body.reason
        )
        if not put:
            raise HTTPException(404, "Container not found")
    except trash.Kept as exc:
        raise ApiError(409, str(exc), code=CODE_CONFLICT, details={"reason": exc.reason}) from None
    await audit.record(
        audit_log,
        "documents.trash",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": pid, "document_id": did},
    )
    return Response(status_code=204)


@router.get("/projects/{project_id}/trash", summary="Information containers (extension): the project's trash")
async def trash_list(
    principal: DocumentsPrincipal, project_id: ProjectId, users: UsersDep, postgres: PostgresDep
) -> list[TrashedDocument]:
    """What is in the trash, the latest first and at most 1,000, for a manager."""
    database = _database(postgres)
    pid, _ = await _manager(users, principal, project_id)
    return [TrashedDocument.model_validate(row) for row in await trash.listed(database, pid)]


@router.post(
    "/projects/{project_id}/trash/{document_id}/restore",
    summary="Information containers (extension): take one back from the trash",
)
async def trash_restore(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    response: Response,
) -> dict[str, Any]:
    """A manager takes the document back, with its versions, checksums and journal as they were. Answers with the
    container and its ``ETag``; 409 when another container has its information identifier by now."""
    database = _database(postgres)
    pid, role = await _manager(users, principal, project_id)
    did = _did(document_id)
    try:
        if not await trash.take_back(database, pid, did, principal.username):
            raise HTTPException(404, "The trash has no such document")
    except trash.Taken as exc:
        details = {"field": "information_id"}
        raise ApiError(409, str(exc), code=CODE_CONFLICT, details=details) from None
    await audit.record(
        audit_log,
        "documents.restore",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": pid, "document_id": did},
    )
    found = await _one(database, principal, pid, did, role, _base(settings))
    response.headers["ETag"] = _etag(found)
    return found
