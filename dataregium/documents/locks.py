# This file was generated with the assistance of an AI coding tool.
"""A container's lock while one person edits it (ADR 0035, F257 a), asked by every write through the extensions. The
Documents API 1.0's own uploads do not ask it (F258 a)."""

from __future__ import annotations

from typing import Any

from dataregium.errors import CODE_LOCKED, ApiError
from dataregium.store.cde import DocumentStore


def refused(held_by: str, until: str) -> ApiError:
    return ApiError(
        423,
        "Someone else holds the container's lock",
        code=CODE_LOCKED,
        details={"field": "lock", "held_by": held_by, "until": until},
    )


async def not_locked(documents: DocumentStore, user_id: str, document_id: str) -> None:
    """423 while someone else holds the document's lock, the managers too, who release it first."""
    held: dict[str, Any] | None = await documents.lock_of_another(user_id=user_id, document_id=document_id)
    if held is not None:
        raise refused(str(held["username"]), str(held["expires_at"]))
