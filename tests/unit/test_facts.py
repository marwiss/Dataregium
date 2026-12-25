# This file was generated with the assistance of an AI coding tool.
"""The elements of a file looked up without a graph (tier 2): the worker, and the answers in the named queries' form."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from ifc_db.queries import QUERIES

from dataregium.ifcgraph import facts
from tests.conftest import FIXTURES_DIR

pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")

WALL = "1Xezbq735AdBO_4DerG66G"
STOREY = "0St1hMhFUHZyrAECcby7I2"


@pytest.fixture(scope="module")
def database(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("facts") / "model.db"
    counts = facts.write_facts(FIXTURES_DIR / "three_walls_gtin.ifc", out, max_entities=10_000)
    assert counts == {"nodes": 190, "references": 301}
    assert [path.name for path in out.parent.iterdir()] == ["model.db"], "the records are gone"
    return out


def rows_of(path: Path, name: str, global_id: str, **limits: int) -> list[dict]:
    answer = facts.answer(path, name, {"global_id": global_id}, **limits)
    assert answer["name"] == name and answer["columns"] == list(QUERIES[name].columns)
    return [dict(zip(answer["columns"], row, strict=True)) for row in answer["rows"]]


def test_an_element_comes_with_its_attributes_and_references(database: Path) -> None:
    (wall,) = rows_of(database, "entity", WALL)
    assert (wall["class"], wall["step_id"], wall["attributes"]["Name"]) == ("IfcWallStandardCase", 242, "YVT-A")
    assert {ref["attribute"] for ref in wall["references"]} >= {"OBJECT_PLACEMENT", "REPRESENTATION"}
    back = {ref["attribute"]: ref for ref in wall["referenced_by"]}
    assert back["RELATED_ELEMENTS"]["class"] == "IfcRelContainedInSpatialStructure"
    assert rows_of(database, "entity", "0" * 22) == []


def test_the_properties_of_an_element_and_of_its_type(database: Path) -> None:
    assert [tuple(row.values()) for row in rows_of(database, "element-properties", WALL)] == [
        ("AC_Pset_RenovationAndPhasing", "Renovation Status", "New", "IFCLABEL", "occurrence"),
        ("Pset_WallCommon", "IsExternal", True, "IFCBOOLEAN", "occurrence"),
        ("Reuse", "GTIN", "3", "IFCLABEL", "occurrence"),
    ]
    assert rows_of(database, "element-properties", STOREY) == []
    cut = facts.answer(database, "element-properties", {"global_id": WALL}, max_rows=1)
    assert len(cut["rows"]) == 1 and cut["truncated"] is True


def test_a_type_gives_its_properties_and_lists_are_lists(tmp_path: Path) -> None:
    import ifcopenshell

    guid = ifcopenshell.guid.new
    model = ifcopenshell.file(schema="IFC4")
    enumerated = model.createIfcPropertyEnumeratedValue(
        "Status", None, [model.createIfcLabel("NEW"), model.createIfcLabel("EXISTING")]
    )
    pset = model.createIfcPropertySet(guid(), None, "Pset_WallCommon", None, [enumerated])
    kind = model.createIfcWallType(guid(), None, "Wall type", None, None, [pset], None, None, None, "STANDARD")
    wall = model.createIfcWall(guid(), None, "O'Hara \"; DROP TABLE nodes; --")
    model.createIfcRelDefinesByType(guid(), None, None, None, [wall], kind)
    source = tmp_path / "typed.ifc"
    model.write(str(source))
    out = tmp_path / "typed.db"
    facts.write_facts(source, out, max_entities=100)
    (row,) = rows_of(out, "element-properties", wall.GlobalId)
    assert row["source"] == "type" and row["value"] == ["NEW", "EXISTING"] and row["type"] == "IFCLABEL"
    assert facts.names(out) == {wall.GlobalId: {"name": wall.Name}}, "text of the file is data"


def test_the_names_have_the_storeys_height_in_metres(database: Path) -> None:
    names = facts.names(database)
    assert names[WALL] == {"name": "YVT-A"} and names[STOREY] == {"name": "1. etasje", "elevation": 1.0}


def test_the_file_is_only_read_and_the_worker_says_what_failed(
    database: Path, tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    with facts._open(database) as opened, pytest.raises(sqlite3.OperationalError):
        opened.execute("DELETE FROM nodes")
    with pytest.raises(Exception, match="100"):
        facts.write_facts(FIXTURES_DIR / "three_walls_gtin.ifc", tmp_path / "small.db", max_entities=100)
    (tmp_path / "no.ifc").write_text("no model")
    assert set(facts.FROM_THE_FILE) == {"entity", "element-properties"}
    assert json.dumps(sorted(facts.FROM_THE_FILE))
