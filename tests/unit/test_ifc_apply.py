# This file was generated with the assistance of an AI coding tool.
"""Applying a change set to a file (ADR 0021): by GlobalId and path, by STEP id, on aggregates, on a copy, and what
is skipped and why. The proposal around it is proved against a database in ``tests/integration/test_ifc_proposal.py``."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import FIXTURES_DIR

pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")

from dataregium.ifcgraph.apply import apply_all, from_ifc

MODEL = FIXTURES_DIR / "three_walls_gtin.ifc"
WALL = "1Xezbq735AdBO_4DerG66G"
PATH_TO_GTIN = "IsDefinedBy[0].RelatingPropertyDefinition.HasProperties[0]"


def apply(tmp_path: Path, *changes: dict[str, Any]) -> tuple[dict[str, Any], Any]:
    import ifcopenshell

    out = tmp_path / "out.ifc"
    summary = apply_all(MODEL, list(changes), out)
    return summary, ifcopenshell.open(str(out))


def test_changes_reach_an_instance_by_guid_and_path_or_by_step_id(tmp_path: Path) -> None:
    summary, model = apply(
        tmp_path,
        {"guid": WALL, "attribute": "Name", "op": "set", "old": "YVT-A", "new": "YVT-A2"},
        {
            "guid": WALL,
            "path": PATH_TO_GTIN,
            "attribute": "NominalValue",
            "op": "set",
            "old": {"type": "IfcLabel", "value": "3"},
            "new": {"type": "IfcLabel", "value": "4"},
        },
        {"step_id": 287, "attribute": "Description", "op": "set", "new": "set by its number"},
        {"step_id": 202, "attribute": "Points", "op": "add", "new": {"step_id": 196}},
        {"step_id": 202, "attribute": "Points", "op": "remove", "index": 0},
    )
    assert summary["problems"] == [] and summary["applied"] == 5 and summary["count"] == 5
    assert sorted(summary["touched"]) == [202, 242, 287]
    wall = model.by_guid(WALL)
    assert wall.Name == "YVT-A2"
    gtin = wall.IsDefinedBy[0].RelatingPropertyDefinition.HasProperties[0]
    assert gtin.id() == 287 and from_ifc(gtin.NominalValue) == {"type": "IfcLabel", "value": "4"}
    assert gtin.Description == "set by its number"
    points = model.by_id(202).Points
    assert len(points) == 5 and points[-1].id() == 196 and points[0].id() == 196


def test_a_copy_leaves_the_shared_instance_to_the_others(tmp_path: Path) -> None:
    import ifcopenshell

    before = ifcopenshell.open(str(MODEL))
    location = before.by_guid(WALL).ObjectPlacement.RelativePlacement.Location
    summary, model = apply(
        tmp_path,
        {
            "guid": WALL,
            "path": "ObjectPlacement.RelativePlacement.Location",
            "attribute": "Coordinates",
            "op": "set",
            "new": [1.0, 2.0, 3.0],
            "copy": True,
        },
    )
    assert summary["problems"] == [] and summary["applied"] == 1
    moved = model.by_guid(WALL).ObjectPlacement.RelativePlacement.Location
    assert moved.id() != location.id() and moved.Coordinates == (1.0, 2.0, 3.0)
    assert model.by_id(location.id()).Coordinates == location.Coordinates, "the original is as it was"


def test_what_cannot_be_applied_is_skipped_and_named(tmp_path: Path) -> None:
    summary, model = apply(
        tmp_path,
        {"guid": WALL, "attribute": "Name", "op": "set", "old": "not the name", "new": "x"},
        {"guid": "0000000000000000000000", "attribute": "Name", "op": "set", "new": "x"},
        {"step_id": 999_999, "attribute": "Name", "op": "set", "new": "x"},
        {"guid": WALL, "path": "NoSuchAttribute", "attribute": "Name", "op": "set", "new": "x"},
        {"guid": WALL, "attribute": "IsDefinedBy", "op": "set", "new": None},
        {"guid": WALL, "attribute": "Name", "op": "set", "new": {"step_id": 202}},
        {"guid": WALL, "attribute": "Name", "op": "set", "new": "applied all the same"},
        {"step_id": 202, "attribute": "Points", "op": "remove", "index": 99},
        {"guid": WALL, "path": "IsDefinedBy[0]", "attribute": "Name", "op": "set", "new": "x", "copy": True},
    )
    assert summary["applied"] == 1 and model.by_guid(WALL).Name == "applied all the same"
    errors = {problem["change"]: problem["error"] for problem in summary["problems"]}
    assert errors[0] == "Name no longer holds the old value"
    assert errors[1] == "no instance with GlobalId 0000000000000000000000"
    assert errors[2] == "no instance #999999"
    assert errors[3] == "IfcWallStandardCase has no attribute NoSuchAttribute"
    assert errors[4] == "IsDefinedBy is an inverse attribute; change the relationship instead"
    assert errors[5].startswith("Name does not take the value")
    assert errors[7] == "Points has no member 99"
    assert errors[8] == "copy needs a path whose last step is a forward attribute"
    assert "YVT" not in json.dumps(summary), "the problems never quote the file"


def test_the_worker_answers_on_stdout(tmp_path: Path) -> None:
    changes = tmp_path / "changes.json"
    changes.write_text(
        json.dumps({"changes": [{"guid": WALL, "attribute": "Name", "op": "set", "new": "from the worker"}]}),
        encoding="utf-8",
    )
    out = tmp_path / "out.ifc"
    run = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "dataregium.ifcgraph.apply", str(MODEL), str(changes), str(out)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout)["applied"] == 1 and out.exists()
    broken = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "dataregium.ifcgraph.apply", str(MODEL), str(tmp_path / "missing.json"), str(out)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert broken.returncode == 2 and json.loads(broken.stderr.strip().splitlines()[-1])["error"]


def test_the_worker_reads_what_the_changes_point_at_in_the_change_sets_form(tmp_path: Path) -> None:
    """For the conflicts of an approval: the base's and the latest version's values beside the proposal's."""
    changes = [
        {"guid": WALL, "attribute": "Name"},
        {"guid": WALL, "path": "OwnerHistory", "attribute": "ChangeAction"},
        {"guid": WALL, "path": "OwnerHistory", "attribute": "CreationDate"},
        {"guid": WALL, "attribute": "OwnerHistory"},
        {"guid": WALL, "path": PATH_TO_GTIN, "attribute": "NominalValue"},
        {"guid": WALL, "attribute": "NoSuchAttribute"},
        {"guid": "0NotInTheModel00000000", "attribute": "Name"},
    ]
    listed = tmp_path / "changes.json"
    listed.write_text(json.dumps({"changes": changes}), encoding="utf-8")
    run = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "dataregium.ifcgraph.apply", str(MODEL), str(listed), "--read"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    values = json.loads(run.stdout)["values"]
    import ifcopenshell

    wall = ifcopenshell.open(str(MODEL)).by_guid(WALL)
    assert values[0] == {"value": "YVT-A", "step_id": wall.id()}, "and the instance the change reaches"
    assert values[1] == {"value": {"enum": "NOCHANGE"}, "step_id": 32}, "an enumeration in the change set's form"
    assert values[2] == {"value": 1693857534, "step_id": 32}
    assert values[3]["value"] == {"step_id": 32}, "an instance without a GlobalId by its STEP id"
    assert values[4]["value"]["type"] == "IfcLabel" and values[4]["value"]["value"] == "3"
    assert values[4]["step_id"] != wall.id(), "the property, not the wall"
    assert "error" in values[5] and values[5]["step_id"] == wall.id() and "error" in values[6]
    assert "step_id" not in values[6], "a GlobalId the model lacks reaches nothing"
    assert not (tmp_path / "out.ifc").exists(), "nothing is written"


