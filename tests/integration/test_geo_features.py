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

from opencde.geo import imports, schema
from opencde.ids import new_id
from opencde.main import create_app
from opencde.postgres.database import Postgres
from opencde.postgres.schema import migrate
from opencde.settings import GraphDialect, Settings
from opencde.storage import LocalStorage, make_key
from opencde.store.documents.postgres import PostgresDocumentRepository
from opencde.store.documents.versions import default_metadata
from tests.conftest import test_settings
from tests.geo_support import LAYER, make_gpkg
from tests.integration.conftest import EMPTY_POSTGRES, NO_GRAPH, PostgresTarget
from tests.integration.conftest_accounts import World, build_world, login_as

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


async def _read(settings: Settings, world: World, data: bytes) -> str:
    """A version of a GeoPackage document in the world's project, read by the module; returns the document's id."""
    postgres = Postgres(
        settings.store_url or "", settings.store_password.get_secret_value(), connect_timeout_seconds=10
    )
    storage = LocalStorage(settings.data_dir)
    try:
        key = make_key("documents", new_id(), "gpkg")
        storage.write_bytes(key, data)
        version = await PostgresDocumentRepository(postgres).create_version(
            project_id=world.project_id,
            document_id=None,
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
        assert await imports.each_round(postgres, storage, settings) == 1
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
    assert (
        client.get(f"{base}/collections/{cid}/items", params={"filter": "namn='Lund'"}, headers=viewer).status_code
        == 400
    )
    assert client.get(f"{base}/collections/{cid}/items", params={"bbox": "1,2,3"}, headers=viewer).status_code == 400
    assert client.get(f"{base}/collections/{cid}/items", params={"limit": 0}, headers=viewer).status_code in (400, 422)
    assert client.get(f"{base}/collections", params={"f": "html"}, headers=viewer).status_code == 400
    outsider = login_as(client, world, "outsider").headers
    assert client.get(f"{base}/collections", headers=outsider).status_code == 404
    assert client.get(f"{base}/collections/{cid}/items", headers=outsider).status_code == 404
    assert client.get("/geo/1.0/projects/not-a-project/collections", headers=viewer).status_code == 404
