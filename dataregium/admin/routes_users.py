# This file was generated with the assistance of an AI coding tool.
"""Admin pages for users: list, create, edit, project roles, password reset, sessions, deletion."""

from __future__ import annotations

import secrets
from typing import Annotated, Any

from fastapi import APIRouter, Path, Query, Request
from fastapi.responses import Response

from dataregium.accounts.roles import Role
from dataregium.admin.access import (
    AdminDep,
    AdminForm,
    admin_context,
    as_typed,
    flag,
    not_found,
    password_confirmed,
    redirect_with_notice,
    text,
)
from dataregium.admin.queries import FiguresDep
from dataregium.auth.dependencies import TokensDep
from dataregium.deps import AuditLogDep, ProjectsDep, UsersDep
from dataregium.ids import is_uuid
from dataregium.store.accounts.sessions import WebSessionsDep
from dataregium.store.accounts.two_step import PostgresTwoStep, TwoStepDep
from dataregium.store.accounts.users import AccountError, User
from dataregium.store.protocols import ProjectStore, UserStore, WebSessionStore
from dataregium.ui.i18n import tr, tr_error
from dataregium.ui.templating import render

router = APIRouter(prefix="/admin/users", include_in_schema=False)

UserId = Annotated[str, Path(alias="user_id", max_length=64)]
ROLES = [role.value for role in Role]


def generated_password() -> str:
    return secrets.token_urlsafe(18)


async def _user_page(
    request: Request,
    admin: AdminDep,
    user: User,
    users: UserStore,
    projects: ProjectStore,
    sessions: WebSessionStore,
    error: str | None = None,
    status_code: int = 200,
    second: PostgresTwoStep | None = None,
    typed: dict[str, Any] | None = None,
) -> Response:
    form = AdminForm(request, admin, "admin-user", user.id)
    held = await second.get(user.id) if second is not None else None
    memberships = await users.memberships(user.id)
    member_of = {project_id for project_id, _, _ in memberships}
    return render(
        request,
        "admin/user.html",
        admin_context(
            request,
            admin,
            "users",
            user=user,
            memberships=memberships,
            other_projects=[p for p in await projects.all() if p.project_id not in member_of],
            roles=ROLES,
            web_sessions=await sessions.live(user_id=user.id),
            form_token=form.token(),
            is_self=user.id == admin.user.id,
            two_step_on=held is not None and held.enabled,
            error=error,
            typed=typed,
        ),
        status_code=status_code,
    )


@router.get("")
async def users_list(
    request: Request, admin: AdminDep, users: UsersDep, figures: FiguresDep, q: str | None = Query(None, max_length=100)
) -> Response:
    found = await users.search(query=(q or "").strip() or None)
    return render(
        request,
        "admin/users.html",
        admin_context(request, admin, "users", users=found, q=q or "", memberships=await figures.membership_counts()),
    )


async def _new_page(
    request: Request, admin: AdminDep, projects: ProjectStore, typed: Any = None, error: str | None = None
) -> Response:
    """The form of a new user, with what was typed when it is refused; never the password."""
    form = AdminForm(request, admin, "admin-user-new")
    names = ("username", "full_name", "email", "project_id", "role")
    values = {name: text(typed, name) for name in names} if typed is not None else {}
    boxes = {
        name: name != "is_admin" if typed is None else flag(typed, name)  # a new user changes the password
        for name in ("is_admin", "must_change_password")
    }
    return render(
        request,
        "admin/user_new.html",
        admin_context(
            request,
            admin,
            "users",
            form_token=form.token(),
            error=error,
            typed=values,
            boxes=boxes,
            projects=[(project.project_id, project.name) for project in await projects.all()],
            roles=ROLES,
        ),
        status_code=400 if error else 200,
    )


@router.get("/new")
async def user_new(request: Request, admin: AdminDep, projects: ProjectsDep) -> Response:
    return await _new_page(request, admin, projects)


@router.post("")
async def user_create(
    request: Request, admin: AdminDep, users: UsersDep, projects: ProjectsDep, audit_log: AuditLogDep
) -> Response:
    """A new user, and when a project is chosen its member from the start (F340 a)."""
    form = AdminForm(request, admin, "admin-user-new")
    data = await request.form()
    if not form.check(data.get("form_token")):
        return await _new_page(request, admin, projects, data, tr(request, "notice.form_expired"))
    project_id, role = text(data, "project_id", max_length=64), text(data, "role", max_length=32)
    if project_id and (role not in ROLES or project_id not in {project.project_id for project in await projects.all()}):
        return await _new_page(request, admin, projects, data, tr(request, "notice.invalid"))
    password = as_typed(data, "password")
    generated = not password
    if generated:
        password = generated_password()
    try:
        user = await users.create(
            text(data, "username", max_length=128),
            password,
            email=text(data, "email", max_length=200) or None,
            full_name=text(data, "full_name", max_length=200) or None,
            is_admin=flag(data, "is_admin"),
            must_change_password=flag(data, "must_change_password") or generated,
        )
    except AccountError as exc:
        return await _new_page(request, admin, projects, data, tr_error(request, exc))
    await form.record(audit_log, "user.create", user_id=user.id, is_admin=user.is_admin)
    if project_id:
        await projects.set_member(project_id, user.id, Role(role))
        await form.record(audit_log, "membership.set", user_id=user.id, project_id=project_id, role=role)
    if generated:
        return render(
            request,
            "admin/secret.html",
            admin_context(
                request,
                admin,
                "users",
                title=tr(request, "admin.secret.password_for", user=user.username),
                lead=tr(request, "admin.secret.password_lead"),
                secret=password,
                back_url=f"/admin/users/{user.id}",
                back_text=tr(request, "admin.secret.open_user"),
            ),
        )
    return redirect_with_notice(f"/admin/users/{user.id}", "created")


