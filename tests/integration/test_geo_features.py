# This file was generated with the assistance of an AI coding tool.
"""OGC API - Features - Part 1 over the geodata module's layers (F211 a; step 8.1 part 3), against PostGIS.

The requirements of the Core and GeoJSON conformance classes that the module meets, as the client asks them: the
landing page's links, the conformance classes, the collections with their extent, the items as GeoJSON in CRS84 with
``limit``, ``next`` and ``bbox``, one item, 400 for a query parameter the API does not define, and 404 for a project
the caller is no member of. Every address wants a token of the Documents scope.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from dataregium.geo import imports, schema
from dataregium.ids import new_id
from dataregium.main import create_app
from dataregium.postgres.database import Postgres
from dataregium.postgres.schema import migrate
from dataregium.settings import GraphDialect, Settings
from dataregium.storage import LocalStorage, make_key
from dataregium.store.documents.postgres import PostgresDocumentRepository
from dataregium.store.documents.versions import default_metadata
from tests.conftest import test_settings
from tests.geo_support import LAYER, POINTS, make_gpkg
from tests.integration.conftest import EMPTY_POSTGRES, NO_GRAPH, GraphTarget, PostgresTarget
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope

pytestmark = pytest.mark.integration

CRS84 = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"


async def _emptied(target: PostgresTarget) -> None:
    postgres = Postgres(target.url, target.password, connect_timeout_seconds=10.0)
    try:
        await migrate(postgres)
        await postgres.execute(EMPTY_POSTGRES)
        await schema.drop(postgres)
    finally:
        await postgres.close()


async def _read(settings: Settings, world: World, data: bytes, document_id: str | None = None) -> str:
    """A version of a GeoPackage document in the world's project, a new document or the next version of
    ``document_id``, read by the module; returns the document's id."""
    postgres = Postgres(
        settings.store_url or "", settings.store_password.get_secret_value(), connect_timeout_seconds=10
    )
    storage = LocalStorage(settings.data_dir)
    try:
        key = make_key("documents", new_id(), "gpkg")
        storage.write_bytes(key, data)
        version = await PostgresDocumentRepository(postgres).create_version(
            project_id=world.project_id,
            document_id=document_id,
            title="Plankarta",
            version_number="1",
            file_name="plankarta.gpkg",
            size_in_bytes=len(data),
            sha256="0" * 64,
            storage_key=key,
            author="editor",
            metadata=default_metadata(
                file_name="plankarta.gpkg", size_in_bytes=len(data), sha256="0" * 64, author="editor", project_name="P"
            ),
        )
        if await imports.each_round(postgres, storage, settings) == 0:
            # The application's own first round of the cleaner may have claimed it: wait for that reading.
            for _ in range(300):
                row = await postgres.one("SELECT state FROM geo.imports WHERE version_id = $1", version.version_id)
                if row is not None and row["state"] != "running":
                    break
                await asyncio.sleep(0.1)
        row = await postgres.one("SELECT state FROM geo.imports WHERE version_id = $1", version.version_id)
        assert row is not None and row["state"] == "done", row
        return version.document_id
    finally:
        await postgres.close()


