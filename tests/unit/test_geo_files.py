# This file was generated with the assistance of an AI coding tool.
"""The geodata files' own way in (F219 e, SA-189): what it takes of a request, without a database."""

from __future__ import annotations

import base64
import hashlib
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from dataregium.geo import files


def test_the_way_in_is_the_modules_only_without_the_dataregium_module() -> None:
    assert files.here(SimpleNamespace(modules=["geo"]))
    assert not files.here(SimpleNamespace(modules=["cde", "geo"]))


@pytest.mark.parametrize(
    ("name", "kind"), [("plankarta.gpkg", "gpkg"), ("Översiktsplan 2030.GeoJSON", "geojson"), (" p.gpkg ", "gpkg")]
)
def test_a_name_gives_the_type_and_nothing_else(name: str, kind: str) -> None:
    assert files._type_of(files._checked_name(name)) == kind


@pytest.mark.parametrize(
    "name", ["../etc/passwd.gpkg", "a\b.gpkg", "plan.shp", "plan", ".gpkg", "x" * 201 + ".gpkg", "tab\t.gpkg", ""]
)
def test_a_name_with_a_path_another_type_or_no_name_is_refused(name: str) -> None:
    with pytest.raises(HTTPException) as refused:
        files._checked_name(name)
    assert refused.value.status_code == 400


def test_the_first_bytes_tell_the_type() -> None:
    assert files._of_its_type(b"SQLite format 3\x00rest", "gpkg")
    assert not files._of_its_type(b"PK\x03\x04", "gpkg")
    assert files._of_its_type(b'\xef\xbb\xbf \r\n{"type":', "geojson")
    assert not files._of_its_type(b"SQLite format 3\x00", "geojson")
    assert not files._of_its_type(b"[1, 2]", "geojson")


def test_the_digest_comes_from_content_digest_or_the_query() -> None:
    body = b"the file"
    hexed = hashlib.sha256(body).hexdigest()
    sent = base64.b64encode(hashlib.sha256(body).digest()).decode()

    def asked(headers: dict[str, str]) -> SimpleNamespace:
        return SimpleNamespace(headers=headers)

    assert files._digest(asked({"content-digest": f"sha-512=:AAAA:, sha-256=:{sent}:"}), None) == hexed  # type: ignore[arg-type]
    assert files._digest(asked({}), hexed.upper()) == hexed  # type: ignore[arg-type]
    assert files._digest(asked({}), None) is None  # type: ignore[arg-type]
    for headers, query in (({"content-digest": "md5=:AAAA:"}, None), ({}, "not-hex")):
        with pytest.raises(HTTPException) as refused:
            files._digest(asked(headers), query)  # type: ignore[arg-type]
        assert refused.value.status_code == 400
