# This file was generated with the assistance of an AI coding tool.
"""``/account``: every signed-in user's own page.

Change the password (the current one is required), turn two-step sign-in on and off (F270 a), see which
applications hold a refresh token and revoke them, see and end browser sessions.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response

from dataregium import audit
from dataregium.admin.access import NOTICES, SignedInDep, as_typed, password_confirmed, redirect_with_notice, text
from dataregium.auth import totp, two_step
from dataregium.auth.dependencies import TokensDep
from dataregium.auth.forms import FormTokenError
from dataregium.deps import AuditLogDep, SettingsDep, UsersDep, client_ip
from dataregium.settings import Settings
from dataregium.store.accounts.sessions import WebSessionsDep
from dataregium.store.accounts.two_step import PostgresTwoStep, TwoStepDep
from dataregium.store.accounts.users import AccountError
from dataregium.store.protocols import WebSessionStore
from dataregium.ui import qr
from dataregium.ui.i18n import tr, tr_error
from dataregium.ui.templating import render
from dataregium.web.dependencies import NO_STORE, form_tokens, page_context, require_same_origin, safe_next

router = APIRouter(include_in_schema=False)

PURPOSE = "web-account"


def _going_on(request: Request) -> str:
    """Where the browser was on its way to when it had to change the password first."""
    return safe_next(request.query_params.get("next"))


def _back_to_account(request: Request, notice: str) -> RedirectResponse:
    query = {"notice": notice}
    going_on = _going_on(request)
    if going_on != "/":
        query["next"] = going_on
    return RedirectResponse("/account?" + urlencode(query), status_code=303, headers=NO_STORE)


async def _page(
    request: Request,
    web_user: SignedInDep,
    tokens: TokensDep,
    sessions: WebSessionStore,
    error: str | None = None,
    status_code: int = 200,
    second: PostgresTwoStep | None = None,
    two_step_setup: dict[str, Any] | None = None,
    two_step_codes: list[str] | None = None,
) -> Response:
    notice = request.query_params.get("notice")
    going_on = _going_on(request)
    held = await second.get(web_user.user.id) if second is not None else None
    state = (
        None
        if second is None
        else {"enabled": held is not None and held.enabled, "recovery_left": held.recovery_left if held else 0}
    )
    return render(
        request,
        "web/account.html",
        page_context(
            request,
            web_user,
            change_password_action="/account" + (f"?{urlencode({'next': going_on})}" if going_on != "/" else ""),
            apps=await tokens.sessions_for_user(web_user.user.id),
            web_sessions=await sessions.live(user_id=web_user.user.id),
            form_token=form_tokens(request, signed_in=True).sign(PURPOSE, {"session": web_user.session_hash}),
            # The page says it itself to someone who has to change the password.
            notice=None
            if notice == "change_password" and web_user.user.must_change_password
            else NOTICES.get(notice or ""),
            notice_kind="error"
            if notice in ("wrong_password", "form_expired", "invalid", "two_step_required")
            else "success",
            password_changed=notice == "password_changed",
            must_change=web_user.user.must_change_password,
            going_on=going_on,
            error=error,
            two_step=state,
            two_step_setup=two_step_setup,
            two_step_codes=two_step_codes,
        ),
        status_code=status_code,
        headers=NO_STORE,  # a page may show the two-step key or the recovery codes, once
    )


def _setup(secret: str, username: str, settings: Settings) -> dict[str, Any]:
    issuer = settings.public_url.split("://", 1)[-1].split("/", 1)[0] or "OpenCDE"
    address = totp.address(secret, username, issuer)
    return {"grouped": totp.grouped(secret), "address": address, "qr": qr.picture(address)}


@router.get("/account")
async def account_page(
    request: Request, web_user: SignedInDep, tokens: TokensDep, sessions: WebSessionsDep, second: TwoStepDep
) -> Response:
    return await _page(request, web_user, tokens, sessions, second=second)


@router.post("/account")
async def account_action(
    request: Request,
    web_user: SignedInDep,
    users: UsersDep,
    tokens: TokensDep,
    sessions: WebSessionsDep,
    audit_log: AuditLogDep,
    second: TwoStepDep,
    settings: SettingsDep,
) -> Response:
    require_same_origin(request)
    data = await request.form()
    token = data.get("form_token")
    try:
        payload = form_tokens(request, signed_in=True).load(token if isinstance(token, str) else None, PURPOSE)
    except FormTokenError:
        return _back_to_account(request, "form_expired")
    if payload.get("session") != web_user.session_hash:
        return _back_to_account(request, "form_expired")
    action = text(data, "action", max_length=32)
    ip = client_ip(request)

    if action == "change_password":
        current, new, repeat = (as_typed(data, f"{name}_password") for name in ("current", "new", "repeat"))
        if not await password_confirmed(request, users, web_user.user, current):
            await audit.record(audit_log, "account.password.failed", actor=web_user.user.id, ip=ip)
            return _back_to_account(request, "wrong_password")
        error = None
        if new != repeat:
            error = tr(request, "account.error.mismatch")
        elif new.strip() == current.strip():  # one someone else has seen is not made one's own
            error = tr(request, "account.error.same_password")
        if error is not None:
            return await _page(request, web_user, tokens, sessions, error=error, status_code=400, second=second)
        try:
            await users.set_password(web_user.user.id, new, must_change=False)
        except AccountError as exc:
            error = tr_error(request, exc)
            return await _page(request, web_user, tokens, sessions, error=error, status_code=400, second=second)
        # Whoever got hold of the old password is not left signed in; the applications stay (F351 a).
        ended = await sessions.delete_for_user(web_user.user.id, keep=web_user.session_hash)
        await audit.record(
            audit_log, "account.password.changed", actor=web_user.user.id, ip=ip, details={"sessions_ended": ended}
        )
        going_on = _going_on(request)
        if going_on != "/":
            return RedirectResponse(going_on, status_code=303, headers=NO_STORE)
        return redirect_with_notice("/account", "password_changed")

    if action.startswith("two_step_"):
        if second is None:
            return _back_to_account(request, "invalid")
        user_id = web_user.user.id
        current, previous = two_step.keys(settings)

        async def page(
            setup: dict[str, Any] | None = None,
            codes: list[str] | None = None,
            error: str | None = None,
            status_code: int = 200,
        ) -> Response:
            return await _page(
                request,
                web_user,
                tokens,
                sessions,
                error=error,
                status_code=status_code,
                second=second,
                two_step_setup=setup,
                two_step_codes=codes,
            )

        if action == "two_step_begin":
            # Whoever sits at a browser left open cannot tie the account to a phone of their own (F353 a).
            if not await password_confirmed(request, users, web_user.user, as_typed(data, "on_password")):
                await audit.record(audit_log, "account.two_step.failed", actor=user_id, ip=ip)
                return _back_to_account(request, "wrong_password")
            secret = totp.new_secret()
            if not await second.begin(user_id, totp.seal(current, secret)):
                return _back_to_account(request, "invalid")  # on already
            await audit.record(audit_log, "account.two_step.begun", actor=user_id, ip=ip)
            return await page(setup=_setup(secret, web_user.user.username, settings))

        if action == "two_step_confirm":
            held = await second.get(user_id)
            if held is None or held.enabled:
                return _back_to_account(request, "invalid")
            try:
                secret = totp.unseal(current, held.sealed, previous)
            except totp.SealError:
                return _back_to_account(request, "invalid")
            step = totp.matching_step(secret, text(data, "setup_code", max_length=32))
            if step is None:
                return await page(
                    setup=_setup(secret, web_user.user.username, settings),
                    error=tr(request, "account.two_step.wrong_code"),
                    status_code=400,
                )
            codes = totp.new_recovery_codes()
            if not await second.enable(user_id, held.sealed, step, [totp.recovery_hash(code) for code in codes]):
                return _back_to_account(request, "invalid")
            await audit.record(audit_log, "account.two_step.enabled", actor=user_id, ip=ip)
            return await page(codes=codes)

        if action == "two_step_disable":
            password, code = as_typed(data, "off_password"), text(data, "off_code", max_length=32)
            held = await second.get(user_id)
            on = held is not None and held.enabled
            if not on or not await password_confirmed(request, users, web_user.user, password, second, code):
                await audit.record(audit_log, "account.two_step.failed", actor=user_id, ip=ip)
                return _back_to_account(request, "wrong_password")
            await second.disable(user_id)
            await audit.record(audit_log, "account.two_step.disabled", actor=user_id, ip=ip)
            return redirect_with_notice("/account", "two_step_off")

        return _back_to_account(request, "invalid")

    if action == "revoke_app":
        await tokens.revoke_family(text(data, "family_id", max_length=64), user_id=web_user.user.id)
        await audit.record(audit_log, "account.app.revoked", actor=web_user.user.id, ip=ip)
        return redirect_with_notice("/account", "revoked")

    if action == "revoke_apps":
        for app in await tokens.sessions_for_user(web_user.user.id):
            await tokens.revoke_family(app["family_id"], user_id=web_user.user.id)
        await audit.record(audit_log, "account.apps.revoked", actor=web_user.user.id, ip=ip)
        return redirect_with_notice("/account", "apps_signed_out")

    if action == "revoke_web":
        session_id = text(data, "session_id", max_length=128)
        if session_id != web_user.session_hash:
            owned = {row["id"] for row in await sessions.live(user_id=web_user.user.id)}
            if session_id in owned:
                await sessions.delete_by_id(session_id)
        return redirect_with_notice("/account", "revoked")

    if action == "sign_out_everywhere":
        await tokens.revoke_all_for_user(web_user.user.id)  # the applications too: everywhere means everywhere
        await sessions.delete_for_user(web_user.user.id)
        await audit.record(audit_log, "account.sign_out_everywhere", actor=web_user.user.id, ip=ip)
        return redirect_with_notice("/signin", "signed_out_everywhere")

    return redirect_with_notice("/account", "invalid")
