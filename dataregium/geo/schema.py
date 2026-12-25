# This file was generated with the assistance of an AI coding tool.
"""The geodata module's migrations (ADR 0033): a series of its own in the schema ``geo``, with its own ledger.

They run only where the module is installed, under the same advisory lock as the server's, after them, so that the
server's tables, its backup and a server without the module never meet the module's. PostGIS is where the database
has it (the postgis image makes it in the database's own schema). :func:`drop` takes the schema away with everything
in it, and PostGIS too when asked, for an installation that leaves the module.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from dataregium.logging import get_logger
from dataregium.postgres.schema import LOCK, LOCK_KEY, MigrationError, compare, migrations
from dataregium.timeutil import now_iso

if TYPE_CHECKING:
    from dataregium.postgres.database import Postgres, Tx

log = get_logger(__name__)

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
SCHEMA = "CREATE SCHEMA IF NOT EXISTS geo"
LEDGER = """
CREATE TABLE IF NOT EXISTS geo.migrations (
    version integer PRIMARY KEY,
    name text NOT NULL,
    applied_at text NOT NULL
)
"""
APPLIED = "SELECT version, name FROM geo.migrations ORDER BY version"
PRESENT = "SELECT to_regclass('geo.migrations') IS NOT NULL AS present"
RECORD = "INSERT INTO geo.migrations (version, name, applied_at) VALUES ($1, $2, $3)"
POSTGIS = "SELECT postgis_lib_version() AS version"
DROP = "DROP SCHEMA IF EXISTS geo CASCADE"
#: PostGIS with what depends on it (the image's topology and geocoder), once the module's tables are gone.
DROP_POSTGIS = "DROP EXTENSION IF EXISTS postgis CASCADE"


async def migrate(postgres: Postgres, folder: Path = MIGRATIONS_DIR) -> int:
    """Apply the module's migrations the database lacks; returns how many ran."""
    shipped = migrations(folder)

    async def work(tx: Tx) -> int:
        await tx.execute(LOCK, LOCK_KEY)
        await tx.execute(SCHEMA)
        await tx.execute(LEDGER)
        recorded = {int(row["version"]): row["name"] for row in await tx.run(APPLIED)}
        known = {migration.version: migration.name for migration in shipped}
        unknown = sorted(set(recorded) - set(known))
        if unknown:
            raise MigrationError(f"the geodata module's schema has migrations this server does not know: {unknown}")
        ran = 0
        for migration in shipped:
            if migration.version in recorded:
                continue
            await tx.script(migration.path.read_text(encoding="utf-8"))
            await tx.execute(RECORD, migration.version, migration.name, now_iso())
            ran += 1
        return ran

    ran = await postgres.write(work)
    (log.info if ran else log.debug)("geo_migrated", ran=ran, version=len(shipped))
    return ran


async def require_current(postgres: Postgres, folder: Path = MIGRATIONS_DIR) -> None:
    """Refuse a database that lacks one of the module's migrations or has one it does not know, without changing it
    (``DATAREGIUM_MIGRATE_AT_START=false``)."""
    pending, unknown = compare(await applied(postgres), migrations(folder))
    if unknown:
        raise MigrationError(f"the geodata module's schema has migrations this server does not know: {unknown}")
    if pending:
        raise MigrationError(
            f"the geodata module's schema lacks the migrations {pending}: run `dataregium migrate` first"
        )


async def applied(postgres: Postgres) -> dict[int, str]:
    """The module's migrations the database has, none before the first; reads only."""
    present = await postgres.one(PRESENT)
    if not present or not present["present"]:
        return {}
    return {int(row["version"]): row["name"] for row in await postgres.run(APPLIED)}


async def postgis_version(postgres: Postgres) -> str:
    row = await postgres.one(POSTGIS)
    return str(row["version"]) if row else ""


async def drop(postgres: Postgres, *, postgis: bool = False) -> None:
    """Take the schema ``geo`` away with the layers and the ledger: the module leaves the database; with ``postgis``
    the extension goes too, so that the database can move to an image without it."""
    await postgres.execute(DROP)
    if postgis:
        await postgres.execute(DROP_POSTGIS)
