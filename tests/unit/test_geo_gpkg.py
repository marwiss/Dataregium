# This file was generated with the assistance of an AI coding tool.
"""Reading a GeoPackage as data (F213 a): its layers, fields and geometries, and the worker that writes the records."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from dataregium.geo import gpkg, imports, worker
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
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1]) == {
        "ok": True,
        "layers": 1,
        "features": 2,
        "confined": 0,
    }
    records = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]
    assert records[0]["layer"]["name"] == LAYER and [r["f"][0] for r in records[1:]] == [1, 2]
    assert worker.main([str(source), str(target), "--max-features", "1"]) == 2
    assert "more than 1 objects" in json.loads(capsys.readouterr().out.strip())["error"]
    (tmp_path / "not.gpkg").write_bytes(b"not a database at all" * 20)
    assert worker.main([str(tmp_path / "not.gpkg"), str(target)]) == 2
    assert json.loads(capsys.readouterr().out.strip())["error"] == gpkg.UNREADABLE, "none of SQLite's words"
    missing = tmp_path / "no such folder" / "secret.geojson"
    assert worker.main([str(missing), str(target), "--format", "geojson"]) == 2
    assert json.loads(capsys.readouterr().out.strip())["error"] == "the file could not be read", "no path"


def test_the_worker_gets_none_of_the_servers_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """A file made to take over the reader finds no setting of the server in the worker's environment."""
    for name, value in {
        "DATAREGIUM_SECRET_KEY": "k" * 40,
        "DATAREGIUM_STORE_PASSWORD": "a-password",
        "DATAREGIUM_STORE_URL": "postgresql://dataregium@store:5432/dataregium",
        "AWS_SECRET_ACCESS_KEY": "x",
    }.items():
        monkeypatch.setenv(name, value)
    environment = imports.worker_environment()
    assert not [name for name in environment if name.startswith(("DATAREGIUM_", "AWS_"))]
    assert set(environment) <= {*imports.KEPT, "MALLOC_ARENA_MAX"}


def test_the_worker_runs_in_its_own_process_with_that_environment(tmp_path: Path) -> None:
    from tests.conftest import test_settings

    settings = test_settings(tmp_path, store_url="postgresql://x@127.0.0.1:9/x", modules=["cde", "geo"])
    source, target = make_gpkg(tmp_path / "plankarta.gpkg"), tmp_path / "records.jsonl"
    asyncio.run(imports._worker(source, target, settings))
    assert len(target.read_text(encoding="utf-8").splitlines()) == 3, "a layer and its two objects"
    (tmp_path / "not.gpkg").write_bytes(b"not a database at all" * 20)
    with pytest.raises(RuntimeError, match="not a GeoPackage"):
        asyncio.run(imports._worker(tmp_path / "not.gpkg", target, settings))


def test_a_geojson_file_is_one_layer_in_its_coordinate_system(tmp_path: Path) -> None:
    from dataregium.geo import geojson
    from tests.geo_support import make_geojson

    layer, rows = geojson.read(make_geojson(tmp_path / "plankarta.geojson"), "plankarta")
    assert (layer.name, layer.title, layer.srid, layer.geometry_type, layer.key) == (
        "plankarta",
        "Markanvändning",
        3006,
        "POINT",
        "id",
    )
    assert [f["name"] for f in layer.fields] == ["namn", "dokumentavsnitt"]
    found = list(rows)
    assert [(fid, props["namn"]) for fid, props, _ in found] == [(1, "Malmö"), (2, "Lund")]
    assert json.loads(found[0][2]) == {"type": "Point", "coordinates": [374500.0, 6164800.0]}
    plain, rows = geojson.read(make_geojson(tmp_path / "b.geojson", crs=None, own_ids=False), "b")
    assert plain.srid == 4326 and plain.key == "rowid" and [fid for fid, *_ in rows] == [1, 2]
    for wrong in (b"[]", b'{"type": "Topology"}', b"not json", b'{"type":"Feature","geometry":{"type":"Circle"}}'):
        (tmp_path / "w.geojson").write_bytes(wrong)
        with pytest.raises(gpkg.NotAGeoPackage):
            layer, rows = geojson.read(tmp_path / "w.geojson", "w")
            list(rows)
    with pytest.raises(gpkg.NotAGeoPackage, match="no EPSG"):
        geojson.srid_of({"crs": {"type": "name", "properties": {"name": "local grid"}}})


def test_the_worker_reads_a_geojson_file_when_told_so(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from tests.geo_support import make_geojson

    source, target = make_geojson(tmp_path / "plankarta.geojson"), tmp_path / "records.jsonl"
    assert worker.main([str(source), str(target), "--format", "geojson", "--name", "plankarta"]) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1]) == {
        "ok": True,
        "layers": 1,
        "features": 2,
        "confined": 0,
    }
    records = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]
    assert records[0]["layer"]["srid"] == 3006 and [r["g"][0] for r in records[1:]] == [1, 2]


