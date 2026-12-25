# This file was generated with the assistance of an AI coding tool.
"""Sign-in and sign-out pages for the server's own UI.

``GET /signin`` shows the form, ``POST /signin`` starts a session and sets the
cookie, ``POST /signout`` deletes the session. The form carries a signed token
(CSRF), the password never appears in a URL, and failures say only that the
user name or password is wrong.
"""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse, Response

from dataregium import audit
from dataregium.auth import throttle, two_step
from dataregium.auth.forms import FormTokenError
from dataregium.deps import AuditLogDep, SettingsDep, SignInThrottleDep, UsersDep, client_ip
from dataregium.ratelimit import limiter, sign_in_limit
from dataregium.store.accounts.sessions import WebSessionsDep, clear_session_cookie, cookie_name, set_session_cookie
from dataregium.store.accounts.sign_in_links import SignInLinksDep, owner, signs_in_without
from dataregium.store.accounts.two_step import TwoStepDep
from dataregium.store.accounts.users import User
from dataregium.store.protocols import AuditLogStore, UserStore, WebSessionStore
from dataregium.ui.i18n import tr
from dataregium.ui.links import after_start
from dataregium.ui.templating import render
from dataregium.web.dependencies import (
    NO_STORE,
    SIGNOUT_PURPOSE,
    WebUserDep,
    change_password_url,
    form_tokens,
    from_another_site,
    page_context,
    require_same_origin,
    safe_next,
    two_step_url,
)

router = APIRouter(tags=["Web UI"], include_in_schema=False)

SIGNIN_PURPOSE = "web-signin"


def _signin_page(request: Request, target: str, error: str | None, status_code: int = 200) -> Response:
    token = form_tokens(request).sign(SIGNIN_PURPOSE, {"next": target})
    request.state.page_query = {"next": target}  # another language after a refused sign-in keeps where it leads
    everywhere = request.query_params.get("notice") == "signed_out_everywhere"
    context = {"form_token": token, "error": error, "signed_out_everywhere": everywhere}
    return render(request, "web/signin.html", context, status_code=status_code)


@router.get("/signin", summary="Sign-in page")
async def signin_page(
    request: Request,
    web_user: WebUserDep,
    users: UsersDep,
    sessions: WebSessionsDep,
    audit_log: AuditLogDep,
    settings: SettingsDep,
    second: TwoStepDep,
    next: str | None = None,
    own: bool = False,
) -> Response:
    """The form, or the page asked for when the browser is signed in. A browser that follows a link from another site,
    as from the app, leaves the session's cookie out (``SameSite=Strict``), so the first answer to it asks once more
    from this server's own page, and then the cookie comes with it. Only a page is reached this way: every form still
    needs its own token and origin. The local engine set to ``none`` asks for nothing (F310 b)."""
    target = safe_next(next)
    if web_user is not None:
        return RedirectResponse(target, status_code=302, headers=NO_STORE)
    if from_another_site(request, own):
        request.state.page_query = {"next": target}
        onward = "/signin?" + urlencode({"next": target, "own": "true"})
        return render(request, "web/continue.html", {"onward": onward}, headers=NO_STORE)
    if settings.is_local and settings.local_sign_in == "none" and (user := await owner(users, second)) is not None:
        response: Response = RedirectResponse(target, status_code=302, headers=NO_STORE)
        await _begin(request, response, user, users, sessions, audit_log, "none")
        return response
    return _signin_page(request, target, None)


async def _begin(
    request: Request,
    response: Response,
    user: User,
    users: UserStore,
    sessions: WebSessionStore,
    audit_log: AuditLogStore,
    way: str,
) -> None:
    """A session on the local engine without a password, in the audit log as any sign-in with the ``way`` it took."""
    ip = client_ip(request)
    set_session_cookie(response, await sessions.create(user.id, ip), request.app.state.settings)
    await users.touch_sign_in(user.id)
    await audit.record(audit_log, "web.sign_in", actor=user.id, ip=ip, details={"way": way})