def test_an_instance_nothing_refers_to_is_deleted_and_one_still_referred_to_is_not(tmp_path: Path) -> None:
    """IFC-DB F13 a: what no GlobalId reaches can be deleted by its STEP id, never what something refers to."""
    import ifcopenshell

    head, tail = MODEL.read_bytes().rsplit(b"ENDSEC;", 1)
    base = tmp_path / "loose.ifc"
    base.write_bytes(head + b"#9001=IFCCARTESIANPOINT((9.,9.,9.));\r\n" + b"ENDSEC;" + tail)
    out = tmp_path / "out.ifc"
    summary = apply_all(base, [{"step_id": 9001, "op": "delete"}, {"step_id": 196, "op": "delete"}], out)
    assert summary["applied"] == 1 and summary["touched"] == [9001]
    assert summary["problems"] == [{"change": 1, "error": "#196 is still referred to; remove what refers to it first"}]
    model = ifcopenshell.open(str(out))
    with pytest.raises(RuntimeError):
        model.by_id(9001)
    assert model.by_id(196).is_a("IfcCartesianPoint")


def guards(model: Any) -> list[tuple[int, str]]:
    """The STEP id guards of a model: their own id and the id they hold."""
    return [(e.id(), e[1]) for e in model.by_type("IfcDocumentReference") if e[2] == "StepIdGuard"]


