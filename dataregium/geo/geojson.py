# This file was generated with the assistance of an AI coding tool.
"""A GeoJSON file (RFC 7946) read as data (F219 d): one layer of its features, their properties and geometries.

Its geometries go to PostGIS as GeoJSON text, which ``ST_GeomFromGeoJSON`` reads; the coordinates are CRS84 as RFC
7946 has them, or the EPSG code an older file names in ``crs`` (``urn:ogc:def:crs:EPSG::3006``, as Swedish exports
often do), which the server transforms. An object's id is the file's when every feature has a whole number of its own,
else its place in the file. The file is data, never instructions; the worker reads it with the limits it reads a
GeoPackage with.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from dataregium.geo.gpkg import Layer, NotAGeoPackage

#: An older file's coordinate system: EPSG codes as URN or as ``EPSG:n``; CRS84 and its aliases are WGS 84.
_EPSG = re.compile(r"(?:urn:ogc:def:crs:EPSG::|EPSG:)(\d{4,6})$", re.IGNORECASE)
_CRS84 = ("urn:ogc:def:crs:OGC:1.3:CRS84", "urn:ogc:def:crs:OGC::CRS84", "http://www.opengis.net/def/crs/OGC/1.3/CRS84")
#: The fields a layer may have and the length of a name: a GeoPackage is held to SQLite's 2000 columns, a GeoJSON
#: file to these, so that a file cannot make every request on the project parse a huge list (review M2).
MAX_FIELDS = 1000
MAX_NAME = 256
GEOMETRIES = frozenset(
    {"Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon", "GeometryCollection"}
)


def srid_of(document: dict[str, Any]) -> int:
    """The EPSG code of the coordinates: 4326 for RFC 7946's CRS84, or the code an older file names."""
    crs = document.get("crs")
    if crs is None:
        return 4326
    name = crs.get("properties", {}).get("name") if isinstance(crs, dict) else None
    if not isinstance(name, str):
        raise NotAGeoPackage("the file's crs names no coordinate system")
    if name in _CRS84:
        return 4326
    found = _EPSG.search(name)
    if found is None:
        raise NotAGeoPackage("the file's crs is no EPSG code")
    return int(found.group(1))


def load(path: Path) -> dict[str, Any]:
    """The file as a JSON object, NaN and the infinities refused."""
    try:
        document = json.loads(path.read_bytes(), parse_constant=_no_constant)
    except NotAGeoPackage:
        raise
    except (ValueError, RecursionError) as exc:
        raise NotAGeoPackage(f"not GeoJSON: {type(exc).__name__}") from None
    if not isinstance(document, dict):
        raise NotAGeoPackage("not GeoJSON: no object")
    return document


def read(path: Path, name: str) -> tuple[Layer, Iterator[tuple[int, dict[str, Any], str | None]]]:
    """The file's one layer, named ``name``, and its features: id, properties and geometry as GeoJSON text."""
    return read_document(load(path), name)


