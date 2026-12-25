# This file was generated with the assistance of an AI coding tool.
"""What a page handler needs: the signed-in user (if any), CSRF checks and safe redirects."""

from __future__ import annotations

from typing import Annotated, Any
from urllib.parse import urlencode, urlsplit

from fastapi import Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from dataregium.auth import two_step
from dataregium.auth.forms import FormTokens
from dataregium.deps import get_postgres
from dataregium.store.accounts.sessions import WebSessionsDep, WebUser, cookie_name
from dataregium.store.accounts.two_step import two_step_store

NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}
SIGNOUT_PURPOSE = "web-signout"
MAX_NEXT_LENGTH = 2000


def form_tokens(request: Request, *, signed_in: bool = False) -> FormTokens:
    """The signer of the forms' tokens. ``signed_in`` is for a form whose token names the browser's session: that
    ends with the session, so the token lasts as long, and a page left open keeps what was typed into it."""
    settings = request.app.state.settings
    return FormTokens(
        settings.secret_key.get_secret_value(),
        max(settings.form_token_ttl_seconds, settings.web_session_ttl_seconds)
        if signed_in
        else settings.form_token_ttl_seconds,
        settings.secret_key_previous.get_secret_value(),
    )


async def current_web_user(request: Request, sessions: WebSessionsDep) -> WebUser | None:
    """The browser's signed-in user, or None. Never raises: pages decide how to ask for sign-in."""
    token = request.cookies.get(cookie_name(request.app.state.settings))
    if not token:
        return None
    web_user = await sessions.resolve(token)
    request.state.web_user = web_user
    return web_user


WebUserDep = Annotated[WebUser | None, Depends(current_web_user)]


def safe_next(value: str | None) -> str:
    """A path on this server to return to after sign-in; anything else becomes ``/`` (no open redirects)."""
    if (
        not value
        or len(value) > MAX_NEXT_LENGTH
        or not value.startswith("/")
        or value.startswith("//")
        or "\\" in value
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        return "/"
    return value


def signin_redirect(request: Request) -> RedirectResponse:
    """Send the browser to the sign-in page and back to the current page afterwards."""
    target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return RedirectResponse("/signin?" + urlencode({"next": safe_next(target)}), status_code=302, headers=NO_STORE)


def continue_url(request: Request) -> str:
    """This page once more, asked for from the server's own (``own``), so that the session's cookie comes along."""
    query = f"{request.url.query}&own=true" if request.url.query else "own=true"
    return f"{request.url.path}?{query}"


def from_another_site(request: Request, own: bool) -> bool:
    """Whether a link from another site, as from the app, led here: the browser then leaves the session's cookie out
    (``SameSite=Strict``)."""
    return request.headers.get("sec-fetch-site") == "cross-site" and not own


def change_password_url(target: str) -> str:
    """The account page, asking for a new password; ``target`` is where to go on to afterwards."""
    query = {"notice": "change_password"}
    if target != "/":
        query["next"] = target
    return "/account?" + urlencode(query)


def password_change_redirect(request: Request) -> RedirectResponse:
    """A password someone else knows has to be changed first; the browser then comes back to the current page."""
    target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return RedirectResponse(change_password_url(safe_next(target)), status_code=302, headers=NO_STORE)


def two_step_url(target: str) -> str:
    """The account page, asking for the second step of the sign-in; ``target`` is where to go on to afterwards."""
    query = {"notice": "two_step_required"}
    if target != "/":
        query["next"] = target
    return "/account?" + urlencode(query)


async def first_on_account(request: Request, web_user: WebUser) -> RedirectResponse | None:
    """Where a signed-in user goes first: a password someone else knows is changed, and the second step of the
    sign-in turned on where the server asks it of everyone (F274 a); the browser then comes back to the current
    page. None when neither is due."""
    if web_user.user.must_change_password:
        return password_change_redirect(request)
    settings = request.app.state.settings
    if await two_step.missing(two_step_store(get_postgres(request)), settings, web_user.user.id, False):
        target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        return RedirectResponse(two_step_url(safe_next(target)), status_code=302, headers=NO_STORE)
    return None


def _origins(request: Request) -> set[str]:
    origins = {urlsplit(request.app.state.settings.public_url)._replace(path="").geturl()}
    host = request.headers.get("host")
    if host:
        origins.add(f"{request.url.scheme}://{host}")
    return origins


def require_same_origin(request: Request) -> None:
    """Refuse cookie-authenticated form posts that a browser marks as cross-site (CSRF defence in depth).

    The signed form token is the primary protection; ``Sec-Fetch-Site`` and ``Origin`` are checked as well
    because they cost nothing and catch mistakes in pages that forget a token.
    """
    site = request.headers.get("sec-fetch-site")
    if site and site not in ("same-origin", "none"):
        raise HTTPException(403, "Cross-site request refused")
    origin = request.headers.get("origin")
    if origin and origin != "null" and origin not in _origins(request):
        raise HTTPException(403, "Cross-site request refused")


def page_context(request: Request, web_user: WebUser | None, **extra: Any) -> dict[str, Any]:
    """Context every signed-in page needs: who is signed in and a token for the sign-out form."""
    context: dict[str, Any] = {"web_user": web_user, "signout_token": None}  # nosec B105
    if web_user is not None:
        context["signout_token"] = form_tokens(request).sign(SIGNOUT_PURPOSE, {"session": web_user.session_hash})
    context.update(extra)
    return context
