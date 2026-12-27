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
from dataregium.admin import queries
from dataregium.admin.access import AdminDep, AdminForm, admin_context, redirect_with_notice, text
from dataregium.admin.doctor import backup_check, run_checks
from dataregium.admin.queries import FiguresDep
from dataregium.auth.dependencies import TokensDep
from dataregium.deps import AuditLogDep, GraphDep, ModelGraphDep, PostgresDep, SettingsDep, StorageDep, UsersDep
from dataregium.settings import env_name
from dataregium.store.accounts.sessions import WebSessionsDep
from dataregium.store.protocols import UserStore
from dataregium.ui.links import dataspatium_link
from dataregium.ui.templating import render

router = APIRouter(prefix="/admin", include_in_schema=False)

AUDIT_LIMIT = 200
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


@router.get("/audit")
async def audit_page(
    request: Request,
    admin: AdminDep,
    audit_log: AuditLogDep,
    users: UsersDep,
    type: str | None = Query(None, max_length=64),
) -> Response:
    prefix = (type or "").strip()[:64] or None
    names = await _names(users)
    rows = _audit_rows(await audit.recent(audit_log, limit=AUDIT_LIMIT, type_prefix=prefix))
    return render(
        request,
        "admin/audit.html",
        admin_context(request, admin, "audit", rows=rows, names=names, type_prefix=prefix or "", limit=AUDIT_LIMIT),
    )


@router.get("/audit.csv")
async def audit_csv(
    request: Request,
    admin: AdminDep,
    audit_log: AuditLogDep,
    type: str | None = Query(None, max_length=64),
) -> Response:
    prefix = (type or "").strip()[:64] or None
    rows = _audit_rows(await audit.recent(audit_log, limit=10_000, type_prefix=prefix))
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["at", "type", "actor", "client_id", "ip", "details"])
    for row in rows:
        writer.writerow([row["at"], row["type"], row["actor"], row["client_id"], row["ip"], row["details"]])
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
