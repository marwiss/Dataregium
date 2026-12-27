# This file was generated with the assistance of an AI coding tool.
"""The geodata module's schema in PostgreSQL with PostGIS (ADR 0033, F211 a, F212 a, F214 a; step 8.1).

Its migrations make the schema ``geo`` with PostGIS and the layers, apart from the server's tables, so that the
server's backup and its wipe never stumble on them; a deleted project takes its layers with it; and ``drop`` takes the
schema away, to be made anew on the next start.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from dataregium.geo import checks, imports, pending_migrations, schema
from dataregium.postgres import tables
from dataregium.postgres.database import Postgres
from dataregium.postgres.schema import MigrationError, migrate
from dataregium.postgres.schema import migrations as server_migrations
from dataregium.store.accounts.postgres import PostgresProjectRepository, PostgresUserRepository
from dataregium.store.documents.postgres import PostgresDocumentRepository
from dataregium.store.documents.versions import default_metadata
from tests.conftest import test_settings
from tests.integration.conftest import EMPTY_POSTGRES, PostgresTarget

pytestmark = pytest.mark.integration

PASSWORD = "a-password-of-this-test"  # nosec B105: the test's own
STORE = "postgresql://x@127.0.0.1:9/x"
SHIPPED = len(
    schema.migrations(schema.MIGRATIONS_DIR)
)  # the module's series, as many as it ships  # the settings' own; the checks are given the database

LAYER = """
INSERT INTO geo.layers (id, project_id, version_id, document_id, version_index, name, srid, created_at)
VALUES ($1, $2, $3, $4, 1, 'plankarta', 3006, '2026-11-28T00:00:00.000Z')
"""
FEATURE = """
INSERT INTO geo.features (layer_id, fid, properties, geom)
VALUES ($1, 1, '{"dokumentavsnitt": "bebyggelse"}', ST_SetSRID(ST_MakePoint(13.0, 55.6), 4326))
"""


@pytest.fixture
async def postgis(postgis_target: PostgresTarget) -> AsyncIterator[Postgres]:
    """The server's tables migrated and emptied, and the module's schema made anew."""
    postgres = Postgres(postgis_target.url, postgis_target.password, connect_timeout_seconds=10.0)
    try:
        await migrate(postgres)
        await postgres.execute(EMPTY_POSTGRES)
        await schema.drop(postgres)
        await PostgresUserRepository(postgres).create("planner", PASSWORD, full_name="Planner")  # the author
        yield postgres
    finally:
        await postgres.close()


async def _a_layer(postgres: Postgres) -> tuple[str, str]:
    """A project with a GeoPackage's version and one layer with one object; returns the project's and layer's ids."""
    project = await PostgresProjectRepository(postgres).create("Översiktsplan")
    version = await PostgresDocumentRepository(postgres).create_version(
        project_id=project.project_id,
        document_id=None,
        title="Plankarta",
        version_number="1",
        file_name="plankarta.gpkg",
        size_in_bytes=1,
        sha256="0" * 64,
        storage_key="documents/plankarta",
        author="planner",
        metadata=default_metadata(
            file_name="plankarta.gpkg", size_in_bytes=1, sha256="0" * 64, author="planner", project_name="Översiktsplan"
        ),
    )
    layer_id = "layer-1"
    await postgres.execute(LAYER, layer_id, project.project_id, version.version_id, version.document_id)
    await postgres.execute(FEATURE, layer_id)
    return project.project_id, layer_id


