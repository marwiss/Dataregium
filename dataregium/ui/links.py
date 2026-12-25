# This file was generated with the assistance of an AI coding tool.
"""Links from the server's pages into a Dataspatium installation.

An extension outside the specifications, agreed with Dataspatium: when the operator sets
``DATAREGIUM_DATASPATIUM_URL``, project and document pages offer "Open in
Dataspatium". The app's route is ``#/inhamta/opencde`` with the server's
public URL and, optionally, the project, the document and the version
index; older app releases open the source and ignore the rest.
"""

from __future__ import annotations

import re
from urllib.parse import urlencode

from dataregium.settings import Settings


def _is_safari(user_agent: str) -> bool:
    """Safari, whose name the other browsers carry too."""
    return "Safari/" in user_agent and re.search(r"Chrom|CriOS|FxiOS|Edg|OPR/|Android", user_agent) is None


def after_start(settings: Settings, user_agent: str) -> str:
    """Where the start file's sign-in leads: the app with this server as its source, or the server's own pages when
    the owner chose them, when no app is configured, or in Safari, which lets no page on https reach a server on
    http, also not on the same computer. The address comes from the settings alone."""
    app = dataspatium_link(settings) if settings.local_opens == "app" and not _is_safari(user_agent) else None
    return app or "/"


def dataspatium_link(
    settings: Settings,
    *,
    project_id: str | None = None,
    document_id: str | None = None,
    version_index: int | None = None,
) -> str | None:
    """The deep link, or ``None`` when no Dataspatium installation is configured."""
    if not settings.dataspatium_url:
        return None
    query: dict[str, str] = {"server": settings.public_url}
    if project_id:
        query["project"] = project_id
    if document_id:
        query["document"] = document_id
        if version_index is not None:
            query["version"] = str(version_index)
    return f"{settings.dataspatium_url.rstrip('/')}/#/inhamta/opencde?{urlencode(query)}"
