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

from dataregium.geo import imports
from dataregium.ids import new_id
from dataregium.main import create_app
from dataregium.postgres.database import Postgres
from dataregium.settings import GraphDialect, Settings
from dataregium.storage import LocalStorage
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


def test_a_detailed_plan_is_judged_against_the_national_specification(
    geodata: tuple[TestClient, World, Settings],
) -> None:
    """Step 10 d5 (F245 b, F249 a): the geometries are checked in PostGIS in the plan's own projection; a gap in the
    plan and a provision outside it stop, a sliver between two provisions warns, and the plan shows as two layers."""
    import copy
    import json

    from tests.conftest import FIXTURES_DIR

    client, world, settings = geodata
    manager = login_as(client, world, "manager").headers
    editor = login_as(client, world, "editor")
    base = f"/documents/1.0/projects/{world.project_id}"
    kinds = client.get("/.well-known/dataregium").json()["extensions"]["containers"]["check_kinds"]
    assert kinds["detaljplan_natspec"] == ["geojson"]
    body = {"level": "PIR", "code": "DP", "title": "Detaljplan 4.1", "check": {"kind": "detaljplan_natspec"}}
    made = client.post(f"{base}/information-requirements", json=body, headers=manager)
    assert made.status_code == 201 and made.json()["check"] == {"kind": "detaljplan_natspec", "version": "4.1"}

    clean = json.loads((FIXTURES_DIR / "detaljplan_4.1.geojson").read_text(encoding="utf-8"))
    broken = copy.deepcopy(clean)
    park = broken["features"][2]["properties"]["bestammelsegeometri"][0]["geometri"]["position"]
    x, y = 674000.0, 6580000.0
    park["coordinates"] = [[[x + 61, y], [x + 120, y], [x + 120, y + 100], [x + 61, y + 100], [x + 61, y]]]
    sliver = copy.deepcopy(clean)
    homes = sliver["features"][1]["properties"]["bestammelsegeometri"][0]["geometri"]["position"]
    homes["coordinates"] = [[[x, y], [x + 60.02, y], [x + 60.02, y + 100], [x, y + 100], [x, y]]]

    urls = {}
    for name, plan in (("ren", clean), ("trasig", broken), ("glapp", sliver)):
        data = json.dumps(plan, ensure_ascii=False).encode("utf-8")
        body = {"title": name, "file": {"file_name": f"{name}.geojson", "size_in_bytes": len(data)}}
        container = client.post(f"{base}/containers", json=body, headers=editor.headers).json()
        _uploaded(client, editor, container["upload"], data)
        urls[name] = f"{base}/containers/{container['container']['document_id']}/requirements"
    assert asyncio.run(_read_all(settings)) == 3

    def judged(name: str) -> tuple[str, str | None]:
        entry = client.get(urls[name], headers=editor.headers).json()["requirements"][0]
        return entry["status"], entry["detail"]

    plan_id = clean["features"][0]["properties"]["objektidentitet"]
    park_id = clean["features"][2]["properties"]["objektidentitet"]
    homes_id = clean["features"][1]["properties"]["objektidentitet"]
    assert judged("ren") == ("passed", None)
    status, detail = judged("trasig")
    assert status == "failed" and f"stop: DP-0003 ({park_id})" in (detail or "")
    assert f"stop: DP-0002 ({plan_id})" in (detail or ""), "the gap between the two provisions"
    assert judged("glapp") == ("passed", f"warning: DP-Krav-0013 ({homes_id})")

    collections = client.get(f"/geo/1.0/projects/{world.project_id}/collections", headers=editor.headers).json()
    names = sorted(c["id"].split(".", 1)[1] for c in collections["collections"])
    assert names == ["detaljplan"] * 3 + ["planbestammelse"] * 3


AS_ONE_LAYER = (
    "DELETE FROM geo.layers WHERE name <> 'innehall'",
    """UPDATE geo.layers SET name = 'op', fields = '[{"name": "feature:typ"}, {"name": "innehallstyp"}]'""",
    "UPDATE geo.imports SET layers = 1, natspec = NULL",
)
AS_UNREAD = (
    "DELETE FROM geo.layers",
    "UPDATE geo.imports SET state = 'failed', layers = 0, error = 'the file could not be read'",
)


