# This file was generated with the assistance of an AI coding tool.
"""Application factory.

``create_app()`` wires settings, logging, middleware, error handling, the
databases and the routers together: the core's, when the process serves it, and
those of the modules it serves (ADR 0033), which the registry in
:mod:`dataregium.modules` gives without the core importing them.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from dataregium import __version__, capabilities, health, processes
from dataregium.accounts import routes_manage as manage_routes
from dataregium.admin import api as admin_api
from dataregium.admin import api_organisations, graph_query, routes_requests
from dataregium.admin import router as admin_router
from dataregium.admin.access import install_page_handlers
from dataregium.auth import metadata as oauth2_metadata
from dataregium.auth import routes as oauth2_routes
from dataregium.auth.resources import APP_API, MCP_PATH
from dataregium.bootstrap import (
    make_graph,
    make_postgres,
    make_storage,
    make_store,
    make_workcopy,
    uses_graph,
    wait_for_graph,
)
from dataregium.errors import install_error_handlers, install_openapi_errors
from dataregium.etag import ETagMiddleware
from dataregium.graph.cleanup import ExpiryCleaner
from dataregium.graph.schema import apply_schema
from dataregium.ids import new_id
from dataregium.logging import configure_logging, get_logger
from dataregium.middleware import (
    ApiCORSMiddleware,
    BodySizeLimitMiddleware,
    ForeignWorkerMiddleware,
    LoopbackHostMiddleware,
    RequestIDMiddleware,
    SecurityHeadersMiddleware,
    UnhandledErrorMiddleware,
)
from dataregium.modules import served
from dataregium.postgres.cleanup import delete_expired as delete_expired_rows
from dataregium.postgres.database import wait_for_postgres
from dataregium.postgres.schema import migrate, require_current
from dataregium.ratelimit import PathRateLimitMiddleware, install_rate_limiting
from dataregium.requestlog import RequestLogMiddleware, RequestLogWriter
from dataregium.settings import LOOPBACK_HOSTS, Settings, names_unread
from dataregium.store.logbook.postgres import request_log_store
from dataregium.timeutil import now_iso
from dataregium.ui.links import dataspatium_link
from dataregium.ui.templating import STATIC_DIR, render
from dataregium.web import account as account_routes
from dataregium.web import file_return
from dataregium.web import routes as web_routes
from dataregium.web.dependencies import NO_STORE, WebUserDep

DESCRIPTION = """\
Server implementation of the buildingSMART OpenCDE APIs:

* **Foundation API 1.0**: service discovery, OAuth2 authorization code with PKCE, current user.
* **BCF API 3.0**: projects, topics, comments, viewpoints, files, documents and events.
* **BCF API 2.1**: the same on the same data, for clients that know nothing newer.
* **Documents API 1.0**: document selection, download, upload and version queries.

The server's own data lives in PostgreSQL, or in a graph database (Neo4j or Memgraph); IFC-DB's models live in
the graph. Source: https://github.com/marwiss/Dataregium

