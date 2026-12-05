# This file was generated with the assistance of an AI coding tool.
"""Type libraries (ADR 0038, F260) against hostile input: a library a change set names is an id the server looks up
among those the container reaches, never a path or a name it opens; a refusal is the same for every cause and quotes
nothing given; and the routes want a token before anything."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from opencde.documents import type_libraries
from opencde.main import create_app
from tests.conftest import test_settings as make_settings

pytestmark = pytest.mark.security

HOSTILE = (
    "../../etc/passwd",
    "C:\Windows\win.ini",
    "file:///etc/passwd",
    "https://example.org/library.ifc",
    "' OR 1=1 --",
    "Typbibliotek",
    "0" * 2000,
)


class Reached:
    """A database that answers REACHED with one library, and records what it was asked."""

    def __init__(self) -> None:
        self.asked: list[tuple[Any, ...]] = []

    async def run(self, query: str, *args: Any) -> list[dict[str, Any]]:
        self.asked.append(args)
        return [{"library_id": "6f6f6f6f-6f6f-4f6f-8f6f-6f6f6f6f6f6f"}]


async def test_a_library_is_an_id_among_those_reached_and_a_refusal_quotes_nothing() -> None:
    database = Reached()
    for hostile in HOSTILE:
        with pytest.raises(type_libraries.LibraryRefused) as refused:
            await type_libraries.reach(database, "u", "p", "c", [hostile])  # ty: ignore[invalid-argument-type]
        assert hostile not in str(refused.value)
    assert all(args[0:3] == ("u", "p", "c") for args in database.asked), "always from the member and the container"
    found = await type_libraries.reach(database, "u", "p", "c", ["6F6F6F6F-6F6F-4F6F-8F6F-6F6F6F6F6F6F"])  # ty: ignore[invalid-argument-type]
    assert list(found) == ["6F6F6F6F-6F6F-4F6F-8F6F-6F6F6F6F6F6F"]
    many = [f"6f6f6f6f-6f6f-4f6f-8f6f-6f6f6f6f6f{n:02d}" for n in range(type_libraries.MAX_PER_CHANGE_SET + 1)]
    with pytest.raises(type_libraries.LibraryRefused):
        await type_libraries.reach(database, "u", "p", "c", many)  # ty: ignore[invalid-argument-type]
    with pytest.raises(type_libraries.LibraryRefused):
        await type_libraries.check(None, "u", "p", "c", [{"tool": "append_type", "library": "x", "type": "t"}])
    await type_libraries.check(None, "u", "p", "c", [{"tool": "create_wall"}])  # no library, nothing to check


def test_the_types_read_are_cut_and_only_texts() -> None:
    read = type_libraries.types_of(
        [
            {"guid": "0" * 40, "name": "x" * 1000, "ifc_class": 5, "predefined_type": None, "description": ["a"]},
            {"name": "no guid"},
            "not an object",
        ]
    )
    assert read == [
        {"guid": "0" * 22, "name": "x" * 255, "ifc_class": None, "predefined_type": None, "description": None}
    ]


def test_the_routes_want_a_token_first(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, store_url="postgresql://cde@127.0.0.1:9/cde")
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        libraries = f"/documents/1.0/projects/{'0' * 32}/type-libraries"
        assert client.get(libraries).status_code == 401
        assert client.get(f"{libraries}/{'0' * 32}/types").status_code == 401
        assert client.post(libraries, json={"document_id": "0" * 32, "level": "project"}).status_code == 401
        assert client.delete(f"{libraries}/{'0' * 32}").status_code == 401
