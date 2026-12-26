# This file was generated with the assistance of an AI coding tool.
"""The difference between two files, element by element (ADR 0021): what was added, removed and changed, by path.
The route and the page are proved against a database in ``tests/integration/test_ifc_diff.py``."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import FIXTURES_DIR

pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
ifc_model_ops: Any = pytest.importorskip("ifc_model_ops", reason="the ifc-db extra is not installed")

from dataregium.documents.routes_diff import IfcDiff  # noqa: E402
from dataregium.ifcgraph.diff import compare  # noqa: E402

MODEL = FIXTURES_DIR / "three_walls_gtin.ifc"
WALLS = ("1Xezbq735AdBO_4DerG66G", "3eT96F_cnDsOufCEsotwtp")


def edited_copy(path: Path) -> tuple[str, str]:
    """The fixture with one wall renamed and moved, its GTIN changed, one wall removed and one wall added."""
    import ifcopenshell
    import ifcopenshell.api
    import ifcopenshell.guid
    import ifcopenshell.util.element

    model = ifcopenshell.open(str(MODEL))
    first, second = model.by_guid(WALLS[0]), model.by_guid(WALLS[1])
    first.Name = "Renamed"
    location = first.ObjectPlacement.RelativePlacement.Location
    x, y, z = location.Coordinates
    location.Coordinates = (x + 100.0, y, z)
    for rel in first.IsDefinedBy:
        if rel.is_a("IfcRelDefinesByProperties") and rel.RelatingPropertyDefinition.Name == "Reuse":
            rel.RelatingPropertyDefinition.HasProperties[0].NominalValue = model.create_entity("IfcLabel", "4")
    new_wall = ifcopenshell.util.element.copy(model, second)
    new_wall.GlobalId = ifcopenshell.guid.new()
    new_wall.Name = "Added"
    ifcopenshell.api.run("root.remove_product", model, product=second)
    model.write(str(path))
    return new_wall.GlobalId, WALLS[1]


def test_the_difference_names_what_was_added_removed_and_changed(tmp_path: Path) -> None:
    edited = tmp_path / "edited.ifc"
    added_guid, _ = edited_copy(edited)
    report = compare(MODEL, edited)
    assert [element["guid"] for element in report["added"]] == [added_guid]
    assert report["added"][0]["name"] == "Added" and report["added"][0]["type"].startswith("IfcWall")
    assert [element["guid"] for element in report["removed"]] == [WALLS[1]]
    assert [element["guid"] for element in report["changed"]] == [WALLS[0]], report["changed"]
    changed = report["changed"][0]
    paths = {attribute["path"]: attribute for attribute in changed["attributes"]}
    scale = report["unit_scale"]["b"]
    assert report["unit_scale"]["a"] == scale and changed["moved"]["distance"] == pytest.approx(100 * scale)
    assert changed["moved"]["turned"] == 0 and len(changed["moved"]["vector"]) == 3
    assert paths["Name"] == {"path": "Name", "old": "YVT-A", "new": "Renamed"}
    assert paths["Reuse.GTIN"] == {"path": "Reuse.GTIN", "old": "3", "new": "4"}
    assert paths["ObjectPlacement"]["old"][0][3] + 100.0 == pytest.approx(paths["ObjectPlacement"]["new"][0][3])
    assert "Representation" not in paths, "the shape itself did not change"
    assert changed["storey"] == "1. etasje" and report["same"] > 0 and report["truncated"] is False


def test_the_answer_has_a_place_for_all_the_core_can_say(tmp_path: Path) -> None:
    catalogue = json.loads(Path(ifc_model_ops.__file__).with_suffix(".json").read_text(encoding="utf-8"))
    said = next(entry for entry in _entries(catalogue) if entry.get("name") == "compare_versions")
    schema = next(value for value in _entries(said) if "unit_scale" in value.get("properties", {}))
    assert set(schema["properties"]) - {"read", "why"} <= set(IfcDiff.model_fields)

    broken = tmp_path / "broken.ifc"
    broken.write_text(MODEL.read_text("utf-8").replace(f"'{WALLS[0]}'", "$"), "utf-8")
    report = compare(MODEL, broken)
    assert report["nameless"][0]["side"] == "b"
    answer = IfcDiff(a={"document_id": "d"}, b={"document_id": "d"}, **report)  # type: ignore[arg-type]
    assert answer.nameless is not None and answer.nameless[0].type.startswith("IfcWall")


def test_a_part_that_got_a_new_globalid_and_was_moved_is_probably_the_same(tmp_path: Path) -> None:
    import ifcopenshell
    import ifcopenshell.guid

    model = ifcopenshell.open(str(MODEL))
    wall = model.by_guid(WALLS[0])
    wall.GlobalId = ifcopenshell.guid.new()
    here = wall.ObjectPlacement.RelativePlacement.Location
    here.Coordinates = (here.Coordinates[0] + 100.0, *here.Coordinates[1:])
    other = tmp_path / "other.ifc"
    model.write(str(other))
    report = compare(MODEL, other)
    assert report["replaced"] == [] and report["replaced_unsure"][0]["old"] == WALLS[0]
    answer = IfcDiff(a={"document_id": "d"}, b={"document_id": "d"}, **report)  # type: ignore[arg-type]
    assert answer.replaced_unsure is not None and answer.replaced_unsure[0].why == "moved"


def _entries(value: Any) -> Any:
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _entries(item)
    elif isinstance(value, list):
        for item in value:
            yield from _entries(item)


def test_the_same_file_differs_in_nothing_and_the_worker_answers_on_stdout(tmp_path: Path) -> None:
    report = compare(MODEL, MODEL)
    assert report["added"] == [] and report["removed"] == [] and report["changed"] == [] and report["same"] > 3
    run = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "dataregium.ifcgraph.diff", str(MODEL), str(MODEL), "--max-entries", "5"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout)["same"] == report["same"]
    broken = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "dataregium.ifcgraph.diff", str(MODEL), str(tmp_path / "missing.ifc")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert broken.returncode == 2 and json.loads(broken.stderr.strip().splitlines()[-1])["error"]


# -- instance by instance (UL-48, fas 5.1) --------------------------------------------------------------------------


def test_the_instances_under_each_element_are_named_by_their_step_ids(tmp_path: Path) -> None:
    """A moved point and a changed property value are brought to the wall they belong to; the removed wall names its
    instances in a's file, among them the storey's relationship that let it go, which marks no other wall; and an
    owner history, which every rooted entity names, is brought to none."""
    import ifcopenshell

    edited = tmp_path / "edited.ifc"
    added_guid, removed_guid = edited_copy(edited)
    before, after = ifcopenshell.open(str(MODEL)), ifcopenshell.open(str(edited))
    wall = after.by_guid(WALLS[0])
    point = wall.ObjectPlacement.RelativePlacement.Location.id()
    gtin = next(
        p.id() for p in after.by_type("IfcPropertySingleValue") if p.Name == "GTIN" and p.NominalValue[0] == "4"
    )
    report = compare(MODEL, edited)
    assert report["by"] == "step"
    changed = {entry["guid"]: entry for entry in report["changed"]}
    assert set(changed) == {WALLS[0]}, "the walls the storey kept are not marked"
    assert {wall.id(), point, gtin} <= set(changed[WALLS[0]]["step_ids"]) and "step_ids_removed" not in changed[
        WALLS[0]
    ]
    removed = report["removed"][0]
    gone = before.by_guid(removed_guid)
    container = gone.ContainedInStructure[0].id()
    assert removed["guid"] == removed_guid and {gone.id(), container} <= set(removed["step_ids_removed"])
    assert "step_ids" not in removed and report["added"][0]["step_ids"] == [after.by_guid(added_guid).id()]
    assert {e["type"] for e in report["unplaced"]} >= {"IfcOwnerHistory"} and report["shared"] == []
    assert all(e["side"] in ("a", "b") and e["change"] in ("added", "removed", "changed") for e in report["unplaced"])


def test_an_instance_that_many_objects_reach_is_shared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import ifcopenshell

    model = ifcopenshell.open(str(MODEL))
    common = max((m for m in model.by_type("IfcMaterial")), key=lambda m: len(model.get_inverse(m))).id()
    model.by_id(common).Name = "Another material"
    edited = tmp_path / "edited.ifc"
    model.write(str(edited))
    monkeypatch.setattr(ifc_model_ops, "VERSION_OWNERS", 1)
    report = compare(MODEL, edited)
    (shared,) = report["shared"]
    assert shared.pop("objects") >= 2, "the fixture has a material several walls reach"
    assert shared == {"step_id": common, "type": "IfcMaterial", "side": "b", "change": "changed"}
    assert all(common not in entry.get("step_ids", []) for entry in report["changed"])


def test_a_re_export_or_two_documents_are_compared_by_globalid(tmp_path: Path) -> None:
    """A file whose GlobalIds have other STEP ids, as a tool that renumbers gives it, is compared by GlobalId alone."""
    import re

    renumbered = tmp_path / "renumbered.ifc"
    renumbered.write_bytes(re.sub(rb"#([0-9]+)", lambda m: b"#%d" % (int(m.group(1)) + 1000), MODEL.read_bytes()))
    report = compare(MODEL, renumbered)
    assert report["by"] == "guid" and report["changed"] == [] and report["unplaced"] == []
    assert compare(MODEL, MODEL, by_guid=True)["by"] == "guid"
    assert compare(MODEL, MODEL)["by"] == "step" and compare(MODEL, MODEL)["unplaced"] == []


def test_a_version_with_a_dangling_reference_is_compared_and_named(tmp_path: Path) -> None:
    """Dataspatium's H3 (SA-282): a property set that is gone read as nothing, not an AttributeError."""
    broken = tmp_path / "broken.ifc"
    broken.write_bytes(MODEL.read_bytes().replace(b"(#110),#125);", b"(#110),#99999);"))
    report = compare(MODEL, broken)
    assert report["dangling"] == [
        {
            "side": "b",
            "step_id": 130,
            "entity": "IfcRelDefinesByProperties",
            "guid": "0l65N8yZCPuwGi0lRf7Opq",
            "attribute": "RelatingPropertyDefinition",
            "missing": 99999,
        }
    ]
    assert compare(MODEL, MODEL)["dangling"] == []


