# This file was generated with the assistance of an AI coding tool.
"""The store's tables in PostgreSQL: plain SQL migrations, run at startup (ADR 0029).

``migrations/NNNN_<area>.sql`` are numbered from 1 without gaps and run in order. ``migrate`` applies those the
database lacks in one transaction, under an advisory lock so that several processes starting at once do not race, and
records each in ``schema_migrations``. PostgreSQL's DDL is transactional, so a migration that fails leaves nothing
behind. A database that holds a migration this server does not know was used by a newer release and is refused. A
released migration is never edited; a change is a new file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from dataregium.logging import get_logger
from dataregium.postgres.database import Postgres, Tx
from dataregium.timeutil import now_iso

log = get_logger(__name__)

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
_FILE_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")
#: The advisory lock the migrations are applied under: any constant, the same in every process of the server.
LOCK_KEY = 0x0DA7A2E6

LOCK = "SELECT pg_advisory_xact_lock($1)"
LEDGER = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version integer PRIMARY KEY,
    name text NOT NULL,
    applied_at text NOT NULL
)
"""
APPLIED = "SELECT version, name FROM schema_migrations ORDER BY version"
LEDGER_PRESENT = "SELECT to_regclass('schema_migrations') IS NOT NULL AS present"
RECORD = "INSERT INTO schema_migrations (version, name, applied_at) VALUES ($1, $2, $3)"


class MigrationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    path: Path


def migrations(folder: Path = MIGRATIONS_DIR) -> list[Migration]:
    """The migrations the server ships, in order."""
    found: list[Migration] = []
    for path in sorted(folder.glob("*.sql")):
        match = _FILE_NAME.match(path.name)
        if match is None:
            raise MigrationError(f"a migration is named NNNN_name.sql: {path.name}")
        found.append(Migration(int(match[1]), path.stem, path))
    if [migration.version for migration in found] != list(range(1, len(found) + 1)):
        raise MigrationError("the migrations are numbered from 1 without gaps")
    return found


async def migrate(postgres: Postgres, folder: Path = MIGRATIONS_DIR, *, until: int | None = None) -> int:
    """Apply the migrations the database lacks, those up to ``until`` alone when it is given (a restore puts a
    backup's rows back at the version they were taken at, and then migrates the rest); returns how many ran."""

    async def work(tx: Tx) -> int:
        return await migrate_in(tx, folder, until=until)

    ran = await postgres.write(work)
    (log.info if ran else log.debug)("postgres_migrated", ran=ran, version=len(migrations(folder)))
    return ran


async def migrate_in(tx: Tx, folder: Path = MIGRATIONS_DIR, *, until: int | None = None) -> int:
    """:func:`migrate` in a transaction the caller has, which a restore puts the rows back in too."""
    shipped = migrations(folder)
    await tx.execute(LOCK, LOCK_KEY)
    await tx.execute(LEDGER)
    recorded = {int(row["version"]): row["name"] for row in await tx.run(APPLIED)}
    known = {migration.version: migration.name for migration in shipped}
    unknown = sorted(set(recorded) - set(known))
    if unknown:
        raise MigrationError(f"the database has migrations this server does not know: {unknown}; a newer release")
    renamed = [version for version, name in recorded.items() if known[version] != name]
    if renamed:
        raise MigrationError(f"the database's migrations {renamed} are not the ones this server ships")
    ran = 0
    for migration in shipped:
        if migration.version in recorded or (until is not None and migration.version > until):
            continue
        await tx.script(migration.path.read_text(encoding="utf-8"))
        await tx.execute(RECORD, migration.version, migration.name, now_iso())
        ran += 1
    return ran


async def require_current(postgres: Postgres, folder: Path = MIGRATIONS_DIR) -> None:
    """Refuse a database that lacks a migration this server ships, or has one it does not know, without changing it:
    the start of a server that leaves the migrations to ``dataregium migrate`` (``DATAREGIUM_MIGRATE_AT_START=false``)."""
    pending, unknown = compare(await applied(postgres), migrations(folder))
    if unknown:
        raise MigrationError(f"the database has migrations this server does not know: {unknown}; a newer release")
    if pending:
        raise MigrationError(f"the database lacks the migrations {pending}: run `dataregium migrate` first")


def compare(had: dict[int, str], shipped: list[Migration]) -> tuple[list[str], list[int]]:
    """The shipped migrations the database lacks, by name, and the versions it has that this server does not ship."""
    known = {migration.version for migration in shipped}
    pending = [migration.name for migration in shipped if migration.version not in had]
    return pending, sorted(set(had) - known)


async def applied(postgres: Postgres) -> dict[int, str]:
    """The migrations the database has, by version: none before the first ran. Reads only, for the doctor and the
    restore, which must not migrate first."""
    present = await postgres.one(LEDGER_PRESENT)
    if not present or not present["present"]:
        return {}
    return {int(row["version"]): row["name"] for row in await postgres.run(APPLIED)}
