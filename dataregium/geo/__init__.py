# This file was generated with the assistance of an AI coding tool.
"""The geodata module (ADR 0033, F211 a, F215 b): the projects' geodata as OGC API - Features, later Tiles, on PostGIS.

Off until ``DATAREGIUM_MODULES`` names ``geo``, and then in a process of its own (``dataregium serve --role geo``) against
the server's PostgreSQL, which needs PostGIS (F212 a). Its tables are in the schema ``geo``, its migrations a series of
their own, and neither the core nor the OpenCDE module imports it, so that turning it off is a setting and removing it
is this package, its entry points and ``dataregium geo drop``. The entry point ``geo`` in ``dataregium.modules`` names
:data:`module`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from dataregium.admin.doctor import Check
from dataregium.geo import imports, requirements, schema
from dataregium.modules import Module
from dataregium.postgres.database import PostgresUnavailable
from dataregium.postgres.schema import compare

if TYPE_CHECKING:
    from fastapi import APIRouter

    from dataregium.postgres.database import Postgres
    from dataregium.settings import Settings


def routers(settings: Settings) -> list[APIRouter]:
    """OGC API - Features and Tiles, read-only, under ``/geo/1.0/projects/{project_id}/``, the caller's projects at
    ``/geo/1.0/projects`` (F222 a), and the files' own way in on a server without the OpenCDE module."""
    from dataregium.geo import files, projects, routes, tiles

    return [projects.router, routes.router, tiles.router, files.router]


def rate_limits(settings: Settings) -> tuple[tuple[str, str], ...]:
    """The vector tiles' bucket of their own (SA-145)."""
    return ((r"^/geo/1\.0/projects/[^/]+/collections/[^/]+/tiles/", settings.rate_limit_tiles),)


def capabilities(settings: Settings) -> dict[str, Any]:
    """The module's part of the capabilities document (agreed with Dataspatium before it reached main)."""
    from dataregium.geo import files, routes, tiles

    return {
        "extensions": {
            "geo": {
                "enabled": True,
                "url": "/geo/1.0/projects/{project_id}/",
                "projects_url": "/geo/1.0/projects",  # the caller's projects, also without the Foundation API (F222 a)
                "collections_url": "/geo/1.0/projects/{project_id}/collections",
                # the layers of an information model's member containers (step 10 d4)
                "model_collections_url": "/geo/1.0/projects/{project_id}/collections?model={model_id}",
                "conformance": [*routes.CONFORMANCE, *routes.FILTER_CONFORMANCE, *tiles.CONFORMANCE],
                "filter": {"enabled": True, "lang": ["cql2-text"], "level": "basic-cql2"},
                "crs": [routes.CRS84],
                "default_limit": routes.DEFAULT_LIMIT,
                "max_limit": routes.MAX_LIMIT,
                "formats": ["gpkg", "geojson"],
                "scope": "documents",
                # The files' own way in (F219 e, SA-189), where the OpenCDE module's Documents API is not.
                "files": {
                    "enabled": files.here(settings),
                    "url": "/geo/1.0/projects/{project_id}/files",
                    "max_size_in_bytes": settings.geo_max_file_bytes,
                },
                "tiles": {
                    "enabled": True,
                    "tile_matrix_sets": ["WebMercatorQuad"],
                    "format": "mvt",
                    "max_zoom": tiles.MAX_ZOOM,
                    "max_features": tiles.MAX_TILE_FEATURES,
                },
            }
        }
    }


async def prepared(state: Any, settings: Settings) -> None:
    """The module's own migrations, after the server's, in the server's PostgreSQL, and the claims on files that a
    stopped process was reading, so that they are read again."""
    if state.postgres is not None:
        if settings.migrate_at_start:
            await schema.migrate(state.postgres)
        else:
            await schema.require_current(state.postgres)
        await imports.forget_left(state.postgres)


async def pending_migrations(postgres: Postgres) -> tuple[list[str], list[int]]:
    """The module's migrations the database lacks, and those it has that this release does not ship."""
    return compare(await schema.applied(postgres), schema.migrations(schema.MIGRATIONS_DIR))


async def each_round(state: Any, settings: Settings) -> None:
    """The versions of geodata documents not read yet, a few a round (B-91)."""
    if state.postgres is not None:
        from dataregium.geo import files

        await imports.each_round(state.postgres, state.storage, settings)
        await files.forget_expired(state.postgres)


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
    abi = imports.confinement()
    if abi:
        confined = Check("geo_confinement", True, "geo_confined", {"abi": abi})
    else:
        allowed = imports.may_read(settings)
        confined = Check("geo_confinement", allowed, "geo_unconfined" if allowed else "geo_unconfined_refused")
    if len(done) < len(shipped):
        return [Check("geo", False, "geo_short", {"done": len(done), "shipped": len(shipped)}), confined]
    return [Check("geo", True, "geo_ok", {"postgis": version, "done": len(done)}), confined]


module = Module(
    name="geo",
    routers=routers,
    api_prefixes=("/geo/",),
    prepared=prepared,
    migrate=schema.migrate,
    pending_migrations=pending_migrations,
    each_round=each_round,
    doctor=checks,
    capabilities=capabilities,
    exposed_headers=("OGC-Tile-Thinned",),
    allowed_headers=("If-Match", "Content-Digest", "Idempotency-Key"),
    upload_patterns=(r"^/geo/1\.0/projects/[^/]+/files$", r"^/geo/1\.0/projects/[^/]+/files/[^/]+/versions$"),
    rate_limits=rate_limits,
    requirement_checks=requirements.CHECKS,
)
