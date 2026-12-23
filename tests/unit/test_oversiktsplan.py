# This file was generated with the assistance of an AI coding tool.
"""A digital comprehensive plan read as Lantmäteriet's national specification has it (step 8, SA-314): recognised by its
content, its plan, decisions and contents as layers, and refused rather than read with something missing."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from opencde.geo import detaljplan, oversiktsplan, worker
from opencde.geo.gpkg import NotAGeoPackage
from tests.conftest import FIXTURES_DIR

PLAN = json.loads((FIXTURES_DIR / "oversiktsplan_2.0.geojson").read_text(encoding="utf-8"))


def _records(tmp_path: Path, document: dict[str, Any], limit: int = 1000) -> tuple[dict[str, int], list[Any]]:
    source, target = tmp_path / "plan.geojson", tmp_path / "records.jsonl"
    source.write_text(json.dumps(document), encoding="utf-8")
    with target.open("w", encoding="utf-8") as out:
        counted = worker.read_geojson(source, out, limit, "plan")
    return counted, [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]


def test_a_delivery_is_recognised_by_its_media_type_alone() -> None:
    assert oversiktsplan.recognised(PLAN) and not detaljplan.recognised(PLAN)
    assert not oversiktsplan.recognised({**PLAN, "feature:mediatyp": "application/geo+json"})
    assert not oversiktsplan.recognised([PLAN])


def test_the_contents_have_their_geometries_in_the_plan_s_projection(tmp_path: Path) -> None:
    counted, records = _records(tmp_path, PLAN)
    assert counted == {"layers": 3, "features": 5}
    layers = [(r["layer"]["name"], r["layer"]["srid"]) for r in records if "layer" in r]
    assert layers == [("oversiktsplan", 3010), ("beslut", 3010), ("innehall", 3010)]
    assert not any("natspec" in r for r in records), "the detailed plan's requirements are not asked of it"
    plan, decision, area, line, whole = [r["g"] for r in records if "g" in r]
    assert plan[2] is None and decision[2] is None and whole[2] is None
    assert json.loads(area[2])["type"] == "Polygon"
    assert json.loads(line[2]) == {"type": "LineString", "coordinates": [[150000, 6400000], [151000, 6401000]]}
    assert [fid for fid, _properties, _geometry in (plan, decision, area, line, whole)] == [1, 2, 3, 4, 5]


def test_a_catalogue_s_value_is_its_word_and_the_geometry_is_no_attribute(tmp_path: Path) -> None:
    _counted, records = _records(tmp_path, PLAN)
    line = [r["g"][1] for r in records if "g" in r][3]
    assert line["innehallstyp"] == "Mångfunktionell bebyggelse" and line["sambandsniva"] == "Regional, Lokal"
    assert line["underErsattning"] is False and "geometri" not in line


def test_contents_in_a_second_projection_get_a_layer_of_their_own() -> None:
    document = copy.deepcopy(PLAN)
    document["features"][3]["properties"]["geometri"]["koordinatsystemPlan"] = "EPSG:3006"
    layers = {name: (srid, len(rows)) for name, srid, rows in oversiktsplan.read(document)}
    assert layers == {
        "oversiktsplan": (3010, 1),
        "beslut": (3010, 1),
        "innehall": (3010, 2),
        "innehall_3006": (3006, 1),
    }


@pytest.mark.parametrize(
    "change",
    [
        {"koordinatsystemPlan": "EPSG:4326"},
        {"koordinatsystemPlan": ["EPSG:3010"]},
        {"typ": "punkt"},
        {"typ": ["yta"]},
        {"position": None},
        {"position": {"type": "Polygon", "coordinates": [["x", "y"]]}},
    ],
)
def test_a_geometry_that_does_not_hold_refuses_the_file_by_its_place(change: dict[str, Any]) -> None:
    document = copy.deepcopy(PLAN)
    document["features"][2]["properties"]["geometri"].update(change)
    with pytest.raises(NotAGeoPackage, match=r"^feature 3 has a geometry"):
        oversiktsplan.read(document)


@pytest.mark.parametrize("feature", [None, {"type": "Feature"}, {"properties": {"feature:typ": "Ignore this"}}])
def test_an_unknown_object_refuses_the_file_without_its_words(feature: Any) -> None:
    with pytest.raises(NotAGeoPackage) as refused:
        oversiktsplan.read({**PLAN, "features": [*PLAN["features"], feature]})
    assert "feature 6" in str(refused.value) and "Ignore" not in str(refused.value)


def test_the_limits_of_a_file_hold_for_a_plan(tmp_path: Path) -> None:
    with pytest.raises(NotAGeoPackage, match="more than 4 objects"):
        _records(tmp_path, PLAN, 4)
    for key, value in (("a" * 300, 1), ("namn", "a\x00b")):
        document = copy.deepcopy(PLAN)
        document["features"][2]["properties"][key] = value
        with pytest.raises(NotAGeoPackage):
            _records(tmp_path, document)
    document = copy.deepcopy(PLAN)
    document["features"][2]["properties"].update({f"f{n}": n for n in range(1001)})
    with pytest.raises(NotAGeoPackage, match="more than 1000 fields"):
        _records(tmp_path, document)