def test_a_deleted_highest_id_is_held_by_a_guard_that_the_next_change_keeps(tmp_path: Path) -> None:
    """F70 d (LD-61): when a change deletes the file's highest instance, the version written carries the app's guard
    at the next id, in IFC2X3's three attributes, so that what the next change makes is numbered above the deleted
    instance; the guard stays as it is."""
    import ifcopenshell

    head, tail = MODEL.read_bytes().rsplit(b"ENDSEC;", 1)
    base = tmp_path / "loose.ifc"
    base.write_bytes(head + b"#9001=IFCCARTESIANPOINT((9.,9.,9.));\r\n" + b"ENDSEC;" + tail)
    first = tmp_path / "first.ifc"
    assert apply_all(base, [{"step_id": 9001, "op": "delete"}], first)["touched"] == [9001]
    assert guards(ifcopenshell.open(str(first))) == [(9002, "9001")]
    assert b"#9002=IFCDOCUMENTREFERENCE($,'9001','StepIdGuard');" in first.read_bytes()
    second = tmp_path / "second.ifc"
    assert apply_all(first, [], second, ops=[NEW_WALL])["ops"]["failed"] is None
    before = {e.id() for e in ifcopenshell.open(str(first))}
    model = ifcopenshell.open(str(second))
    assert guards(model) == [(9002, "9001")], "never moved or edited"
    made = {e.id() for e in model} - before
    assert made and min(made) > 9002, "the wall's instances are numbered above the guard"


def test_the_guard_has_the_apps_form_in_ifc4_and_only_the_highest_stays(tmp_path: Path) -> None:
    import ifcopenshell

    model = ifcopenshell.file(schema="IFC4")
    for x in range(3):
        model.createIfcCartesianPoint((float(x), 0.0, 0.0))
    model.create_entity("IfcDocumentReference", None, "1", "StepIdGuard", id=10)  # an older, lower guard
    model.create_entity("IfcDocumentReference", None, "20", "StepIdGuard", id=21)  # the app's, holding 20
    base = tmp_path / "ifc4.ifc"
    model.write(str(base))
    out = tmp_path / "out.ifc"
    apply_all(base, [{"step_id": 3, "op": "delete"}], out)
    written = ifcopenshell.open(str(out))
    assert guards(written) == [(21, "20")], "of several guards the highest stays, and it is enough"
    assert b"#21=IFCDOCUMENTREFERENCE($,'20','StepIdGuard',$,$);" in out.read_bytes()


def test_the_documents_history_holds_an_id_a_later_version_deleted(tmp_path: Path) -> None:
    """UL-48, LD-61: a change set tried on a version whose file no longer has the document's highest id gets that id
    from the server (``--max-step-id``), so that what it makes is numbered above it and a guard holds it."""
    import ifcopenshell

    base = tmp_path / "base.ifc"
    base.write_bytes(MODEL.read_bytes())
    top = int(ifcopenshell.open(str(base)).get_max_id())
    out = tmp_path / "out.ifc"
    assert apply_all(base, [], out, ops=[NEW_WALL], max_step_id=top + 50)["ops"]["failed"] is None
    model = ifcopenshell.open(str(out))
    made = {e.id() for e in model} - {e.id() for e in ifcopenshell.open(str(base))}
    assert made and min(made) > top + 50, "nothing the change made takes an id the document had"


