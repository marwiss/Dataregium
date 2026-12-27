# This file was generated with the assistance of an AI coding tool.
"""Admin overview, sessions, audit log and settings pages."""

from __future__ import annotations

import asyncio
import csv
import io
import json
from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response

from dataregium import audit, processes
from dataregium.accounts.roles import Role
from dataregium.admin import queries
from dataregium.admin.access import AdminDep, AdminForm, admin_context, redirect_with_notice, text
from dataregium.admin.doctor import backup_check, run_checks
from dataregium.admin.queries import FiguresDep
from dataregium.auth.dependencies import TokensDep
from dataregium.deps import (
    AuditLogDep,
    ClientsDep,
    GraphDep,
    ModelGraphDep,
    PostgresDep,
    ProjectsDep,
    SettingsDep,
    StorageDep,
    UsersDep,
)
from dataregium.settings import env_name
from dataregium.store.accounts.sessions import WebSessionsDep
from dataregium.store.protocols import ClientStore, ProjectStore, UserStore
from dataregium.ui.i18n import tr
from dataregium.ui.links import dataspatium_link
from dataregium.ui.templating import render

router = APIRouter(prefix="/admin", include_in_schema=False)

ROLES = {role.value for role in Role}
AUDIT_LIMIT = 200
AUDIT_SEARCHED = 5_000  # how far back a search looks
SAFE_SETTINGS = (
    "environment",
    "public_url",
    "store_url",
    "graph_dialect",
    "graph_uri",
    "graph_user",
    "graph_database",
    "graph_public_bolt_url",
    "graph_query_enabled",
    "graph_query_max_rows",
    "graph_query_timeout_seconds",
    "mcp_enabled",
    "dataspatium_url",
    "admin_api_enabled",
    "data_dir",
    "backup_dir",
    "max_upload_bytes",
    "upload_part_bytes",
    "max_image_bytes",
    "max_json_body_bytes",
    "authorization_code_ttl_seconds",
    "access_token_ttl_seconds",
    "refresh_token_ttl_seconds",
    "web_session_ttl_seconds",
    "web_session_idle_seconds",
    "form_token_ttl_seconds",
    "documents_session_ttl_seconds",
    "upload_session_ttl_seconds",
    "dynamic_client_registration",
    "allow_localhost_redirects",
    "rate_limits_enabled",
    "admin_ui_enabled",
    "server_assigned_id_prefix",
    "ifcgraph_enabled",
    "bsdd_enabled",
    "bsdd_api_url",
    "rooms_enabled",
    "request_log_enabled",
    "request_log_retention_hours",
    "cors_origins",
    "trusted_proxies",
    "cleanup_interval_seconds",
    "log_level",
    "log_json",
)


async def _names(users: UserStore) -> dict[str, str]:
    """The user names by id, for the events' actors, which the log keeps by id."""
    return {user.id: user.username for user in await users.search(limit=1000)}


@router.get("")
async def overview(
    request: Request,
    admin: AdminDep,
    graph: GraphDep,
    postgres: PostgresDep,
    figures: FiguresDep,
    audit_log: AuditLogDep,
    settings: SettingsDep,
    users: UsersDep,
) -> Response:
    reachable = await queries.store_answers(graph, postgres, settings)
    counts = await figures.counts() if reachable else {}
    recent = await audit.recent(audit_log, limit=10) if reachable else []
    running = await processes.running(postgres) if reachable and postgres is not None else []
    return render(
        request,
        "admin/overview.html",
        admin_context(
            request,
            admin,
            "overview",
            counts=counts,
            recent=recent,
            names=await _names(users) if recent else {},
            processes=running,
            registry=postgres is not None,
            backup=await asyncio.to_thread(backup_check, settings),
            graph_ok=reachable,
            dialect="postgres" if postgres is not None else graph.dialect.name.value,  # the store's
            tier=settings.tier.value,
            dataspatium=dataspatium_link(settings),
        ),
    )


# ---------------------------------------------------------------------------- sessions


@router.get("/sessions")
async def sessions_page(request: Request, admin: AdminDep, tokens: TokensDep, sessions: WebSessionsDep) -> Response:
    form = AdminForm(request, admin, "admin-sessions")
    return render(
        request,
        "admin/sessions.html",
        admin_context(
            request,
            admin,
            "sessions",
            families=await tokens.live_families(),
            web_sessions=await sessions.live(),
            form_token=form.token(),
        ),
    )


@router.post("/sessions")
async def sessions_action(
    request: Request, admin: AdminDep, audit_log: AuditLogDep, tokens: TokensDep, sessions: WebSessionsDep
) -> Response:
    form = AdminForm(request, admin, "admin-sessions")
    data = await request.form()
    if not form.check(data.get("form_token")):
        return redirect_with_notice("/admin/sessions", "form_expired")
    action = text(data, "action", max_length=32)
    if action == "revoke_family":
        user_id, family_id = text(data, "user_id", max_length=64), text(data, "family_id", max_length=64)
        await tokens.revoke_family(family_id, user_id=user_id)
        await form.record(audit_log, "session.revoke_family", user_id=user_id)
    elif action == "revoke_web":
        session_id = text(data, "session_id", max_length=128)
        await sessions.delete_by_id(session_id)
        await form.record(audit_log, "session.revoke_web")
    elif action == "revoke_user":
        user_id = text(data, "user_id", max_length=64)
        await tokens.revoke_all_for_user(user_id)
        await form.record(audit_log, "session.revoke_user", user_id=user_id)
    else:
        return redirect_with_notice("/admin/sessions", "invalid")
    return redirect_with_notice("/admin/sessions", "revoked")


