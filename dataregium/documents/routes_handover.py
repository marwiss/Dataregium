# This file was generated with the assistance of an AI coding tool.
"""A project's handover to operation: an extension of the Documents API (ADR 0035, K17, F250 a-F253 a; step 10 e).

Under ``/documents/1.0``:

* ``GET projects/{project_id}/handover``: the project's state (``open``, ``closed``, ``expired``) and its latest
  closing, with the containers the member sees that were handed over and those that were not; for every member.
* ``POST projects/{project_id}/handover``: a manager closes the project, under If-Match. Afterwards every member acts
  as a viewer everywhere in the project; a server administrator may reopen it from the administration.
* ``GET organisations/{organisation_id}/assets/{asset_id}/information``: what has been handed over to the asset from
  every project closed on it, for the organisation's members, and ``…/information/{document_id}/download`` the file.

They need the server's own data in PostgreSQL (F232 a); without it they answer 404. The logic is in
:mod:`dataregium.handover`.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Path, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from dataregium import audit, handover
from dataregium.accounts.roles import Role
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.bcf.binary import file_response
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, StorageDep, UsersDep, client_ip
from dataregium.documents.routes_containers import MAX_PAGE, ProjectId, _database, _etag
from dataregium.errors import CODE_CONFLICT, CODE_VALIDATION, ApiError
from dataregium.ids import is_uuid, normalize_guid
from dataregium.postgres.database import Tx
from dataregium.repos.deps import GitDep
from dataregium.repos.reading import restore

TAG = "Handover (extension)"
router = APIRouter(prefix="/documents/1.0", tags=[TAG])

OrganisationId = Annotated[str, Path(alias="organisation_id", max_length=64)]
AssetId = Annotated[str, Path(alias="asset_id", max_length=64)]
DocumentId = Annotated[str, Path(alias="document_id", max_length=64)]


class HandoverPOST(BaseModel):
    """The closing: until when the project is kept, why, and which information model goes to the asset."""

    model_config = ConfigDict(extra="forbid")

    retain_until: str = Field(
        max_length=10, description="The date the project is kept until, YYYY-MM-DD: today or later, at most 100 years"
    )
    reason: str | None = Field(None, max_length=handover.REASON)
    model_id: str | None = Field(
        None, max_length=64, description="Hand over only this information model's containers; all when left out"
    )


def _id(value: str, what: str) -> str:
    if not is_uuid(value):
        raise HTTPException(404, f"{what} not found")
    return normalize_guid(value)


def _refused(exc: handover.HandoverError) -> ApiError:
    if exc.code == "closed":
        return ApiError(409, str(exc), code=CODE_CONFLICT, details={"state": handover.CLOSED})
    if exc.code == "not_found":
        return ApiError(404, str(exc), code="not_found")
    return ApiError(400, str(exc), code=CODE_VALIDATION, details={"field": exc.field})


def _precondition(message: str) -> ApiError:
    return ApiError(412, message, code="version_conflict", details={"field": "If-Match"})


async def _member(users: UsersDep, user_id: str, project_id: str) -> tuple[str, Role]:
    pid = _id(project_id, "Project")
    role = await users.project_role(user_id, pid)
    if role is None:
        raise HTTPException(404, "Project not found")
    return pid, role


@router.get("/projects/{project_id}/handover", summary="Handover (extension): the project's")
async def handover_get(
    principal: DocumentsPrincipal, project_id: ProjectId, users: UsersDep, postgres: PostgresDep, response: Response
) -> dict[str, Any]:
    """The project's state and its latest closing, for every member; the containers are those the member sees.
    ``actions`` is ``["close"]`` for a manager of an open project."""
    database = _database(postgres)
    pid, role = await _member(users, principal.user_id, project_id)
    found = await handover.view(database, principal.user_id, pid)
    found["actions"] = ["close"] if role is Role.MANAGER and found["state"] == handover.OPEN else []
    response.headers["ETag"] = _etag(found)
    return found


@router.post("/projects/{project_id}/handover", summary="Handover (extension): close the project")
async def handover_post(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    body: HandoverPOST,
    users: UsersDep,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """A manager closes the project with the ETag of ``GET``: 428 without If-Match, 412 with ``field: "If-Match"``
    when the handover has changed since, 409 with ``state`` when the project is closed already, and 400 with
    ``field`` for a ``retain_until`` that is not a date from today to a hundred years on or a ``model_id`` that is
    not the project's. The answer is as ``GET``."""
    database = _database(postgres)
    pid, role = await _member(users, principal.user_id, project_id)
    if role is not Role.MANAGER:
        raise HTTPException(403, "Only a manager of an open project closes it")
    try:
        retain = handover.retain_until(body.retain_until)
    except handover.HandoverError as exc:
        raise _refused(exc) from None
    model_id = body.model_id
    if model_id is not None:
        if not is_uuid(model_id):
            raise _refused(handover.HandoverError("model_id is not an information model", field="model_id"))
        model_id = normalize_guid(model_id)

    async def seen(source: Any) -> str:
        found = await handover.view(source, principal.user_id, pid)
        return _etag({**found, "actions": ["close"] if found["state"] == handover.OPEN else []})

    if if_match is None:
        raise HTTPException(428, "Send If-Match with the handover's ETag")
    if if_match != await seen(database):
        raise _precondition("The project's handover has changed since it was read")

    async def work(tx: Tx) -> None:
        if await seen(tx) != if_match:
            raise _precondition("The project's handover has changed since it was read")
        await handover.close(tx, pid, principal.username, retain=retain, reason=body.reason or None, model_id=model_id)

    try:
        await database.write(work)
    except handover.HandoverError as exc:
        raise _refused(exc) from None
    await audit.record(
        audit_log,
        "project.handover",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": pid, "retain_until": retain, "model_id": model_id},
    )
    found = await handover.view(database, principal.user_id, pid)
    found["actions"] = []
    response.headers["ETag"] = _etag(found)
    return found


