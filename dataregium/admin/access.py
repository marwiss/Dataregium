# This file was generated with the assistance of an AI coding tool.
"""Who may use the admin pages, and the protections every admin form shares.

* Only signed-in users with ``is_admin`` get anything but ``404`` under
  ``/admin``; anonymous browsers are sent to the sign-in page.
* Every POST carries a signed token bound to the admin's session and to the
  object it changes, and must look same-origin to the browser.
* Dangerous actions (resetting someone's password, granting the admin role,
  rotating a client secret, deleting) also need the admin's own password.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from dataregium import audit
from dataregium.auth import throttle, two_step
from dataregium.auth.forms import FormTokenError
from dataregium.deps import client_ip, get_graph, get_postgres, get_sign_in_throttle
from dataregium.modules import installed
from dataregium.settings import MAX_PASSWORD_LENGTH
from dataregium.store.accounts.sessions import WebUser
from dataregium.store.accounts.two_step import PostgresTwoStep, TwoStepDep
from dataregium.store.accounts.users import User
from dataregium.store.protocols import AuditLogStore, UserStore
from dataregium.ui.i18n import tr
from dataregium.ui.templating import render
from dataregium.web.dependencies import (
    NO_STORE,
    WebUserDep,
    form_tokens,
    page_context,
    password_change_redirect,
    require_same_origin,
    safe_next,
    signin_redirect,
    two_step_url,
)

# ``?notice=<name>`` after a redirect; the page translates the catalogue key (dataregium/ui/i18n/<lang>.json).
NOTICES = {
    name: f"notice.{name}"
    for name in (
        "saved",
        "created",
        "document_added",
        "deleted",
        "revoked",
        "approved",
        "member_saved",
        "member_removed",
        "extensions_saved",
        "password_changed",
        "apps_signed_out",
        "change_password",
        "wrong_password",
        "form_expired",
        "not_yourself",
        "invalid",
        "name_taken",
        "in_use",
        "file_refused",
        "two_step_off",
        "two_step_reset",
        "two_step_required",
        "reason_missing",
        "signed_out_everywhere",
        "no_such_user",
        "last_manager",
        "trashed",
        "taken_back",
        "trash_locked",
        "trash_kept",
        "trash_taken",
        "purged",
        "purge_busy",
    )
}


REFUSALS = {
    "wrong_password",
    "form_expired",
    "not_yourself",
    "invalid",
    "name_taken",
    "in_use",
    "file_refused",
    "reason_missing",
    "no_such_user",
    "last_manager",
    "trash_locked",
    "trash_kept",
    "trash_taken",
    "purge_busy",
}


class SignInRequired(Exception):
    """Raised by page dependencies when the browser has no session; the handler redirects to /signin."""


class PageNotFound(Exception):
    """Raised for pages that must not reveal their existence (non-admins under /admin)."""


class PasswordChangeRequired(Exception):
    """Raised by page dependencies when the user has a password someone else knows."""


class TwoStepRequired(Exception):
    """Raised for an administrator who has yet to turn the second step of the sign-in on (F271 a)."""


async def current_admin(request: Request, web_user: WebUserDep, second: TwoStepDep) -> WebUser:
    if web_user is None:
        raise SignInRequired
    if not web_user.user.is_admin:
        raise PageNotFound
    if web_user.user.must_change_password:
        raise PasswordChangeRequired
    if await two_step.missing(second, request.app.state.settings, web_user.user.id, True):
        raise TwoStepRequired
    return web_user


AdminDep = Annotated[WebUser, Depends(current_admin)]


async def signed_in_user(web_user: WebUserDep) -> WebUser:
    if web_user is None:
        raise SignInRequired
    return web_user


SignedInDep = Annotated[WebUser, Depends(signed_in_user)]


#: What an error page says, by status (``page.error.<status>``); another status gets the general words.
ERROR_PAGES = (400, 403, 404, 409, 413, 429, 503)


def _as_page(handler: Any) -> Any:
    """An error handler whose answer is a page for a browser and the OpenCDE error body for everything else. A browser
    that opens an address asks for ``text/html`` by name; a client of the API does not."""

    async def answer(request: Request, exc: Exception) -> Response:
        response = await handler(request, exc)
        if "text/html" not in request.headers.get("accept", "") or not isinstance(response, JSONResponse):
            return response
        status = response.status_code
        about = str(status) if status in ERROR_PAGES else "other"
        detail = json.loads(bytes(response.body)).get("message") if status in (400, 409) else None
        page = render(
            request,
            "web/message.html",
            page_context(
                request,
                getattr(request.state, "web_user", None),
                title=tr(request, "page.not_found.title" if status == 404 else "page.error.title"),
                message=tr(request, f"page.error.{about}"),
                hint=detail,
                link_url="/",
                link_text=tr(request, "page.error.start"),
            ),
            status_code=status,
            headers=NO_STORE,
        )
        for name in ("allow", "retry-after", "www-authenticate"):
            if name in response.headers:
                page.headers[name] = response.headers[name]
        return page

    return answer


def install_page_handlers(app: Any) -> None:
    """Turn the page exceptions into a redirect or an HTML 404, and an error a browser meets into a page (V9)."""
    for kind, handler in list(app.exception_handlers.items()):
        app.add_exception_handler(kind, _as_page(handler))

    async def _sign_in(request: Request, _exc: SignInRequired) -> Response:
        return signin_redirect(request)

    async def _change_password(request: Request, _exc: PasswordChangeRequired) -> Response:
        return password_change_redirect(request)

    async def _two_step(request: Request, _exc: TwoStepRequired) -> Response:
        target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        return RedirectResponse(two_step_url(safe_next(target)), status_code=302, headers=NO_STORE)

    async def _not_found(request: Request, _exc: PageNotFound) -> Response:
        return render(
            request,
            "web/message.html",
            page_context(
                request,
                getattr(request.state, "web_user", None),
                title=tr(request, "page.not_found.title"),
                message=tr(request, "page.not_found.message"),
                link_url="/",
                link_text=tr(request, "page.error.start"),
            ),
            status_code=404,
        )

    app.add_exception_handler(SignInRequired, _sign_in)
    app.add_exception_handler(PasswordChangeRequired, _change_password)
    app.add_exception_handler(TwoStepRequired, _two_step)
    app.add_exception_handler(PageNotFound, _not_found)


@dataclass(frozen=True)
class AdminForm:
    """The checks a POST to an admin page runs before anything changes."""

    request: Request
    admin: WebUser
    purpose: str
    subject: str = ""

    def token(self) -> str:
        return form_tokens(self.request, signed_in=True).sign(
            self.purpose, {"session": self.admin.session_hash, "subject": self.subject}
        )

    def check(self, token: Any) -> bool:
        require_same_origin(self.request)
        try:
            tokens = form_tokens(self.request, signed_in=True)
            data = tokens.load(token if isinstance(token, str) else None, self.purpose)
        except FormTokenError:
            return False
        return data.get("session") == self.admin.session_hash and data.get("subject") == self.subject

    async def record(self, audit_log: AuditLogStore, action: str, **details: Any) -> None:
        await audit.record(
            audit_log,
            f"admin.{action}",
            actor=self.admin.user.id,
            ip=client_ip(self.request),
            details={key: value for key, value in details.items() if value is not None},
        )


async def password_confirmed(
    request: Request,
    users: UserStore,
    user: User,
    password: Any,
    second: PostgresTwoStep | None = None,
    code: str = "",
) -> bool:
    """Re-authentication for dangerous actions: the user's own password, right now, and with ``second`` a code of the
    second step. Behind the same wait as the sign-in, so that whoever has got hold of a session cannot try passwords
    without end; 429 while it lasts."""
    if not isinstance(password, str) or not password or len(password) > MAX_PASSWORD_LENGTH:
        return False
    throttles = get_sign_in_throttle(get_graph(request), get_postgres(request))
    settings = request.app.state.settings
    try:
        found = await throttle.authenticate(users, throttles, settings, user.username, password, second, code)
    except throttle.SignInThrottled as exc:
        said = tr(request, "signin.error.throttled", seconds=exc.seconds)
        raise HTTPException(429, said, {"Retry-After": str(exc.seconds)}) from None
    return found is not None


def redirect_with_notice(path: str, notice: str) -> RedirectResponse:
    return RedirectResponse(f"{path}?notice={notice}", status_code=303, headers=NO_STORE)


def notice_kind(notice: str | None) -> str:
    return "error" if notice in REFUSALS else "success"


def admin_context(request: Request, admin: WebUser, active: str, **extra: Any) -> dict[str, Any]:
    notice = request.query_params.get("notice")
    return page_context(
        request,
        admin,
        active=active,
        notice=NOTICES.get(notice or ""),
        notice_kind=notice_kind(notice),
        # The installed modules' pages in the menu (ADR 0033); the overview tells which roles run.
        admin_pages=[page for module in installed(request.app.state.settings) for page in module.admin_pages],
        **extra,
    )


def text(form: Any, name: str, *, max_length: int = 200, default: str = "") -> str:
    value = form.get(name)
    if not isinstance(value, str):
        return default
    return value.strip()[:max_length]


def as_typed(form: Any, name: str) -> str:
    """A password as it was typed, spaces and all: the sign-in page takes it so, and the policy says when it is too
    long."""
    value = form.get(name)
    return value if isinstance(value, str) else ""


def lines(form: Any, name: str, *, max_items: int = 200, max_length: int = 2000) -> list[str]:
    """A textarea with one value per line, trimmed, de-duplicated, bounded."""
    raw = text(form, name, max_length=max_items * max_length)
    result: list[str] = []
    for line in raw.replace("\r", "").split("\n"):
        value = line.strip()[:max_length]
        if value and value not in result:
            result.append(value)
    return result[:max_items]


def flag(form: Any, name: str) -> bool:
    return form.get(name) in ("on", "true", "1", "yes")


def not_found() -> HTTPException:
    return HTTPException(404, "Not found")
