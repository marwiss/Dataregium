# This file was generated with the assistance of an AI coding tool.
"""OAuth2 scopes.

The OpenCDE specifications do not define scopes, so this server keeps a small
fixed set. A client that asks for nothing gets everything a user may do with
the standard APIs; a client that asks for an unknown scope is refused
(``invalid_scope``). Routes of the BCF API require ``bcf``, routes of the
Documents API ``documents``. The ``admin`` scope opens the administration API
(an extension outside the specifications) and must be asked for explicitly;
it works only for users who are administrators. The ``project`` scope opens the
administration of the projects a user manages (an extension too), asked for
explicitly as well; the role in each project decides. ``mcp`` opens the read
tools of the MCP endpoint and ``mcp:propose`` its change sets too (ADR 0028):
asked for explicitly, and only together with the endpoint as the token's
resource (:mod:`dataregium.auth.resources`), so that they never reach the REST APIs.
``app:control`` and ``app:serve`` are the two sides of the relay to the app
(ADR 0048): the AI program's, with the relay's own MCP endpoint as the resource,
and the app's, which opens the relay and nothing else. Each is asked for alone.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dataregium.settings import Settings

SCOPES: dict[str, str] = {
    "profile": "Who you are (Foundation API current-user).",
    "bcf": "Issue management through the BCF API.",
    "documents": "Document exchange through the Documents API.",
    "project": "Administration of the projects you manage (members and roles).",
    "admin": "Server administration (users, projects, clients, logs) for administrators.",
    "mcp": "AI tools (MCP): reading the models, queries and proposals of your projects, and running clash checks. "
    "Nothing is approved or published this way.",
    "mcp:propose": "AI tools (MCP): proposing change sets, which a person then approves or rejects. "
    "Nothing is approved or published this way.",
    "app:control": "AI program: using your open Dataspatium through this server. It reads what the app shows it, and "
    "you approve each change in the app.",
    "app:serve": "Dataspatium: fetching what your AI program asks for, from this server, and answering it.",
}

DEFAULT_SCOPES = ("profile", "bcf", "documents")
MCP_READ = "mcp"
MCP_PROPOSE = "mcp:propose"
MCP_SCOPES = (MCP_READ, MCP_PROPOSE)
APP_CONTROL = "app:control"
APP_SERVE = "app:serve"
APP_SCOPES = (APP_CONTROL, APP_SERVE)


class ScopeError(ValueError):
    pass


def parse_scope(requested: str | None) -> list[str]:
    """Split a space-separated scope string; unknown or duplicate values are errors."""
    if requested is None or not requested.strip():
        return list(DEFAULT_SCOPES)
    scopes: list[str] = []
    for value in requested.split():
        if value not in SCOPES:
            raise ScopeError(f"unknown scope '{value}'")
        if value not in scopes:
            scopes.append(value)
    return scopes


def scope_string(scopes: list[str]) -> str:
    return " ".join(scopes)


def offered_scopes(settings: Settings) -> list[str]:
    """The scopes this server grants: the MCP ones only while its MCP endpoint is on, the relay's while it is."""
    off = (() if settings.mcp_enabled else MCP_SCOPES) + (() if settings.app_relay_enabled else APP_SCOPES)
    return [name for name in SCOPES if name not in off]
