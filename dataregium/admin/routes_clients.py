# This file was generated with the assistance of an AI coding tool.
"""Admin pages for OAuth2 clients: list, register, edit, rotate secret, revoke tokens, delete."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Path, Request
from fastapi.responses import Response

from dataregium.admin.access import (
    AdminDep,
    AdminForm,
    admin_context,
    flag,
    lines,
    not_found,
    password_confirmed,
    redirect_with_notice,
    text,
)
from dataregium.auth.dependencies import TokensDep
from dataregium.deps import AuditLogDep, ClientsDep, UsersDep
from dataregium.ids import is_uuid, normalize_guid
from dataregium.store.oauth2.clients import MAX_DESCRIPTION, Client, ClientError
from dataregium.ui.i18n import tr, tr_error
from dataregium.ui.templating import render

router = APIRouter(prefix="/admin/clients", include_in_schema=False)

ClientId = Annotated[str, Path(alias="client_id", max_length=64)]


def _client_page(
    request: Request, admin: AdminDep, client: Client, error: str | None = None, status_code: int = 200
) -> Response:
    form = AdminForm(request, admin, "admin-client", client.client_id)
    return render(
        request,
        "admin/client.html",
        admin_context(request, admin, "clients", client=client, form_token=form.token(), error=error),
        status_code=status_code,
    )


def _secret_page(request: Request, admin: AdminDep, client: Client, secret: str, lead_key: str) -> Response:
    return render(
        request,
        "admin/secret.html",
        admin_context(
            request,
            admin,
            "clients",
            title=tr(request, "admin.secret.client_secret_for", client=client.name),
            lead=tr(request, lead_key),
            secret=secret,
            extra_label=tr(request, "admin.secret.client_id"),
            extra_value=client.client_id,
            back_url=f"/admin/clients/{client.client_id}",
            back_text=tr(request, "admin.secret.open_client"),
        ),
    )


@router.get("")
async def clients_list(request: Request, admin: AdminDep, clients: ClientsDep) -> Response:
    return render(request, "admin/clients.html", admin_context(request, admin, "clients", clients=await clients.all()))


def _new_page(request: Request, admin: AdminDep, typed: Any = None, error: str | None = None) -> Response:
    """The form of a new client, with what was typed when it is refused."""
    form = AdminForm(request, admin, "admin-client-new")
    limits = {"name": 200, "description": MAX_DESCRIPTION, "url": 2000, "redirect_uris": 20000, "kind": 16}
    values: dict[str, Any] = {name: text(typed, name, max_length=n) for name, n in limits.items()} if typed else {}
    if typed:
        values["pkce_optional"] = flag(typed, "pkce_optional")
    return render(
        request,
        "admin/client_new.html",
        admin_context(request, admin, "clients", form_token=form.token(), error=error, typed=values),
        status_code=400 if error else 200,
    )


@router.get("/new")
async def client_new(request: Request, admin: AdminDep) -> Response:
    return _new_page(request, admin)


@router.post("")
async def client_create(request: Request, admin: AdminDep, clients: ClientsDep, audit_log: AuditLogDep) -> Response:
    form = AdminForm(request, admin, "admin-client-new")
    data = await request.form()
    if not form.check(data.get("form_token")):
        return _new_page(request, admin, data, tr(request, "notice.form_expired"))
    public = text(data, "kind", max_length=16) != "confidential"
    try:
        client, secret = await clients.create(
            text(data, "name", max_length=200),
            lines(data, "redirect_uris", max_items=10, max_length=2000),
            public=public,
            description=text(data, "description", max_length=MAX_DESCRIPTION) or None,
            url=text(data, "url", max_length=2000) or None,
            created_by=admin.user.id,
            pkce_optional=flag(data, "pkce_optional"),
            headless_uploads=flag(data, "headless_uploads"),
        )
    except ClientError as exc:
        return _new_page(request, admin, data, tr_error(request, exc))
    await form.record(audit_log, "client.create", client_id=client.client_id, public=public)
    if secret:
        return _secret_page(request, admin, client, secret, "admin.secret.client_secret_lead")
    return redirect_with_notice(f"/admin/clients/{client.client_id}", "created")


@router.get("/{client_id}")
async def client_page(request: Request, admin: AdminDep, client_id: ClientId, clients: ClientsDep) -> Response:
    client = await clients.get(normalize_guid(client_id)) if is_uuid(client_id) else None
    if client is None:
        raise not_found()
    return _client_page(request, admin, client)


@router.post("/{client_id}")
async def client_action(
    request: Request,
    admin: AdminDep,
    client_id: ClientId,
    clients: ClientsDep,
    users: UsersDep,
    tokens: TokensDep,
    audit_log: AuditLogDep,
) -> Response:
    client = await clients.get(normalize_guid(client_id)) if is_uuid(client_id) else None
    if client is None:
        raise not_found()
    form = AdminForm(request, admin, "admin-client", client.client_id)
    data = await request.form()
    page = f"/admin/clients/{client.client_id}"
    if not form.check(data.get("form_token")):
        return redirect_with_notice(page, "form_expired")
    action = text(data, "action", max_length=32)

    try:
        if action == "update":
            disabled = flag(data, "disabled")
            await clients.update(
                client.client_id,
                name=text(data, "name", max_length=200) or None,
                description=text(data, "description", max_length=MAX_DESCRIPTION),
                url=text(data, "url", max_length=2000),
                redirect_uris=lines(data, "redirect_uris", max_items=10, max_length=2000),
                disabled=disabled,
                pkce_optional=flag(data, "pkce_optional"),
                headless_uploads=flag(data, "headless_uploads"),
            )
            if disabled and not client.disabled:
                await tokens.revoke_all_for_client(client.client_id)
            await form.record(audit_log, "client.update", client_id=client.client_id, disabled=disabled)
            return redirect_with_notice(page, "saved")

        if action == "approve":
            await clients.update(client.client_id, disabled=False)
            await form.record(audit_log, "client.approve", client_id=client.client_id)
            return redirect_with_notice(page, "approved")

        if action == "rotate":
            if not await password_confirmed(request, users, admin.user, data.get("confirm_password")):
                return redirect_with_notice(page, "wrong_password")
            secret = await clients.rotate_secret(client.client_id)
            await form.record(audit_log, "client.rotate_secret", client_id=client.client_id)
            return _secret_page(request, admin, client, secret, "admin.secret.client_secret_rotated_lead")

        if action == "revoke":
            await tokens.revoke_all_for_client(client.client_id)
            await form.record(audit_log, "client.revoke_tokens", client_id=client.client_id)
            return redirect_with_notice(page, "revoked")

        if action == "delete":
            if not await password_confirmed(request, users, admin.user, data.get("confirm_password")):
                return redirect_with_notice(page, "wrong_password")
            await clients.delete(client.client_id)
            await form.record(audit_log, "client.delete", client_id=client.client_id, name=client.name)
            return redirect_with_notice("/admin/clients", "deleted")
    except ClientError as exc:
        return _client_page(request, admin, client, error=tr_error(request, exc), status_code=400)

    return redirect_with_notice(page, "invalid")
