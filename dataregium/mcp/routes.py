# This file was generated with the assistance of an AI coding tool.
"""``POST /mcp``: the MCP endpoint (ADR 0028), Streamable HTTP with JSON answers only, mounted while
``DATAREGIUM_MCP_ENABLED`` is true.

A request passes, in order: the ``Origin`` check against DNS rebinding (403); the token, bound to the endpoint, with
``mcp`` (401 and 403 from :mod:`dataregium.mcp.auth`); the body, at most 1 MB of JSON (413, 415); one JSON-RPC message
and no batch (400). A notification is accepted with 202. A request of revision 2026-07-28 then has its ``_meta``
checked (``-32602``), its headers against its body (``-32020``) and its revision (``-32022``), all 400, and is one of
``server/discover``, ``tools/list`` and ``tools/call`` (else 404 and ``-32601``). A request of a handshake revision
(2025-11-25, 2025-06-18, 2025-03-26) may be ``initialize``, ``ping``, ``tools/list`` or ``tools/call``, and is answered
without a session: no ``Mcp-Session-Id`` is ever made, and one sent is ignored. GET and DELETE answer 405. A tool
needs its scope (403 ``insufficient_scope`` for a step-up), and a user makes at most 120 tool calls a minute. The
request log gets the method and the tool's name, never the body; nothing a client sends is logged.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from dataregium.auth.resources import MCP_PATH
from dataregium.deps import GraphDep, SettingsDep, client_ip, get_postgres, get_storage
from dataregium.errors import CODE_FORBIDDEN, ApiError
from dataregium.graph.graph import Graph
from dataregium.ifcgraph.service import ifcgraph_service
from dataregium.ifcgraph.turns import ASKER
from dataregium.logging import get_logger
from dataregium.mcp import protocol, registry, transport
from dataregium.mcp.auth import McpPrincipal, require_mcp_scope
from dataregium.mcp.change_sets import CHANGE_SET_TOOLS
from dataregium.mcp.clash import GET_CLASH_CHECK, START_CLASH_CHECK
from dataregium.mcp.core_reads import CORE_READ_TOOLS
from dataregium.mcp.ifc_models import LIST_MODELS
from dataregium.mcp.ifcmcp_tools import IFCMCP_TOOLS
from dataregium.mcp.proposals import GET_PROPOSAL, LIST_PROPOSALS
from dataregium.mcp.protocol import (
    INVALID_PARAMS,
    METHOD_NOT_FOUND,
    McpError,
)
from dataregium.mcp.publication import GET_PUBLICATION
from dataregium.mcp.queries import SERVER_QUERY
from dataregium.mcp.shared_commands import SHARED_TOOLS
from dataregium.mcp.type_libraries import LIST_TYPE_LIBRARIES
from dataregium.ratelimit import RATE_MCP_TOOL_CALLS, wait_seconds
from dataregium.settings import Settings
from dataregium.store.oauth2.tokens import Principal

TAG = "MCP (extension)"

#: The tools in the order ``tools/list`` gives them, which stays the same between releases but for what is added:
#: Dataspatium's order, with the tool that finds the models first.
TOOLS: tuple[registry.Tool, ...] = (
    LIST_MODELS,
    *CHANGE_SET_TOOLS,
    GET_PROPOSAL,
    LIST_PROPOSALS,
    SERVER_QUERY,
    GET_PUBLICATION,
    START_CLASH_CHECK,
    GET_CLASH_CHECK,
    LIST_TYPE_LIBRARIES,
    *IFCMCP_TOOLS,  # IfcMCP's, then the core's, as what is added comes last (ADR 0031, F824 a)
    *CORE_READ_TOOLS,
    *SHARED_TOOLS,  # what Dataspatium and the server both have by one name
)
#: The tools a change begins with. A sign-in that only reads is told of these alone among those that propose: the call is
#: refused with the scope it takes, the program asks the person for it, and the list then has them all (F350 a).
_BEGINNINGS = frozenset({"open_changeset", "ifc_open"})
_BY_NAME = {tool.name: tool for tool in TOOLS}

log = get_logger(__name__)


def _own_origin(settings: Settings) -> str:
    parts = urlsplit(settings.public_url)
    return f"{parts.scheme}://{parts.netloc}".lower()


def check_origin(request: Request, settings: SettingsDep) -> None:
    """A browser's request comes from the server's own origin or one ``DATAREGIUM_CORS_ORIGINS`` names, never ``null``
    and not through ``*`` (the specification's guard against DNS rebinding); the usual MCP clients send none."""
    origin = request.headers.get("origin")
    if origin is None:
        return
    if origin.lower() not in {_own_origin(settings), *settings.named_origins}:
        raise ApiError(403, "Requests from this origin may not reach the MCP endpoint", code=CODE_FORBIDDEN)


router = APIRouter(tags=[TAG])

_JSONRPC_BODY = {"type": "object", "description": "One JSON-RPC 2.0 request or notification; no batches."}


@router.post(
    MCP_PATH,
    summary="Call the MCP endpoint: server/discover, tools/list and tools/call (extension)",
    dependencies=[Depends(check_origin)],
    response_class=JSONResponse,
    openapi_extra={"requestBody": {"required": True, "content": {"application/json": {"schema": _JSONRPC_BODY}}}},
    responses={
        202: {"description": "A notification, accepted"},
        400: {"description": "A JSON-RPC error: a body or `_meta` that is not right, headers that do not match it"},
        404: {"description": "A JSON-RPC error: a method the endpoint does not have (`-32601`)"},
        413: {"description": "The body is larger than 1 MB"},
    },
)
async def mcp_endpoint(request: Request, caller: McpPrincipal, settings: SettingsDep, graph: GraphDep) -> Response:
    """One JSON-RPC message per request, answered with one JSON object (Streamable HTTP without SSE). Revision
    2026-07-28, and 2025-11-25 to 2025-03-26 without sessions. The answers are data from the projects."""
    return await transport.handle(
        request,
        tools=_BY_NAME,
        answer=lambda method, params, modern: _answer(request, caller, settings, graph, method, params, modern),
    )


async def _answer(
    request: Request,
    caller: Principal,
    settings: Settings,
    graph: Graph,
    method: str,
    params: dict[str, Any],
    modern: bool,
) -> dict[str, Any]:
    if (known := transport.greeting(method, params, modern, protocol.INSTRUCTIONS)) is not None:
        return known
    if method == "tools/list":
        if params.get("cursor") is not None:
            raise McpError(INVALID_PARAMS, "There is one page of tools and no cursor")
        offered = [tool for tool in TOOLS if tool.offered(settings)]
        allowed = [tool for tool in offered if caller.has_scope(tool.scope) or tool.name in _BEGINNINGS]
        ttl_ms = protocol.LIST_TTL_MS if len(allowed) == len(offered) else 0  # it grows with the sign-in
        tools = {"tools": [tool.definition() for tool in allowed]}
        return protocol.complete(tools, modern=modern, cacheable=True, ttl_ms=ttl_ms)
    if method == "tools/call":
        return protocol.complete(await _call(request, caller, settings, graph, params), modern=modern)
    raise McpError(METHOD_NOT_FOUND, "Method not found")


async def _call(
    request: Request, caller: Principal, settings: Settings, graph: Graph, params: dict[str, Any]
) -> dict[str, Any]:
    name, arguments = params.get("name"), params.get("arguments", {})
    if not isinstance(name, str):
        raise McpError(INVALID_PARAMS, "tools/call needs the tool's name")
    tool = _BY_NAME.get(name)
    if tool is None or not tool.offered(settings):
        raise McpError(INVALID_PARAMS, "Unknown tool: tools/list names the tools")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise McpError(INVALID_PARAMS, "The arguments must be an object")
    context = registry.ToolContext(
        principal=caller,
        settings=settings,
        graph=graph,
        tool=tool.name,
        ip=client_ip(request),
        client_info=registry.client_info(params.get("_meta")),
        storage=get_storage(request),
        ifcgraph=ifcgraph_service(request),
        postgres=get_postgres(request),
    )
    if not caller.has_scope(tool.scope):
        await context.record("mcp.denied", reason="scope", scope=tool.scope)
        require_mcp_scope(caller, tool.scope, settings)
    wait = wait_seconds(RATE_MCP_TOOL_CALLS, "mcp-tool-calls", caller.user_id)  # every token of the user at once
    if wait is not None:
        log.warning("mcp_tool_calls_limited", client_id=caller.client_id)
        return registry.error_result(
            f"Too many tool calls: at most {RATE_MCP_TOOL_CALLS.replace('/', ' a ')} for each user. "
            f"Try again in {wait} seconds."
        )
    ASKER.set(caller.user_id)
    return await registry.call(tool, context, arguments)
