# This file was generated with the assistance of an AI coding tool.
"""Bearer-token authentication for API routes.

``Authorization: Bearer <token>`` is the only way to call the BCF and
Documents APIs (Foundation API 2.2; cookies are never accepted there). A
missing or bad token yields ``401`` with a ``WWW-Authenticate`` header;
a token without the scope a route needs yields ``403``. A token bound to a
resource (RFC 8707), the MCP endpoint's, is no token here either: every REST
route reaches its principal through ``current_principal``, which answers it
``401 invalid_token`` (ADR 0028), so that an AI's token never reaches the
approval or the publication. The app's token for the relay (ADR 0048) opens
the relay alone and is answered the same way.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from dataregium.auth import two_step
from dataregium.auth.scopes import APP_SERVE
from dataregium.deps import GraphDep, PostgresDep, SettingsDep
from dataregium.errors import (
    CODE_INSUFFICIENT_SCOPE,
    CODE_REAUTHENTICATION_REQUIRED,
    CODE_TWO_STEP_REQUIRED,
    CODE_UNAUTHENTICATED,
    ApiError,
)
from dataregium.graph.graph import Graph
from dataregium.postgres.database import Postgres
from dataregium.settings import Settings
from dataregium.store.accounts.two_step import TwoStepDep
from dataregium.store.oauth2.postgres import token_store
from dataregium.store.oauth2.tokens import Principal
from dataregium.store.protocols import TokenStore
from dataregium.timeutil import later_iso

BEARER_CHALLENGE = {"WWW-Authenticate": 'Bearer realm="dataregium"'}

# Declares the scheme in the OpenAPI document, so that every operation behind ``current_principal`` says it
# needs a token and the interactive documentation offers to enter one. Refusals stay in ``current_principal``.
BEARER_SCHEME = HTTPBearer(
    auto_error=False,
    scheme_name="bearer",
    description="An access token from the OAuth2 flow of the Foundation API.",
)


def token_repository(graph: Graph, settings: Settings, postgres: Postgres | None = None) -> TokenStore:
    """The codes and tokens: in PostgreSQL when ``DATAREGIUM_STORE_URL`` names it (ADR 0029), in the graph otherwise."""
    return token_store(graph, postgres, settings)


def get_tokens(graph: GraphDep, postgres: PostgresDep, settings: SettingsDep) -> TokenStore:
    return token_repository(graph, settings, postgres)


TokensDep = Annotated[TokenStore, Depends(get_tokens)]


def bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


async def current_principal(
    request: Request,
    tokens: TokensDep,
    _declared: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER_SCHEME)],
) -> Principal:
    token = bearer_token(request)
    if token is None:
        raise ApiError(401, "Authentication required", code=CODE_UNAUTHENTICATED, headers=BEARER_CHALLENGE)
    principal = await tokens.principal(token)
    if principal is None:
        raise HTTPException(  # code "invalid_token" follows from the status
            401,
            "Invalid or expired access token",
            headers={"WWW-Authenticate": 'Bearer realm="dataregium", error="invalid_token"'},
        )
    if principal.resource is not None:
        raise HTTPException(
            401,
            "This access token is for the MCP endpoint, not for this API",
            headers={"WWW-Authenticate": 'Bearer realm="dataregium", error="invalid_token"'},
        )
    if principal.has_scope(APP_SERVE):
        raise HTTPException(
            401,
            "This access token is for the relay to the app, not for this API",
            headers={"WWW-Authenticate": 'Bearer realm="dataregium", error="invalid_token"'},
        )
    request.state.principal = principal
    return principal


PrincipalDep = Annotated[Principal, Depends(current_principal)]


def require_scope(scope: str) -> Callable[[Principal], Principal]:
    """Dependency factory: the principal must hold ``scope``."""

    def check(principal: PrincipalDep) -> Principal:
        if not principal.has_scope(scope):
            raise ApiError(
                403,
                f"This operation needs the '{scope}' scope",
                code=CODE_INSUFFICIENT_SCOPE,
                headers={"WWW-Authenticate": f'Bearer realm="dataregium", error="insufficient_scope", scope="{scope}"'},
            )
        return principal

    return check


BcfPrincipal = Annotated[Principal, Depends(require_scope("bcf"))]
DocumentsPrincipal = Annotated[Principal, Depends(require_scope("documents"))]


async def admin_principal(
    principal: Annotated[Principal, Depends(require_scope("admin"))], settings: SettingsDep, second: TwoStepDep
) -> Principal:
    """The administration API: the ``admin`` scope and the administrator role, both, and the second step of the
    sign-in turned on where the server asks it of administrators (F271 a)."""
    if not principal.is_admin:
        raise HTTPException(403, "This operation needs an administrator account")
    if await two_step.missing(second, settings, principal.user_id, True):
        raise ApiError(
            403,
            "This operation needs the second step of the sign-in; turn it on from the account page",
            code=CODE_TWO_STEP_REQUIRED,
        )
    return principal


AdminPrincipal = Annotated[Principal, Depends(admin_principal)]

# Dangerous administration calls need an authentication this recent: a refresh never renews it, only a new
# authorization (the app opens the sign-in page again), which is what "fresh" means to the client.
REAUTHENTICATION_WINDOW_SECONDS = 600


def fresh_admin_principal(principal: AdminPrincipal) -> Principal:
    if principal.auth_time is None or principal.auth_time < later_iso(-REAUTHENTICATION_WINDOW_SECONDS):
        raise ApiError(
            403,
            "This operation needs a sign-in from the last ten minutes; authorize again and retry",
            code=CODE_REAUTHENTICATION_REQUIRED,
        )
    return principal


FreshAdminPrincipal = Annotated[Principal, Depends(fresh_admin_principal)]