# ---------------------------------------------------------------------------- audit log


def _details_text(details: Any) -> str:
    """An event's details as the JSON they were stored as, for the page and the CSV: never Python's own repr."""
    if not details:
        return ""
    if isinstance(details, str):
        return details
    return json.dumps(details, sort_keys=True, ensure_ascii=False, default=str)


def _audit_rows(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "at": row.get("at"),
            "type": row.get("type"),
            "actor": row.get("actor_user_id") or "",  # the field the event keeps, as /admin/api/audit reads it
            "client_id": row.get("client_id") or "",
            "ip": row.get("ip") or "",
            "details": _details_text(row.get("details")),
        }
        for row in events
    ]


async def _in_words(
    request: Request, events: list[dict[str, Any]], users: UserStore, clients: ClientStore, projects: ProjectStore
) -> list[dict[str, Any]]:
    """The events with what a person reads (F347 a): who, with which application, and the project, person and role
    each is about. An administrator is no member of the projects, so a document is only its id."""
    names = await _names(users)
    apps = {client.client_id: client.name for client in await clients.all()}
    of = {"project_id": {project.project_id: project.name for project in await projects.all()}, "user_id": names}
    of["client_id"] = apps
    rows = _audit_rows(events)
    for event, row in zip(events, rows, strict=True):
        found = event.get("details")
        details = found if isinstance(found, dict) else {}
        about = [
            of[key].get(str(details[key])) or "" for key in ("project_id", "user_id", "client_id") if key in details
        ]
        about += [str(details[key]) for key in ("username", "name", "tool") if details.get(key)]
        if details.get("role") in ROLES:
            about.append(tr(request, f"role.{details['role']}"))
        row["who"] = names.get(row["actor"], row["actor"])
        row["app"] = apps.get(row["client_id"], row["client_id"])
        row["about"] = [text for text in dict.fromkeys(about) if text]
    return rows


def _matching(request: Request, rows: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    """The rows every word of the search is in, in what the page says or in the raw text behind it."""
    words = query.casefold().split()

    def holds(row: dict[str, Any]) -> bool:
        said = [tr(request, f"event.{row['type']}"), row["who"], row["app"], *row["about"]]
        whole = " ".join([*said, *(str(row[key]) for key in ("at", "type", "ip", "details"))]).casefold()
        return all(word in whole for word in words)

    return [row for row in rows if holds(row)] if words else rows


@router.get("/audit")
async def audit_page(
    request: Request,
    admin: AdminDep,
    audit_log: AuditLogDep,
    users: UsersDep,
    clients: ClientsDep,
    projects: ProjectsDep,
    type: str | None = Query(None, max_length=64),
    q: str = Query("", max_length=100),
) -> Response:
    prefix = (type or "").strip()[:64] or None
    events = await audit.recent(audit_log, limit=AUDIT_SEARCHED if q.strip() else AUDIT_LIMIT, type_prefix=prefix)
    rows = _matching(request, await _in_words(request, events, users, clients, projects), q)[:AUDIT_LIMIT]
    return render(
        request,
        "admin/audit.html",
        admin_context(
            request,
            admin,
            "audit",
            rows=rows,
            type_prefix=prefix or "",
            q=q.strip(),
            limit=AUDIT_LIMIT,
            searched=AUDIT_SEARCHED,
        ),
    )


def _cell(value: object) -> str:
    """A value as a spreadsheet shows it: one that begins as a formula does gets an apostrophe before it, since a
    client's id in a refused call is whatever was sent."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


@router.get("/audit.csv")
async def audit_csv(
    request: Request,
    admin: AdminDep,
    audit_log: AuditLogDep,
    users: UsersDep,
    clients: ClientsDep,
    projects: ProjectsDep,
    type: str | None = Query(None, max_length=64),
    q: str = Query("", max_length=100),
) -> Response:
    prefix = (type or "").strip()[:64] or None
    events = await audit.recent(audit_log, limit=10_000, type_prefix=prefix)
    rows = _matching(request, await _in_words(request, events, users, clients, projects), q)
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["at", "type", "actor", "client_id", "ip", "details"])
    for row in rows:
        cells = (row[name] for name in ("at", "type", "actor", "client_id", "ip", "details"))
        # nosemgrep: python.django.security.injection.csv-writer-injection.csv-writer-injection
        writer.writerow([_cell(value) for value in cells])
    return Response(
        buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="audit.csv"', "Cache-Control": "no-store"},
    )


# ---------------------------------------------------------------------------- settings


@router.get("/settings")
async def settings_page(
    request: Request,
    admin: AdminDep,
    graph: GraphDep,
    models: ModelGraphDep,
    settings: SettingsDep,
    storage: StorageDep,
    postgres: PostgresDep,
) -> Response:
    values = [(env_name(name), getattr(settings, name)) for name in SAFE_SETTINGS]
    shown = [(name, value.value if hasattr(value, "value") else value) for name, value in values]
    checks = await run_checks(settings, models, storage, store=graph, postgres=postgres)
    return render(
        request, "admin/settings.html", admin_context(request, admin, "settings", values=shown, checks=checks)
    )
