# This file was generated with the assistance of an AI coding tool.
"""The geodata module (ADR 0033, F211 a, F215 b): the projects' geodata as OGC API - Features, later Tiles, on PostGIS.

Off until ``OPENCDE_MODULES`` names ``geo``, and then in a process of its own (``opencde serve --role geo``) against
the server's PostgreSQL, which needs PostGIS (F212 a). Its tables are in the schema ``geo``, its migrations a series of
their own, and neither the core nor the OpenCDE module imports it, so that turning it off is a setting and removing it
is this package, its entry points and ``opencde geo drop``. The entry point ``geo`` in ``dataregium.modules`` names
:data:`module`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from opencde.admin.doctor import Check
from opencde.geo import imports, schema
from opencde.modules import Module
from opencde.postgres.database import PostgresUnavailable

if TYPE_CHECKING:
    from fastapi import APIRouter

    from opencde.postgres.database import Postgres
    from opencde.settings import Settings


def routers(settings: Settings) -> list[APIRouter]:
    """None yet: Features Part 1 comes in step 8.1's third part."""
    return []


async def prepared(state: Any, settings: Settings) -> None:
    """The module's own migrations, after the server's, in the server's PostgreSQL, and the claims on files that a
    stopped process was reading, so that they are read again."""
    if state.postgres is not None:
        await schema.migrate(state.postgres)
        await imports.forget_left(state.postgres)


async def each_round(state: Any, settings: Settings) -> None:
    """The versions of geodata documents not read yet, a few a round (B-91)."""
    if state.postgres is not None:
        await imports.each_round(state.postgres, state.storage, settings)


async def checks(settings: Settings, postgres: Postgres | None) -> list[Check]:
    """Whether PostGIS answers in the schema ``geo`` and the module's migrations are all there."""
    if postgres is None:
        return [Check("geo", False, "geo_needs_postgres")]
    shipped = schema.migrations(schema.MIGRATIONS_DIR)
    try:
        done = await schema.applied(postgres)
        version = await schema.postgis_version(postgres) if done else ""
    except PostgresUnavailable:  # the store's own check says what is wrong with the database
        return [Check("geo", True, "geo_unknown")]
    if len(done) < len(shipped):
        return [Check("geo", False, "geo_short", {"done": len(done), "shipped": len(shipped)})]
    return [Check("geo", True, "geo_ok", {"postgis": version, "done": len(done)})]


module = Module(
    name="geo",
    routers=routers,
    api_prefixes=("/geo/",),
    prepared=prepared,
    each_round=each_round,
    doctor=checks,
)
