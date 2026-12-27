# This file was generated with the assistance of an AI coding tool.
"""One JSON-RPC message over HTTP as MCP has it: what every MCP endpoint of the server shares (ADR 0028).

The body is at most 1 MB of JSON and one message, no batch. A notification is accepted with 202. A request of revision
2026-07-28 has its ``_meta`` checked, its headers against its body and its revision; one of a handshake revision is
answered without a session. The endpoint gives its tools' names and what answers a request; the request log gets the
method and the tool's name, never the body.
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable, Container
from typing import Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from neo4j.exceptions import ServiceUnavailable

from dataregium.errors import CODE_PAYLOAD_TOO_LARGE, ApiError, error_response
from dataregium.graph.dialect import refused_for_memory
from dataregium.graph.graph import DatabaseFull
from dataregium.logging import get_logger
from dataregium.mcp import protocol
from dataregium.mcp.protocol import (
    CLIENT_CAPABILITIES_KEY,
    HANDSHAKE_VERSIONS,
    HEADER_MISMATCH,
    INTERNAL_ERROR,
    INVALID_PARAMS,
    INVALID_REQUEST,
    MODERN_VERSION,
    PARSE_ERROR,
    PROTOCOL_VERSION_KEY,
    McpError,
)
from dataregium.postgres.database import PostgresUnavailable

MAX_BODY_BYTES = 1_048_576
#: An escape that is half a character; the two halves together are a whole one.
_HALVES = re.compile(rb"\\u[dD][89a-fA-F]")
_MODERN_METHODS = ("server/discover", "tools/list", "tools/call")
_HANDSHAKE_METHODS = ("initialize", "ping", "tools/list", "tools/call")

#: Answers a request: the method, its params, and whether it is of revision 2026-07-28.
Answer = Callable[[str, dict[str, Any], bool], Awaitable[dict[str, Any]]]

log = get_logger(__name__)


async def handle(request: Request, *, tools: Container[str], answer: Answer) -> Response:
    """The answer to one message; the origin and the token are the endpoint's own to check first."""
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        return error_response(415, "The body must be JSON (Content-Type: application/json)")
    raw = await _body(request)
    if raw is None:
        return error_response(413, f"Request body exceeds {MAX_BODY_BYTES} bytes", code=CODE_PAYLOAD_TOO_LARGE)
    try:
        message = json.loads(raw, parse_constant=_refuse_constant)
        if _HALVES.search(raw):  # the answer repeats the id, and no answer can carry half a character
            json.dumps(message, ensure_ascii=False).encode()
    except (ValueError, RecursionError):
        return _error(None, McpError(PARSE_ERROR, "Parse error: the body is not JSON"), modern=True)
    if isinstance(message, list):
        return _error(None, McpError(INVALID_REQUEST, "Batches are not accepted: one message per request"), True)
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        failure = McpError(INVALID_REQUEST, "The body must be one JSON-RPC 2.0 request or notification")
        return _error(message.get("id") if isinstance(message, dict) else None, failure, True)
    version = request.headers.get(protocol.VERSION_HEADER)
    modern = version is not None and version not in HANDSHAKE_VERSIONS
    if "id" not in message:
        if modern and version != MODERN_VERSION:
            return _error(None, protocol.unsupported_version(version or ""), True)
        return Response(status_code=202)
    request_id = message["id"]
    if not protocol.is_request_id(request_id):
        return _error(None, McpError(INVALID_REQUEST, "The id must be a string or an integer"), True)
    method: str = message["method"]
    params = message.get("params", {})
    request.state.mcp_operation = _operation(method, params, modern, tools)
    try:
        if not isinstance(params, dict):
            raise McpError(INVALID_PARAMS, "params must be an object")
        if modern:
            _check_modern(request, method, params)
        result = await answer(method, params, modern)
    except McpError as failure:
        return _error(request_id, failure, modern)
    except (ApiError, ServiceUnavailable, PostgresUnavailable, DatabaseFull):  # 503, as the routes answer
        raise
    except Exception as exc:  # the answer names no cause; the log has the type and the method, never the body
        if refused_for_memory(exc):  # a named query's own transaction at a full graph: 503, as the routes answer
            raise DatabaseFull from exc
        log.exception("mcp_internal_error", operation=request.state.mcp_operation, error_type=type(exc).__name__)
        return _error(request_id, McpError(INTERNAL_ERROR, "Internal error"), modern)
    return JSONResponse({"jsonrpc": "2.0", "id": request_id, "result": result})