@pytest.fixture
def geodata(postgis_target: PostgresTarget, tmp_path: Path) -> Iterator[tuple[TestClient, World, str]]:
    asyncio.run(_emptied(postgis_target))
    settings = test_settings(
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
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:  # its start makes the module's schema
        document_id = asyncio.run(_read(settings, world, make_gpkg(tmp_path / "plankarta.gpkg").read_bytes()))
        yield client, world, document_id


def test_the_landing_page_and_the_conformance_link_what_the_client_needs(
    geodata: tuple[TestClient, World, str],
) -> None:
    client, world, _document_id = geodata
    headers = login_as(client, world, "viewer").headers
    base = f"/geo/1.0/projects/{world.project_id}"
    landing = client.get(f"{base}/", headers=headers)
    assert landing.status_code == 200
    rels = {link["rel"]: link["href"] for link in landing.json()["links"]}
    assert {"self", "service-desc", "conformance", "data"} <= set(rels)
    assert client.get(f"{base}/api", headers=headers).json()["paths"], "the API's definition"
    conforms = client.get(f"{base}/conformance", headers=headers).json()["conformsTo"]
    assert "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core" in conforms
    assert "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/geojson" in conforms
    caps = client.get("/.well-known/dataregium").json()["extensions"]["geo"]
    assert caps["enabled"] and caps["collections_url"] == "/geo/1.0/projects/{project_id}/collections"


def test_a_layer_is_a_collection_and_its_objects_geojson_in_crs84(geodata: tuple[TestClient, World, str]) -> None:
    client, world, document_id = geodata
    headers = login_as(client, world, "viewer").headers
    base = f"/geo/1.0/projects/{world.project_id}"
    (collection,) = client.get(f"{base}/collections", headers=headers).json()["collections"]
    cid = f"{document_id}.{LAYER}"
    assert collection["id"] == cid and collection["title"] == "Markanvändning" and collection["crs"] == [CRS84]
    west, south, east, north = collection["extent"]["spatial"]["bbox"][0]
    assert 12.9 < west < east < 13.4 and 55.5 < south < north < 55.8
    assert client.get(f"{base}/collections/{cid}", headers=headers).json()["id"] == cid

    page = client.get(f"{base}/collections/{cid}/items", params={"limit": 1}, headers=headers)
    assert page.status_code == 200 and page.headers["content-type"].startswith("application/geo+json")
    body = page.json()
    assert body["type"] == "FeatureCollection" and body["numberMatched"] == 2 and body["numberReturned"] == 1
    (first,) = body["features"]
    assert first["id"] == 1 and first["geometry"]["type"] == "Point" and first["properties"]["namn"] == "Malmö"
    assert first["properties"]["dokumentavsnitt"] == "bebyggelse", "the ÖP's link to the plan's text, as data"
    following = next(link["href"] for link in body["links"] if link["rel"] == "next")
    address = urlsplit(following)
    rest = client.get(f"{address.path}?{address.query}", headers=headers).json()
    assert [f["id"] for f in rest["features"]] == [2] and not any(link["rel"] == "next" for link in rest["links"])

    around_lund = client.get(
        f"{base}/collections/{cid}/items", params={"bbox": "13.1,55.65,13.3,55.75"}, headers=headers
    )
    assert [f["id"] for f in around_lund.json()["features"]] == [2]
    one = client.get(f"{base}/collections/{cid}/items/2", headers=headers)
    assert one.status_code == 200 and one.json()["properties"]["namn"] == "Lund"
    assert client.get(f"{base}/collections/{cid}/items/9", headers=headers).status_code == 404


def test_the_api_refuses_what_it_does_not_define_and_shows_no_one_elses_project(
    geodata: tuple[TestClient, World, str],
) -> None:
    client, world, document_id = geodata
    base = f"/geo/1.0/projects/{world.project_id}"
    cid = f"{document_id}.{LAYER}"
    assert client.get(f"{base}/collections").status_code == 401, "a token, always"
    viewer = login_as(client, world, "viewer").headers
    assert client.get(f"{base}/collections/{cid}/items", params={"sortby": "namn"}, headers=viewer).status_code == 400
    assert client.get(f"{base}/collections/{cid}/items", params={"bbox": "1,2,3"}, headers=viewer).status_code == 400
    assert client.get(f"{base}/collections/{cid}/items", params={"limit": 0}, headers=viewer).status_code in (400, 422)
    assert client.get(f"{base}/collections", params={"f": "html"}, headers=viewer).status_code == 400
    outsider = login_as(client, world, "outsider").headers
    assert client.get(f"{base}/collections", headers=outsider).status_code == 404
    assert client.get(f"{base}/collections/{cid}/items", headers=outsider).status_code == 404
    assert client.get("/geo/1.0/projects/not-a-project/collections", headers=viewer).status_code == 404


def test_the_callers_projects_are_listed_with_their_geodata_and_no_one_elses(
    geodata: tuple[TestClient, World, str],
) -> None:
    """F222 a: a client finds a project without the Foundation API or the user typing its id."""
    client, world, _document_id = geodata
    assert client.get("/geo/1.0/projects").status_code == 401, "a token, always"
    viewer = login_as(client, world, "viewer").headers
    body = client.get("/geo/1.0/projects", headers=viewer).json()
    assert body["user"] == {"id": "viewer", "name": "Viewer"}
    assert body["links"][0]["rel"] == "self" and body["links"][0]["href"].endswith("/geo/1.0/projects")
    (project,) = body["projects"]
    assert (project["project_id"], project["name"], project["role"]) == (world.project_id, "Building permit", "viewer")
    assert project["layers"] == 1 and project["last_import_at"], "the layer read and when"
    rels = {link["rel"]: link["href"] for link in project["links"]}
    assert set(rels) == {"self"}, "the OpenCDE module's Documents API takes the files on this server"
    assert urlsplit(rels["self"]).path == f"/geo/1.0/projects/{world.project_id}/"
    assert client.get(urlsplit(rels["self"]).path, headers=viewer).status_code == 200

    outsider = login_as(client, world, "outsider").headers
    (other,) = client.get("/geo/1.0/projects", headers=outsider).json()["projects"]
    assert other["project_id"] == world.other_project_id and other["role"] == "manager"
    assert other["layers"] == 0 and other["last_import_at"] is None
    assert client.get("/geo/1.0/projects", params={"f": "html"}, headers=viewer).status_code == 400
    assert (
        client.get("/geo/1.0/projects", headers=login_with_scope(client, world, "viewer", "bcf").headers).status_code
        == 403
    )
    caps = client.get("/.well-known/dataregium").json()["extensions"]["geo"]
    assert caps["projects_url"] == "/geo/1.0/projects"


def test_an_earlier_version_is_read_by_its_number_and_the_versions_link_both_ways(
    geodata: tuple[TestClient, World, str], tmp_path: Path
) -> None:
    """F219 a, SA-141: the second version of the plan adds an object; the collection shows the latest, ?version=1 the
    first with its own extent, and the links walk between them and to the Documents API's versions."""
    client, world, document_id = geodata
    settings = client.app.state.settings  # type: ignore[attr-defined]
    third = (3, 380000.0, 6200000.0, "Landskrona", "hamn")
    second = make_gpkg(tmp_path / "plankarta-2.gpkg", (*POINTS, third)).read_bytes()
    assert asyncio.run(_read(settings, world, second, document_id)) == document_id
    headers = login_as(client, world, "viewer").headers
    cid = f"{document_id}.{LAYER}"
    base = f"/geo/1.0/projects/{world.project_id}/collections/{cid}"

    latest = client.get(base, headers=headers).json()
    assert latest["version_index"] == 2 and [v["version_index"] for v in latest["versions"]] == [2, 1]
    assert latest["fid_stable"] and latest["fid_key"] == "fid"
    rels = {link["rel"]: link["href"] for link in latest["links"]}
    assert rels["predecessor-version"].endswith(f"{cid}?version=1") and "successor-version" not in rels
    assert rels["describedby"].endswith(f"/documents/1.0/documents/{document_id}/versions/2")
    assert client.get(base, headers=headers).headers["cache-control"] == "no-store", "the latest may change"

    first = client.get(base, params={"version": 1}, headers=headers)
    assert first.headers["cache-control"] == "private, max-age=3600"
    body = first.json()
    rels = {link["rel"]: link["href"] for link in body["links"]}
    assert body["version_index"] == 1 and "predecessor-version" not in rels
    tiles = rels["http://www.opengis.net/def/rel/ogc/1.0/tilesets-vector"]
    assert tiles.endswith(f"{cid}/tiles?version=1"), "an earlier version leads to its own tiles"
    assert rels["successor-version"].endswith(cid) and rels["latest-version"].endswith(cid)
    assert body["extent"]["spatial"]["bbox"][0][3] < latest["extent"]["spatial"]["bbox"][0][3], "its own extent"
    assert body["versions"][1]["links"][0]["href"].endswith("/versions/1")

    old = client.get(f"{base}/items", params={"version": 1}, headers=headers).json()
    new = client.get(f"{base}/items", headers=headers).json()
    assert (old["numberMatched"], new["numberMatched"]) == (2, 3)
    assert all("version=1" in link["href"] for link in old["links"] if link["rel"] in ("self", "collection"))
    assert client.get(f"{base}/items/3", params={"version": 1}, headers=headers).status_code == 404
    assert client.get(f"{base}/items/3", headers=headers).json()["properties"]["namn"] == "Landskrona"
    assert client.get(base, params={"version": 9}, headers=headers).status_code == 404
    collections = f"/geo/1.0/projects/{world.project_id}/collections"
    assert client.get(collections, params={"version": 1}, headers=headers).status_code == 400


def test_a_filter_in_cql2_text_names_the_queryables_alone(geodata: tuple[TestClient, World, str]) -> None:
    """F219 c: the queryables are the layer's fields; a Basic CQL2 filter selects on them, and anything else is 400."""
    client, world, document_id = geodata
    headers = login_as(client, world, "viewer").headers
    base = f"/geo/1.0/projects/{world.project_id}/collections/{document_id}.{LAYER}"
    schema = client.get(f"{base}/queryables", headers=headers)
    assert schema.headers["content-type"].startswith("application/schema+json")
    properties = schema.json()["properties"]
    assert properties["namn"] == {"type": "string"} and "bild" in properties
    nature = client.get(f"{base}/items", params={"filter": "dokumentavsnitt = 'natur'", "limit": 1}, headers=headers)
    body = nature.json()
    assert [f["properties"]["namn"] for f in body["features"]] == ["Lund"] and body["numberMatched"] == 1
    assert all("filter=" in link["href"] for link in body["links"] if link["rel"] == "self")
    either = client.get(
        f"{base}/items",
        params={"filter": "namn = 'Malmö' OR namn = 'Lund'", "filter-lang": "cql2-text"},
        headers=headers,
    )
    assert either.json()["numberMatched"] == 2
    none = client.get(f"{base}/items", params={"filter": "NOT (namn IS NOT NULL)"}, headers=headers)
    assert none.json()["numberMatched"] == 0
    for bad in ("okänd = 1", "namn = 1; DROP TABLE geo.features", "S_INTERSECTS(geom, POINT(13 55))"):
        refused = client.get(f"{base}/items", params={"filter": bad}, headers=headers)
        assert refused.status_code == 400 and refused.json()["message"].startswith("filter:"), bad
    assert (
        client.get(
            f"{base}/items", params={"filter": "namn = 'x'", "filter-lang": "cql2-json"}, headers=headers
        ).status_code
        == 400
    )
    conforms = client.get(f"/geo/1.0/projects/{world.project_id}/conformance", headers=headers).json()["conformsTo"]
    assert "http://www.opengis.net/spec/cql2/1.0/conf/basic-cql2" in conforms


def test_in_tier_3_the_module_runs_beside_the_graph(
    postgis_target: PostgresTarget, graph_target: GraphTarget, tmp_path: Path
) -> None:
    """In one process with IFC-DB's graph, and in a process of its own, which has no way to the graph and asks it
    nothing (compose.geo.yaml)."""
    asyncio.run(_emptied(postgis_target))
    settings = test_settings(
        tmp_path,
        graph_dialect=graph_target.dialect,
        graph_uri=graph_target.uri,
        graph_user=graph_target.user,
        graph_password=graph_target.password,
        store_url=postgis_target.url,
        store_password=SecretStr(postgis_target.password),
        ifcgraph_enabled=True,
        modules=["cde", "geo"],
        cleanup_interval_seconds=3600,
    )
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        document_id = asyncio.run(_read(settings, world, make_gpkg(tmp_path / "plankarta.gpkg").read_bytes()))
        assert client.get("/readyz").json()["graph"] == "ok"
        headers = login_as(client, world, "viewer").headers
        collections = f"/geo/1.0/projects/{world.project_id}/collections"
        assert [each["id"] for each in client.get(collections, headers=headers).json()["collections"]] == [
            f"{document_id}.{LAYER}"
        ]
    apart = settings.model_copy(update={"roles": ["geo"], "graph_uri": NO_GRAPH})
    with TestClient(create_app(apart, startup_wait_seconds=5)) as client:
        assert client.get("/readyz").json()["graph"] == "none"
        assert client.get(collections, headers=headers).status_code == 200