# -- Dataspatium's write tools in a change set (``ops``), before its changes --------------------------------------

OTHER_WALL = "3eT96F_cnDsOufCEsotwtp"  # YVT-B, #373
STOREY_RELATIONSHIP = "0PUNS2OuLwupG5o8M6iDor"  # the storey's IfcRelContainedInSpatialStructure, #257
LOCATION = f"{WALL}/ObjectPlacement.RelativePlacement.Location.Coordinates"
NEW_GTIN = {"tool": "set_properties", "ids": [WALL], "pset": "Reuse", "properties": {"GTIN": "4"}}
NEW_WALL = {"tool": "create_wall", "start": [0, 0], "end": [4, 0], "name": "New"}


def test_the_operations_come_first_and_a_change_they_made_counts_as_applied(tmp_path: Path) -> None:
    """The app sends the changes its operations make to existing instances beside them, for the merge: a change the
    operations made already counts as applied and is not made twice, one they did not make is applied as any, and
    one that says otherwise than the operations did is an issue."""
    import ifcopenshell

    ops = [
        NEW_GTIN,
        NEW_WALL,
        {"tool": "create_storeys_and_grid", "storeys": [{"name": "2. etasje", "elevation": 3}]},
        {"tool": "assign", "ids": [OTHER_WALL], "storey": "2. etasje"},
    ]
    made = [
        {
            "guid": WALL,
            "path": PATH_TO_GTIN,
            "attribute": "NominalValue",
            "op": "set",
            "old": {"type": "IfcLabel", "value": "3"},
            "new": {"type": "IfcLabel", "value": "4"},
        },
        {"guid": STOREY_RELATIONSHIP, "attribute": "RelatedElements", "op": "remove", "old": {"guid": OTHER_WALL}},
    ]
    rename = {"guid": OTHER_WALL, "attribute": "Name", "op": "set", "old": "YVT-B", "new": "YVT-B2"}
    other = {**made[0], "new": {"type": "IfcLabel", "value": "5"}}
    out = tmp_path / "out.ifc"
    summary = apply_all(MODEL, [*made, rename, other], out, ops=ops, proposer="anna")
    assert summary["applied"] == 3 and summary["count"] == 4
    assert summary["problems"] == [{"change": 3, "error": "NominalValue no longer holds the old value"}]
    assert summary["ops"]["applied"] == summary["ops"]["count"] == 4 and summary["ops"]["failed"] is None
    model = ifcopenshell.open(str(out))
    assert from_ifc(model.by_id(287).NominalValue) == {"type": "IfcLabel", "value": "4"}
    assert model.by_guid(OTHER_WALL).Name == "YVT-B2"
    assert OTHER_WALL not in [element.GlobalId for element in model.by_guid(STOREY_RELATIONSHIP).RelatedElements]
    assert model.by_guid(summary["ops"]["created"]["new-1"]).Name == "New"
    assert {WALL, OTHER_WALL, summary["ops"]["created"]["new-1"]} <= set(summary["ops"]["objects"])


def test_an_operation_that_fails_leaves_the_changes_unapplied(tmp_path: Path) -> None:
    import ifcopenshell

    rename = {"guid": OTHER_WALL, "attribute": "Name", "op": "set", "new": "YVT-B2"}
    nowhere = {**NEW_WALL, "storey": "nowhere"}
    out = tmp_path / "out.ifc"
    summary = apply_all(MODEL, [rename], out, ops=[NEW_GTIN, nowhere, NEW_WALL], keep_theirs=[f"{WALL}/.Name"])
    assert summary["ops"]["failed"] == {
        "op": 1,
        "tool": "create_wall",
        "error": "no storey named 'nowhere'; the storeys are 1. etasje",
    }
    assert summary["ops"]["applied"] == 1 and summary["applied"] == 0 and summary["problems"] == []
    assert ifcopenshell.open(str(out)).by_guid(OTHER_WALL).Name == "YVT-B"


