# This file was generated with the assistance of an AI coding tool.
"""The geometry and the elements of a version without a graph (tier 2, PLAN 18), on PostgreSQL alone: read from the file
the first time a member asks, 409 with ``Retry-After`` meanwhile, kept by the content, and gone with the project."""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.ifcgraph.gltf import read_glb
from dataregium.main import create_app
from dataregium.postgres.cleanup import delete_expired
from dataregium.settings import Settings
from dataregium.timeutil import later_iso
from tests.integration.conftest import bim_settings
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
from tests.integration.helpers import Session, in_database
from tests.integration.test_git_repos import _upload
from tests.integration.test_ifc_validation import MODEL, WALLS, upload
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)]
pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")


@pytest.fixture
def tier_2(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World, Settings]]:
    on = bim_settings(settings, ifcgraph_validate_uploads=False)
    world = build_world(on)
    with TestClient(create_app(on, startup_wait_seconds=30)) as client:
        yield client, world, on


def address(version: dict[str, Any]) -> str:
    return f"/documents/1.0/documents/{version['document_id']}/versions/{version['version_index']}"


def answered(client: TestClient, session: Session, url: str, **params: str) -> Any:
    """The answer once the file is read, waited for as a client does."""
    deadline = time.monotonic() + 240
    while True:
        response = client.get(url, params=params, headers=session.headers)
        if response.status_code != 409:
            return response
        assert int(response.headers["retry-after"]) > 0 and response.json()["reason"] == "not_ready", response.text
        assert time.monotonic() < deadline, "the file was not read in time"
        time.sleep(0.5)


def rows(settings: Settings) -> list[dict[str, Any]]:
    return in_database(settings, "", "SELECT * FROM model_extracts ORDER BY created_at")


def test_the_geometry_and_the_elements_come_from_the_file(tier_2: tuple[TestClient, World, Settings]) -> None:
    client, world, settings = tier_2
    editor, outsider = login_as(client, world, "editor"), login_as(client, world, "outsider")
    web_sign_in(client, world, "editor")
    version = upload(client, world, editor, "three_walls_gtin.ifc", MODEL.read_bytes())
    url = address(version)
    storage = client.app.state.storage  # type: ignore[attr-defined]

    for path in ("/ifc-geometry", "/ifc-queries", "/ifc-queries/entity?global_id=" + WALLS[0]):
        assert client.get(url + path, headers=outsider.headers).status_code == 404, "not a member"
    assert rows(settings) == [], "an outsider's question starts no work"

    first = client.get(url + "/ifc-geometry", headers=editor.headers)
    assert first.status_code == 409 and first.headers["retry-after"] == "5", first.text
    glb = answered(client, editor, url + "/ifc-geometry")
    assert glb.status_code == 200 and glb.headers["content-type"] == "model/gltf-binary", glb.text
    document, _ = read_glb(glb.content)
    products = {node["name"]: node["extras"] for node in document["nodes"] if "mesh" in node}
    assert len(products) == 3 and products[WALLS[0]]["name"] == "YVT-A"
    storeys = [node["extras"] for node in document["nodes"] if "children" in node and "extras" in node]
    assert [(storey["name"], storey["elevation"]) for storey in storeys] == [("1. etasje", 1.0)]
    known = client.get(url + "/ifc-geometry", headers={**editor.headers, "If-None-Match": glb.headers["etag"]})
    assert known.status_code == 304
    assert client.get(url + "/ifc-geometry", params={"lod": "x"}, headers=editor.headers).status_code == 400

    listed = client.get(url + "/ifc-queries", headers=editor.headers).json()
    assert listed["model_state"] == "done" and listed["workcopy"] is False
    assert {query["name"] for query in listed["queries"]} == {"entity", "element-properties", "changed-since"}
    entity = answered(client, editor, url + "/ifc-queries/entity", global_id=WALLS[0]).json()
    assert dict(zip(entity["columns"], entity["rows"][0], strict=True))["class"] == "IfcWallStandardCase"
    properties = answered(client, editor, url + "/ifc-queries/element-properties", global_id=WALLS[0]).json()
    assert any(row[:2] == ["Reuse", "GTIN"] for row in properties["rows"])
    refused = client.get(url + "/ifc-queries/entity", params={"global_id": "' OR 1=1 --"}, headers=editor.headers)
    assert refused.status_code == 400, "a GlobalId only"
    assert client.get(url + "/ifc-queries/element-classes", headers=editor.headers).status_code == 404

    # The same bytes as another document are not read again.
    again = upload(client, world, editor, "copy.ifc", MODEL.read_bytes())
    assert client.get(address(again) + "/ifc-geometry", headers=editor.headers).status_code == 200
    (row,) = rows(settings)
    kept = [key for key in storage.iter_keys("geometry") if row["extract_id"] in key]
    assert len(kept) == 3, "the records, the facts and the glTF built from them"

    # Files that are gone, as after a restore, are read again; an expired row takes its files along.
    for key in kept:
        storage.delete(key)
    assert client.get(url + "/ifc-geometry", headers=editor.headers).status_code == 409
    assert answered(client, editor, url + "/ifc-geometry").status_code == 200
    in_database(settings, "", "UPDATE model_extracts SET expires_at = '2020-01-01T00:00:00.000Z' RETURNING extract_id")
    postgres = client.app.state.postgres  # type: ignore[attr-defined]
    assert client.portal.call(lambda: delete_expired(postgres, storage=storage)) >= 1
    assert rows(settings) == [] and list(storage.iter_keys("geometry")) == []