def _information(row: dict[str, Any], base: str, organisation_id: str, asset_id: str) -> dict[str, Any]:
    file = None
    if row["file_name"] is not None:
        file = {"file_name": row["file_name"], "size_in_bytes": row["size_in_bytes"], "sha256": row["sha256"]}
    return {
        "project": {"project_id": row["project_id"], "name": row["project_name"], "closed_at": row["closed_at"]},
        "document_id": row["document_id"],
        "information_id": row["information_id"],
        "title": row["title"],
        "container_type": row["container_type"],
        "classification": row["classification"],
        "revision_number": row["revision_number"],
        "code": row["code"],
        "version_index": row["version_index"],
        "handed_over_at": row["handed_over_at"],
        "file": file,
        "links": {
            "download": f"{base}/organisations/{organisation_id}/assets/{asset_id}/information/"
            f"{row['document_id']}/download"
        },
    }


@router.get(
    "/organisations/{organisation_id}/assets/{asset_id}/information",
    summary="Handover (extension): what an asset has been handed",
)
async def asset_information(
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    asset_id: AssetId,
    postgres: PostgresDep,
    settings: SettingsDep,
    request: Request,
    response: Response,
    top: Annotated[int, Query(alias="$top", ge=1, le=MAX_PAGE)] = MAX_PAGE,
    skip: Annotated[int, Query(alias="$skip", ge=0, le=10_000_000)] = 0,
) -> list[dict[str, Any]]:
    """The revisions handed over to the asset from every project closed on it, by project, for the members of the
    asset's organisation, who need not be members of the projects (F252 a); 404 for anyone else. A fuller page has
    ``X-Total-Count`` and ``Link: rel="next"``."""
    database = _database(postgres)
    oid, aid = _id(organisation_id, "Organisation"), _id(asset_id, "Asset")
    rows = await database.run(handover.ASSET_INFORMATION, principal.user_id, oid, aid, top, skip)
    if not rows and skip == 0 and not await database.one(_ASSET_SEEN, principal.user_id, oid, aid):
        raise HTTPException(404, "Asset not found")
    base = f"{settings.public_url.rstrip('/')}/documents/1.0"
    total = int(rows[0]["total"]) if rows else 0
    response.headers["X-Total-Count"] = str(total)
    if skip + len(rows) < total:
        following = request.url.include_query_params(**{"$skip": str(skip + len(rows)), "$top": str(top)})
        response.headers["Link"] = f'<{following}>; rel="next"'
    return [_information(row, base, oid, aid) for row in rows]


_ASSET_SEEN = """
SELECT 1 FROM organisation_members om JOIN assets a ON a.organisation_id = om.organisation_id
WHERE om.user_id = $1 AND om.organisation_id = $2 AND a.id = $3
"""


@router.get(
    "/organisations/{organisation_id}/assets/{asset_id}/information/{document_id}/download",
    summary="Handover (extension): a handed-over version's file",
    response_class=StreamingResponse,
)
async def asset_information_download(
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    asset_id: AssetId,
    document_id: DocumentId,
    postgres: PostgresDep,
    storage: StorageDep,
    git: GitDep,
) -> StreamingResponse:
    """The file of the version handed over to the asset, for the members of its organisation; 404 otherwise."""
    database = _database(postgres)
    oid, aid, did = _id(organisation_id, "Organisation"), _id(asset_id, "Asset"), _id(document_id, "Document")
    row = await database.one(handover.ASSET_FILE, principal.user_id, oid, aid, did)
    if row is None:
        raise HTTPException(404, "Document not found")
    await restore(
        git,
        storage,
        storage_key=row["storage_key"],
        project_id=row["project_id"],
        document_id=row["document_id"],
        file_name=row["file_name"],
        commit=row["commit"],
    )
    return file_response(storage, row["storage_key"], media_type="application/octet-stream", filename=row["file_name"])