@router.post("/signin/link", summary="Sign in with the start file's secret")
@limiter.limit(sign_in_limit)
async def signin_link(
    request: Request,
    users: UsersDep,
    sessions: WebSessionsDep,
    audit_log: AuditLogDep,
    settings: SettingsDep,
    second: TwoStepDep,
    links: SignInLinksDep,
    token: Annotated[str, Form(max_length=128)] = "",
) -> Response:
    """The page the start file opens posts here (F310 b), so that the secret is in no address. That page is a file on
    the computer, another origin than the server's: the secret is what the request is trusted for, not where it comes
    from, and nobody else can make one. The answer leads on from the server's own page, where the cookie is sent, to
    the app or to the server's pages."""
    if not settings.is_local or settings.local_sign_in != "link" or links is None:
        raise HTTPException(404)
    user_id = await links.take(token)
    user = await users.get(user_id) if user_id is not None else None
    if user is None or not await signs_in_without(second, user):
        await audit.record(audit_log, "web.sign_in.failed", ip=client_ip(request), details={"way": "link"})
        return _signin_page(request, "/", tr(request, "signin.error.link"), status_code=400)
    onward = after_start(settings, request.headers.get("user-agent", ""))
    lead = tr(request, "signin.link.lead" if onward == "/" else "signin.link.lead_app")
    context = {"onward": onward, "lead": lead}
    response = render(request, "web/continue.html", context, headers=NO_STORE)
    await _begin(request, response, user, users, sessions, audit_log, "link")
    return response


@router.post("/signin", summary="Sign in")
@limiter.limit(sign_in_limit)
async def signin_submit(
    request: Request,
    users: UsersDep,
    sessions: WebSessionsDep,
    audit_log: AuditLogDep,
    throttles: SignInThrottleDep,
    settings: SettingsDep,
    second: TwoStepDep,
    form_token: Annotated[str | None, Form()] = None,
    username: Annotated[str, Form(max_length=128)] = "",
    password: Annotated[str, Form(max_length=256)] = "",
    code: Annotated[str, Form(max_length=32)] = "",
) -> Response:
    require_same_origin(request)
    try:
        data = form_tokens(request).load(form_token, SIGNIN_PURPOSE)
    except FormTokenError:
        return _signin_page(request, "/", tr(request, "signin.error.expired"), status_code=400)
    target = safe_next(data.get("next"))
    ip = client_ip(request)

    try:
        user = await throttle.authenticate(users, throttles, settings, username, password, second, code)
    except throttle.SignInThrottled as exc:
        await audit.record(audit_log, "web.sign_in.throttled", ip=ip, details={"username": username[:128]})
        error = tr(request, "signin.error.throttled", seconds=exc.seconds)
        return _signin_page(request, target, error, status_code=429)
    if user is None:
        await audit.record(audit_log, "web.sign_in.failed", ip=ip, details={"username": username[:128]})
        return _signin_page(request, target, tr(request, "signin.error.credentials"))

    token = await sessions.create(user.id, ip)
    await users.touch_sign_in(user.id)
    await audit.record(audit_log, "web.sign_in", actor=user.id, ip=ip)
    if user.must_change_password:
        target = change_password_url(target)
    elif await two_step.missing(second, settings, user.id, False):  # the administration asks its own
        target = two_step_url(target)  # F274 a: everyone turns the second step on first
    response = RedirectResponse(target, status_code=302, headers=NO_STORE)
    set_session_cookie(response, token, settings)
    return response


@router.post("/signout", summary="Sign out")
async def signout(
    request: Request,
    sessions: WebSessionsDep,
    web_user: WebUserDep,
    audit_log: AuditLogDep,
    signout_token: Annotated[str | None, Form()] = None,
    next_page: Annotated[str | None, Form(alias="next")] = None,
) -> Response:
    require_same_origin(request)
    target = safe_next(next_page)
    after = "/" if target == "/" else f"/signin?{urlencode({'next': target})}"
    response = RedirectResponse(after, status_code=302, headers=NO_STORE)
    if web_user is not None:
        try:
            form_tokens(request).load(signout_token, SIGNOUT_PURPOSE)
        except FormTokenError:
            return render(
                request,
                "web/message.html",
                page_context(
                    request,
                    web_user,
                    title=tr(request, "signout.error.title"),
                    message=tr(request, "signout.error.expired"),
                ),
                status_code=400,
            )
        cookie = request.cookies.get(cookie_name(request.app.state.settings))
        if cookie:
            await sessions.delete(cookie)
        await audit.record(audit_log, "web.sign_out", actor=web_user.user.id, ip=client_ip(request))
    clear_session_cookie(response, request.app.state.settings)
    return response