def read_document(
    document: dict[str, Any], name: str
) -> tuple[Layer, Iterator[tuple[int, dict[str, Any], str | None]]]:
    """A parsed GeoJSON document's one layer and its features, as :func:`read` gives them."""
    if document.get("type") == "FeatureCollection" and isinstance(document.get("features"), list):
        features = document["features"]
    elif document.get("type") == "Feature":
        features = [document]
    else:
        raise NotAGeoPackage("not GeoJSON: neither a FeatureCollection nor a Feature")
    srid = srid_of(document)
    ids = [feature.get("id") if isinstance(feature, dict) else None for feature in features]
    own = all(isinstance(i, int) and not isinstance(i, bool) for i in ids) and len(set(ids)) == len(ids)
    fields: dict[str, str] = {}
    kinds: set[str] = set()
    for feature in features:
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise NotAGeoPackage("not GeoJSON: a member of features is no Feature")
        geometry = feature.get("geometry")
        if geometry is not None and (not isinstance(geometry, dict) or geometry.get("type") not in GEOMETRIES):
            raise NotAGeoPackage("not GeoJSON: a geometry of an unknown type")
        if geometry is not None:
            _positions(geometry)
            kinds.add(str(geometry["type"]))
        properties = feature.get("properties") or {}
        if not isinstance(properties, dict):
            raise NotAGeoPackage("not GeoJSON: a feature's properties are no object")
        no_nul(properties)
        for key, value in properties.items():
            if len(str(key)) > MAX_NAME:
                raise NotAGeoPackage(f"a property's name is longer than {MAX_NAME} characters")
            fields.setdefault(str(key), field_type(value))
            if len(fields) > MAX_FIELDS:
                raise NotAGeoPackage(f"the file has more than {MAX_FIELDS} fields")
    layer = Layer(
        name=name,
        title=document.get("name") if isinstance(document.get("name"), str) else None,
        description=None,
        geometry_column="geometry",
        geometry_type=kinds.pop().upper() if len(kinds) == 1 else "GEOMETRY",
        srid=srid,
        key="id" if own else "rowid",
        fields=[{"name": key, "type": kind} for key, kind in fields.items()],
    )

    def rows() -> Iterator[tuple[int, dict[str, Any], str | None]]:
        for place, feature in enumerate(features, start=1):
            fid = int(feature["id"]) if own else place
            properties = feature.get("properties") or {}
            geometry = feature.get("geometry")
            yield fid, dict(properties), json.dumps(geometry) if geometry is not None else None

    return layer, rows()


#: How deep a geometry's coordinates may nest: a MultiPolygon's are four levels, a collection adds its own.
MAX_NESTING = 8


def _positions(geometry: dict[str, Any], depth: int = 0) -> None:
    """A geometry's coordinates are positions of at least two numbers, nested as its type wants at most, for PostGIS
    reads a string or a boolean there as 0 without a word."""
    if depth > MAX_NESTING:
        raise NotAGeoPackage("not GeoJSON: geometries nest too deep")
    if geometry.get("type") == "GeometryCollection":
        members = geometry.get("geometries")
        if not isinstance(members, list):
            raise NotAGeoPackage("not GeoJSON: a GeometryCollection without geometries")
        for member in members:
            if not isinstance(member, dict) or member.get("type") not in GEOMETRIES:
                raise NotAGeoPackage("not GeoJSON: a geometry of an unknown type")
            _positions(member, depth + 1)
        return
    stack = [(geometry.get("coordinates"), depth)]
    while stack:
        value, level = stack.pop()
        if not isinstance(value, list) or level > MAX_NESTING:
            raise NotAGeoPackage("not GeoJSON: a geometry's coordinates are no nested lists of numbers")
        if value and all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in value):
            if len(value) < 2:
                raise NotAGeoPackage("not GeoJSON: a position has fewer than two numbers")
            continue
        stack.extend((item, level + 1) for item in value)


def _no_constant(name: str) -> Any:
    """NaN and the infinities are no JSON (RFC 8259), and PostgreSQL's jsonb refuses them."""
    raise NotAGeoPackage(f"not GeoJSON: {name} is no number")


def no_nul(value: Any, depth: int = 0) -> None:
    """A NUL in a text, which jsonb cannot hold, is refused here rather than by the database."""
    if depth > 64:
        raise NotAGeoPackage("not GeoJSON: properties nest too deep")
    if isinstance(value, str):
        if "\x00" in value:
            raise NotAGeoPackage("not GeoJSON: a text holds a NUL character")
    elif isinstance(value, dict):
        for key, item in value.items():
            no_nul(key, depth + 1)
            no_nul(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            no_nul(item, depth + 1)


def field_type(value: Any) -> str:
    if isinstance(value, bool):
        return "BOOLEAN"
    if isinstance(value, int):
        return "INTEGER"
    if isinstance(value, float):
        return "REAL"
    return "TEXT"
