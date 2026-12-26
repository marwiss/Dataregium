# This file was generated with the assistance of an AI coding tool.
"""Who may use the relay to the app (ADR 0048): the accounts ``DATAREGIUM_APP_RELAY_USERS`` names, with two tokens.

The AI program's token is bound to ``<public_url>/app/mcp`` and holds ``app:control``; the app's own holds
``app:serve``. Neither opens the other's side or any other API, and no other token opens the relay. The relay joins the
two sides of one account by its id.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials

from dataregium.auth.dependencies import BEARER_CHALLENGE, BEARER_SCHEME, TokensDep, bearer_token
from dataregium.auth.metadata import CACHEABLE, TAG
from dataregium.auth.resources import app_resource
from dataregium.auth.scopes import APP_CONTROL, APP_SERVE
from dataregium.deps import SettingsDep
from dataregium.errors import CODE_FORBIDDEN, CODE_INVALID_TOKEN, CODE_UNAUTHENTICATED, ApiError
from dataregium.mcp.auth import ProtectedResourceMetadata
from dataregium.settings import Settings
from dataregium.store.oauth2.tokens import Principal

METADATA_PATH = "/.well-known/oauth-protected-resource/app/mcp"

router = APIRouter(tags=[TAG])


def allowed(settings: Settings, username: str) -> bool:
    """Whether the account may use the relay; nobody may unless named."""
    return username in settings.app_relay_users


def _named(request: Request, principal: Principal, settings: Settings) -> Principal:
    if not allowed(settings, principal.username):
        raise ApiError(403, "This account may not use the relay to the app", code=CODE_FORBIDDEN)
    request.state.principal = principal
    return principal


def refuse_browsers(request: Request) -> None:
    """The AI programs call from their servers, never from a page: a request with an ``Origin`` is refused."""
    if request.headers.get("origin") is not None:
        raise ApiError(403, "Requests from a browser may not reach this endpoint", code=CODE_FORBIDDEN)


async def control_principal(
    request: Request,
    tokens: TokensDep,
    settings: SettingsDep,
    _declared: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER_SCHEME)],
) -> Principal:
    """The caller of ``/app/mcp``: a token bound to it that holds ``app:control``."""
    named = f'resource_metadata="{settings.url(METADATA_PATH)}", scope="{APP_CONTROL}"'
    token = bearer_token(request)
    if token is None:
        headers = {"WWW-Authenticate": f"Bearer {named}"}
        raise ApiError(401, "Authentication required", code=CODE_UNAUTHENTICATED, headers=headers)
    principal = await tokens.principal(token)
    if principal is None or principal.resource != app_resource(settings) or not principal.has_scope(APP_CONTROL):
        headers = {"WWW-Authenticate": f'Bearer error="invalid_token", {named}'}
        raise ApiError(
            401, "Invalid or expired access token for the relay to the app", code=CODE_INVALID_TOKEN, headers=headers
        )
    return _named(request, principal, settings)


async def serve_principal(
    request: Request,
    tokens: TokensDep,
    settings: SettingsDep,
    _declared: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER_SCHEME)],
) -> Principal:
    """The app at ``/app/1.0``: a token that holds ``app:serve``, bound to no resource."""
    token = bearer_token(request)
    if token is None:
        raise ApiError(401, "Authentication required", code=CODE_UNAUTHENTICATED, headers=BEARER_CHALLENGE)
    principal = await tokens.principal(token)
    if principal is None or principal.resource is not None or not principal.has_scope(APP_SERVE):
        raise HTTPException(
            401,
            "Invalid or expired access token for the relay to the app",
            headers={"WWW-Authenticate": f'Bearer realm="dataregium", error="invalid_token", scope="{APP_SERVE}"'},
        )
    return _named(request, principal, settings)


ControlPrincipal = Annotated[Principal, Depends(control_principal)]
ServePrincipal = Annotated[Principal, Depends(serve_principal)]


@router.get(METADATA_PATH, summary="Protected resource metadata of the relay's MCP endpoint (RFC 9728)")
async def app_resource_metadata(response: Response, settings: SettingsDep) -> ProtectedResourceMetadata:
    """The resource an AI program's token for the relay is bound to, who issues it and with which scope. No
    authentication."""
    response.headers["Cache-Control"] = CACHEABLE
    return ProtectedResourceMetadata(
        resource=app_resource(settings),
        authorization_servers=[settings.public_url],
        scopes_supported=[APP_CONTROL],
        bearer_methods_supported=["header"],
    )
