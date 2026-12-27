# This file was generated with the assistance of an AI coding tool.
"""Admin pages for projects: list, create, rename, members and roles, BCF extensions, checks, AI policy, deletion."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Path, Request
from fastapi.responses import Response

from dataregium import handover as handovers
from dataregium import modules, organisations
from dataregium.accounts.roles import Role
from dataregium.admin.access import (
    AdminDep,
    AdminForm,
    admin_context,
    lines,
    not_found,
    password_confirmed,
    redirect_with_notice,
    text,
)
from dataregium.admin.queries import FiguresDep
from dataregium.deps import AuditLogDep, ProjectsDep, UsersDep, get_postgres
from dataregium.ids import is_uuid, normalize_guid
from dataregium.store.accounts.postgres import ifc_runs_off, set_ifc_runs_off
from dataregium.store.accounts.projects import AI_POLICIES, EXTENSION_LISTS, PRAXI_STATUSES, AccountError, Project
from dataregium.store.protocols import ProjectStore
from dataregium.ui.i18n import tr, tr_error
from dataregium.ui.links import dataspatium_link
from dataregium.ui.templating import render

router = APIRouter(prefix="/admin/projects", include_in_schema=False)

ProjectId = Annotated[str, Path(alias="project_id", max_length=64)]
ROLES = [role.value for role in Role]


async def _project_page(
    request: Request,
    admin: AdminDep,
    project: Project,
    projects: ProjectStore,
    users: UsersDep,
    error: str | None = None,
    status_code: int = 200,
) -> Response:
    form = AdminForm(request, admin, "admin-project", project.project_id)
    members = await projects.members(project.project_id)
    member_ids = {user.id for user, _ in members}
    extensions = await projects.extensions(project.project_id) or {}
    postgres = get_postgres(request)
    links: list[tuple[str, str]] = []
    linked = ""
    closing = await postgres.one(handovers.RECORD, project.project_id) if postgres is not None else None
    if postgres is not None:  # an organisation, or one of its assets (step 10 d3)
        for organisation in await organisations.all_organisations(postgres):
            oid = organisation["organisation_id"]
            links.append((oid, organisation["name"]))
            for asset in await postgres.run(organisations.ASSETS, oid):
                links.append((f"{oid}:{asset['asset_id']}", f"{organisation['name']} / {asset['name']}"))
        held = await organisations.of_project(postgres, project.project_id)
        if held["organisation"]:
            linked = held["organisation"]["organisation_id"]
            if held["asset"]:
                linked += ":" + held["asset"]["asset_id"]
    return render(
        request,
        "admin/project.html",
        admin_context(
            request,
            admin,
            "projects",
            project=project,
            members=members,
            other_users=[u for u in await users.search(limit=1000) if u.id not in member_ids],
            roles=ROLES,
            # (name, value); the page labels each list with t("admin.project.ext.<name>")
            extensions=[(name, "\n".join(extensions.get(name, []))) for name in EXTENSION_LISTS],
            organisation_links=links,
            organisation_linked=linked,
            organisations_available=postgres is not None,
            # None where the server does not offer heavy work on models (ADR 0043)
            ifc_runs=not await ifc_runs_off(postgres, project.project_id)
            if postgres is not None and request.app.state.settings.ifc_runs_on
            else None,
            trash=await modules.trash_of(request.app.state, project.project_id),
            handover=closing,  # the latest closing (K17), also one that was reopened
            form_token=form.token(),
            error=error,
            may_open=admin.user.id in member_ids,  # the project's own page is its members'
            dataspatium_link=dataspatium_link(request.app.state.settings, project_id=project.project_id),
        ),
        status_code=status_code,
    )


@router.get("")
async def projects_list(request: Request, admin: AdminDep, projects: ProjectsDep, figures: FiguresDep) -> Response:
    postgres = get_postgres(request)
    return render(
        request,
        "admin/projects.html",
        admin_context(
            request,
            admin,
            "projects",
            projects=await projects.all(),
            stats=await figures.project_stats(),
            # closed and expired projects are marked; an expired one is the administrator's to delete (F251 a)
            handover_states=await handovers.states(postgres) if postgres is not None else {},
        ),
    )


def _new_page(
    request: Request, admin: AdminDep, name: str = "", error: str | None = None, *, taken: bool = False
) -> Response:
    form = AdminForm(request, admin, "admin-project-new")
    return render(
        request,
        "admin/project_new.html",
        admin_context(request, admin, "projects", form_token=form.token(), error=error, typed_name=name, taken=taken),
        status_code=400 if error else 200,
    )


@router.get("/new")
async def project_new(request: Request, admin: AdminDep) -> Response:
    return _new_page(request, admin)


@router.post("")
async def project_create(request: Request, admin: AdminDep, projects: ProjectsDep, audit_log: AuditLogDep) -> Response:
    form = AdminForm(request, admin, "admin-project-new")
    data = await request.form()
    name = text(data, "name", max_length=200)
    if not form.check(data.get("form_token")):
        return _new_page(request, admin, name, tr(request, "notice.form_expired"))
    if text(data, "same_name", max_length=200) != name and any(  # two of one name are allowed, once it is meant
        project.name.casefold() == name.casefold() for project in await projects.all()
    ):
        return _new_page(request, admin, name, tr(request, "admin.project_new.taken", name=name), taken=True)
    try:
        project = await projects.create(name)
    except AccountError as exc:
        return _new_page(request, admin, name, tr_error(request, exc))
    await form.record(audit_log, "project.create", project_id=project.project_id)
    return redirect_with_notice(f"/admin/projects/{project.project_id}", "created")


@router.get("/{project_id}")
async def project_page(
    request: Request, admin: AdminDep, project_id: ProjectId, projects: ProjectsDep, users: UsersDep
) -> Response:
    project = await projects.get(normalize_guid(project_id)) if is_uuid(project_id) else None
    if project is None:
        raise not_found()
    return await _project_page(request, admin, project, projects, users)


@router.post("/{project_id}")
async def project_action(
    request: Request,
    admin: AdminDep,
    project_id: ProjectId,
    projects: ProjectsDep,
    users: UsersDep,
    audit_log: AuditLogDep,
) -> Response:
    project = await projects.get(normalize_guid(project_id)) if is_uuid(project_id) else None
    if project is None:
        raise not_found()
    form = AdminForm(request, admin, "admin-project", project.project_id)
    data = await request.form()
    page = f"/admin/projects/{project.project_id}"
    if not form.check(data.get("form_token")):
        return redirect_with_notice(page, "form_expired")
    action = text(data, "action", max_length=32)

    try:
        if action == "rename":
            await projects.rename(project.project_id, text(data, "name", max_length=200))
            await form.record(audit_log, "project.rename", project_id=project.project_id)
            return redirect_with_notice(page, "saved")

        if action == "member":
            user_id, role = text(data, "user_id", max_length=64), text(data, "role", max_length=32)
            if role not in ROLES or not is_uuid(user_id):
                return redirect_with_notice(page, "invalid")
            await projects.set_member(project.project_id, user_id, Role(role))
            await form.record(audit_log, "membership.set", user_id=user_id, project_id=project.project_id, role=role)
            return redirect_with_notice(page, "member_saved")

        if action == "remove_member":
            user_id = text(data, "user_id", max_length=64)
            if is_uuid(user_id):
                await projects.remove_member(project.project_id, user_id)
                await form.record(audit_log, "membership.remove", user_id=user_id, project_id=project.project_id)
            return redirect_with_notice(page, "member_removed")

        if action == "extensions":
            values = {name: lines(data, name, max_items=200, max_length=100) for name in EXTENSION_LISTS}
            await projects.set_extensions(project.project_id, values)
            await form.record(audit_log, "project.extensions", project_id=project.project_id)
            return redirect_with_notice(page, "extensions_saved")

        if action == "praxi_statuses":  # the ready set for topic_status; the other lists stay as they are
            kept = await projects.extensions(project.project_id) or {}
            values = {name: list(kept.get(name, [])) for name in EXTENSION_LISTS}
            await projects.set_extensions(project.project_id, values | {"topic_status": list(PRAXI_STATUSES)})
            await form.record(audit_log, "project.extensions", project_id=project.project_id, preset="praxi")
            return redirect_with_notice(page, "extensions_saved")

        if action == "checks":
            block = data.get("block_on_validation_errors") == "on"
            await projects.set_block_on_validation_errors(project.project_id, block)
            ordered: dict[str, bool] = {}
            postgres = get_postgres(request)
            if postgres is not None and request.app.state.settings.ifc_runs_on:
                ordered["ifc_runs"] = data.get("ifc_runs") == "on"
                await set_ifc_runs_off(postgres, project.project_id, not ordered["ifc_runs"])
            await form.record(
                audit_log, "project.checks", project_id=project.project_id, block_on_validation_errors=block, **ordered
            )
            return redirect_with_notice(page, "saved")

        if action == "organisation":
            postgres = get_postgres(request)
            chosen = text(data, "organisation", max_length=140)
            oid, _, aid = chosen.partition(":")
            if postgres is None or (oid and not is_uuid(oid)) or (aid and not is_uuid(aid)):
                return redirect_with_notice(page, "invalid")
            try:
                await organisations.link_project(
                    postgres,
                    project.project_id,
                    normalize_guid(oid) if oid else None,
                    normalize_guid(aid) if aid else None,
                )
            except organisations.OrganisationError:
                return redirect_with_notice(page, "invalid")
            await form.record(
                audit_log,
                "project.organisation",
                project_id=project.project_id,
                organisation_id=oid or None,
                asset_id=aid or None,
            )
            return redirect_with_notice(page, "saved")

        if action == "ai_policy":
            policy = text(data, "ai_policy", max_length=16)
            if policy not in AI_POLICIES:
                return redirect_with_notice(page, "invalid")
            await projects.set_ai_policy(project.project_id, policy)
            await form.record(audit_log, "project.ai_policy", project_id=project.project_id, ai_policy=policy)
            return redirect_with_notice(page, "saved")

        if action == "approval":
            another = data.get("approval_by_another") == "on"
            await projects.set_approval_by_another(project.project_id, another)
            await form.record(audit_log, "project.approval", project_id=project.project_id, approval_by_another=another)
            return redirect_with_notice(page, "saved")

        if action == "reopen":  # a closed project open again, with the reason in each container's journal (F253 a)
            postgres = get_postgres(request)
            reason = text(data, "reopen_reason", max_length=handovers.REASON).strip()
            if postgres is None:
                return redirect_with_notice(page, "invalid")
            if not reason:
                return redirect_with_notice(page, "reason_missing")

            async def work(tx: Any) -> bool:
                return await handovers.reopen(tx, project.project_id, admin.user.username, reason)

            if not await postgres.write(work):
                return redirect_with_notice(page, "invalid")
            await form.record(audit_log, "project.reopen", project_id=project.project_id)
            return redirect_with_notice(page, "saved")

        if action == "purge":  # a document in the trash, for good (F312 a)
            document_id = text(data, "document_id", max_length=64)
            if get_postgres(request) is None or not is_uuid(document_id):
                return redirect_with_notice(page, "invalid")
            if not await password_confirmed(request, users, admin.user, data.get("confirm_password")):
                return redirect_with_notice(page, "wrong_password")
            try:
                held = await modules.purge(request.app.state, project.project_id, document_id)
            except modules.Busy:
                return redirect_with_notice(page, "purge_busy")
            if held is None:
                return redirect_with_notice(page, "invalid")
            await form.record(audit_log, "document.purge", project_id=project.project_id, **held)
            return redirect_with_notice(page, "purged")

        if action == "delete":
            if not await password_confirmed(request, users, admin.user, data.get("confirm_password")):
                return redirect_with_notice(page, "wrong_password")
            await modules.delete_project(request.app.state, projects, project.project_id)
            await form.record(audit_log, "project.delete", project_id=project.project_id, name=project.name)
            return redirect_with_notice("/admin/projects", "deleted")
    except AccountError as exc:
        return await _project_page(
            request, admin, project, projects, users, error=tr_error(request, exc), status_code=400
        )

    return redirect_with_notice(page, "invalid")
