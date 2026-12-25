# This file was generated with the assistance of an AI coding tool.
"""The answer while someone else holds a container's lock (ADR 0035, F257 a), as every write through the extensions
gives it."""

from __future__ import annotations

import asyncio
from typing import Any, cast

import pytest

from dataregium.documents.locks import not_locked
from dataregium.errors import ApiError
from dataregium.store.cde import DocumentStore


class Locks:
    def __init__(self, held: dict[str, Any] | None) -> None:
        self.held = held

    async def lock_of_another(self, *, user_id: str, document_id: str) -> dict[str, Any] | None:
        return self.held


def test_a_lock_of_another_names_who_holds_it_and_until_when() -> None:
    until = "2026-12-23T04:00:00.000Z"
    documents = cast("DocumentStore", Locks({"username": "anna", "expires_at": until}))
    with pytest.raises(ApiError) as refused:
        asyncio.run(not_locked(documents, "u", "d"))
    assert (refused.value.status_code, refused.value.code) == (423, "locked")
    assert refused.value.details == {"field": "lock", "held_by": "anna", "until": until}


def test_no_lock_of_another_keeps_nobody_out() -> None:
    asyncio.run(not_locked(cast("DocumentStore", Locks(None)), "u", "d"))
