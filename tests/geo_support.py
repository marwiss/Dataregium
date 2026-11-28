# This file was generated with the assistance of an AI coding tool.
"""A small GeoPackage made for the geodata module's tests: one layer of points in SWEREF 99 TM, as the ÖP package's
plankarta.gpkg has its layers, with a name and a field that need quoting."""

from __future__ import annotations

import sqlite3
import struct
from pathlib import Path

#: Malmö and Lund in SWEREF 99 TM (EPSG:3006), and about where they are in WGS 84.
POINTS = ((1, 374500.0, 6164800.0, "Malmö", "bebyggelse"), (2, 387000.0, 6177400.0, "Lund", "natur"))
NEAR_WGS84 = {1: (13.0, 55.6), 2: (13.2, 55.7)}
LAYER = 'mark"användning'  # a quote in the name, as the file may have it

SCHEMA = """
CREATE TABLE gpkg_spatial_ref_sys (srs_name TEXT NOT NULL, srs_id INTEGER PRIMARY KEY, organization TEXT NOT NULL,
    organization_coordsys_id INTEGER NOT NULL, definition TEXT NOT NULL, description TEXT);
CREATE TABLE gpkg_contents (table_name TEXT PRIMARY KEY, data_type TEXT NOT NULL, identifier TEXT UNIQUE,
    description TEXT DEFAULT '', last_change TEXT, min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE,
    srs_id INTEGER);
CREATE TABLE gpkg_geometry_columns (table_name TEXT NOT NULL, column_name TEXT NOT NULL,
    geometry_type_name TEXT NOT NULL, srs_id INTEGER NOT NULL, z TINYINT NOT NULL, m TINYINT NOT NULL);
"""


def geometry(x: float, y: float, srs_id: int = 3006, envelope: bool = False) -> bytes:
    """A GeoPackage point: the header (little endian, an envelope or none) and the point as WKB."""
    flags = 0b1 | (0b10 if envelope else 0)
    header = b"GP" + bytes([0, flags]) + struct.pack("<i", srs_id)
    if envelope:
        header += struct.pack("<4d", x, x, y, y)
    return header + struct.pack("<BIdd", 1, 1, x, y)


def make_gpkg(path: Path, points: tuple[tuple[int, float, float, str, str], ...] = POINTS) -> Path:
    connection = sqlite3.connect(path)
    try:
        connection.executescript(SCHEMA)
        connection.execute(
            "INSERT INTO gpkg_spatial_ref_sys VALUES ('SWEREF99 TM', 3006, 'EPSG', 3006, 'PROJCS[\"SWEREF99 TM\"]', '')"
        )
        quoted = '"' + LAYER.replace('"', '""') + '"'
        connection.execute(
            f"CREATE TABLE {quoted} (fid INTEGER PRIMARY KEY AUTOINCREMENT, geom BLOB, namn TEXT, dokumentavsnitt TEXT,"
            " bild BLOB)"
        )
        connection.execute(
            "INSERT INTO gpkg_contents (table_name, data_type, identifier, description, srs_id) "
            "VALUES (?, 'features', 'Markanvändning', 'Översiktsplanens markanvändning', 3006)",
            (LAYER,),
        )
        connection.execute("INSERT INTO gpkg_geometry_columns VALUES (?, 'geom', 'POINT', 3006, 0, 0)", (LAYER,))
        for fid, x, y, name, section in points:
            connection.execute(
                f"INSERT INTO {quoted} VALUES (?, ?, ?, ?, ?)",  # noqa: S608  # the test's own table
                (fid, geometry(x, y, envelope=fid == 2), name, section, b"\x89PNG"),
            )
        connection.commit()
    finally:
        connection.close()
    return path


def make_geojson(path: Path, *, crs: str | None = "urn:ogc:def:crs:EPSG::3006", own_ids: bool = True) -> Path:
    """The same two points as a GeoJSON file: in SWEREF 99 TM as an older export names it, or in CRS84 without a crs."""
    import json

    features = []
    for fid, x, y, name, section in POINTS:
        lon, lat = NEAR_WGS84[fid]
        coordinates = [x, y] if crs else [lon, lat]
        feature = {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": coordinates},
            "properties": {"namn": name, "dokumentavsnitt": section},
        }
        if own_ids:
            feature["id"] = fid
        features.append(feature)
    document: dict = {"type": "FeatureCollection", "name": "Markanvändning", "features": features}
    if crs:
        document["crs"] = {"type": "name", "properties": {"name": crs}}
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return path
