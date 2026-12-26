# This file was generated with the assistance of an AI coding tool.
"""An AI writes nowhere that something is approved (ADR 0028): the words, as Dataspatium's own test has them, the
operations of the catalogue, the change sets over MCP, and an IfcApproval in the model."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from dataregium.mcp import approval_words as words
from dataregium.mcp import write_tools
from tests.conftest import FIXTURES_DIR

SAYS = [
    "Approved", "APPROVED", "Approved, not rejected", "ApprovedByClient", "Ap\u200bproved", "Godkänt",
    "Godkänd av beställaren", "Fastställd", "Genehmigt", "Freigegeben", "Unterzeichnet", "Signed", "Accepted",
    "Godkjent", "Godkendt", "Hyväksytty", "Samþykkt",
]  # fmt: skip
SAYS_NOT = [
    "Ej godkänd", "Ogodkänd", "NOT_APPROVED", "NotApproved", "Unapproved", "Not yet approved", "För godkännande",
    "Väntar på godkännande", "Submitted for approval", "Approval pending", "Nicht genehmigt", "Closed", "Open", "DRAFT",
    "Unsigned", "Designed", "EXISTING", "",
]  # fmt: skip


def test_the_words_are_dataspatiums() -> None:
    assert [text for text in SAYS if not words.approves(text)] == []
    assert [text for text in SAYS_NOT if words.approves(text)] == []


@pytest.mark.parametrize(
    ("name", "value", "said"),
    [
        ("ApprovalStatus", "Pending", False),
        ("ApprovedBy", "NN", True),
        ("Godkänd", True, True),
        ("Godkänd", "nej", False),
        ("Typgodkännande", "SC0123", False),
        ("Skede", "Godkänd", True),
        ("FireRating", "EI60", False),
        ("Status", {"type": "IfcLabel", "value": "Approved"}, True),
        ("Status", {"list": ["NEW", "Approved"]}, True),
        ("Status", {"value": "Approved", "unit": None}, True),
        ("Status", {"type": "IfcLabel", "value": "NEW"}, False),
        ("ApprovedBy", None, False),
    ],
)
def test_a_field_that_says_so(name: str, value: Any, said: bool) -> None:
    assert words.field(name, value, own=True) is said
    assert words.sets({"properties": [{"name": name, "value": value}]}) is said


def test_no_other_operation_of_the_catalogue_is_taken_for_an_approval() -> None:
    taken = {
        operation["name"]
        for operation in write_tools.CATALOGUE["operations"]
        for example in operation.get("examples") or []
        if words.sets(example["tool"])
    }
    assert taken <= {"set_approval"}, "an example of these would be refused"


def test_json_given_as_text_is_read_and_a_question_is_none() -> None:
    assert words.sets({"attributes": json.dumps({"Status": "Approved"})})
    assert not words.sets({"where": {"Status": "Approved"}, "description": "Status: Approved"})
    assert not words.sets({"attributes": "[" * 100_000})


# -- in the model -----------------------------------------------------------------------------------------------------

MODEL = FIXTURES_DIR / "three_walls_gtin.ifc"


def _with_an_approval(path: Path) -> tuple[int, int, str]:
    """The fixture in IFC4, where IfcApproval has a Status, with a wall under an approval that waits."""
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    import ifcopenshell.api.project
    import ifcopenshell.api.root
    import ifcopenshell.guid

    model = ifcopenshell.api.project.create_file(version="IFC4")
    ifcopenshell.api.root.create_entity(model, ifc_class="IfcProject", name="P")
    walls = [ifcopenshell.api.root.create_entity(model, ifc_class="IfcWall", name=name) for name in ("A", "B")]
    approval = model.create_entity("IfcApproval", Name="Release", Status="Requested")
    model.create_entity(
        "IfcRelAssociatesApproval",
        GlobalId=ifcopenshell.guid.new(),
        RelatedObjects=walls,
        RelatingApproval=approval,
    )
    model.write(str(path))
    return approval.id(), walls[0].id(), walls[0].GlobalId


def test_an_edit_that_makes_or_changes_an_approval_is_not_written(tmp_path: Path) -> None:
    pytest.importorskip("ifcmcp", reason="IfcMCP is not installed")
    copy = tmp_path / "copy.ifc"
    approval, wall, _ = _with_an_approval(copy)
    from dataregium.ifcgraph import mcp_worker

    before = copy.read_bytes()

    def edit(function: str, params: dict[str, Any], held: Any = None) -> None:
        call = {"function_path": function, "params": params}
        mcp_worker.run(copy, "ifc_edit", call, write=True, max_step_id=0, proposer="anna", held=held)

    held = mcp_worker.Held(copy)
    for kept in (None, held):
        with pytest.raises(mcp_worker.Refused, match="only a person approves"):
            edit("attribute.edit_attributes", {"product": approval, "attributes": {"Description": "Ready"}}, kept)
        assert copy.read_bytes() == before
    assert held.model is None and not held.unwritten, "opened again from the file"
    edit("attribute.edit_attributes", {"product": wall, "attributes": {"Name": "C"}})
    edit("root.remove_product", {"product": wall})
    assert copy.read_bytes() != before, "an element under the approval goes as before"


def test_a_change_set_of_an_ai_that_changes_an_approval_has_a_problem(tmp_path: Path) -> None:
    base, out = tmp_path / "base.ifc", tmp_path / "out.ifc"
    approval, _, guid = _with_an_approval(base)
    import ifcopenshell

    from dataregium.ifcgraph import apply
    from dataregium.ifcgraph.service import _problem_issue

    change = {"step_id": approval, "op": "set", "attribute": "Description", "old": None, "new": "Ready"}
    summary = apply.apply_all(base, [change], out, by_ai=True)
    assert [_problem_issue(problem)["message"] for problem in summary["problems"]] == [
        "only a person approves: the change set makes or changes an approval (IfcApproval)"
    ]
    assert apply.apply_all(base, [change], out)["problems"] == [], "a person's own change set"
    name = {"guid": guid, "op": "set", "attribute": "Name", "old": "A", "new": "C"}
    assert apply.apply_all(base, [name], out, by_ai=True)["problems"] == []
    gone = apply.apply_all(base, [], out, ops=[{"tool": "delete_elements", "ids": [guid], "confirm": True}], by_ai=True)
    assert gone["ops"]["failed"] is None and gone["problems"] == [], "an element under it is deleted as before"
    walls = [wall.GlobalId for wall in ifcopenshell.open(str(base)).by_type("IfcWall")]
    every = apply.apply_all(base, [], out, ops=[{"tool": "delete_elements", "ids": walls, "confirm": True}], by_ai=True)
    assert every["problems"] == [] and not ifcopenshell.open(str(out)).by_type("IfcApproval"), "it goes with its last"
    from dataregium.ifcgraph.approvals import approvals, written

    model = ifcopenshell.open(str(base))
    standing = approvals(model)
    model.remove(model.by_type("IfcRelAssociatesApproval")[0])
    assert not written(standing, model), "what is under it may leave it"
    model.remove(model.by_id(approval))
    assert written(standing, model), "an approval of what is left is not taken away"


def test_the_worker_knows_an_ais_change_set_by_its_provenance(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    from dataregium.ifcgraph import apply

    seen = []
    monkeypatch.setattr(apply, "keep_stdout_for_the_answer", lambda: None)
    monkeypatch.setattr(apply, "apply_all", lambda *_a, **options: seen.append(options["by_ai"]) or {})
    for provenance in ({"tool_call": "mcp:create_wall"}, {"tool_call": "app"}, {}, None):
        changes = tmp_path / "changes.json"
        changes.write_text(json.dumps({"changes": [], "provenance": provenance}), encoding="utf-8")
        shutil.copyfile(MODEL, tmp_path / "base.ifc")
        assert apply.main([str(tmp_path / "base.ifc"), str(changes), str(tmp_path / "out.ifc")]) == 0
    capsys.readouterr()
    assert seen == [True, False, False, False]
