# This file was generated with the assistance of an AI coding tool.
"""Admin pages for organisations and assets (ADR 0035, F243; step 10 d3): list and create, and on an organisation's
page its name, assets, members, teams and projects, and deletion. A project is linked on its own page."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Request
from fastapi.responses import Response

from dataregium import organisations
from dataregium.admin.access import (
    AdminDep,
    AdminForm,
    admin_context,
    not_found,
    password_confirmed,
    redirect_with_notice,
    text,
)
from dataregium.deps import AuditLogDep, PostgresDep, UsersDep
from dataregium.ids import is_uuid, normalize_guid
from dataregium.postgres.database import Postgres
from dataregium.ui.templating import render

router = APIRouter(prefix="/admin/organisations", include_in_schema=False)

OrganisationId = Annotated[str, Path(alias="organisation_id", max_length=64)]


def _notice(exc: organisations.OrganisationError) -> str:
    if exc.status == 409:
        return "name_taken" if exc.field == "name" else "in_use"
    return "invalid"


def _uuid(value: str) -> str | None:
    return normalize_guid(value) if is_uuid(value) else None


@router.get("")
async def organisations_list(request: Request, admin: AdminDep, postgres: PostgresDep) -> Response:
    form = AdminForm(request, admin, "admin-organisation-new")
    found = await organisations.all_organisations(postgres) if postgres is not None else []
    return render(
        request,
        "admin/organisations.html",
        admin_context(
            request,
            admin,
            "organisations",
            organisations=found,
            available=postgres is not None,
            form_token=form.token(),
        ),
    )


@router.post("")
async def organisation_create(
    request: Request, admin: AdminDep, postgres: PostgresDep, audit_log: AuditLogDep
) -> Response:
    form = AdminForm(request, admin, "admin-organisation-new")
    data = await request.form()
    if not form.check(data.get("form_token")):
        return redirect_with_notice("/admin/organisations", "form_expired")
    if postgres is None:
        raise not_found()
    try:
        oid = await organisations.create(
            postgres, text(data, "name"), text(data, "description", max_length=4000), admin.user.username
        )
    except organisations.OrganisationError as exc:
        return redirect_with_notice("/admin/organisations", _notice(exc))
    await form.record(audit_log, "organisation.create", organisation_id=oid)
    return redirect_with_notice(f"/admin/organisations/{oid}", "created")


async def _found(postgres: Postgres | None, organisation_id: str) -> tuple[Postgres, dict]:
    oid = _uuid(organisation_id)
    if postgres is None or oid is None:
        raise not_found()
    found = await organisations.detail(postgres, oid)
    if found is None:
        raise not_found()
    return postgres, found


@router.get("/{organisation_id}")
async def organisation_page(
    request: Request, admin: AdminDep, organisation_id: OrganisationId, postgres: PostgresDep, users: UsersDep
) -> Response:
    database, found = await _found(postgres, organisation_id)
    form = AdminForm(request, admin, "admin-organisation", found["organisation_id"])
    members = {row["user_id"] for row in found["members"]}
    teams = {row["team_id"] for row in found["teams"]}
    return render(
        request,
        "admin/organisation.html",
        admin_context(
            request,
            admin,
            "organisations",
            organisation=found,
            other_users=[u for u in await users.search(limit=1000) if u.id not in members],
            other_teams=[
                {**row, "label": f"{row['name']} ({row['project_name']})"}
                for row in await database.run(organisations.ALL_TEAMS)
                if row["team_id"] not in teams
            ],
            roles=list(organisations.ROLES),
            form_token=form.token(),
        ),
    )


@router.post("/{organisation_id}")
async def organisation_action(
    request: Request,
    admin: AdminDep,
    organisation_id: OrganisationId,
    postgres: PostgresDep,
    users: UsersDep,
    audit_log: AuditLogDep,
) -> Response:
    database, found = await _found(postgres, organisation_id)
    oid = found["organisation_id"]
    form = AdminForm(request, admin, "admin-organisation", oid)
    data = await request.form()
    page = f"/admin/organisations/{oid}"
    if not form.check(data.get("form_token")):
        return redirect_with_notice(page, "form_expired")
    action = text(data, "action", max_length=32)
    try:
        if action == "rename":
            given = {"name": text(data, "name"), "description": text(data, "description", max_length=4000)}
            await organisations.change(database, oid, given, admin.user.username)
            await form.record(audit_log, "organisation.update", organisation_id=oid)
            return redirect_with_notice(page, "saved")
        if action == "member":
            user_id, role = _uuid(text(data, "user_id", max_length=64)), text(data, "role", max_length=16)
            if user_id is None:
                return redirect_with_notice(page, "invalid")
            await organisations.set_member(database, oid, user_id, role)
            await form.record(audit_log, "organisation.member", organisation_id=oid, user_id=user_id, role=role)
            return redirect_with_notice(page, "member_saved")
        if action == "remove_member":
            user_id = _uuid(text(data, "user_id", max_length=64))
            if user_id is not None:
                await organisations.remove_member(database, oid, user_id)
                await form.record(audit_log, "organisation.member_remove", organisation_id=oid, user_id=user_id)
            return redirect_with_notice(page, "member_removed")
        if action == "team":
            team_id = text(data, "team_id", max_length=64)
            await organisations.add_team(database, oid, team_id)
            await form.record(audit_log, "organisation.team", organisation_id=oid, team_id=team_id)
            return redirect_with_notice(page, "saved")
        if action == "remove_team":
            team_id = text(data, "team_id", max_length=64)
            await organisations.remove_team(database, oid, team_id)
            await form.record(audit_log, "organisation.team_remove", organisation_id=oid, team_id=team_id)
            return redirect_with_notice(page, "saved")
        if action == "asset":
            name, description = text(data, "asset_name"), text(data, "asset_description", max_length=4000)
            asset_id = await organisations.create_asset(database, oid, name, description, admin.user.username)
            await form.record(audit_log, "asset.create", organisation_id=oid, asset_id=asset_id)
            return redirect_with_notice(page, "created")
        if action == "remove_asset":
            asset_id = _uuid(text(data, "asset_id", max_length=64))
            if asset_id is None or asset_id not in {row["asset_id"] for row in found["assets"]}:
                return redirect_with_notice(page, "invalid")
            await organisations.delete_asset(database, asset_id)
            await form.record(audit_log, "asset.delete", asset_id=asset_id)
            return redirect_with_notice(page, "deleted")
        if action == "delete":
            if not await password_confirmed(request, users, admin.user, data.get("confirm_password")):
                return redirect_with_notice(page, "wrong_password")
            await organisations.delete(database, oid)
            await form.record(audit_log, "organisation.delete", organisation_id=oid)
            return redirect_with_notice("/admin/organisations", "deleted")
    except organisations.OrganisationError as exc:
        return redirect_with_notice(page, _notice(exc))
    return redirect_with_notice(page, "invalid")