async def test_the_migrations_make_postgis_and_the_layers_in_a_schema_of_their_own(
    postgis: Postgres, tmp_path: Path
) -> None:
    assert await schema.applied(postgis) == {}
    assert await schema.migrate(postgis) == SHIPPED
    assert await schema.migrate(postgis) == 0, "run again, nothing is left to do"
    assert (await schema.applied(postgis))[1] == "0001_layers"
    assert (await schema.postgis_version(postgis)).startswith("3.")
    assert await tables.unknown(postgis) == [], "the server's backup knows every table of its own schema"
    found = await checks(test_settings(tmp_path, store_url=STORE), postgis)
    assert (found[0].key, found[0].ok, found[0].detail_key) == ("geo", True, "geo_ok")
    confined = found[1]
    assert confined.key == "geo_confinement" and confined.ok, "the suite runs outside production"
    assert confined.detail_key == ("geo_confined" if imports.confinement() else "geo_unconfined")


async def test_a_deleted_project_takes_its_layers_and_the_wipe_takes_them_all(postgis: Postgres) -> None:
    await schema.migrate(postgis)
    project_id, _layer = await _a_layer(postgis)
    near = await postgis.one(
        "SELECT count(*) AS n FROM geo.features WHERE ST_DWithin(geom, ST_SetSRID(ST_MakePoint(13, 55.6), 4326), 0.01)"
    )
    assert near is not None and near["n"] == 1, "the geometry is PostGIS's"
    assert await PostgresProjectRepository(postgis).delete(project_id)
    assert (await postgis.one("SELECT count(*) AS n FROM geo.layers"))["n"] == 0  # type: ignore[index]
    assert (await postgis.one("SELECT count(*) AS n FROM geo.features"))["n"] == 0  # type: ignore[index]
    await _a_layer(postgis)
    await tables.wipe(postgis)
    assert (await postgis.one("SELECT count(*) AS n FROM geo.layers"))["n"] == 0  # type: ignore[index]


async def test_a_restore_makes_the_servers_tables_anew_and_the_modules_still_refer_to_them(
    postgis: Postgres, postgis_target: PostgresTarget
) -> None:
    await schema.migrate(postgis)
    await _a_layer(postgis)
    assert await tables.load(postgis, lambda: [], replace=True, until=len(server_migrations()) - 1) == 0
    after = Postgres(postgis_target.url, postgis_target.password, connect_timeout_seconds=10.0)
    try:  # a connection of its own, as the server's after its restart
        assert (await after.one("SELECT count(*) AS n FROM geo.layers"))["n"] == 0  # type: ignore[index]
        await PostgresUserRepository(after).create("planner", PASSWORD, full_name="Planner")
        project_id, _layer = await _a_layer(after)
        assert await PostgresProjectRepository(after).delete(project_id)
        assert (await after.one("SELECT count(*) AS n FROM geo.layers"))["n"] == 0  # type: ignore[index]
    finally:
        await after.close()


async def test_drop_takes_the_schema_away_and_the_next_start_makes_it_anew(postgis: Postgres, tmp_path: Path) -> None:
    await schema.migrate(postgis)
    await schema.drop(postgis)
    present = await postgis.one("SELECT to_regnamespace('geo') IS NOT NULL AS present")
    assert present is not None and not present["present"]
    assert await schema.applied(postgis) == {}
    found = await checks(test_settings(tmp_path, store_url=STORE), postgis)
    assert (found[0].ok, found[0].detail_key) == (False, "geo_short")
    assert await schema.migrate(postgis) == SHIPPED


async def test_a_server_that_does_not_migrate_names_the_modules_migrations_and_waits_for_them(
    postgis: Postgres,
) -> None:
    shipped = [migration.name for migration in schema.migrations(schema.MIGRATIONS_DIR)]
    assert await pending_migrations(postgis) == (shipped, [])
    with pytest.raises(MigrationError, match="run `dataregium migrate` first"):
        await schema.require_current(postgis)
    assert await schema.migrate(postgis) == SHIPPED
    assert await pending_migrations(postgis) == ([], [])
    await schema.require_current(postgis)
    await postgis.execute("INSERT INTO geo.migrations (version, name, applied_at) VALUES (999, 'newer', 'x')")
    assert await pending_migrations(postgis) == ([], [999])
    with pytest.raises(MigrationError, match="does not know"):
        await schema.require_current(postgis)
