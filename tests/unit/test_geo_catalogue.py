# This file was generated with the assistance of an AI coding tool.
"""Boverket's catalogue of plan provisions as an installation fetches it (F255 a, PLAN step 10 g): its release and
its provisions by id, and nothing of a body that is not one."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from dataregium.cli import app
from dataregium.geo import catalogue

ID = "F4F88548-433A-4AB3-B378-00036B3DF21A"


def _body(**changed: object) -> bytes:
    found = {
        "id": 7,
        "namn": "20251201",
        "publicerad": "2025-12-01T10:39:00",
        "bestammelser": [
            {"id": ID, "bestammelseformulering": "Bostäder", "forklaring": "…"},
            {"id": "not-a-uuid", "bestammelseformulering": "Park"},
            {"id": "0b6e2f00-0000-4000-8000-000000000002", "bestammelseformulering": ""},
            {"id": "0b6e2f00-0000-4000-8000-000000000003", "bestammelseformulering": "x" * 4001},
            {"id": "0b6e2f00-0000-4000-8000-000000000004", "bestammelseformulering": None},
            "not a provision",
        ],
        **changed,
    }
    return json.dumps(found, ensure_ascii=False).encode("utf-8")


def test_a_release_gives_its_name_and_its_provisions_by_id() -> None:
    found = catalogue.parse(_body())
    assert found == catalogue.Catalogue("20251201", {ID.lower(): "Bostäder"}), "only a UUID and a bounded wording"


@pytest.mark.parametrize(
    "body",
    [
        b"<html>",
        b"[]",
        _body(bestammelser=None),
        _body(bestammelser=[]),
        _body(namn=None),
        _body(namn="2025/../12"),
        _body(bestammelser=[{"id": "x", "bestammelseformulering": "y"}]),
        b" " * (catalogue.MAX_BYTES + 1),
    ],
)
def test_what_is_no_catalogue_is_refused(body: bytes) -> None:
    with pytest.raises(catalogue.CatalogueError) as refused:
        catalogue.parse(body)
    assert "Bostäder" not in str(refused.value)


def test_the_command_wants_the_terms_accepted_first(tmp_path: Path) -> None:
    saved = tmp_path / "release.json"
    saved.write_bytes(_body())
    refused = CliRunner().invoke(app, ["geo", "catalogue", "--file", str(saved)])
    assert refused.exit_code == 1 and "--accept-terms" in refused.output