def _text_changes() -> dict[str, tuple[str, str]]:
    """Changes to the fixture's text whose effect lies away from the statement: (pattern, replacement)."""
    return {
        "a wall's name": (r"(IFCWALL\w*\('[^']+',[^,]*,)'[^']*'", r"\1'Renamed'"),
        "a storey's GlobalId": (r"(IFCBUILDINGSTOREY\(')[^']{22}", r"\g<1>0000000000000000000001"),
        "a storey's name": (r"(IFCBUILDINGSTOREY\('[^']+',[^,]*,)'[^']*'", r"\1'Renamed'"),
        "a type's GlobalId": (r"(IFCWALLTYPE\(')[^']{22}", r"\g<1>0000000000000000000002"),
        "a property": (r"(IFCPROPERTYSINGLEVALUE\('GTIN',[^,]*,IFC\w+\(')[^']*", r"\g<1>changed"),
        "a property set's name": (r"(IFCPROPERTYSET\('[^']+',[^,]*,)'[^']*'", r"\1'Renamed'"),
        "a relationship gone": (r"#\d+\s*=\s*IFCRELDEFINESBYPROPERTIES\([^;]*;", ""),
        "a container gone": (r"#\d+\s*=\s*IFCRELCONTAINEDINSPATIALSTRUCTURE\([^;]*;", ""),
        "a whole gone": (r"#\d+\s*=\s*IFCRELAGGREGATES\([^;]*;", ""),
        "the first point": (r"(IFCCARTESIANPOINT\(\()[^,)]*", r"\g<1>12.5"),
        "a direction of no length": (r"(IFCDIRECTION\(\()[^)]*", r"\g<1>0.,0.,0."),
    }


