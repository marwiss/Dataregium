# This file was generated with the assistance of an AI coding tool.
"""``dataregium upgrade-check``: run in the new release's image before the server is restarted on it. The doctor's checks
for what the process serves, the migrations the new release will apply, whether the release before it can read the
database afterwards, and whether the process writes the stored files or only reads them. It changes nothing."""

from __future__ import annotations

from dataregium import __version__
from dataregium.admin.doctor import Check, reads_only, run_checks
from dataregium.graph.graph import Graph
from dataregium.modules import installed
from dataregium.postgres import schema
from dataregium.postgres.database import Postgres, PostgresUnavailable
from dataregium.settings import Settings
from dataregium.storage import LocalStorage

#: The doctor's rows for migrations not applied yet, which are what an upgrade expects, and what they become.
EXPECTED = {"migrations_short": "migrations_to_apply", "geo_short": "geo_to_apply"}
ROLES = ("core", "cde", "geo")


class UnknownMigrations(Exception):
    """The database has migrations of a module that this release does not know."""


async def upgrade_checks(
    settings: Settings, graph: Graph, storage: LocalStorage, *, store: Graph | None, postgres: Postgres | None
) -> list[Check]:
    checks = [
        Check(check.key, True, EXPECTED[check.detail_key], check.params) if check.detail_key in EXPECTED else check
        for check in await run_checks(settings, graph, storage, store=store, postgres=postgres, served_only=True)
    ]
    try:
        pending = await pending_migrations(settings, postgres)
    except UnknownMigrations as exc:
        checks.append(Check("upgrade_migrations", False, "migrations_newer", {"unknown": str(exc)}))
        pending = None
    if pending is not None:
        named = {"names": ", ".join(pending), "version": __version__}
        checks.append(Check("upgrade_migrations", True, "upgrade_pending" if pending else "upgrade_none", named))
        checks.append(Check("rollback", True, "rollback_backup" if pending else "rollback_free", named))
    served = ", ".join(role for role in ROLES if settings.serves(role))
    checks.append(
        Check("upgrade_role", True, "role_reads" if reads_only(settings) else "role_writes", {"roles": served})
    )
    return checks


async def pending_migrations(settings: Settings, postgres: Postgres | None) -> list[str] | None:
    """The migrations of PostgreSQL, and of the installed modules, that the database lacks; None without PostgreSQL or
    when it does not answer (the doctor's row says so). A migration of PostgreSQL's own that the database has and this
    release does not know is the doctor's to fail (``migrations_newer``); a module's is raised here."""
    if postgres is None:
        return None
    try:
        pending, _ = schema.compare(await schema.applied(postgres), schema.migrations())
        for module in installed(settings):
            if module.pending_migrations is None:
                continue
            lacking, newer = await module.pending_migrations(postgres)
            if newer:  # the database was used by a newer release
                raise UnknownMigrations(", ".join(f"{module.name}/{version:04d}" for version in newer))
            pending += [f"{module.name}/{name}" for name in lacking]
    except PostgresUnavailable:
        return None
    return pending
