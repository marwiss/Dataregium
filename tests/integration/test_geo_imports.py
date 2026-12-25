# This file was generated with the assistance of an AI coding tool.
"""The geodata module reads the projects' GeoPackages into PostGIS (F213 a, B-91, ADR 0033; step 8.1 part 2).

A version of a .gpkg document that the module has not read is claimed, read by the worker in a process of its own and
loaded in one transaction, its geometries transformed from SWEREF 99 TM to WGS 84; a file that cannot be read is
marked failed and not read again; a project's deletion takes its layers and its claims.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from dataregium.geo import imports, schema
from dataregium.ids import new_id
from dataregium.postgres.database import Postgres
from dataregium.postgres.schema import migrate
from dataregium.storage import LocalStorage, make_key
from dataregium.store.accounts.postgres import PostgresProjectRepository, PostgresUserRepository
from dataregium.store.documents.postgres import PostgresDocumentRepository
from dataregium.store.documents.versions import default_metadata
from tests.conftest import test_settings
from tests.geo_support import LAYER, NEAR_WGS84, make_gpkg
from tests.integration.conftest import EMPTY_POSTGRES, PostgresTarget

pytestmark = pytest.mark.integration

PASSWORD = "a-password-of-this-test"  # nosec B105: the test's own
STORE = "postgresql://x@127.0.0.1:9/x"  # the settings' own; the import is given the database


@pytest.fixture
async def postgis(postgis_target: PostgresTarget) -> AsyncIterator[Postgres]:
    postgres = Postgres(postgis_target.url, postgis_target.password, connect_timeout_seconds=10.0)
    try:
        await migrate(postgres)
        await postgres.execute(EMPTY_POSTGRES)
        await schema.drop(postgres)
        await schema.migrate(postgres)
        await PostgresUserRepository(postgres).create("planner", PASSWORD, full_name="Planner")
        yield postgres
    finally:
        await postgres.close()


async def _version(postgres: Postgres, storage: LocalStorage, data: bytes, file_name: str) -> tuple[str, str]:
    """A project with one version of a document holding ``data``; returns the project's and the version's ids."""
    project = await PostgresProjectRepository(postgres).create(f"Översiktsplan {new_id()[:8]}")
    key = make_key("documents", new_id(), "gpkg")
    storage.write_bytes(key, data)
    version = await PostgresDocumentRepository(postgres).create_version(
        project_id=project.project_id,
        document_id=None,
        title=file_name,
        version_number="1",
        file_name=file_name,
        size_in_bytes=len(data),
        sha256="0" * 64,
        storage_key=key,
        author="planner",
        metadata=default_metadata(
            file_name=file_name, size_in_bytes=len(data), sha256="0" * 64, author="planner", project_name=project.name
        ),
    )
    return project.project_id, version.version_id


async def test_a_geopackage_becomes_a_layer_in_wgs_84(postgis: Postgres, tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path / "data")
    settings = test_settings(tmp_path, store_url=STORE, modules=["cde", "geo"])
    data = make_gpkg(tmp_path / "plankarta.gpkg").read_bytes()
    project_id, version_id = await _version(postgis, storage, data, "plankarta.gpkg")

    assert await imports.each_round(postgis, storage, settings) == 1
    assert await imports.each_round(postgis, storage, settings) == 0, "a version is read once"
    layer = await postgis.one("SELECT * FROM geo.layers WHERE version_id = $1", version_id)
    assert layer is not None and layer["name"] == LAYER and layer["srid"] == 3006 and layer["feature_count"] == 2
    assert layer["project_id"] == project_id and layer["title"] == "Markanvändning"
    west, south, east, north = layer["bbox"]
    assert 12.9 < west < east < 13.4 and 55.5 < south < north < 55.8
    rows = await postgis.run(
        "SELECT fid, properties, ST_X(geom) AS x, ST_Y(geom) AS y, ST_SRID(geom) AS srid FROM geo.features "
        "WHERE layer_id = $1 ORDER BY fid",
        layer["id"],
    )
    for row in rows:
        lon, lat = NEAR_WGS84[row["fid"]]
        assert row["srid"] == 4326 and abs(row["x"] - lon) < 0.1 and abs(row["y"] - lat) < 0.1, row
    assert [r["properties"]["dokumentavsnitt"] for r in rows] == ["bebyggelse", "natur"]
    done = await postgis.one("SELECT state, layers, features FROM geo.imports WHERE version_id = $1", version_id)
    assert done == {"state": "done", "layers": 1, "features": 2}

    assert await PostgresProjectRepository(postgis).delete(project_id)
    for table in ("geo.layers", "geo.features", "geo.imports"):
        assert (await postgis.one(f"SELECT count(*) AS n FROM {table}"))["n"] == 0, table  # type: ignore[index]  # noqa: S608


async def test_a_file_that_is_no_geopackage_fails_once_with_its_reason(postgis: Postgres, tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path / "data")
    settings = test_settings(tmp_path, store_url=STORE, modules=["cde", "geo"])
    _project_id, version_id = await _version(postgis, storage, b"not a database" * 50, "broken.gpkg")
    assert await imports.each_round(postgis, storage, settings) == 0
    failed = await postgis.one("SELECT state, error FROM geo.imports WHERE version_id = $1", version_id)
    assert failed is not None and failed["state"] == "failed" and "not a GeoPackage" in failed["error"]
    assert await imports.each_round(postgis, storage, settings) == 0
    assert (await postgis.one("SELECT count(*) AS n FROM geo.layers"))["n"] == 0  # type: ignore[index]


async def test_a_claim_left_by_a_stopped_process_is_read_again(postgis: Postgres, tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path / "data")
    settings = test_settings(tmp_path, store_url=STORE, modules=["cde", "geo"])
    project_id, version_id = await _version(
        postgis, storage, make_gpkg(tmp_path / "plankarta.gpkg").read_bytes(), "plankarta.gpkg"
    )
    await postgis.execute(imports.CLAIM, version_id, project_id, "2026-11-28T00:00:00.000Z")
    assert await imports.each_round(postgis, storage, settings) == 0, "claimed: another process has it"
    assert await imports.forget_left(postgis) == 1
    assert await imports.each_round(postgis, storage, settings) == 1


async def test_a_geojson_file_in_sweref_99_tm_becomes_a_layer_in_wgs_84(postgis: Postgres, tmp_path: Path) -> None:
    """F219 d: a GeoJSON file that names EPSG:3006 in crs, as older Swedish exports do, is read and transformed."""
    from tests.geo_support import make_geojson

    storage = LocalStorage(tmp_path / "data")
    settings = test_settings(tmp_path, store_url=STORE, modules=["cde", "geo"])
    data = make_geojson(tmp_path / "plankarta.geojson").read_bytes()
    _project_id, version_id = await _version(postgis, storage, data, "plankarta.geojson")
    assert await imports.each_round(postgis, storage, settings) == 1
    layer = await postgis.one("SELECT * FROM geo.layers WHERE version_id = $1", version_id)
    assert layer is not None and (layer["name"], layer["srid"], layer["fid_key"]) == ("plankarta", 3006, "id")
    rows = await postgis.run(
        "SELECT fid, ST_X(geom) AS x, ST_Y(geom) AS y FROM geo.features WHERE layer_id = $1 ORDER BY fid", layer["id"]
    )
    for row in rows:
        lon, lat = NEAR_WGS84[row["fid"]]
        assert abs(row["x"] - lon) < 0.1 and abs(row["y"] - lat) < 0.1, row


async def test_a_file_whose_content_the_database_refuses_fails_with_its_code_alone(
    postgis: Postgres, tmp_path: Path
) -> None:
    """The security review's M1: a geometry PostGIS cannot read fails the version, with the database's code and none of
    its words, rather than leaving the claim running until the process stops."""
    storage = LocalStorage(tmp_path / "data")
    settings = test_settings(tmp_path, store_url=STORE, modules=["cde", "geo"])
    data = b'{"type":"Feature","geometry":{"type":"Point","coordinates":[[1,2]]},"properties":{"namn":"x"}}'
    _project_id, version_id = await _version(postgis, storage, data, "broken.geojson")
    assert await imports.each_round(postgis, storage, settings) == 0
    failed = await postgis.one("SELECT state, error FROM geo.imports WHERE version_id = $1", version_id)
    assert failed is not None and failed["state"] == "failed", failed
    assert failed["error"].startswith("the database refused the file's content ("), failed["error"]
    assert await imports.each_round(postgis, storage, settings) == 0, "not read again"