Uses ifc-model-ops, https://github.com/marwiss/IFC-Model-Ops, licensed under AGPL-3.0-or-later.
"""

OPENAPI_TAGS = [
    {"name": "Foundation API", "description": "Service discovery and authentication (Foundation API 1.0)."},
    {"name": "BCF API", "description": "Issue management (BCF API 3.0)."},
    {"name": "BCF API 2.1", "description": "Issue management for clients that know nothing newer than 2.1."},
    {"name": "Documents API", "description": "Document exchange (Documents API 1.0)."},
    {"name": "operations", "description": "Health endpoints for containers and monitoring."},
    {
        "name": "Administration (extension)",
        "description": "Outside the OpenCDE specifications: administration for clients holding the `admin` scope.",
    },
    {
        "name": "Capabilities (extension)",
        "description": "Outside the OpenCDE specifications: which extensions and limits this server has.",
    },
    {
        "name": "OAuth2 metadata (extension)",
        "description": "Outside the OpenCDE specifications: the authorization server metadata (RFC 8414) and, while "
        "the MCP endpoint is on, its protected resource metadata (RFC 9728).",
    },
    {
        "name": "MCP (extension)",
        "description": "Outside the OpenCDE specifications: the Model Context Protocol endpoint for AI programs, while "
        "it is on (ADR 0028). Its tools read the projects' models; nothing is approved or published through it.",
    },
    {
        "name": "Relay to the app (extension)",
        "description": "Outside the OpenCDE specifications: the commands of a user's AI program on their way to the same "
        "user's open Dataspatium, while it is on (ADR 0048).",
    },
    {
        "name": "IFC validation (extension)",
        "description": "Outside the OpenCDE specifications: the result of checking an uploaded IFC file against the IFC "
        "schema. The version's metadata carries a summary and the address of this report.",
    },
    {
        "name": "Modelling operations (extension)",
        "description": "Outside the OpenCDE specifications: a change set of ifc-model-ops's operations, built step by "
        "step on an IFC version, tried with GlobalIds derived from its id and proposed on a BCF topic (ADR 0036).",
    },
    {
        "name": "Handover (extension)",
        "description": "Outside the OpenCDE specifications: a project closed and handed over to its asset's operation, "
        "the rest kept read-only until the day it is kept to (ISO 19650 K17, ADR 0035).",
    },
]


#: Robots that show a shared link's title and picture, and neither index nor train on what they fetch.
PREVIEW_ROBOTS = (
    "LinkedInBot",
    "facebookexternalhit",
    "Twitterbot",
    "Slackbot-LinkExpanding",
    "Discordbot",
    "WhatsApp",
    "TelegramBot",
    "SkypeUriPreview",
)
SEARCH_ROBOTS = ("Googlebot", "Bingbot", "DuckDuckBot")


def create_app(settings: Settings | None = None, *, startup_wait_seconds: float = 60.0) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.log_level, settings.log_json)
    log = get_logger(__name__)
    core = settings.serves("core")
    modules = served(settings)
    key = settings.git_github_app_key_file
    if settings.serves("geo") and key is not None and key.exists():
        # The geodata module reads users' files; the process that does must not be able to read the GitHub App's key,
        # which may write to every repository the app is installed on (the security review's M3).
        raise RuntimeError("the geodata module runs in a process without the GitHub App's key: DATAREGIUM_ROLES apart")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        app.state.settings = settings
        app.state.started_at = time.monotonic()  # the administration API reports the uptime from it
        app.state.graph = make_graph(settings)
        app.state.workcopy = make_workcopy(settings)
        app.state.store = make_store(settings) or app.state.graph  # the server's own data (F24 a)
        app.state.postgres = make_postgres(settings)  # the server's own data in PostgreSQL (ADR 0029)
        # No graph at all in tiers 1 and 2, where PostgreSQL holds the server's own data and IFC-DB is off (F58 a):
        # the IFC graph's connection is made, as the choosers take it, but never connected.
        app.state.uses_graph = uses_graph(settings)
        app.state.storage = make_storage(settings)
        # A module's services; a process that serves none of them has none (ADR 0033).
        app.state.git = app.state.ifcgraph = None
        for module in modules:
            if module.start is not None:
                await module.start(app.state, settings)

        roles = [*(["core"] if core else []), *(module.name for module in modules)]
        process_id, started_at = new_id(), now_iso()  # this process in the registry (ADR 0033)

        async def each_round() -> None:
            if app.state.postgres is not None:
                try:  # the registry's trouble never stops the round
                    await processes.seen(
                        app.state.postgres,
                        process_id,
                        roles,
                        __version__,
                        started_at,
                        settings.cleanup_interval_seconds,
                    )
                except Exception as exc:
                    log.warning("process_registry_failed", error=type(exc).__name__)
            if core and app.state.postgres is not None:
                await delete_expired_rows(app.state.postgres, storage=app.state.storage)
            for module in modules:
                if module.each_round is not None:
                    await module.each_round(app.state, settings)

        cleaner = ExpiryCleaner(  # what expires is in PostgreSQL when it holds the server's own data
            app.state.store if app.state.postgres is None and core else None,
            settings.cleanup_interval_seconds,
            app.state.storage,
            each_round=each_round,
        )
        app.state.requestlog = (
            RequestLogWriter(
                request_log_store(app.state.store, app.state.postgres), settings.request_log_retention_hours
            )
            if settings.request_log_enabled
            else None
        )
        if unread := names_unread():
            log.warning("settings_unread", names=sorted(unread))  # the names alone: a value may be a secret
        log.info(
            "server_starting",
            version=__version__,
            environment=settings.environment,
            public_url=settings.public_url,
            graph_dialect=settings.graph_dialect.value if app.state.uses_graph else None,
            graph_database=settings.database_name if app.state.uses_graph else None,
            store="postgres" if app.state.postgres is not None else "graph",
            roles=roles,
        )
        if startup_wait_seconds > 0:
            if app.state.uses_graph:
                await wait_for_graph(app.state.graph, startup_wait_seconds)
                await apply_schema(app.state.graph)
            if app.state.store is not app.state.graph:
                await wait_for_graph(app.state.store, startup_wait_seconds)
                await apply_schema(app.state.store)
            if app.state.workcopy is not None and app.state.uses_graph:
                await wait_for_graph(app.state.workcopy, startup_wait_seconds)
                await apply_schema(app.state.workcopy)
            if app.state.postgres is not None:
                await wait_for_postgres(app.state.postgres, startup_wait_seconds)
                if settings.migrate_at_start:
                    await migrate(app.state.postgres)
                else:  # `dataregium migrate` ran before this process started (compose.prod.yaml's service migrate)
                    await require_current(app.state.postgres)
            for module in modules:
                if module.prepared is not None:
                    await module.prepared(app.state, settings)
            cleaner.start()
        try:
            yield
        finally:
            await cleaner.stop()
            if app.state.postgres is not None:
                with contextlib.suppress(Exception):  # the row expires anyway
                    await processes.gone(app.state.postgres, process_id)
            for module in reversed(modules):
                if module.stop is not None:
                    await module.stop(app.state, settings)
            if app.state.workcopy is not None:
                await app.state.workcopy.close()
            if app.state.requestlog is not None:
                await app.state.requestlog.close()
            if app.state.store is not app.state.graph:
                await app.state.store.close()
            if app.state.postgres is not None:
                await app.state.postgres.close()
            await app.state.graph.close()
            log.info("server_stopped")

    app = FastAPI(
        title="Dataregium OpenCDE server",
        description=DESCRIPTION,
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if settings.api_docs_on else None,  # Swagger UI from a CDN: off in production by default
        redoc_url=None,
        openapi_tags=OPENAPI_TAGS,
        license_info={"name": "AGPL-3.0-or-later", "url": "https://www.gnu.org/licenses/agpl-3.0.html"},
    )

    install_error_handlers(app)
    install_openapi_errors(app)
    install_page_handlers(app)
    install_rate_limiting(
        app,
        settings.rate_limits_enabled,
        production=settings.is_production,
        storage_uri=settings.rate_limit_storage.get_secret_value(),
        sign_in=settings.rate_limit_sign_in,
    )

    # Middleware runs outermost-last: request id first, then size limit, CORS, ETag, headers on the way out.
    # Unhandled errors are turned into the spec 500 innermost, so CORS and the security headers still apply.
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(
        PathRateLimitMiddleware,
        api_limit=settings.rate_limit_api,
        patterns=tuple(rule for module in modules if module.rate_limits for rule in module.rate_limits(settings)),
    )
    app.add_middleware(ForeignWorkerMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(ETagMiddleware, prefixes=_unique(*(module.api_prefixes for module in modules)))
    app.add_middleware(
        ApiCORSMiddleware,
        include_prefixes=_unique(
            ("/foundation/", "/manage/", "/admin/api/", "/.well-known/"), *(module.api_prefixes for module in modules)
        ),
        exclude_patterns=_unique(*(module.page_patterns for module in modules)),
        allow_private_network=settings.is_local,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        # Content-Disposition carries the file name of binary uploads (Foundation API 1.9) and downloads; If-Match
        # guards the writes on a read (the containers, their template, the control plans' properties).
        allow_headers=[
            *_unique(
                (
                    "Authorization",
                    "Content-Type",
                    "Content-Disposition",
                    "Accept",
                    "If-Match",
                    "If-None-Match",
                    "X-Request-ID",
                ),
                *(module.allowed_headers for module in modules),
            )
        ],
        expose_headers=[
            *_unique(
                ("ETag", "Location", "Content-Disposition", "X-Request-ID", "X-Total-Count", "Link", "Retry-After"),
                *(module.exposed_headers for module in modules),
            )
        ],
        max_age=600,
    )
    if settings.mcp_enabled and settings.named_origins:
        # The MCP endpoint is shared with the named origins only, which its own check lets in (ADR 0028).
        app.add_middleware(
            ApiCORSMiddleware,
            include_prefixes=(MCP_PATH,),
            exclude_patterns=(),
            allow_private_network=settings.is_local,
            allow_origins=settings.named_origins,
            allow_credentials=False,
            allow_methods=["POST"],
            allow_headers=[
                "Authorization",
                "Content-Type",
                "Accept",
                "MCP-Protocol-Version",
                "Mcp-Method",
                "Mcp-Name",
                "X-Request-ID",
            ],
            # The challenge names the metadata and the scope to ask for.
            expose_headers=["WWW-Authenticate", "X-Request-ID"],
            max_age=600,
        )
    if settings.app_relay_enabled and settings.named_origins:
        # The app's side of the relay, for the named origins only; the AI program's side is shared with no page.
        app.add_middleware(
            ApiCORSMiddleware,
            include_prefixes=(f"{APP_API}/",),
            exclude_patterns=(),
            allow_private_network=settings.is_local,
            allow_origins=settings.named_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
            expose_headers=["Retry-After", "X-Request-ID"],
            max_age=600,
        )
    if settings.is_local:
        # Added last, so that it is the first layer a request meets (ADR 0023).
        app.add_middleware(LoopbackHostMiddleware, hosts=LOOPBACK_HOSTS)
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=settings.max_json_body_bytes,
        exempt_prefixes=_unique(*(module.upload_prefixes for module in modules)),
        exempt_patterns=_unique(*(module.upload_patterns for module in modules)),
    )
    app.add_middleware(RequestLogMiddleware)  # sees the final status; inside the request id so it can record it
    app.add_middleware(RequestIDMiddleware)

    app.state.home = next((page for module in modules if module.home and (page := module.home(settings))), None)
    app.include_router(health.router)
    for module in modules:  # only the APIs the server offers (DATAREGIUM_APIS); sign-in serves them all
        for router in module.routers(settings):
            app.include_router(router)
    if not core:
        return app
    app.include_router(oauth2_routes.router)
    app.include_router(oauth2_metadata.router)
    app.include_router(web_routes.router)
    if settings.file_return_enabled:
        app.include_router(file_return.router)
    app.include_router(account_routes.router)
    app.include_router(manage_routes.router)
    if settings.admin_ui_enabled:
        app.include_router(admin_router.router)
    if settings.admin_api_enabled:
        app.include_router(routes_requests.api_router)
        app.include_router(admin_api.router)
        app.include_router(api_organisations.router)
        if settings.graph_query_enabled and settings.store_url is None:  # it reads the store alone (ADR 0029)
            app.include_router(graph_query.router)
    app.include_router(capabilities.router)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False, response_class=HTMLResponse)
    async def index(request: Request, web_user: WebUserDep) -> Response:
        if web_user is not None:  # someone signed in has projects to go to (F304 b)
            return RedirectResponse(app.state.home or "/account", status_code=302, headers=NO_STORE)
        return render(
            request,
            "index.html",
            {
                "version": __version__,
                "dataspatium": dataspatium_link(settings),
                "foundation": settings.offers("foundation"),
                "preview": f"{settings.public_url.rstrip('/')}/",
            },
        )

    @app.get("/robots.txt", include_in_schema=False, response_class=PlainTextResponse)
    async def robots() -> str:
        """No robot is to read the server, neither a search engine's nor an AI company's (B-140). Those that show a
        shared link's title and picture may read the start page alone (F313 a), and so may the search engines, who
        else never see that it is not to be shown among their results (F314 a)."""
        page = "Allow: /$\nAllow: /?lang=\n"
        previews = "".join(f"User-agent: {name}\n" for name in PREVIEW_ROBOTS)
        searches = "".join(f"User-agent: {name}\n" for name in SEARCH_ROBOTS)
        return (
            f"{previews}{page}Allow: /static/preview-\nDisallow: /\n\n"
            f"{searches}{page}Disallow: /\n\n"
            "User-agent: *\nDisallow: /\n"
        )

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon() -> FileResponse:
        """Browsers ask for this path unprompted; the pages themselves link the SVG and PNG icons."""
        return FileResponse(
            STATIC_DIR / "favicon.ico", media_type="image/x-icon", headers={"Cache-Control": "public, max-age=86400"}
        )

    return app


def _unique(*groups: tuple[str, ...]) -> tuple[str, ...]:
    """The prefixes or patterns of the core and the modules, each once, in order."""
    return tuple(dict.fromkeys(item for group in groups for item in group))
