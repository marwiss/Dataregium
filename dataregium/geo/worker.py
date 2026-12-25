# This file was generated with the assistance of an AI coding tool.
"""The worker that reads one geodata file (F213 a): ``python -m dataregium.geo.worker <file> <records> --memory-mb N``.

It runs in a process of its own with a memory limit and the server's time limit, so that a file made to hurt the
reader hurts the worker alone. It writes the records as JSON lines, a layer and then its objects, ``{"layer": {...}}``
and ``{"f": [fid, properties, wkb_hex]}`` (a GeoPackage's) or ``{"g": [fid, properties, geojson]}`` (a GeoJSON
file's, F219 d), and answers on its last line of standard output: ``{"ok": true, ...}`` or
``{"error": "..."}`` with exit code 2. It never touches the server's database. With ``--confine``, which the server
always gives, it shuts itself in with Landlock to the one file it reads before it reads it, and says in ``confined``
which ABI did it, 0 where the system has none.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from typing import IO, Any

from dataregium.confine import confine
from dataregium.geo import detaljplan, geojson, gpkg, oversiktsplan, oversiktsplan_rules


def limit_memory(megabytes: int) -> None:
    """The worker's address space (POSIX), as IFC-DB's workers limit theirs, without the module needing IFC-DB;
    nothing on Windows, where the tests run it, nor on macOS, which refuses the limit."""
    if sys.platform == "darwin":
        return
    try:
        resource: Any = importlib.import_module("resource")  # POSIX only
    except ImportError:  # Windows
        return
    limit = megabytes * 1024 * 1024
    _soft, hard = resource.getrlimit(resource.RLIMIT_AS)
    if hard != resource.RLIM_INFINITY:
        limit = min(limit, hard)
    resource.setrlimit(resource.RLIMIT_AS, (limit, hard))


def read_geojson(source: Path, out: IO[str], max_features: int, name: str) -> dict[str, int]:
    """Write a GeoJSON file's one layer and its objects to ``out``, a detailed plan's two and what it breaks of the
    national specification (step 10 d5), or a comprehensive plan's layers and what it breaks; returns how many of each."""
    document = geojson.load(source)
    if detaljplan.recognised(document):
        return read_detaljplan(document, out, max_features)
    if oversiktsplan.recognised(document):
        return read_oversiktsplan(document, out, max_features)
    layer, rows = geojson.read_document(document, name)
    counted = {"layers": 1, "features": 0}
    _layer(out, layer, rows, counted, max_features)
    return counted


def _layer(out: IO[str], layer: gpkg.Layer, rows: Any, counted: dict[str, int], max_features: int) -> None:
    out.write(json.dumps({"layer": layer.__dict__}, ensure_ascii=False) + "\n")
    for fid, properties, geometry in rows:
        counted["features"] += 1
        if counted["features"] > max_features:
            raise gpkg.NotAGeoPackage(f"the file has more than {max_features} objects")
        out.write(json.dumps({"g": [fid, properties, geometry]}, ensure_ascii=False, default=str) + "\n")


def _within(document: dict[str, Any], max_features: int) -> None:
    """A plan's features are as many as allowed and hold no NUL, before they are read."""
    if len(document["features"]) > max_features:
        raise gpkg.NotAGeoPackage(f"the file has more than {max_features} objects")
    geojson.no_nul(document["features"])


def _plan_layer(name: str, srid: int, rows: list[Any]) -> gpkg.Layer:
    """A layer of a plan's rows, with the fields they have."""
    fields: dict[str, str] = {}
    for _fid, properties, _geometry in rows:
        for key, value in properties.items():
            if len(key) > geojson.MAX_NAME:
                raise gpkg.NotAGeoPackage(f"a property's name is longer than {geojson.MAX_NAME} characters")
            fields.setdefault(key, geojson.field_type(value))
        if len(fields) > geojson.MAX_FIELDS:
            raise gpkg.NotAGeoPackage(f"the file has more than {geojson.MAX_FIELDS} fields")
    return gpkg.Layer(
        name=name,
        title=None,
        description=None,
        geometry_column="geometry",
        geometry_type="GEOMETRY",
        srid=srid,
        key="rowid",
        fields=[{"name": key, "type": kind} for key, kind in fields.items()],
    )