def test_what_cannot_be_read_says_so_once_and_no_model_is_asked_about(
    tier_2: tuple[TestClient, World, Settings],
) -> None:
    client, world, settings = tier_2
    editor = login_as(client, world, "editor")
    admin = login_with_scope(client, world, "admin", "profile admin")
    web_sign_in(client, world, "editor")
    text = upload(client, world, editor, "notes.txt", b"no model")
    assert client.get(address(text) + "/ifc-geometry", headers=editor.headers).status_code == 404
    broken = upload(client, world, editor, "broken.ifc", MODEL.read_bytes()[:3000])
    for path, params in (("/ifc-geometry", {}), ("/ifc-queries/entity", {"global_id": WALLS[0]})):
        response = answered(client, editor, address(broken) + path, **params)
        assert response.status_code == 404 and response.json()["reason"] == "final", response.text
        assert "retry-after" not in response.headers and "ifcextract-" not in response.text, "no path of the server's"
    assert len(rows(settings)) == 1
    good = upload(client, world, editor, "good.ifc", MODEL.read_bytes())
    assert answered(client, editor, address(good) + "/ifc-geometry").status_code == 200
    storage = client.app.state.storage  # type: ignore[attr-defined]
    gone = client.delete(f"/admin/api/projects/{world.project_id}", headers=admin.headers)
    assert gone.status_code == 204, gone.text
    assert rows(settings) == [] and list(storage.iter_keys("geometry")) == [], "the files go with the project"


def test_only_the_latest_version_keeps_its_shapes(tier_2: tuple[TestClient, World, Settings]) -> None:
    client, world, settings = tier_2
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    first = upload(client, world, editor, "house.ifc", MODEL.read_bytes())
    assert answered(client, editor, address(first) + "/ifc-geometry").status_code == 200
    in_a_week = later_iso(7 * 86_400)
    (row,) = rows(settings)
    assert row["expires_at"] > in_a_week

    on_first = {"file_name": "house.ifc", "document_id": first["document_id"], "base_version_index": 1}
    second = _upload(client, world, editor, on_first, MODEL.read_bytes().replace(b"YVT-A", b"YVT-Z"), "2")
    (row,) = rows(settings)
    assert row["expires_at"] < in_a_week, "a newer version came"
    assert client.get(address(first) + "/ifc-geometry", headers=editor.headers).status_code == 200
    assert rows(settings)[0]["expires_at"] < in_a_week, "asking for the old one does not make it the latest"
    assert answered(client, editor, address(second) + "/ifc-geometry").status_code == 200
    assert sorted(one["expires_at"] > in_a_week for one in rows(settings)) == [False, True]

    # The old one's files go, and are made again for whoever asks.
    postgres, storage = client.app.state.postgres, client.app.state.storage  # type: ignore[attr-defined]
    client.portal.call(lambda: delete_expired(postgres, later_iso(2 * 86_400), storage))  # type: ignore[union-attr]
    assert len(rows(settings)) == 1