def test_keep_theirs_gives_each_key_back_the_value_the_file_held(tmp_path: Path) -> None:
    """A key given up gets the latest version's value back after the operations and the changes, also where an
    operation put a new instance on its path, as a move gives the wall a new point; the rest of the operations
    stand."""
    import ifcopenshell

    before = ifcopenshell.open(str(MODEL)).by_guid(WALL).ObjectPlacement.RelativePlacement.Location.Coordinates
    ops = [{"tool": "transform_elements", "ids": [WALL], "dx": 1, "dy": 0, "dz": 0}, NEW_GTIN, NEW_WALL]
    rename = {"guid": OTHER_WALL, "attribute": "Name", "op": "set", "new": "ours"}
    out = tmp_path / "out.ifc"
    summary = apply_all(
        MODEL, [rename], out, ops=ops, keep_theirs=[LOCATION, "#287.NominalValue", f"{OTHER_WALL}/.Name"]
    )
    assert summary["problems"] == [] and summary["ops"]["failed"] is None
    model = ifcopenshell.open(str(out))
    moved = model.by_guid(WALL).ObjectPlacement.RelativePlacement.Location
    assert moved.Coordinates == before, "where the latest version had it, on the point the move made"
    assert from_ifc(model.by_id(287).NominalValue) == {"type": "IfcLabel", "value": "3"}
    assert model.by_guid(OTHER_WALL).Name == "YVT-B" and model.by_guid(summary["ops"]["created"]["new-1"])

    gone = apply_all(MODEL, [], out, ops=ops, keep_theirs=["#999999.Name", f"{WALL}/.Nothing", f"{WALL}.IsDefinedBy"])
    assert gone["problems"] == [
        {"keep": 0, "error": "no instance #999999"},
        {"keep": 1, "error": "IfcWallStandardCase has no attribute Nothing"},
        {"keep": 2, "error": "IsDefinedBy is an inverse attribute"},
    ]
    stale = {"guid": OTHER_WALL, "attribute": "Name", "op": "set", "old": "not the latest", "new": "ours"}
    kept = apply_all(MODEL, [stale], out, keep_theirs=[f"{OTHER_WALL}/.Name"])
    assert kept["problems"] == [] and kept["applied"] == 1, "a change on a key given up is left out, not failed"
    assert ifcopenshell.open(str(out)).by_guid(OTHER_WALL).Name == "YVT-B"
    deleted = apply_all(
        MODEL, [], out, ops=[{"tool": "delete_elements", "ids": [WALL], "confirm": True}], keep_theirs=[LOCATION]
    )
    assert deleted["problems"] == [{"keep": 0, "error": f"no instance with GlobalId {WALL}"}], "nothing to give back"


def test_the_worker_applies_the_operations_and_takes_the_proposer_as_an_argument(tmp_path: Path) -> None:
    import ifcopenshell

    changes = tmp_path / "changes.json"
    changes.write_text(json.dumps({"changes": [], "ops": [NEW_WALL], "ops_form": "dataspatium-tools/1"}), "utf-8")
    out = tmp_path / "out.ifc"
    run = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "dataregium.ifcgraph.apply", str(MODEL), str(changes), str(out), "--proposer=-anna"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stderr
    answer = json.loads(run.stdout)
    assert answer["count"] == 0 and answer["ops"]["applied"] == 1
    assert answer["ops"]["notes"] == [
        "IsExternal was left out on the walls of storey 1. etasje that the change set made or changed, and on their "
        "doors and windows: 8 wall ends stand open, so the app cannot tell outside from inside"
    ], "the new wall stands alone, so the topology tells no outside"
    model = ifcopenshell.open(str(out))
    wall = model.by_guid(answer["ops"]["created"]["new-1"])
    assert wall.OwnerHistory.OwningApplication.ApplicationIdentifier == "Dataregium", "this server's history"
    named = [person for person in model.by_type("IfcPerson") if person.Id == "-anna"]
    assert not named, "the proposer, also with a name like an option, is taken and kept out of the file (1.34.0)"
