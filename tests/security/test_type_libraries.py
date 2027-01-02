# This file was generated with the assistance of an AI coding tool.
"""Type libraries (ADR 0038, F260) against hostile input: a library a change set names is an id the server looks up
among those the container reaches, never a path or a name it opens; a refusal is the same for every cause and quotes
nothing given; and the routes want a token before anything."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.documents import type_libraries
from dataregium.main import create_app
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
    with pytest.raises(type_libraries.LibraryRefused):  # catalogue 1.53.0: an element out of a library too
        await type_libraries.check(None, "u", "p", "c", [{"tool": "append_element", "library": "x", "element": "e"}])
    with pytest.raises(type_libraries.LibraryRefused):
        await type_libraries.check(None, "u", "p", "c", [{"tool": "append_flat", "library": "x", "rooms": ["r"]}])
    await type_libraries.check(None, "u", "p", "c", [{"tool": "create_wall"}])  # no library, nothing to check


def test_the_types_read_are_cut_and_only_texts() -> None:
    read = type_libraries.types_of(
        [
            {
                "guid": "0" * 40,
                "name": "x" * 1000,
                "ifc_class": 5,
                "predefined_type": None,
                "description": ["a"],
                "shape": "yes",
            },
            {"name": "no guid"},
            "not an object",
        ]
    )
    assert read == [
        {
            "guid": "0" * 22,
            "name": "x" * 255,
            "ifc_class": None,
            "predefined_type": None,
            "description": None,
            "shape": None,
        }
    ], "whether a type has a shape is true, false or unknown"


def test_the_routes_want_a_token_first(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, store_url="postgresql://cde@127.0.0.1:9/cde")
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        libraries = f"/documents/1.0/projects/{'0' * 32}/type-libraries"
        assert client.get(libraries).status_code == 401
        assert client.get(f"{libraries}/{'0' * 32}/types").status_code == 401
        assert client.get(f"{libraries}/{'0' * 32}/file").status_code == 401
        assert client.get(f"{libraries}/{'0' * 32}/types/{'0' * 22}/preview.glb").status_code == 401
        assert client.post(libraries, json={"document_id": "0" * 32, "level": "project"}).status_code == 401
        assert client.delete(f"{libraries}/{'0' * 32}").status_code == 401
        uploaded = (
            f"/documents/1.0/organisations/{'0' * 32}/type-libraries",
            f"/documents/1.0/organisations/{'0' * 32}/assets/{'1' * 32}/type-libraries",
            "/documents/1.0/users/me/type-libraries",
            "/admin/api/type-libraries",
        )
        for url in uploaded:
            assert client.get(url).status_code == 401, url
            assert client.post(url, params={"name": "x"}, content=b"ISO").status_code == 401, url
            assert client.post(f"{url}/{'0' * 32}/versions", content=b"ISO").status_code == 401, url
            assert client.delete(f"{url}/{'0' * 32}").status_code == 401, url


@pytest.mark.parametrize("name", ["../../etc/passwd.ifc", r"..\..\x.ifc", "/abs/olut.ifc", "typer.IFC"])
async def test_an_uploaded_file_is_kept_under_a_key_the_server_makes(tmp_path: Path, name: str) -> None:
    """The file's name from Content-Disposition is kept as text alone; the key is a new UUID in the library category,
    and a name that is no IFC file is refused before anything is written."""
    from dataregium.documents.routes_type_library_files import receive
    from dataregium.storage import LocalStorage

    class Body:
        headers = {"content-disposition": f'attachment; filename="{name}"', "content-length": "4"}

        async def stream(self) -> Any:
            yield b"ISO-"

    storage = LocalStorage(tmp_path)
    settings = make_settings(tmp_path)
    got = await receive(Body(), storage, settings)  # type: ignore[arg-type]
    category, key = got["storage_key"].split("/")
    assert category == "type-libraries" and ".." not in key and "\\" not in key
    assert [p.name for p in (tmp_path / "type-libraries").iterdir()] == [key]
    assert got["size"] == 4 and len(got["sha256"]) == 64


async def test_an_uploaded_file_that_is_no_ifc_file_is_refused_before_it_is_written(tmp_path: Path) -> None:
    from dataregium.documents.routes_type_library_files import receive
    from dataregium.errors import ApiError
    from dataregium.storage import LocalStorage

    class Body:
        headers = {"content-disposition": 'attachment; filename="typer.ifc.exe"'}

        async def stream(self) -> Any:
            yield b"MZ"

    with pytest.raises(ApiError):
        await receive(Body(), LocalStorage(tmp_path), make_settings(tmp_path))  # type: ignore[arg-type]
    assert not list(tmp_path.glob("type-libraries/*")), "nothing written"  # noqa: ASYNC240


def test_a_library_upload_is_counted_by_its_route_and_nothing_else_is() -> None:
    """The routes that take a library's file count its bytes against their own limit, so the JSON body limit leaves
    them alone; every other path of theirs, and a look-alike, stays under it."""
    from dataregium.cde import module
    from dataregium.middleware import BodySizeLimitMiddleware

    limit = BodySizeLimitMiddleware(None, 10, module.upload_prefixes, module.upload_patterns)  # type: ignore[arg-type]
    oid, lid = "0" * 32, "1" * 32
    for path in (
        "/admin/api/type-libraries",
        f"/admin/api/type-libraries/{lid}/versions",
        f"/documents/1.0/organisations/{oid}/type-libraries",
        f"/documents/1.0/organisations/{oid}/type-libraries/{lid}/versions",
        f"/documents/1.0/organisations/{oid}/assets/{lid}/type-libraries",
        f"/documents/1.0/organisations/{oid}/assets/{lid}/type-libraries/{lid}/versions",
        "/documents/1.0/users/me/type-libraries",
        f"/documents/1.0/users/me/type-libraries/{lid}/versions",
    ):
        assert limit.is_exempt(path), path
    for path in (
        f"/documents/1.0/projects/{oid}/type-libraries",
        f"/admin/api/type-libraries/{lid}/versions/x",
        f"/documents/1.0/users/{oid}/type-libraries",
        f"/documents/1.0/organisations/{oid}/assets/{lid}/type-libraries/{lid}",
        f"/documents/1.0/organisations/{oid}/assets/type-libraries",
        "/admin/api/organisations",
    ):
        assert not limit.is_exempt(path), path


@pytest.mark.parametrize("guid", ["../../etc/passwd", "0" * 21, "0" * 23, "abc def ghi jkl mno pq", "0" * 21 + "/"])
def test_a_preview_names_a_type_by_its_globalid_alone(guid: str) -> None:
    """The type in a preview's path is a GlobalId or nothing, and the worker is given only one found among the
    library's types, never a path."""
    import re

    from dataregium.documents.routes_type_libraries import GLOBAL_ID

    assert not re.match(GLOBAL_ID, guid)
    assert re.match(GLOBAL_ID, "2noAxHu0L8i9LZwf8wSqLE")
