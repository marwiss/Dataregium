# This file was generated with the assistance of an AI coding tool.
"""Resource indicators (RFC 8707): which resource a token is for.

A token is for the REST APIs unless the client names a ``resource``. The resources a client may name are the MCP
endpoint, ``<public_url>/mcp`` (ADR 0028, F31 a), and the relay's to the app, ``<public_url>/app/mcp`` (ADR 0048), each
only while it is on; anything else is ``invalid_target``. A token for the first holds ``mcp`` and, when asked for,
``mcp:propose``, one for the second ``app:control``, and nothing else, and those scopes come only with it. The app's own
side of the relay, ``app:serve``, has no resource and stands alone. The authorization code and the token family keep the resource, so a refreshed token is bound as the first was.
The REST APIs refuse a bound token (``current_principal``), and the MCP endpoint takes nothing else
(:mod:`dataregium.mcp.auth`, :mod:`dataregium.relay.auth`), so that an AI's token never reaches the approval or the publication.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING
from urllib.parse import urlsplit, urlunsplit

from dataregium.auth.scopes import APP_CONTROL, APP_SCOPES, APP_SERVE, MCP_READ, MCP_SCOPES, ScopeError

if TYPE_CHECKING:
    from dataregium.settings import Settings

MCP_PATH = "/mcp"
APP_MCP_PATH = "/app/mcp"
APP_API = "/app/1.0"  # the app's side of the relay, which has no resource


class TargetError(ValueError):
    """``invalid_target`` (RFC 8707 §2): the resource is invalid, missing, unknown or malformed."""


def canonical(uri: str) -> str:
    """The form resources are compared in: scheme and host in lower case and no trailing slash, as the MCP
    specification writes a server's canonical URI."""
    parts = urlsplit(uri)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), parts.query, parts.fragment))


def mcp_resource(settings: Settings) -> str:
    """The MCP endpoint as a resource."""
    return canonical(settings.url(MCP_PATH))


def app_resource(settings: Settings) -> str:
    """The relay's MCP endpoint as a resource."""
    return canonical(settings.url(APP_MCP_PATH))


def _known(settings: Settings) -> list[str]:
    """The values ``resource`` may take on this server."""
    mcp = [mcp_resource(settings)] if settings.mcp_enabled else []
    return mcp + ([app_resource(settings)] if settings.app_relay_enabled else [])


def requested(values: Iterable[str] | None, settings: Settings) -> str | None:
    """The resource a request names, in canonical form, or None when it names none; blank values name none.

    Raises :class:`TargetError` for anything but an endpoint that is on, and for more than one resource.
    The client's value is never repeated in the error."""
    try:
        named = {canonical(value) for value in values or () if value.strip()}
    except ValueError:  # urlsplit refuses some malformed addresses outright
        raise TargetError("malformed resource") from None
    if not named:
        return None
    if len(named) > 1:
        raise TargetError("a token is bound to one resource only")
    (resource,) = named
    known = _known(settings)
    if resource not in known:
        only = f"; the only one is {known[0]}" if len(known) == 1 else f"; it is one of {', '.join(known)}"
        raise TargetError("unknown resource" + (only if known else ""))
    return resource


def binding(scopes: list[str], values: Iterable[str] | None, settings: Settings) -> str | None:
    """The resource an authorization request binds its token to, or None for the REST APIs.

    Refuses what does not go together: :class:`~dataregium.auth.scopes.ScopeError` for the scopes (``invalid_scope``),
    :class:`TargetError` for the resource (``invalid_target``). While an endpoint is off, its resource is unknown and
    so are its scopes."""
    resource = requested(values, settings)
    mcp = [scope for scope in scopes if scope in MCP_SCOPES]
    if mcp and not settings.mcp_enabled:
        raise ScopeError(f"unknown scope '{mcp[0]}'")
    app = [scope for scope in scopes if scope in APP_SCOPES]
    if app and not settings.app_relay_enabled:
        raise ScopeError(f"unknown scope '{app[0]}'")
    if app and len(scopes) > 1:
        raise ScopeError(f"the scope '{app[0]}' is asked for alone")
    if app == [APP_SERVE]:
        if resource is not None:
            raise TargetError(f"the scope '{APP_SERVE}' goes without a resource")
        return None
    if resource == app_resource(settings) and not app:
        raise ScopeError(f"a token for {resource} holds {APP_CONTROL} and no other scope")
    if app == [APP_CONTROL]:
        if resource != app_resource(settings):
            raise TargetError(f"the scope '{APP_CONTROL}' needs resource={app_resource(settings)}")
        return resource
    if resource is None:
        if mcp:
            raise TargetError(f"the scope '{mcp[0]}' needs resource={mcp_resource(settings)}")
        return None
    if MCP_READ not in scopes or len(mcp) != len(scopes):
        raise ScopeError("a token for the MCP endpoint holds mcp, mcp:propose when asked for, and no other scope")
    return resource