def test_a_geojson_file_with_what_jsonb_cannot_hold_or_too_many_fields_is_refused(tmp_path: Path) -> None:
    """The security review's M1 and M2: NaN, a NUL in a text and a flood of fields are refused by the reader, before
    the database or a request ever meets them."""
    from dataregium.geo import geojson

    def feature(properties: str) -> bytes:
        head = '{"type":"Feature","geometry":{"type":"Point","coordinates":[13,55]},"properties":'
        return (head + properties + "}").encode()

    many = "{" + ",".join(f'"f{n}": 1' for n in range(geojson.MAX_FIELDS + 1)) + "}"
    for content, words in (
        (feature('{"a": NaN}'), "NaN"),
        (feature('{"a": "x\\u0000y"}'), "NUL"),
        (feature(many), "fields"),
        (feature('{"' + "n" * 300 + '": 1}'), "longer"),
        *(
            # PostGIS reads a string or a boolean among the coordinates as 0 without a word (L-197)
            (shape.encode(), "numbers|fewer than two|without geometries|nest too deep")
            for shape in (
                '{"type":"Feature","geometry":{"type":"Point","coordinates":["a","b"]},"properties":{}}',
                '{"type":"Feature","geometry":{"type":"Point","coordinates":[true, 1]},"properties":{}}',
                '{"type":"Feature","geometry":{"type":"Point","coordinates":"x"},"properties":{}}',
                '{"type":"Feature","geometry":{"type":"LineString","coordinates":[[1,2],[3]]},"properties":{}}',
                '{"type":"Feature","geometry":{"type":"GeometryCollection"},"properties":{}}',
                '{"type":"Feature","geometry":{"type":"Point","coordinates":' + "[" * 12 + "1,2" + "]" * 12 + "}"
                ',"properties":{}}',
            )
        ),
    ):
        (tmp_path / "w.geojson").write_bytes(content)
        with pytest.raises(gpkg.NotAGeoPackage, match=words):
            geojson.read(tmp_path / "w.geojson", "w")


#: A worker that confines itself and then tries the file it was given and another; prints what it could open.
TRY_TO_LEAVE = """
import sys
from pathlib import Path
from typing import Any
from dataregium.confine import confine
abi = confine(read=[Path(sys.argv[1])])
opened = []
for name in sys.argv[1:]:
    try:
        open(name, "rb").close()
        opened.append(name)
    except PermissionError:
        pass
print(abi, len(opened), opened[0] == sys.argv[1] if opened else False)
"""


def test_the_confined_worker_opens_its_one_file_and_nothing_else(tmp_path: Path) -> None:
    """The security review's M3: under Landlock the worker that reads one project's file cannot open another's, nor
    the GitHub App's key. Where the system has no Landlock (Windows, where the suite runs, or an older kernel) the
    worker reads as before and says so."""
    import subprocess
    import sys

    source, target = make_gpkg(tmp_path / "plankarta.gpkg"), tmp_path / "records.jsonl"
    other = tmp_path / "another-projects.gpkg"
    other.write_bytes(source.read_bytes())
    command = [sys.executable, "-m", "dataregium.geo.worker", str(source), str(target), "--confine"]
    ran = subprocess.run(command, capture_output=True, text=True, check=True)  # noqa: S603  # the test's own command
    answer = json.loads(ran.stdout.splitlines()[-1])
    assert answer["ok"] and answer["features"] == 2, answer
    from dataregium.confine import landlock_abi

    assert answer["confined"] == landlock_abi()
    if not answer["confined"]:
        pytest.skip("this system has no Landlock: the worker reads unconfined")
    trying = [sys.executable, "-c", TRY_TO_LEAVE, str(source), str(other)]
    tried = subprocess.run(trying, capture_output=True, text=True, check=True)  # noqa: S603  # the test's own command
    abi, opened, own = tried.stdout.split()
    assert int(abi) > 0 and opened == "1" and own == "True", tried.stdout


def test_in_production_the_files_wait_unread_where_the_worker_cannot_be_confined(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Security first: a production server on a system without Landlock leaves the files unread rather than read them
    unconfined, until ``DATAREGIUM_GEO_ALLOW_UNCONFINED`` says otherwise; development reads them as before."""
    from types import SimpleNamespace

    def settings(production: bool, allowed: bool) -> Any:
        return SimpleNamespace(is_production=production, geo_allow_unconfined=allowed)

    monkeypatch.setattr(imports, "confinement", lambda: 0)
    assert not imports.may_read(settings(True, False))
    assert imports.may_read(settings(True, True)) and imports.may_read(settings(False, False))
    assert asyncio.run(imports.each_round(None, None, settings(True, False))) == 0, "the database is not even asked"  # type: ignore[arg-type]
    monkeypatch.setattr(imports, "confinement", lambda: 6)
    assert imports.may_read(settings(True, False))