@router.get("/{user_id}")
async def user_page(
    request: Request,
    admin: AdminDep,
    user_id: UserId,
    users: UsersDep,
    projects: ProjectsDep,
    sessions: WebSessionsDep,
    second: TwoStepDep,
) -> Response:
    user = await users.get(user_id) if is_uuid(user_id) else None
    if user is None:
        raise not_found()
    return await _user_page(request, admin, user, users, projects, sessions, second=second)


@router.post("/{user_id}")
async def user_action(
    request: Request,
    admin: AdminDep,
    user_id: UserId,
    users: UsersDep,
    projects: ProjectsDep,
    sessions: WebSessionsDep,
    tokens: TokensDep,
    audit_log: AuditLogDep,
    second: TwoStepDep,
) -> Response:
    user = await users.get(user_id) if is_uuid(user_id) else None
    if user is None:
        raise not_found()
    form = AdminForm(request, admin, "admin-user", user.id)
    data = await request.form()
    page = f"/admin/users/{user.id}"
    if not form.check(data.get("form_token")):
        return redirect_with_notice(page, "form_expired")
    action = text(data, "action", max_length=32)
    is_self = user.id == admin.user.id

    if action == "update":
        wants_admin = flag(data, "is_admin")
        disabled = flag(data, "disabled")
        if is_self and (not wants_admin or disabled):
            return redirect_with_notice(page, "not_yourself")
        if wants_admin != user.is_admin and not await password_confirmed(
            request, users, admin.user, data.get("confirm_password")
        ):
            key = "notice.wrong_password" if data.get("confirm_password") else "admin.user.confirm_missing"
            typed = {
                "full_name": text(data, "full_name", max_length=200),
                "email": text(data, "email", max_length=200),
                "is_admin": wants_admin,
                "disabled": disabled,
            }
            return await _user_page(
                request,
                admin,
                user,
                users,
                projects,
                sessions,
                error=tr(request, key),
                status_code=400,
                second=second,
                typed=typed,
            )
        await users.update(
            user.id,
            full_name=text(data, "full_name", max_length=200) or None,
            email=text(data, "email", max_length=200) or None,
            is_admin=wants_admin,
            disabled=disabled,
        )
        if disabled and not user.disabled:
            await tokens.revoke_all_for_user(user.id)
        await form.record(audit_log, "user.update", user_id=user.id, is_admin=wants_admin, disabled=disabled)
        return redirect_with_notice(page, "saved")

    if action == "membership":
        project_id, role = text(data, "project_id", max_length=64), text(data, "role", max_length=32)
        if role not in ROLES or not is_uuid(project_id):
            return redirect_with_notice(page, "invalid")
        try:
            await projects.set_member(project_id, user.id, Role(role))
        except AccountError:
            return redirect_with_notice(page, "invalid")
        await form.record(audit_log, "membership.set", user_id=user.id, project_id=project_id, role=role)
        return redirect_with_notice(page, "member_saved")

    if action == "remove_membership":
        project_id = text(data, "project_id", max_length=64)
        if is_uuid(project_id):
            await projects.remove_member(project_id, user.id)
            await form.record(audit_log, "membership.remove", user_id=user.id, project_id=project_id)
        return redirect_with_notice(page, "member_removed")

    if action == "reset_password":
        if not await password_confirmed(request, users, admin.user, data.get("confirm_password")):
            return redirect_with_notice(page, "wrong_password")
        password = generated_password()
        await users.set_password(user.id, password, must_change=True)
        await tokens.revoke_all_for_user(user.id)
        await form.record(audit_log, "user.reset_password", user_id=user.id)
        return render(
            request,
            "admin/secret.html",
            admin_context(
                request,
                admin,
                "users",
                title=tr(request, "admin.secret.new_password_for", user=user.username),
                lead=tr(request, "admin.secret.new_password_lead"),
                secret=password,
                back_url=page,
                back_text=tr(request, "admin.secret.back_user"),
            ),
        )

    if action == "reset_two_step":
        if not await password_confirmed(request, users, admin.user, data.get("confirm_password")):
            return redirect_with_notice(page, "wrong_password")
        if second is not None and await second.disable(user.id):
            await form.record(audit_log, "user.reset_two_step", user_id=user.id)
        return redirect_with_notice(page, "two_step_reset")

    if action == "revoke_sessions":
        await tokens.revoke_all_for_user(user.id)
        await form.record(audit_log, "user.revoke_sessions", user_id=user.id)
        return redirect_with_notice(page, "revoked")

    if action == "delete":
        if is_self:
            return redirect_with_notice(page, "not_yourself")
        if not await password_confirmed(request, users, admin.user, data.get("confirm_password")):
            return redirect_with_notice(page, "wrong_password")
        await tokens.revoke_all_for_user(user.id)
        await users.delete(user.id)
        await form.record(audit_log, "user.delete", user_id=user.id, username=user.username)
        return redirect_with_notice("/admin/users", "deleted")

    return redirect_with_notice(page, "invalid")