async def _left_by_an_earlier_release(settings: Settings, statements: tuple[str, ...]) -> None:
    """The database as an earlier release left it, and then the migration that has its plans read again."""
    from dataregium.geo import schema

    postgres = Postgres(
        settings.store_url or "", settings.store_password.get_secret_value(), connect_timeout_seconds=10
    )
    script = (schema.MIGRATIONS_DIR / "0007_plans_read_again.sql").read_text(encoding="utf-8")
    try:
        for statement in statements:
            await postgres.execute(statement)
        await postgres.write(lambda tx: tx.script(script))
    finally:
        await postgres.close()


def test_a_comprehensive_plan_shows_its_contents_on_the_map(geodata: tuple[TestClient, World, Settings]) -> None:
    """Step 8, SA-314: its geometries lie in the national specification's own form, and are served as any layer's."""
    from tests.conftest import FIXTURES_DIR

    client, world, settings = geodata
    editor = login_as(client, world, "editor")
    base = f"/documents/1.0/projects/{world.project_id}"
    data = (FIXTURES_DIR / "oversiktsplan_2.0.geojson").read_bytes()
    body = {"title": "ÖP", "file": {"file_name": "op.geojson", "size_in_bytes": len(data)}}
    container = client.post(f"{base}/containers", json=body, headers=editor.headers).json()
    _uploaded(client, editor, container["upload"], data)
    assert asyncio.run(_read_all(settings)) == 1

    address = f"/geo/1.0/projects/{world.project_id}/collections"
    collections = client.get(address, headers=editor.headers).json()["collections"]
    ids = {c["id"].split(".", 1)[1]: c["id"] for c in collections}
    assert set(ids) == {"oversiktsplan", "beslut", "innehall"}
    contents = client.get(f"{address}/{ids['innehall']}/items", headers=editor.headers).json()["features"]
    assert [f["geometry"] and f["geometry"]["type"] for f in contents] == ["Polygon", "LineString", None, "Polygon"]
    longitude, latitude = contents[0]["geometry"]["coordinates"][0][0]
    assert 10 < longitude < 25 and 55 < latitude < 70, "transformed from the plan's projection"
    assert contents[0]["properties"]["innehallstyp"] == "Mångfunktionell bebyggelse"
    plan = client.get(f"{address}/{ids['oversiktsplan']}/items", headers=editor.headers).json()["features"]
    assert [f["geometry"] for f in plan] == [None]

    # As an earlier release left it, one layer without geometries, and one it could not read: migration 0007.
    for left in (AS_ONE_LAYER, AS_UNREAD):
        asyncio.run(_left_by_an_earlier_release(settings, left))
        assert asyncio.run(_read_all(settings)) == 1, "read again"
        collections = client.get(address, headers=editor.headers).json()["collections"]
        assert {c["id"].split(".", 1)[1] for c in collections} == {"oversiktsplan", "beslut", "innehall"}
        asyncio.run(_left_by_an_earlier_release(settings, ()))
        assert asyncio.run(_read_all(settings)) == 0, "once"


