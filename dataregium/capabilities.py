# This file was generated with the assistance of an AI coding tool.
"""The capabilities document: what this server offers beyond the OpenCDE specifications.

``GET /.well-known/dataregium`` (no authentication, CORS as for the API, cacheable
for a few minutes) tells a client which extensions are on, so that it can
adapt instead of probing: dynamic client registration, the request log, the
administration API, the IFC graph and whether its database is published, the
MCP endpoint for AI programs, and the limits a client must respect. Nothing in
it is secret. A server without the document answers 404, which a client reads
as "no extensions". Unknown keys are to be treated as absent. Agreed with
Dataspatium.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from dataregium import __version__
from dataregium.accounts.routes_manage import ROLES as MANAGE_ROLES
from dataregium.auth.scopes import offered_scopes
from dataregium.deps import SettingsDep
from dataregium.modules import installed
from dataregium.settings import Settings

router = APIRouter(tags=["Capabilities (extension)"])

ADMIN_API_VERSION = 1  # counts breaking changes of the administration API


def capabilities(settings: Settings) -> dict[str, Any]:
    """The core's part, with each installed module's APIs, BCF versions and extensions merged in (ADR 0033)."""
    document: dict[str, Any] = {
        "server": {"name": "Dataregium OpenCDE server", "version": __version__, "public_url": settings.public_url},
        "tier": settings.tier.value,  # documents, bim-gis or experimental (OB-46 b, agreed with Dataspatium)
        "apis": {},
        "bcf_versions": [],
        "scopes": offered_scopes(settings),
        "extensions": {
            "dynamic_client_registration": {
                "enabled": settings.dynamic_client_registration,
                "public_clients": True,
                "initial_access_token": bool(settings.dynamic_client_registration_token.get_secret_value()),
                "approval": settings.dynamic_client_approval,
                "unused_days": settings.dynamic_client_unused_days,
                "url": "/foundation/oauth2/reg",
            },
            "request_log": {
                "enabled": settings.request_log_enabled,
                "retention_hours": settings.request_log_retention_hours,
                "url": "/admin/api/requests",
            },
            "admin_api": {
                "enabled": settings.admin_api_enabled,
                "version": ADMIN_API_VERSION,
                "url": "/admin/api",
                "scope": "admin",
            },
            "project_administration": {
                "enabled": True,
                "url": "/manage/1.0/projects",
                "teams_url": "/manage/1.0/projects/{project_id}/teams",
                "scope": "project",
                "roles": list(MANAGE_ROLES),
                "for": "managers of a project",
            },
            "graph_query": (
                {
                    "enabled": True,
                    "url": "/admin/api/graph/query",
                    "max_rows": settings.graph_query_max_rows,
                    "timeout_seconds": settings.graph_query_timeout_seconds,
                }
                if settings.admin_api_enabled and settings.graph_query_enabled and settings.store_url is None
                else {"enabled": False}
            ),
        },
        "limits": {
            "max_upload_bytes": settings.max_upload_bytes,
            "max_image_bytes": settings.max_image_bytes,
            "access_token_ttl_seconds": settings.access_token_ttl_seconds,
        },
        "links": {"dataspatium": settings.dataspatium_url or None},
    }
    for module in installed(settings):
        if module.capabilities is not None:
            part = module.capabilities(settings)
            document["apis"].update(part.get("apis", {}))
            document["bcf_versions"] += part.get("bcf_versions", [])
            document["extensions"].update(part.get("extensions", {}))
    return document


@router.get("/.well-known/dataregium", summary="Capabilities (extension): what this server offers beyond the specs")
@router.get(
    "/.well-known/kontroll",
    summary="Capabilities (extension): the same document under the former name",
    deprecated=True,
)
async def well_known_dataregium(settings: SettingsDep) -> JSONResponse:
    """The server's extensions, limits and links, for clients that adapt to them. Never anything secret.

    ``/.well-known/kontroll`` is the path from before the rename of 2026-11-08 and answers the same.
    """
    return JSONResponse(capabilities(settings), headers={"Cache-Control": "public, max-age=300"})
