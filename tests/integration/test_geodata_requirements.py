# This file was generated with the assistance of an AI coding tool.
"""The geodata's checks of information requirements and the layers of an information model (ADR 0035, F245 a; step
10 d4), against PostGIS: a requirement names the coordinate system or the layers and fields a GeoPackage must have, is
judged once the geodata module has read the file, and the layers of a model's member containers are a collection
list of their own."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from opencde.geo import imports
from opencde.ids import new_id
from opencde.main import create_app
from opencde.postgres.database import Postgres
from opencde.settings import GraphDialect, Settings
from opencde.storage import LocalStorage
from tests.conftest import test_settings as make_settings
from tests.geo_support import LAYER, make_gpkg
from tests.integration.conftest import NO_GRAPH, PostgresTarget
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.test_containers import _uploaded
from tests.integration.test_geo_features import _emptied

pytestmark = pytest.mark.integration


async def _read_all(settings: Settings) -> int:
    postgres = Postgres(
        settings.store_url or "", settings.store_password.get_secret_value(), connect_timeout_seconds=10
    )
    try:
        return await imports.each_round(postgres, LocalStorage(settings.data_dir), settings)
    finally:
        await postgres.close()


@pytest.fixture
def geodata(postgis_target: PostgresTarget, tmp_path: Path) -> Iterator[tuple[TestClient, World, Settings]]:
    asyncio.run(_emptied(postgis_target))
    settings = make_settings(
        tmp_path,
        graph_dialect=GraphDialect.NEO4J,
        graph_uri=NO_GRAPH,
        store_url=postgis_target.url,
        store_password=SecretStr(postgis_target.password),
        ifcgraph_enabled=False,
        modules=["cde", "geo"],
        cleanup_interval_seconds=3600,
    )
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world, settings


def test_a_geopackage_is_judged_against_the_projects_geodata_requirements(
    geodata: tuple[TestClient, World, Settings], tmp_path: Path
) -> None:
    client, world, settings = geodata
    manager = login_as(client, world, "manager").headers
    editor = login_as(client, world, "editor")
    base = f"/documents/1.0/projects/{world.project_id}"
    kinds = client.get("/.well-known/dataregium").json()["extensions"]["containers"]["check_kinds"]
    assert kinds["geodata_crs"] == ["gpkg", "geojson"] and kinds["ids"] == ["ifc"]

    def made(code: str, check: dict) -> dict:
        body = {"level": "PIR", "code": code, "title": code, "check": check}
        answer = client.post(f"{base}/information-requirements", json=body, headers=manager)
        assert answer.status_code == 201, answer.text
        return answer.json()

    crs = made("G-1", {"kind": "geodata_crs", "crs": "urn:ogc:def:crs:EPSG::3006"})
    assert crs["check"] == {"kind": "geodata_crs", "crs": "EPSG:3006"} and crs["file_types"] == ["gpkg", "geojson"]
    made("G-2", {"kind": "geodata_layers", "layers": [{"name": LAYER, "fields": ["namn", "plan_id"]}]})
    made("G-3", {"kind": "geodata_readable"})
    for wrong in (
        {"kind": "geodata_crs", "crs": "SWEREF"},
        {"kind": "geodata_layers", "layers": []},
        {"kind": "step", "crs": "EPSG:3006"},
        {"kind": "geodata_unknown"},
    ):
        refused = client.post(
            f"{base}/information-requirements",
            json={"level": "PIR", "code": "X", "title": "X", "check": wrong},
            headers=manager,
        )
        assert refused.status_code == 400 and refused.json()["field"] == "check", wrong

    data = make_gpkg(tmp_path / "plankarta.gpkg").read_bytes()
    body = {"title": "Plankarta", "file": {"file_name": "plankarta.gpkg", "size_in_bytes": len(data)}}
    container = client.post(f"{base}/containers", json=body, headers=editor.headers)
    document = container.json()["container"]["document_id"]
    _uploaded(client, editor, container.json()["upload"], data)
    url = f"{base}/containers/{document}/requirements"
    before = {e["code"]: e for e in client.get(url, headers=editor.headers).json()["requirements"]}
    assert {e["status"] for e in before.values()} == {"not_checked"}
    assert before["G-3"]["detail"] == "the geodata module has not read the file yet"

    assert asyncio.run(_read_all(settings)) == 1
    after = {e["code"]: e for e in client.get(url, headers=editor.headers).json()["requirements"]}
    assert (after["G-1"]["status"], after["G-3"]["status"]) == ("passed", "passed")
    assert (after["G-2"]["status"], after["G-2"]["detail"]) == ("failed", f"field plan_id in {LAYER}")
    assert after["G-2"]["check"]["layers"] == [{"name": LAYER, "fields": ["namn", "plan_id"]}]

    one = f"{base}/information-requirements/{crs['requirement_id']}"
    held = client.get(one, headers=manager)
    changed = client.patch(
        one,
        json={"check": {"kind": "geodata_crs", "crs": "EPSG:3010"}},
        headers={**manager, "If-Match": held.headers["ETag"]},
    )
    assert changed.status_code == 200 and changed.json()["check"]["crs"] == "EPSG:3010", changed.text
    judged = {e["code"]: e for e in client.get(url, headers=editor.headers).json()["requirements"]}
    assert (judged["G-1"]["status"], judged["G-1"]["detail"]) == ("failed", f"{LAYER} (EPSG:3006)")


def test_an_information_models_layers_are_a_list_of_their_own(
    geodata: tuple[TestClient, World, Settings], tmp_path: Path
) -> None:
    client, world, settings = geodata
    editor = login_as(client, world, "editor")
    viewer = login_as(client, world, "viewer").headers
    base = f"/documents/1.0/projects/{world.project_id}"
    geo = f"/geo/1.0/projects/{world.project_id}/collections"
    caps = client.get("/.well-known/dataregium").json()["extensions"]["geo"]
    assert caps["model_collections_url"] == "/geo/1.0/projects/{project_id}/collections?model={model_id}"

    documents = []
    for name in ("plan", "oversikt"):
        data = make_gpkg(tmp_path / f"{name}.gpkg").read_bytes()
        body = {"title": name, "file": {"file_name": f"{name}.gpkg", "size_in_bytes": len(data)}}
        container = client.post(f"{base}/containers", json=body, headers=editor.headers).json()
        _uploaded(client, editor, container["upload"], data)
        documents.append(container["container"]["document_id"])
    assert asyncio.run(_read_all(settings)) == 2
    for name in ("Detaljplan", "Tom"):
        made = client.post(f"{base}/information-models", json={"name": name}, headers=editor.headers)
        assert made.status_code == 201, made.text
    models = {m["name"]: m for m in client.get(f"{base}/information-models", headers=editor.headers).json()}
    plan = models["Detaljplan"]
    held = client.get(f"{base}/information-models/{plan['model_id']}", headers=editor.headers)
    added = client.put(
        f"{base}/information-models/{plan['model_id']}/members/{documents[0]}",
        headers={**editor.headers, "If-Match": held.headers["ETag"]},
    )
    assert added.status_code == 200, added.text

    assert len(client.get(geo, headers=viewer).json()["collections"]) == 2
    of_model = client.get(geo, params={"model": plan["model_id"]}, headers=viewer)
    assert of_model.status_code == 200
    assert [c["id"] for c in of_model.json()["collections"]] == [f"{documents[0]}.{LAYER}"]
    assert of_model.json()["links"][0]["href"].endswith(f"/collections?model={plan['model_id']}")
    assert client.get(geo, params={"model": models["Tom"]["model_id"]}, headers=viewer).json()["collections"] == []
    assert client.get(geo, params={"model": new_id()}, headers=viewer).status_code == 404
    assert client.get(geo, params={"model": "x"}, headers=viewer).status_code == 404
    assert client.get(geo, params={"other": "x"}, headers=viewer).status_code == 400