def test_a_comprehensive_plan_is_checked_against_the_national_specification(
    geodata: tuple[TestClient, World, Settings],
) -> None:
    """Step 8, SA-314: a clean plan passes; a use outside the plan's boundary and a line that crosses itself are
    warnings PostGIS finds, and a missing fact of the schema stops the delivery."""
    import copy
    import json

    from tests.conftest import FIXTURES_DIR

    client, world, settings = geodata
    manager = login_as(client, world, "manager").headers
    editor = login_as(client, world, "editor")
    base = f"/documents/1.0/projects/{world.project_id}"
    kinds = client.get("/.well-known/dataregium").json()["extensions"]["containers"]["check_kinds"]
    assert kinds["oversiktsplan_natspec"] == ["geojson"]
    body = {"level": "PIR", "code": "ÖP", "title": "Översiktsplan 1.0", "check": {"kind": "oversiktsplan_natspec"}}
    made = client.post(f"{base}/information-requirements", json=body, headers=manager)
    assert made.status_code == 201 and made.json()["check"] == {"kind": "oversiktsplan_natspec", "version": "1.0"}

    clean = json.loads((FIXTURES_DIR / "oversiktsplan_2.0.geojson").read_text(encoding="utf-8"))
    crossed, stopped = copy.deepcopy(clean), copy.deepcopy(clean)
    use, line = (crossed["features"][n]["properties"] for n in (2, 3))
    x, y = 150000.0, 6400000.0
    use["geometri"]["position"]["coordinates"] = [[[x, y], [x + 9000, y], [x + 9000, y + 900], [x, y + 900], [x, y]]]
    line["geometri"].update(
        dimension=2,
        position={"type": "LineString", "coordinates": [[x, y], [x + 500, y + 500], [x + 500, y], [x, y + 500]]},
    )
    del stopped["features"][0]["properties"]["kommunnamn"]
    urls = {}
    for name, plan in (("ren", clean), ("korsad", crossed), ("stoppad", stopped)):
        data = json.dumps(plan, ensure_ascii=False).encode("utf-8")
        body = {"title": name, "file": {"file_name": f"{name}.geojson", "size_in_bytes": len(data)}}
        container = client.post(f"{base}/containers", json=body, headers=editor.headers).json()
        _uploaded(client, editor, container["upload"], data)
        urls[name] = f"{base}/containers/{container['container']['document_id']}/requirements"
    assert asyncio.run(_read_all(settings)) == 3

    def judged(name: str) -> tuple[str, str]:
        entry = client.get(urls[name], headers=editor.headers).json()["requirements"][0]
        return entry["status"], entry["detail"] or ""

    assert judged("ren") == ("passed", "")
    status, detail = judged("korsad")
    assert status == "passed" and f"warning: OP-055 ({use['objektidentitet']})" in detail
    assert f"warning: ÖP-X04 ({line['objektidentitet']})" in detail
    plan_id = clean["features"][0]["properties"]["objektidentitet"]
    assert judged("stoppad") == ("failed", f"stop: ÖP-X01 ({plan_id})")


async def _catalogue(settings: Settings, provisions: dict[str, str]) -> None:
    from dataregium.geo import catalogue

    postgres = Postgres(
        settings.store_url or "", settings.store_password.get_secret_value(), connect_timeout_seconds=10
    )
    try:
        await catalogue.store(postgres, catalogue.Catalogue("20251201", provisions))
    finally:
        await postgres.close()


def test_a_provisions_wording_is_held_to_the_installations_catalogue(
    geodata: tuple[TestClient, World, Settings],
) -> None:
    """F255 a: with Boverket's catalogue fetched, a provision whose wording is not the catalogue's, or whose reference
    the catalogue lacks, warns (DP-Krav-0017); the plan still passes."""
    import json

    from tests.conftest import FIXTURES_DIR

    client, world, settings = geodata
    manager = login_as(client, world, "manager").headers
    editor = login_as(client, world, "editor")
    base = f"/documents/1.0/projects/{world.project_id}"
    body = {"level": "PIR", "code": "DP", "title": "Detaljplan 4.1", "check": {"kind": "detaljplan_natspec"}}
    assert client.post(f"{base}/information-requirements", json=body, headers=manager).status_code == 201
    plan = json.loads((FIXTURES_DIR / "detaljplan_4.1.geojson").read_text(encoding="utf-8"))
    homes, park = (plan["features"][i]["properties"] for i in (1, 2))
    asyncio.run(_catalogue(settings, {homes["planbestammelsekatalogreferens"]: "Bostäder", new_id(): "Park"}))

    data = json.dumps(plan, ensure_ascii=False).encode("utf-8")
    made = {"title": "plan", "file": {"file_name": "plan.geojson", "size_in_bytes": len(data)}}
    container = client.post(f"{base}/containers", json=made, headers=editor.headers).json()
    _uploaded(client, editor, container["upload"], data)
    assert asyncio.run(_read_all(settings)) == 1
    url = f"{base}/containers/{container['container']['document_id']}/requirements"
    entry = client.get(url, headers=editor.headers).json()["requirements"][0]
    assert (entry["status"], entry["detail"]) == ("passed", f"warning: DP-Krav-0017 ({park['objektidentitet']})")
