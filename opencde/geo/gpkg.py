# This file was generated with the assistance of an AI coding tool.
"""A GeoPackage (OGC 12-128r19) read as data (F213 a): its feature tables, their fields and their rows' geometries as
WKB, with the coordinate system each layer names.

The file is opened read-only and immutable, with ``trusted_schema`` off, so that nothing in it runs: no trigger, no
view's function, no extension. Its table and column names are data; the only SQL built from them is SQLite's own on
this file, with each name quoted, and none of it reaches the server's database.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: The bytes of a GeoPackage geometry's envelope, by the flags' envelope indicator (12-128r19, 2.1.3).
ENVELOPE = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}
EMPTY = 0b10000

LAYERS = """
SELECT c.table_name, c.identifier, c.description, g.column_name, g.geometry_type_name, g.srs_id,
       s.organization, s.organization_coordsys_id
FROM gpkg_contents c
JOIN gpkg_geometry_columns g ON g.table_name = c.table_name
LEFT JOIN gpkg_spatial_ref_sys s ON s.srs_id = g.srs_id
WHERE c.data_type = 'features'
ORDER BY c.table_name
"""
IS_TABLE = "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?"


#: What a file SQLite cannot read is called, instead of SQLite's own words, which may quote the file.
UNREADABLE = "not a GeoPackage, or a damaged one"


class NotAGeoPackage(ValueError):
    pass


@dataclass(frozen=True)
class Layer:
    """A feature table: its name, as the file has it, its words, its geometry column and type, and its EPSG code."""

    name: str
    title: str | None
    description: str | None
    geometry_column: str
    geometry_type: str
    srid: int
    key: str  # the column that numbers its rows: its integer primary key, or SQLite's rowid
    fields: list[dict[str, str]] = field(default_factory=list)


def quoted(name: str) -> str:
    """A name from the file as an SQLite identifier: in double quotes, each quote doubled."""
    return '"' + name.replace('"', '""') + '"'


def connect(path: Path) -> sqlite3.Connection:
    """The file, read-only and immutable, and nothing in it trusted."""
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)
    connection.execute("PRAGMA trusted_schema = OFF")
    connection.execute("PRAGMA temp_store = MEMORY")  # no file of its own: the confined worker opens none
    return connection


def srid_of(srs_id: int, organization: str | None, code: int | None) -> int:
    """The EPSG code of a layer's coordinate system: its organisation's when that is EPSG, an undefined geographic
    one (0) as WGS 84, else the GeoPackage's own number when it names one."""
    if organization and organization.upper() == "EPSG" and code:
        return int(code)
    if srs_id == 0:
        return 4326
    if srs_id > 0:
        return srs_id
    raise NotAGeoPackage(f"a layer has the undefined Cartesian coordinate system ({srs_id}), which cannot be placed")


def layers(connection: sqlite3.Connection) -> list[Layer]:
    """The feature tables, by name; a name that is no table of the file is passed over."""
    try:
        rows = connection.execute(LAYERS).fetchall()
    except sqlite3.DatabaseError:
        raise NotAGeoPackage(UNREADABLE) from None
    found = []
    for name, title, description, column, geometry_type, srs_id, organization, code in rows:
        if not connection.execute(IS_TABLE, (name,)).fetchone():
            continue
        columns = connection.execute(f"PRAGMA table_info({quoted(name)})").fetchall()
        key = next((c[1] for c in columns if c[5] == 1 and str(c[2]).upper() == "INTEGER"), "rowid")
        fields = [{"name": c[1], "type": str(c[2])} for c in columns if c[1] not in (column, key)]
        found.append(
            Layer(
                name=str(name),
                title=title,
                description=description,
                geometry_column=str(column),
                geometry_type=str(geometry_type),
                srid=srid_of(int(srs_id), organization, code),
                key=str(key),
                fields=fields,
            )
        )
    return found


def wkb_of(blob: bytes | None) -> bytes | None:
    """The WKB of a GeoPackage geometry, without its header and envelope; None for an empty one or none."""
    if blob is None:
        return None
    if len(blob) < 8 or blob[:2] != b"GP":
        raise NotAGeoPackage("a geometry without the GeoPackage header")
    flags = blob[3]
    if flags & EMPTY:
        return None
    size = ENVELOPE.get((flags >> 1) & 0b111)
    if size is None:
        raise NotAGeoPackage("a geometry with an unknown envelope")
    return bytes(blob[8 + size :])


def features(connection: sqlite3.Connection, layer: Layer) -> Iterator[tuple[int, dict[str, Any], bytes | None]]:
    """Each row's number, its other fields as JSON values (bytes left out) and its geometry's WKB."""
    names = [f["name"] for f in layer.fields]
    columns = ", ".join(quoted(n) for n in [layer.key, layer.geometry_column, *names])
    # The names are the file's own, quoted, against the file alone, opened read-only.
    cursor = connection.execute(f"SELECT {columns} FROM {quoted(layer.name)}")  # noqa: S608  # nosec B608
    for fid, geometry, *values in cursor:
        properties = {name: value for name, value in zip(names, values, strict=True) if not isinstance(value, bytes)}
        yield int(fid), properties, wkb_of(geometry)