def _refuse_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


async def _body(request: Request) -> bytes | None:
    """The body, or None when it is over the limit, declared or counted."""
    declared = request.headers.get("content-length")
    if declared is not None and (not declared.isdigit() or int(declared) > MAX_BODY_BYTES):
        return None
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            return None
    return bytes(body)


def _error(request_id: Any, failure: McpError, modern: bool) -> JSONResponse:
    status = protocol.MODERN_STATUS.get(failure.code, 200) if modern else 200
    if failure.code in (PARSE_ERROR, INVALID_REQUEST):
        status = 400  # a body that is no request, whatever the revision
    return JSONResponse(protocol.error_message(request_id, failure), status_code=status)


def _check_modern(request: Request, method: str, params: dict[str, Any]) -> None:
    """Revision 2026-07-28: ``_meta`` carries the revision and the capabilities, the headers say what the body says,
    and the revision is one this endpoint answers, in this order, as the official SDK checks them."""
    meta = params.get("_meta")
    if not isinstance(meta, dict) or PROTOCOL_VERSION_KEY not in meta or CLIENT_CAPABILITIES_KEY not in meta:
        raise McpError(INVALID_PARAMS, f"params._meta must carry {PROTOCOL_VERSION_KEY} and {CLIENT_CAPABILITIES_KEY}")
    if not isinstance(meta[CLIENT_CAPABILITIES_KEY], dict):
        raise McpError(INVALID_PARAMS, f"{CLIENT_CAPABILITIES_KEY} must be an object")
    for header in protocol.ROUTING_HEADERS:
        if len(request.headers.getlist(header)) > 1:
            raise McpError(HEADER_MISMATCH, f"The {header} header appears more than once")
    if request.headers.get(protocol.VERSION_HEADER) != meta[PROTOCOL_VERSION_KEY]:
        raise McpError(HEADER_MISMATCH, f"The MCP-Protocol-Version header does not match {PROTOCOL_VERSION_KEY}")
    if request.headers.get(protocol.METHOD_HEADER) != method:
        raise McpError(HEADER_MISMATCH, "The Mcp-Method header does not match the method")
    name = params.get("name")
    if method == "tools/call" and name is not None:
        if protocol.decode_header(request.headers.get(protocol.NAME_HEADER)) != name:
            raise McpError(HEADER_MISMATCH, "The Mcp-Name header does not match the tool's name")
    if meta[PROTOCOL_VERSION_KEY] != MODERN_VERSION:
        version = meta[PROTOCOL_VERSION_KEY]
        if not isinstance(version, str):
            raise McpError(INVALID_PARAMS, f"{PROTOCOL_VERSION_KEY} must be a string")
        raise protocol.unsupported_version(version)


def _operation(method: str, params: Any, modern: bool, tools: Container[str]) -> str:
    """What the request log keeps of a request: a method the endpoint has and a tool it has, never what else the
    client wrote."""
    if method not in (_MODERN_METHODS if modern else _HANDSHAKE_METHODS):
        return "unknown method"
    name = params.get("name") if isinstance(params, dict) else None
    return f"{method} {name}" if method == "tools/call" and isinstance(name, str) and name in tools else method


def greeting(method: str, params: dict[str, Any], modern: bool, instructions: str) -> dict[str, Any] | None:
    """The answer to what a client asks before it asks for the tools, or None for any other method."""
    if modern and method == "server/discover":
        discovery = {
            "supportedVersions": list(protocol.PROTOCOL_VERSIONS),
            "capabilities": protocol.CAPABILITIES,
            "instructions": instructions,
        }
        return protocol.complete(discovery, modern=True, cacheable=True)
    if not modern and method == "initialize":
        return _initialize(params, instructions)
    if not modern and method == "ping":
        return {}
    return None


def _initialize(params: dict[str, Any], instructions: str) -> dict[str, Any]:
    """The handshake of 2025-11-25 and before, without a session: the client's revision when it is one of them,
    else the newest, as the handshake has it."""
    asked = params.get("protocolVersion")
    if not isinstance(asked, str):
        raise McpError(INVALID_PARAMS, "initialize needs protocolVersion")
    return {
        "protocolVersion": asked if asked in HANDSHAKE_VERSIONS else HANDSHAKE_VERSIONS[0],
        "capabilities": protocol.CAPABILITIES,
        "serverInfo": dict(protocol.SERVER_INFO),
        "instructions": instructions,
    }
