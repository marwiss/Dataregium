# This file was generated with the assistance of an AI coding tool.
"""Reading a GeoPackage as data (F213 a): its layers, fields and geometries, and the worker that writes the records."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from opencde.geo import gpkg, worker
from tests.geo_support import LAYER, POINTS, geometry, make_gpkg


def test_the_layers_and_their_rows_come_as_data(tmp_path: Path) -> None:
    connection = gpkg.connect(make_gpkg(tmp_path / "plankarta.gpkg"))
    try:
        (layer,) = gpkg.layers(connection)
        assert (layer.name, layer.title, layer.srid, layer.geometry_type, layer.key) == (
            LAYER,
            "Markanvändning",
            3006,
            "POINT",
            "fid",
        )
        assert [f["name"] for f in layer.fields] == ["namn", "dokumentavsnitt", "bild"]
        rows = list(gpkg.features(connection, layer))
    finally:
        connection.close()
    assert [(fid, props["namn"], props["dokumentavsnitt"]) for fid, props, _ in rows] == [
        (fid, name, section) for fid, _x, _y, name, section in POINTS
    ]
    assert all("bild" not in props for _, props, _ in rows), "bytes stay out of the properties"
    assert rows[0][2] == geometry(*POINTS[0][1:3])[8:], "the WKB, the header taken off"
    assert rows[1][2] == geometry(*POINTS[1][1:3])[8:], "and the envelope too"


def test_the_file_is_read_only_and_nothing_else_is_a_geopackage(tmp_path: Path) -> None:
    path = make_gpkg(tmp_path / "plankarta.gpkg")
    connection = gpkg.connect(path)
    try:
        with pytest.raises(sqlite3.OperationalError):
            connection.execute("DELETE FROM gpkg_contents")
    finally:
        connection.close()
    plain = tmp_path / "plain.gpkg"
    sqlite3.connect(plain).close()
    with pytest.raises(gpkg.NotAGeoPackage):
        gpkg.layers(gpkg.connect(plain))
    with pytest.raises(gpkg.NotAGeoPackage, match="header"):
        gpkg.wkb_of(b"XX\x00\x01\x00\x00\x00\x00")
    assert gpkg.wkb_of(b"GP\x00\x11\x00\x00\x00\x00") is None, "the empty flag"
    assert gpkg.wkb_of(None) is None


def test_the_coordinate_system_is_epsgs_or_the_files_own() -> None:
    assert gpkg.srid_of(100, "EPSG", 3006) == 3006
    assert gpkg.srid_of(0, None, None) == 4326, "an undefined geographic one is WGS 84"
    assert gpkg.srid_of(3010, "NONE", None) == 3010
    with pytest.raises(gpkg.NotAGeoPackage, match="Cartesian"):
        gpkg.srid_of(-1, None, None)


def test_the_worker_writes_the_records_and_answers_on_its_last_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source, target = make_gpkg(tmp_path / "plankarta.gpkg"), tmp_path / "records.jsonl"
    assert worker.main([str(source), str(target)]) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1]) == {"ok": True, "layers": 1, "features": 2}
    records = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]
    assert records[0]["layer"]["name"] == LAYER and [r["f"][0] for r in records[1:]] == [1, 2]
    assert worker.main([str(source), str(target), "--max-features", "1"]) == 2
    assert "more than 1 objects" in json.loads(capsys.readouterr().out.strip())["error"]
    (tmp_path / "not.gpkg").write_bytes(b"not a database at all" * 20)
    assert worker.main([str(tmp_path / "not.gpkg"), str(target)]) == 2
