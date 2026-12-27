# This file was generated with the assistance of an AI coding tool.
"""Error responses in the OpenCDE format.

Foundation API 1.6 prescribes one error body for all OpenCDE APIs
(``spec/foundation-api/schemas/error.json``): ``{"message": "..."}``. Nothing
else is ever returned on failure: no stack traces, no echoed input, no
internal identifiers. Unexpected exceptions are logged with the request id
so an operator can find them.

As an extension outside the specifications, every error the server shapes
itself also carries a stable ``code`` (``{"message": "...", "code":
"not_found"}``) that a client can act on or translate, while ``message``
stays the English text for people. The list is closed and documented in
``docs/en/client-guide.md``; a client treats an unknown code like a missing one
and shows the message. The code follows from the status unless the raising
code names one (``ApiError``), as the few places where one status covers two
different client reactions do (no token versus a stale token, a request body
over the limit versus a chosen file over the limit).
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from neo4j.exceptions import ServiceUnavailable, TransientError
from starlette import status
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import Match

from dataregium.graph.dialect import refused_for_memory
from dataregium.graph.graph import DatabaseFull
from dataregium.logging import get_logger
from dataregium.postgres.database import NotText, PostgresUnavailable

log = get_logger(__name__)

# Codes a client may act on, by status. Statuses outside this table (405, 415 from the framework) carry no code.
CODE_VALIDATION = "validation_error"  # 400: body, query, OData or extension value not accepted
CODE_LOCALHOST_REDIRECT = "localhost_redirect"  # 400: a client asked to come back to http://localhost
CODE_UNAUTHENTICATED = "unauthenticated"  # 401: no bearer token at all
CODE_INVALID_TOKEN = "invalid_token"  # 401: a label for a stale token, not a secret  # noqa: S105  # nosec B105
CODE_INSUFFICIENT_SCOPE = "insufficient_scope"  # 403: token lacks the scope the route needs
CODE_OWN_PROPOSAL = "own_proposal"  # 403: another person than the proposer approves in this project
CODE_FORBIDDEN = "forbidden"  # 403: the role does not allow the action
CODE_REAUTHENTICATION_REQUIRED = "reauthentication_required"  # 403: a fresh sign-in is needed (administration)
CODE_TWO_STEP_REQUIRED = "two_step_required"  # 403: an administrator without the second step (administration)
CODE_NOT_FOUND = "not_found"  # 404: absent, outside the user's projects, or a feature that is off
CODE_CONFLICT = "conflict"  # 409: a guid that already exists
CODE_VERSION_CONFLICT = "version_conflict"  # 412: the upload builds on a version that is no longer the latest
CODE_IFC_VALIDATION_FAILED = "ifc_validation_failed"  # 422: the project refuses a file with validation errors
CODE_DANGLING_REFERENCE = "dangling_reference"  # 422: an IFC file refers to instances it does not have
CODE_BASE_CHANGED = "base_changed"  # 409: a STEP patch's base is not the bytes it names
CODE_NO_PATCH = "no_patch"  # 409: no STEP patch gives the one version of the other: fetch the file
CODE_INVALID_PATCH = "invalid_patch"  # 422: a STEP patch not in its form, or not one its base takes
CODE_PATCH_MISMATCH = "patch_mismatch"  # 422: a STEP patch makes another file than the one it names
CODE_LOCKED = "locked"  # 423: someone else holds the container's lock
CODE_PRECONDITION_REQUIRED = "precondition_required"  # 428: the change needs If-Match with the ETag that was read
CODE_PAYLOAD_TOO_LARGE = "payload_too_large"  # 413: the request body is over the server's limit
CODE_UPLOAD_TOO_LARGE = "upload_too_large"  # 413: a chosen file or part is over the upload limit
CODE_RATE_LIMITED = "rate_limited"  # 429
CODE_INTERNAL_ERROR = "internal_error"  # 500
CODE_UNAVAILABLE = "unavailable"  # 503: the graph database cannot be reached or is full

CODES_BY_STATUS = {
    400: CODE_VALIDATION,
    401: CODE_INVALID_TOKEN,
    403: CODE_FORBIDDEN,
    404: CODE_NOT_FOUND,
    409: CODE_CONFLICT,
    412: CODE_VERSION_CONFLICT,
    413: CODE_PAYLOAD_TOO_LARGE,
    423: CODE_LOCKED,
    428: CODE_PRECONDITION_REQUIRED,
    429: CODE_RATE_LIMITED,
    500: CODE_INTERNAL_ERROR,
    503: CODE_UNAVAILABLE,
}


class ApiError(HTTPException):
    """An error whose code differs from the one the status implies; ``details`` are fields the body carries besides."""

    def __init__(
        self,
        status_code: int,
        message: str,
        *,
        code: str,
        headers: dict[str, str] | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(status_code, message, headers)
        self.code = code
        self.details = details


def wrong_field(message: str, field: str) -> ApiError:
    """400 with the request's field that is wrong beside the message (F290 a), so that a client need not read its
    words. ``field`` is a name the server chose, never one the request made up."""
    return ApiError(400, message, code=CODE_VALIDATION, details={"field": field})


class UserFacingError(ValueError):
    """A request that cannot be fulfilled, with a message that is safe to show.

    ``str(exc)`` is the English message, for the CLI and the API. ``key`` names the same text in
    the UI catalogues (``error.*``) and ``params`` fills its placeholders, so that a page shows it
    in the user's language (``dataregium.ui.i18n.tr_error``). A parameter may itself carry ``key``
    and ``params`` (a password problem, for instance), or be a list of such values.
    """

    def __init__(self, message: str, *, key: str | None = None, **params: Any) -> None:
        super().__init__(message)
        self.key = key
        self.params = params


def error_body(
    status_code: int, message: str, code: str | None = None, details: dict[str, Any] | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {"message": message}
    code = code or CODES_BY_STATUS.get(status_code)
    if code:
        body["code"] = code
    if details:
        body.update(details)
    return body


def error_response(
    status_code: int,
    message: str,
    headers: dict[str, str] | None = None,
    code: str | None = None,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    return JSONResponse(error_body(status_code, message, code, details), status_code=status_code, headers=headers)


def _location(error: Any) -> str:
    return ".".join(str(piece) for piece in error.get("loc", ()) if piece not in ("body", "query", "path"))


def _summarize_validation(exc: RequestValidationError) -> str:
    """Name the offending fields without reflecting the submitted values."""
    parts = []
    for error in exc.errors()[:5]:
        parts.append(f"{_location(error) or 'request'}: {error.get('msg', 'invalid')}")
    return "Invalid request. " + "; ".join(parts)


def _first_field(exc: RequestValidationError) -> dict[str, Any] | None:
    """The field of the body or the query that the first error is in, as ``field`` beside the message (F290 a), such
    as ``team_id`` or ``ops``: its name, never its value, and none for a key the client made up."""
    errors = exc.errors()
    if not errors or errors[0].get("type") == "extra_forbidden":
        return None
    location = tuple(errors[0].get("loc", ()))
    if len(location) < 2 or location[0] not in ("body", "query", "path") or not isinstance(location[1], str):
        return None  # the body as a whole, JSON that does not parse (its offset), a header or a cookie
    return {"field": location[1]}


ERROR_SCHEMA = {
    "title": "Error",
    "type": "object",
    "description": "The OpenCDE error body (Foundation API), with the server's stable `code` beside the message.",
    "properties": {
        "message": {"type": "string"},
        "code": {"type": "string"},
        "field": {
            "type": "string",
            "description": "The field that is wrong, where the server can tell, such as `team_id` or `ops`; read it "
            "rather than the message, whose words may change.",
        },
    },
    "required": ["message"],
}


def install_openapi_errors(app: FastAPI) -> None:
    """The API document says what the server answers to a request it cannot read: ``400`` with the error body, where
    FastAPI writes ``422`` with its own validation schema (F13 b, S-2)."""
    original = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = original()
        invalid = {
            "description": "Invalid request: a parameter or the body does not have the expected form",
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}},
        }
        for item in schema.get("paths", {}).values():
            for operation in item.values():
                responses = operation.get("responses", {}) if isinstance(operation, dict) else {}
                if "HTTPValidationError" in str(responses.get("422", "")):
                    del responses["422"]
                    responses.setdefault("400", invalid)
        components = schema.setdefault("components", {}).setdefault("schemas", {})
        for name in ("HTTPValidationError", "ValidationError"):
            components.pop(name, None)
        components["Error"] = ERROR_SCHEMA
        return schema

    app.openapi = openapi  # ty: ignore[invalid-assignment]  (FastAPI documents replacing it)


METHODS = ("DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT")


def _methods(app: FastAPI, scope: Any) -> list[str]:
    """Every method the address has, when it lacks the request's. Starlette names those of the first route that fits
    alone, and a method each is a route of its own here. Empty where a route took the request and refused it."""

    def has(method: str) -> bool:
        asked = {**scope, "method": method}
        return any(route.matches(asked)[0] is Match.FULL for route in app.router.routes)

    return [] if has(scope["method"]) else [method for method in METHODS if has(method)]


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def _http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
        headers = dict(exc.headers) if exc.headers else None
        if exc.status_code == status.HTTP_405_METHOD_NOT_ALLOWED and (allowed := _methods(app, request.scope)):
            headers = {**(headers or {}), "Allow": ", ".join(allowed)}
        return error_response(
            exc.status_code, detail, headers, code=getattr(exc, "code", None), details=getattr(exc, "details", None)
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(status.HTTP_400_BAD_REQUEST, _summarize_validation(exc), details=_first_field(exc))

    @app.exception_handler(ServiceUnavailable)
    async def _database_unavailable(request: Request, exc: ServiceUnavailable) -> JSONResponse:
        # The driver could not reach the database (down, restarting, network). Nothing about it is the client's
        # fault, and the message never repeats the driver's text, which names hosts and ports.
        log.error("database_unavailable", path=request.url.path, error_type=type(exc).__name__)
        return error_response(status.HTTP_503_SERVICE_UNAVAILABLE, "The database is not available right now")

    @app.exception_handler(PostgresUnavailable)
    async def _postgres_unavailable(request: Request, exc: PostgresUnavailable) -> JSONResponse:
        # PostgreSQL could not be reached or went away (ADR 0029), as for the graph's driver above; the error type
        # is the driver's, for the operator, and nothing of its text reaches the client.
        cause = type(exc.__cause__ or exc).__name__
        log.error("database_unavailable", path=request.url.path, error_type=cause)
        return error_response(status.HTTP_503_SERVICE_UNAVAILABLE, "The database is not available right now")

    @app.exception_handler(NotText)
    async def _not_text(request: Request, _exc: NotText) -> JSONResponse:
        # A NUL in a parameter or a body, wherever it was: nothing was written, and it is the sender's to mend.
        log.warning("text_refused", path=request.url.path)
        return error_response(status.HTTP_400_BAD_REQUEST, "A text in the request has a NUL character")

    @app.exception_handler(DatabaseFull)
    async def _database_full(request: Request, exc: DatabaseFull) -> JSONResponse:
        # The database had no memory left for the statement and rolled it back; its operator raises the limit.
        log.error("database_full", path=request.url.path)
        return error_response(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc))

    @app.exception_handler(TransientError)
    async def _transient(request: Request, exc: TransientError) -> JSONResponse:
        # A refusal for want of memory from a transaction of its own (the named queries), past the graph's check;
        # any other transient error goes on to the error middleware, which answers 500 as before.
        if not refused_for_memory(exc):
            raise exc
        return await _database_full(request, DatabaseFull())

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error", path=request.url.path, error_type=type(exc).__name__)
        return error_response(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error")
