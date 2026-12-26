# This file was generated with the assistance of an AI coding tool.
"""What a side of a clash check is narrowed to, and its clashes grouped with their severity (P-2918)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from dataregium.documents.routes_clash import IfcClashWhere
from dataregium.ifcgraph.clash_triage import discipline_of, grouped, severity_of
from dataregium.mcp import shared_commands
from dataregium.mcp.registry import ToolRefusal
from tests.conftest import FIXTURES_DIR

#: Dataspatium's file, copied unchanged: what both try find_clashes on.
CASES = json.loads((FIXTURES_DIR / "shared-clash-cases.json").read_text(encoding="utf-8"))


def _element(guid: str | None, ifc_class: str = "IfcWall", name: str | None = None, **more: Any) -> dict[str, Any]:
    return {"document_id": "d", "version_index": 1, "id": 1, "guid": guid, "type": ifc_class, "name": name} | more


def _clash(a: dict[str, Any], b: dict[str, Any], depth: float = 0.01, kind: str = "intersection") -> dict[str, Any]:
    return {"a": a, "b": b, "kind": kind, "depth": depth, "distance": 0.0, "point": [0.0, 0.0, 0.0]}


@pytest.mark.parametrize(
    ("ifc_class", "name", "model", "discipline"),
    [
        ("IfcBeam", None, "", "str"),
        ("IfcWall", None, "PRJ-STR-01.ifc", "str"),
        ("IfcWall", None, "house.ifc", "arc"),
        ("IfcSlab", None, "Bärande stomme.ifc", "str"),
        ("IfcDoor", "fire door", "K-01.ifc", "arc"),
        ("IfcDuctSegment", None, "", "hvac"),
        ("IfcPipeSegment", None, "", "plu"),
        ("IfcPipeSegment", "Spillvatten 110", "", "drn"),
        ("IfcPipeSegment", "Sprinkler main", "", "fp"),
        ("IfcFlowSegment", "anything", "", "mep"),
        ("IfcBuildingElementProxy", "Kanal 200", "", "hvac"),
        ("IfcBuildingElementProxy", None, "PRJ_EL_01.ifczip", "ele"),
        ("IfcBuildingElementProxy", None, "thing.ifc", "other"),
    ],
)
def test_a_discipline_comes_from_the_class_the_name_and_the_model(
    ifc_class: str, name: str | None, model: str, discipline: str
) -> None:
    assert discipline_of(_element("x", ifc_class, name), model) == discipline


def test_an_insulation_has_the_discipline_of_what_it_covers() -> None:
    pipe = {"type": "IfcPipeSegment", "name": "Avlopp"}
    assert discipline_of(_element("x", "IfcCovering", covers=pipe), "A-01") == "drn"
    assert discipline_of(_element("x", "IfcCovering"), "K-01") == "arc"


@pytest.mark.parametrize(
    ("depth", "kind", "a", "b", "severity"),
    [
        (0.1, "intersection", "IfcWall", "IfcWall", "critical"),
        (0.025, "intersection", "IfcWall", "IfcWall", "major"),
        (0.0249, "intersection", "IfcWall", "IfcWall", "minor"),
        (0.5, "clearance", "IfcWall", "IfcWall", "minor"),
        (0.003, "intersection", "IfcBeam", "IfcDuctSegment", "major"),
        (0.0, "clearance", "IfcPipeSegment", "IfcColumn", "major"),
        (0.003, "intersection", "IfcBeam", "IfcColumn", "minor"),
    ],
)
def test_the_severity_is_the_depth_and_the_structure(depth: float, kind: str, a: str, b: str, severity: str) -> None:
    assert severity_of(_clash(_element("a", a), _element("b", b), depth, kind), {"a": "", "b": ""}) == severity


def test_a_clash_is_in_the_group_of_the_element_with_the_most() -> None:
    pipe, tie = _element("pipe", "IfcPipeSegment"), _element("tie")
    clashes = [
        _clash(_element("w1"), pipe),
        _clash(_element("w2"), pipe, 0.03),
        _clash(tie, _element("other"), 0.2),
        _clash(_element(None, id=7), _element("w3")),
        _clash(_element(None, id=8), _element("w4")),
    ]
    groups, count, places = grouped(clashes, {"a": "", "b": ""}, 200)
    said = [(group["element"]["guid"], group["side"], group["count"], group["severity"]) for group in groups]
    assert said == [
        ("tie", "a", 1, "critical"),
        ("pipe", "b", 2, "major"),
        (None, "a", 1, "minor"),
        (None, "a", 1, "minor"),
    ], "by severity, then count; a tie is side a's, and elements without a GlobalId are kept apart"
    assert (count, places) == (4, [1, 1, 0, 2, 3])
    few, count, places = grouped(clashes, {"a": "", "b": ""}, 1)
    assert (len(few), count, places) == (1, 4, [None, None, 0, None, None])


def test_an_answer_has_the_groups_it_was_asked_for() -> None:
    row: dict[str, Any] = {"id": "j", "state": "done", "count": 2, "set_a": 2, "set_b": 1, "missing": 0}
    row |= {
        "truncated": False,
        "clashes": [_clash(_element("w1"), _element("p")), _clash(_element("w2"), _element("p"))],
    }
    told = {"limit": 1, "group_by": "element", "group_limit": 5, "names": {"a": "a.ifc", "b": "b.ifc"}}
    answer = shared_commands._job(row | {"request": {"answer": told}})
    assert answer["groups"] == [
        {
            "element": {"guid": "p", "ifc_class": "IfcWall", "name": None},
            "side": "b",
            "count": 2,
            "severity": "minor",
        }
    ]
    assert (answer["group_count"], answer["groups_truncated"], answer["truncated"]) == (1, False, True)
    assert [clash["group"] for clash in answer["clashes"]] == [0]


def test_a_name_the_model_does_not_have_is_the_callers_to_mend() -> None:
    row = {"id": "j", "state": "failed", "request": {}, "error": "CannotCheck: the model has no storey named Plan 9"}
    with pytest.raises(ToolRefusal, match=r"^the model has no storey named Plan 9$"):
        shared_commands._job(row)
    assert shared_commands._job(row | {"error": "TimedOut: 60 s"}) == {"job": "j", "state": "failed"}


@pytest.mark.parametrize(
    "where",
    [
        {"property": {"set": "P", "name": "n", "value": 1, "missing": True}},
        {"property": {"set": "", "name": "n"}},
        {"property": {"set": "P", "name": "n", "value": [1]}},
        {"storey": ""},
        {"room": "1"},
    ],
)
def test_a_condition_that_says_nothing_clear_is_refused(where: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        IfcClashWhere.model_validate(where)


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda case: case["name"])
def test_the_app_and_the_server_answer_the_same_clashes_alike(case: dict[str, Any]) -> None:
    def side(element: dict[str, Any]) -> dict[str, Any]:
        named = {"guid": element["guid"], "type": element["ifc_class"], "name": element["name"], "id": element["id"]}
        return named | {"document_id": element["model"], "version_index": 1}

    names = {key: f"{case['models'][clash[key]['model']]}.ifc" for clash in case["clashes"] for key in ("a", "b")} or {
        "a": "a.ifc",
        "b": "b.ifc",
    }
    asked = {key: value for key, value in case["arguments"].items() if value is not None}
    told = {"limit": 200, "names": names} | ({"group_limit": 200} if "group_by" in asked else {}) | asked
    clashes = [clash | {"a": side(clash["a"]), "b": side(clash["b"])} for clash in case["clashes"]]
    for clash in clashes:
        parts = [
            {"class" if key == "ifc_class" else key: value for key, value in part.items()}
            for part in clash.pop("parts", [])
        ]
        clash.update({"parts": parts} if parts else {})
    row = {"id": "j", "state": "done", "request": {"answer": told}, "clashes": clashes, "count": len(clashes)}
    row |= {"set_a": case["set_a"], "set_b": case["set_b"], "missing": case["untried"], "truncated": case["cut"]}
    answer = shared_commands._job(row)
    empty = [key for key in ("a", "b") if case[f"set_{key}"] == 0]
    assert answer.pop("empty", []) == empty and bool(answer.pop("note", "")) is bool(empty)
    assert answer == case["answer"], "the file's answers leave out the words for an empty side"


@pytest.mark.parametrize("case", CASES["where"], ids=lambda case: case["name"])
def test_the_app_and_the_server_narrow_a_side_alike(case: dict[str, Any]) -> None:
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    import ifcopenshell

    from dataregium.ifcgraph.clash import _selected
    from dataregium.ifcgraph.clash_sides import CannotCheck, narrowed

    lines = "\n".join(CASES["ifc"])
    ifc = ifcopenshell.file.from_string(lines.replace("'IFC4'", f"'{case.get('schema', 'IFC4')}'"))

    def left() -> list[str]:
        where = IfcClashWhere.model_validate(case["where"]).model_dump() if case["where"] else None
        return sorted(element.GlobalId for element in narrowed(ifc, _selected(ifc, case["types"]), where))

    if "error" not in case:
        assert left() == sorted(case["guids"])
        return
    with pytest.raises((CannotCheck, ValidationError)) as refused:
        left()
    said = str(refused.value)
    assert all(name in said for name in case["error"]), said


@pytest.mark.parametrize(
    ("part", "case"),
    [(part, case) for part in ("shapes", "wholes") for case in CASES[part]["cases"]],
    ids=lambda value: value if isinstance(value, str) else value["name"],
)
def test_the_app_and_the_server_try_the_same_elements(part: str, case: dict[str, Any], tmp_path: Path) -> None:
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    from dataregium.documents.routes_clash import nothing_tried
    from dataregium.ifcgraph.clash import check

    model = tmp_path / "model.ifc"
    model.write_text("\n".join(CASES[part]["ifc"]), encoding="utf-8")
    where = {
        key: IfcClashWhere.model_validate(case[key]["where"]).model_dump() if case[key]["where"] else None
        for key in ("a", "b")
    }
    asked: dict[str, Any] = {"tolerance": 0.002, "clearance": 0.05, "max_clashes": 100, "where": where}
    types = {f"types_{key}": case[key]["types"] or [] for key in ("a", "b")}
    found = check(model, model, mode="intersection", **asked, **types)
    empty = nothing_tried(found).get("empty", [])
    assert {key: found[key] for key in ("count", "set_a", "set_b")} | {"untried": found["missing"]} == {
        key: value for key, value in case["answer"].items() if key != "empty"
    }
    assert empty == case["answer"].get("empty", [])
    told = {
        (frozenset((one["a"]["guid"], one["b"]["guid"])), frozenset(p["global_id"] for p in one.get("parts", [])))
        for one in found["clashes"]
    }
    assert told == {(frozenset(one["pair"]), frozenset(one["parts"])) for one in case.get("clashes", [])}


@pytest.fixture(scope="module")
def house() -> Any:
    """Three walls: two on Plan 1, one of them in a room there, and one on Plan 2 whose type gives the property."""
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    import ifcopenshell
    import ifcopenshell.guid

    ifc = ifcopenshell.file(schema="IFC4")

    def make(ifc_class: str, name: str | None = None, **more: Any) -> Any:
        return ifc.create_entity(ifc_class, GlobalId=ifcopenshell.guid.new(), Name=name, **more)

    one, two = make("IfcBuildingStorey", "Plan 1"), make("IfcBuildingStorey", "Plan 2")
    room = make("IfcSpace", "101")
    make("IfcRelAggregates", RelatingObject=one, RelatedObjects=[room])
    walls = [make("IfcWall", name) for name in ("stands", "in the room", "upstairs")]
    for storey, wall in zip((one, room, two), walls, strict=True):
        make("IfcRelContainedInSpatialStructure", RelatingStructure=storey, RelatedElements=[wall])
    system = make("IfcSystem", "KV01")
    make("IfcRelAssignsToGroup", RelatingGroup=system, RelatedObjects=[walls[0]])
    make("IfcZone", "Zone A")

    def pset(**values: Any) -> Any:
        held = [
            ifc.create_entity("IfcPropertySingleValue", Name=name, NominalValue=ifc.create_entity(kind, value))
            for name, (kind, value) in values.items()
        ]
        return make("IfcPropertySet", "Pset_WallCommon", HasProperties=held)

    own = pset(FireRating=("IfcLabel", "EI60"), LoadBearing=("IfcBoolean", True), Width=("IfcReal", 1.0))
    make("IfcRelDefinesByProperties", RelatedObjects=[walls[0]], RelatingPropertyDefinition=own)
    of_type = make(
        "IfcWallType", "W", HasPropertySets=[pset(FireRating=("IfcLabel", "EI30"))], PredefinedType="STANDARD"
    )
    make("IfcRelDefinesByType", RelatedObjects=[walls[0], walls[2]], RelatingType=of_type)
    return ifc


def _property(name: str, value: Any = None, *, missing: bool = False, pset: str = "Pset_WallCommon") -> dict[str, Any]:
    return {"property": {"set": pset, "name": name, "value": value, "missing": missing}}


@pytest.mark.parametrize(
    ("where", "kept"),
    [
        (None, {"stands", "in the room", "upstairs"}),
        ({"storey": "Plan 1", "system": None, "property": None}, {"stands", "in the room"}),
        ({"system": "KV01"}, {"stands"}),
        ({"storey": "Plan 2", "system": "KV01"}, set()),
        (_property("FireRating"), {"stands", "upstairs"}),
        (_property("FireRating", "EI30"), {"upstairs"}),
        (_property("FireRating", "ei30"), set()),
        (_property("FireRating", missing=True), {"in the room"}),
        (_property("LoadBearing", True), {"stands"}),
        (_property("LoadBearing", 1), set()),
        (_property("Width", 1), {"stands"}),
        (_property("Width", True), set()),
    ],
)
def test_a_side_is_narrowed_by_storey_system_and_property(house: Any, where: Any, kept: set[str]) -> None:
    from dataregium.ifcgraph.clash_sides import narrowed

    assert {wall.Name for wall in narrowed(house, set(house.by_type("IfcWall")), where)} == kept


@pytest.mark.parametrize(
    ("where", "said"),
    [
        ({"storey": "Plan 9"}, "no storey of that name; it has Plan 1, Plan 2"),
        ({"system": "Zone A"}, "no system of that name; it has KV01"),
        (_property("FireRating", pset="Pset_X"), "no property set of that name; it has Pset_WallCommon"),
        (_property("Fire"), "no property of that name; it has FireRating, LoadBearing, Width"),
    ],
)
def test_a_name_the_model_lacks_is_said_with_those_it_has(house: Any, where: Any, said: str) -> None:
    from dataregium.ifcgraph.clash_sides import CannotCheck, narrowed

    with pytest.raises(CannotCheck) as refused:
        narrowed(house, set(house.by_type("IfcWall")), where)
    assert str(refused.value) == f"the model has {said}"


def test_the_names_said_fit_in_what_a_check_keeps_of_its_failure() -> None:
    from dataregium.ifcgraph.clash_sides import _said

    said = str(_said("property set", [f"{number:02}" + "n" * 60 for number in range(30)]))
    assert len(said) < 280 and said.endswith(" more"), said
    assert str(_said("storey", [str(number) for number in range(12)])).endswith(" and 2 more")
    assert str(_said("storey", [None])).endswith("it has none")


def test_the_worker_checks_only_what_a_side_is_narrowed_to(tmp_path: Path) -> None:
    pytest.importorskip("ifcclash", reason="the ifc-db extra is not installed")
    import ifcopenshell
    import ifcopenshell.util.element

    from dataregium.ifcgraph.clash import check

    model = FIXTURES_DIR / "three_walls_gtin.ifc"
    ifc = ifcopenshell.open(str(model))
    walls = ifc.by_type("IfcWall")
    ifc.create_entity(
        "IfcRelAssignsToGroup",
        GlobalId="1" * 22,
        RelatedObjects=[walls[0]],
        RelatingGroup=ifc.create_entity("IfcSystem", GlobalId="2" * 22, Name="S"),
    )
    ifc.create_entity("IfcSystem", GlobalId="3" * 22, Name="Empty")
    walls[2].Representation = None
    ifc.create_entity(
        "IfcRelAssignsToGroup",
        GlobalId="1" * 21 + "2",
        RelatedObjects=[walls[2]],
        RelatingGroup=ifc.create_entity("IfcSystem", GlobalId="2" * 21 + "3", Name="Unshaped"),
    )
    ifc.write(str(tmp_path / "b.ifc"))

    def found(name: str | None, types: list[str]) -> dict[str, Any]:
        return check(
            model,
            tmp_path / "b.ifc",
            mode="intersection",
            tolerance=0.002,
            clearance=0.05,
            types_a=[],
            types_b=types,
            max_clashes=100,
            where={"a": None, "b": {"system": name}} if name else None,
        )

    assert found(None, [])["set_b"] == 2, "the third has no shape"
    for types in ([], ["IfcWall"]):
        assert found("S", types)["set_b"] == 1
    nothing = found("Empty", [])
    assert (nothing["set_a"], nothing["set_b"], nothing["count"]) == (3, 0, 0), "nothing left is not everything"
    assert nothing["missing"] == 0
    unshaped = found("Unshaped", [])
    assert (unshaped["set_b"], unshaped["count"], unshaped["missing"]) == (0, 0, 1)
