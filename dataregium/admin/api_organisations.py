# This file was generated with the assistance of an AI coding tool.
"""The organisations and assets in the JSON administration API (ADR 0035, F243; step 10 d3).

For an administrator, as the rest of ``/admin/api``: lists answer ``{"items": [...], "total": n}``, a delete needs an
authentication from the last ten minutes, and every write leaves an audit event. They need the server's own data in
PostgreSQL; without it they answer 404.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from dataregium import organisations
from dataregium.admin.api import IdPath, _listing, _record
from dataregium.auth.dependencies import AdminPrincipal, FreshAdminPrincipal
from dataregium.deps import AuditLogDep, PostgresDep
from dataregium.errors import CODE_CONFLICT, CODE_VALIDATION, ApiError
from dataregium.ids import is_uuid, normalize_guid
from dataregium.postgres.database import Postgres

router = APIRouter(prefix="/admin/api", tags=["Administration (extension)"])


class OrganisationBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=organisations.NAME)
    description: str | None = Field(None, max_length=organisations.DESCRIPTION)


class OrganisationPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=1, max_length=organisations.NAME)
    description: str | None = Field(None, max_length=organisations.DESCRIPTION)


class RoleBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["member", "manager"]


class LinkBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organisation_id: str | None = Field(None, max_length=64)
    asset_id: str | None = Field(None, max_length=64)


def _database(postgres: Postgres | None) -> Postgres:
    if postgres is None:
        raise HTTPException(404, "Organisations need the server's own data in PostgreSQL")
    return postgres


def _id(value: str | None, what: str) -> str:
    if value is None or not is_uuid(value):
        raise HTTPException(404, f"{what} not found")
    return normalize_guid(value)


def _failed(exc: organisations.OrganisationError) -> Exception:
    details = {"field": exc.field} if exc.field else None
    if exc.status == 404:
        return HTTPException(404, str(exc).capitalize())
    code = CODE_CONFLICT if exc.status == 409 else CODE_VALIDATION
    return ApiError(exc.status, str(exc).capitalize(), code=code, details=details)


async def _detail(database: Postgres, organisation_id: str) -> dict[str, Any]:
    found = await organisations.detail(database, organisation_id)
    if found is None:
        raise HTTPException(404, "Organisation not found")
    return found


@router.get("/organisations", summary="Administration (extension): organisations")
async def organisations_list(principal: AdminPrincipal, postgres: PostgresDep) -> dict[str, Any]:
    database = _database(postgres)
    found = [await _detail(database, row["organisation_id"]) for row in await organisations.all_organisations(database)]
    return _listing(found)


@router.post("/organisations", status_code=201, summary="Administration (extension): create an organisation")
async def organisation_create(
    request: Request, principal: AdminPrincipal, body: OrganisationBody, postgres: PostgresDep, audit_log: AuditLogDep
) -> dict[str, Any]:
    database = _database(postgres)
    try:
        oid = await organisations.create(database, body.name, body.description, principal.username)
    except organisations.OrganisationError as exc:
        raise _failed(exc) from None
    await _record(request, audit_log, principal, "organisation.create", organisation_id=oid)
    return await _detail(database, oid)


@router.get("/organisations/{organisation_id}", summary="Administration (extension): one organisation")
async def organisation_get(principal: AdminPrincipal, organisation_id: IdPath, postgres: PostgresDep) -> dict[str, Any]:
    return await _detail(_database(postgres), _id(organisation_id, "Organisation"))


@router.patch("/organisations/{organisation_id}", summary="Administration (extension): change an organisation")
async def organisation_patch(
    request: Request,
    principal: AdminPrincipal,
    organisation_id: IdPath,
    body: OrganisationPatch,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    database = _database(postgres)
    oid = _id(organisation_id, "Organisation")
    try:
        await organisations.change(database, oid, body.model_dump(exclude_unset=True), principal.username)
    except organisations.OrganisationError as exc:
        raise _failed(exc) from None
    await _record(request, audit_log, principal, "organisation.update", organisation_id=oid)
    return await _detail(database, oid)


@router.delete(
    "/organisations/{organisation_id}", status_code=204, summary="Administration (extension): delete an organisation"
)
async def organisation_delete(
    request: Request,
    principal: FreshAdminPrincipal,
    organisation_id: IdPath,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
) -> Response:
    """Its assets, members and teams go with it; 409 while a project, a requirement or a type library names it."""
    database = _database(postgres)
    oid = _id(organisation_id, "Organisation")
    try:
        await organisations.delete(database, oid)
    except organisations.OrganisationError as exc:
        raise _failed(exc) from None
    await _record(request, audit_log, principal, "organisation.delete", organisation_id=oid)
    return Response(status_code=204)


@router.put("/organisations/{organisation_id}/members/{user_id}", summary="Administration (extension): a member")
async def organisation_member_put(
    request: Request,
    principal: AdminPrincipal,
    organisation_id: IdPath,
    user_id: IdPath,
    body: RoleBody,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    database = _database(postgres)
    oid, uid = _id(organisation_id, "Organisation"), _id(user_id, "User")
    try:
        await organisations.set_member(database, oid, uid, body.role)
    except organisations.OrganisationError as exc:
        raise _failed(exc) from None
    await _record(
        request, audit_log, principal, "organisation.member", organisation_id=oid, user_id=uid, role=body.role
    )
    return await _detail(database, oid)


@router.delete(
    "/organisations/{organisation_id}/members/{user_id}", summary="Administration (extension): remove a member"
)
async def organisation_member_delete(
    request: Request,
    principal: AdminPrincipal,
    organisation_id: IdPath,
    user_id: IdPath,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    database = _database(postgres)
    oid, uid = _id(organisation_id, "Organisation"), _id(user_id, "User")
    await _detail(database, oid)
    await organisations.remove_member(database, oid, uid)
    await _record(request, audit_log, principal, "organisation.member_remove", organisation_id=oid, user_id=uid)
    return await _detail(database, oid)


@router.put("/organisations/{organisation_id}/teams/{team_id}", summary="Administration (extension): a team in it")
async def organisation_team_put(
    request: Request,
    principal: AdminPrincipal,
    organisation_id: IdPath,
    team_id: IdPath,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    database = _database(postgres)
    oid = _id(organisation_id, "Organisation")
    try:
        await organisations.add_team(database, oid, team_id)
    except organisations.OrganisationError as exc:
        raise _failed(exc) from None
    await _record(request, audit_log, principal, "organisation.team", organisation_id=oid, team_id=team_id)
    return await _detail(database, oid)


@router.delete(
    "/organisations/{organisation_id}/teams/{team_id}", summary="Administration (extension): take a team out"
)
async def organisation_team_delete(
    request: Request,
    principal: AdminPrincipal,
    organisation_id: IdPath,
    team_id: IdPath,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    database = _database(postgres)
    oid = _id(organisation_id, "Organisation")
    await _detail(database, oid)
    await organisations.remove_team(database, oid, team_id)
    await _record(request, audit_log, principal, "organisation.team_remove", organisation_id=oid, team_id=team_id)
    return await _detail(database, oid)


@router.post(
    "/organisations/{organisation_id}/assets", status_code=201, summary="Administration (extension): create an asset"
)
async def asset_create(
    request: Request,
    principal: AdminPrincipal,
    organisation_id: IdPath,
    body: OrganisationBody,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    database = _database(postgres)
    oid = _id(organisation_id, "Organisation")
    try:
        aid = await organisations.create_asset(database, oid, body.name, body.description, principal.username)
    except organisations.OrganisationError as exc:
        raise _failed(exc) from None
    await _record(request, audit_log, principal, "asset.create", organisation_id=oid, asset_id=aid)
    return await database.one(organisations.ASSET, aid) or {}


@router.patch("/assets/{asset_id}", summary="Administration (extension): change an asset")
async def asset_patch(
    request: Request,
    principal: AdminPrincipal,
    asset_id: IdPath,
    body: OrganisationPatch,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    database = _database(postgres)
    aid = _id(asset_id, "Asset")
    try:
        await organisations.change_asset(database, aid, body.model_dump(exclude_unset=True), principal.username)
    except organisations.OrganisationError as exc:
        raise _failed(exc) from None
    await _record(request, audit_log, principal, "asset.update", asset_id=aid)
    return await database.one(organisations.ASSET, aid) or {}


@router.delete("/assets/{asset_id}", status_code=204, summary="Administration (extension): delete an asset")
async def asset_delete(
    request: Request, principal: FreshAdminPrincipal, asset_id: IdPath, postgres: PostgresDep, audit_log: AuditLogDep
) -> Response:
    """409 while a project, a requirement or a type library names it."""
    database = _database(postgres)
    aid = _id(asset_id, "Asset")
    try:
        await organisations.delete_asset(database, aid)
    except organisations.OrganisationError as exc:
        raise _failed(exc) from None
    await _record(request, audit_log, principal, "asset.delete", asset_id=aid)
    return Response(status_code=204)


@router.get("/projects/{project_id}/organisation", summary="Administration (extension): a project's organisation")
async def project_organisation_get(
    principal: AdminPrincipal, project_id: IdPath, postgres: PostgresDep
) -> dict[str, Any]:
    return await organisations.of_project(_database(postgres), _id(project_id, "Project"))


@router.put("/projects/{project_id}/organisation", summary="Administration (extension): link a project")
async def project_organisation_put(
    request: Request,
    principal: AdminPrincipal,
    project_id: IdPath,
    body: LinkBody,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    """The project's organisation and, optionally, one of its assets; ``null`` for both unlinks it. The
    organisation's OIR, and the asset's AIR, then reach the project's containers."""
    database = _database(postgres)
    pid = _id(project_id, "Project")
    oid = normalize_guid(body.organisation_id) if body.organisation_id and is_uuid(body.organisation_id) else None
    aid = normalize_guid(body.asset_id) if body.asset_id and is_uuid(body.asset_id) else None
    if (body.organisation_id and oid is None) or (body.asset_id and aid is None):
        raise ApiError(400, "Not an id", code=CODE_VALIDATION)
    try:
        await organisations.link_project(database, pid, oid, aid)
    except organisations.OrganisationError as exc:
        raise _failed(exc) from None
    await _record(
        request, audit_log, principal, "project.organisation", project_id=pid, organisation_id=oid, asset_id=aid
    )
    return await organisations.of_project(database, pid)