def read_detaljplan(document: dict[str, Any], out: IO[str], max_features: int) -> dict[str, int]:
    """A detailed plan's plans and provisions as two layers in its projection, after the record
    ``{"natspec": {"version": …, "srid": …, "findings": […]}}`` with what its attributes break."""
    _within(document, max_features)
    plan = detaljplan.read(document)
    natspec = {"version": detaljplan.VERSION, "srid": plan.srid, "findings": plan.findings}
    out.write(json.dumps({"natspec": natspec}, ensure_ascii=False) + "\n")
    counted = {"layers": 0, "features": 0}
    for name, rows in ((detaljplan.PLAN_LAYER, plan.plans), (detaljplan.PROVISION_LAYER, plan.provisions)):
        counted["layers"] += 1
        _layer(out, _plan_layer(name, plan.srid, rows), rows, counted, max_features)
    return counted


def read_oversiktsplan(document: dict[str, Any], out: IO[str], max_features: int) -> dict[str, int]:
    """A comprehensive plan's plan, decisions and contents as layers, the contents in their projection, after the
    record ``natspec`` with what its attributes break."""
    _within(document, max_features)
    plan = oversiktsplan.read(document)
    out.write(json.dumps({"natspec": plan.natspec()}, ensure_ascii=False) + "\n")
    counted = {"layers": 0, "features": 0}
    for name, srid, rows in plan.layers:
        counted["layers"] += 1
        _layer(out, _plan_layer(name, srid, rows), rows, counted, max_features)
    return counted


def read(source: Path, out: IO[str], max_features: int) -> dict[str, int]:
    """Write the GeoPackage's layers and objects to ``out``; returns how many of each."""
    connection = gpkg.connect(source)
    counted = {"layers": 0, "features": 0}
    try:
        for layer in gpkg.layers(connection):
            counted["layers"] += 1
            out.write(json.dumps({"layer": layer.__dict__}, ensure_ascii=False) + "\n")
            for fid, properties, wkb in gpkg.features(connection, layer):
                counted["features"] += 1
                if counted["features"] > max_features:
                    raise gpkg.NotAGeoPackage(f"the file has more than {max_features} objects")
                row = [fid, properties, wkb.hex() if wkb is not None else None]
                out.write(json.dumps({"f": row}, ensure_ascii=False, default=str) + "\n")
    finally:
        connection.close()
    return counted


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dataregium.geo.worker")
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--memory-mb", type=int, default=0)
    parser.add_argument("--max-features", type=int, default=1_000_000)
    parser.add_argument("--format", choices=("gpkg", "geojson"), default="gpkg")
    parser.add_argument("--name", default="features", help="A GeoJSON file's layer: the name of its file")
    parser.add_argument("--confine", action="store_true", help="Shut the process in with Landlock where it can be")
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    confined = 0
    try:
        with args.target.open("w", encoding="utf-8") as out:
            if args.confine:
                for specification in (detaljplan, oversiktsplan_rules):
                    specification.requirements()  # read from the server's own files, which are out of reach after this
                confined = confine(read=[args.source])  # before a byte of it is read (review M3)
            if args.format == "geojson":
                counted = read_geojson(args.source, out, args.max_features, args.name)
            else:
                counted = read(args.source, out, args.max_features)
    except (gpkg.NotAGeoPackage, gpkg.sqlite3.DatabaseError, OSError) as exc:
        # SQLite's words may quote the file and the system's name a path: every reader of the project sees the answer.
        said = str(exc) if isinstance(exc, gpkg.NotAGeoPackage) else gpkg.UNREADABLE
        if isinstance(exc, OSError):
            said = "the file could not be read"
        print(json.dumps({"error": said[:500]}))  # noqa: T201  # the answer to the server
        return 2
    print(json.dumps({"ok": True, **counted, "confined": confined}))  # noqa: T201
    return 0


if __name__ == "__main__":
    sys.exit(main())
