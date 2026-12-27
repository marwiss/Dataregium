# This file was generated with the assistance of an AI coding tool.
"""The limits on a question to a layer: one the database ends is the client's to narrow, never a fault of the server."""

from __future__ import annotations

from typing import Any

import pytest
from asyncpg.exceptions import QueryCanceledError
from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError

from dataregium.geo import routes


async def test_a_question_over_the_databases_time_is_a_400_that_says_so() -> None:
    class Slow:
        async def write(self, work: Any) -> Any:
            raise QueryCanceledError("canceling statement due to statement timeout")

    with pytest.raises(HTTPException) as refused:
        await routes.bounded(Slow(), lambda tx: tx.one("SELECT 1"))  # ty: ignore[invalid-argument-type]
    assert refused.value.status_code == 400 and "smaller part" in refused.value.detail


@pytest.mark.parametrize("kind", [routes.Offset, routes.Version])
def test_a_number_the_database_has_no_room_for_is_refused_before_it(kind: Any) -> None:
    assert TypeAdapter(kind).validate_python(1_000_000_000) == 1_000_000_000
    with pytest.raises(ValidationError):
        TypeAdapter(kind).validate_python(10**30)