@pytest.mark.parametrize("change", list(_text_changes()))
@pytest.mark.parametrize("turned", [False, True])
def test_only_what_a_change_reaches_is_read_and_the_answer_is_the_same(
    change: str, turned: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = MODEL.read_text(encoding="utf-8")
    pattern, replacement = _text_changes()[change]
    edited = tmp_path / "edited.ifc"
    altered, count = re.subn(pattern, replacement, text, count=1)
    assert count == 1 and altered != text, change
    edited.write_text(altered, encoding="utf-8")
    pair = (edited, MODEL) if turned else (MODEL, edited)
    how: list[str] = []
    real = ifc_model_ops.compare_versions

    def told(*args: Any, **options: Any) -> dict[str, Any]:
        report = real(*args, **options)
        how.append(report["read"])
        return report

    monkeypatch.setattr(ifc_model_ops, "compare_versions", told)
    short = compare(*pair)
    monkeypatch.setattr(ifc_model_ops, "compare_versions", lambda *a, **o: told(*a, **{**o, "whole": True}))
    full = compare(*pair)
    assert short["by"] == full["by"] == "step" and how == ["part", "whole"]
    assert short == full, change
    json.dumps(short, allow_nan=False)


def test_a_row_with_too_few_arguments_is_compared_all_the_same(tmp_path: Path) -> None:
    """IfcOpenShell refuses such a row in a part of a file, which is then read whole."""
    edited = tmp_path / "short.ifc"
    edited.write_bytes(MODEL.read_bytes().replace(b"(#104,#102,#100);", b"(#104,#102);"))
    report = compare(MODEL, edited)
    assert report["by"] == "step" and len(report["changed"]) == 1, {k: v for k, v in report.items() if k != "changed"}


def test_a_part_under_another_guid_is_replaced(tmp_path: Path) -> None:
    other = "0Xezbq735AdBO_4DerG66G"
    again = tmp_path / "again.ifc"
    again.write_bytes(MODEL.read_bytes().replace(WALLS[0].encode(), other.encode()))
    report = compare(MODEL, again)
    assert report["replaced"] == [{"old": WALLS[0], "new": other, "why": "place"}]
    assert [one["guid"] for one in (*report["removed"], *report["added"])] == [WALLS[0], other]
