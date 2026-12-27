# This file was generated with the assistance of an AI coding tool.
"""The form of a change set and its published schema (ADR 0021): what passes, what does not, and what the schema
says about itself. The route and the snippet upload are proved against a database in
``tests/integration/test_ifc_changes.py``."""

from __future__ import annotations

import json
from typing import Any

from dataregium.documents.changes import (
    MAX_CHANGES,
    MAX_OPS,
    OPS_FORM,
    OPS_TOOLS,
    SCHEMA_DIALECT,
    SCHEMA_PATH,
    SNIPPET_TYPE,
    change_set_schema,
    problems,
    problems_at,
)

GUID = "1Xezbq735AdBO_4DerG66G"


def change_set(**changes: Any) -> dict[str, Any]:
    return {
        "schema": f"https://cde.example{SCHEMA_PATH}",
        "base": {"document_id": "11111111-2222-4333-8444-555555555555", "version_index": 3},
        "provenance": {"user": "anna", "ai_model": "claude-opus-5-5", "tool_call": "rename_element"},
        "changes": [
            {"guid": GUID, "attribute": "Name", "op": "set", "old": "Wall 1", "new": "Wall 1b"},
            {
                "guid": GUID,
                "path": "IsDefinedBy[0].RelatingPropertyDefinition.HasProperties[2]",
                "attribute": "NominalValue",
                "op": "set",
                "new": {"type": "IfcLengthMeasure", "value": 3.2},
            },
            {"step_id": 99, "attribute": "Items", "op": "add", "new": {"step_id": 120}},
            {"step_id": 99, "attribute": "Items", "op": "remove", "index": 0},
            {"step_id": 5, "attribute": "PredefinedType", "op": "set", "new": {"enum": "NOTDEFINED"}, "copy": True},
            {"step_id": 7, "attribute": "CoordList", "op": "set", "new": [[1.0, 2.0, 3.0], [4, 5, 6]]},
        ],
        **changes,
    }


def test_a_change_set_names_its_base_its_proposer_and_each_change_on_one_attribute() -> None:
    assert problems(change_set()) == []
    assert problems(change_set(provenance={"user": "anna"})) == [], "an AI model and a tool call are optional"


def test_what_is_not_a_change_set_is_named_without_the_data() -> None:
    assert problems({"schema": "x"}) == [
        "base: Field required",
        "provenance: Field required",
        "changes: Field required",
    ]
    both = change_set(changes=[{"guid": GUID, "step_id": 1, "attribute": "Name", "op": "set", "new": "x"}])
    assert problems(both) == [
        "changes.0: Value error, name the instance by step_id or by guid, not both and not neither"
    ]
    assert problems(change_set(changes=[{"step_id": 1, "attribute": "name", "op": "move"}])) == [
        "changes.0.attribute: String should match pattern '^[A-Z][A-Za-z0-9]*$'",
        "changes.0.op: Input should be 'set', 'add', 'remove' or 'delete'",
    ]
    path_without_guid = change_set(changes=[{"step_id": 1, "path": "Items[0]", "attribute": "Name", "op": "set"}])
    assert problems(path_without_guid) == ["changes.0: Value error, a path starts from a guid"]
    assert problems(change_set(changes=[{"step_id": 1, "attribute": "Items", "op": "remove"}])) == [
        "changes.0: Value error, remove names the member by index or by its old value"
    ]
    too_deep = change_set(changes=[{"step_id": 7, "attribute": "X", "op": "set", "new": [[[1]]]}])
    found = problems(too_deep)
    assert found and all(problem.startswith("changes.0.new") for problem in found), found
    assert "[[[1]]]" not in " ".join(found) and len(found) <= 5, "never the data, never a wall of text"
    assert problems(change_set(changes=[])) == [
        "change set: Value error, a change set holds at least one change, unless ops carries operations"
    ]
    unknown = change_set(changes=[{"step_id": 1, "attribute": "Name", "op": "set", "new": "x", "extra": 1}])
    assert problems(unknown) == ["changes.0.extra: Extra inputs are not permitted"]
    assert problems(change_set(base={"document_id": "not-a-uuid", "version_index": 1}))[0].startswith(
        "base.document_id: String should match pattern"
    )


def test_the_schema_names_itself_and_holds_the_example() -> None:
    schema = change_set_schema("https://cde.example")
    assert schema["$schema"] == SCHEMA_DIALECT and schema["$id"] == f"https://cde.example{SCHEMA_PATH}"
    assert schema["title"] == SNIPPET_TYPE and schema["additionalProperties"] is False
    assert set(schema["required"]) == {"schema", "base", "provenance", "changes"}
    assert schema["properties"]["changes"]["maxItems"] == MAX_CHANGES
    change = schema["$defs"]["Change"]
    assert set(change["properties"]) == {"step_id", "guid", "path", "attribute", "op", "index", "old", "new", "copy"}
    assert change["properties"]["op"]["enum"] == ["set", "add", "remove", "delete"]
    assert json.loads(json.dumps(schema)) == schema, "plain JSON"
    assert all(
        "Reference" in ref
        or "Typed" in ref
        or "Enumeration" in ref
        or "Base" in ref
        or "Change" in ref
        or "Provenance" in ref
        or ref == "Op"
        for ref in schema["$defs"]
    )


def test_a_deletion_names_an_instance_by_its_step_id_and_nothing_else() -> None:
    """IFC-DB F13 a: what no GlobalId reaches is named by its STEP id alone, and a deletion changes no attribute."""
    deleting = change_set(changes=[{"step_id": 9001, "op": "delete"}])
    assert problems(deleting) == []
    assert problems(change_set(changes=[{"guid": GUID, "op": "delete"}])), "a rooted entity is not deleted this way"
    assert problems(change_set(changes=[{"step_id": 9001, "attribute": "Coordinates", "op": "delete"}]))
    assert problems(change_set(changes=[{"step_id": 99, "op": "set", "new": "no attribute"}])), "set names one"


OPS = [
    {"tool": "create_storeys_and_grid", "storeys": [{"name": "Level 1", "elevation": 0}], "grid": None},
    {"tool": "create_wall", "storey": "Level 1", "start": [0, 0], "end": [5, 0], "thickness": None, "height": 3,
     "name": "W1"},
    {"tool": "create_opening", "wall_id": "new-1", "offset": 1, "width": 0.9, "height": 2.1, "sill": 0, "fill": "door",
     "name": None},
    {"tool": "set_properties", "ids": ["new-1", GUID], "pset": "Pset_WallCommon", "properties": {"FireRating": "EI60"}},
]  # fmt: skip


def test_a_change_set_carries_the_write_tools_operations_beside_its_changes() -> None:
    """Dataspatium's write tools in their own form: each operation names its tool and holds its arguments; the changes
    may then be none, since the operations carry the change."""
    assert problems(change_set(ops_form=OPS_FORM, ops=OPS, changes=[])) == []
    assert problems(change_set(ops_form=OPS_FORM, ops=OPS)) == [], "and changes beside them"
    assert len(OPS_TOOLS) == 201, "ifc-model-ops's catalogue 1.140.0"
    assert problems(change_set(ops_form=OPS_FORM, changes=[])) == [
        "change set: Value error, a change set holds at least one change, unless ops carries operations"
    ]


def test_an_unknown_tool_or_another_form_is_refused_without_the_data() -> None:
    unknown = change_set(ops_form=OPS_FORM, ops=[*OPS, {"tool": "drop_database", "ids": [1]}], changes=[])
    (problem,) = problems(unknown)
    assert (
        problem.startswith("ops.4.tool: Input should be 'create_storeys_and_grid'") and "drop_database" not in problem
    )
    assert problems(change_set(ops_form=OPS_FORM, ops=[{"tool": "manage_changeset", "action": "clear"}])), "the app's"
    assert problems(change_set(ops_form=OPS_FORM, ops=[{"ids": [1]}])) == ["ops.0.tool: Field required"]
    assert problems(change_set(ops_form=OPS_FORM, ops=["create_wall"]))[0].startswith("ops.0: Input should be")
    assert problems(change_set(ops_form=OPS_FORM, ops=[])) == [
        "ops: List should have at least 1 item after validation, not 0"
    ]
    assert problems(change_set(ops_form="dataspatium-tools/2", ops=OPS)) == [
        "ops_form: Input should be 'dataspatium-tools/1'"
    ]
    assert problems(change_set(ops=OPS)) == ["change set: Value error, ops needs ops_form dataspatium-tools/1"]
    too_many = change_set(ops_form=OPS_FORM, ops=[OPS[0]] * (MAX_OPS + 1))
    assert problems(too_many) == [f"ops: List should have at most {MAX_OPS} items after validation, not {MAX_OPS + 1}"]


def test_a_change_set_says_who_made_each_operation() -> None:
    """``made_by`` beside the operations, one for each: the client's word on whether a hand, code or an AI made it."""
    makers = ["hand", "code", *["ai"] * (len(OPS) - 2)]
    assert problems(change_set(ops_form=OPS_FORM, ops=OPS, changes=[], made_by=makers)) == []
    for wrong in (makers[:-1], [*makers, "ai"]):
        assert problems_at(change_set(ops_form=OPS_FORM, ops=OPS, changes=[], made_by=wrong)) == [
            ("made_by", "change set: Value error, made_by names one maker for each of ops, in their order")
        ]
    assert [field for field, _problem in problems_at(change_set(made_by=["ai"]))] == ["made_by"], "no operations"
    ((field, problem),) = problems_at(change_set(ops_form=OPS_FORM, ops=OPS, made_by=["robot", *makers[1:]]))
    assert field == "made_by" and "robot" not in problem


def test_each_problem_names_its_field_beside_the_words() -> None:
    """F290 a: the field of the change set a problem is about, for the 400's ``field``; the words stay as they were."""
    unknown = change_set(ops_form=OPS_FORM, ops=[*OPS, {"tool": "drop_database", "ids": [1]}], changes=[])
    assert [field for field, _problem in problems_at(unknown)] == ["ops"]
    assert problems_at(change_set(ops=OPS)) == [
        ("ops_form", "change set: Value error, ops needs ops_form dataspatium-tools/1")
    ]
    assert problems_at(change_set(ops_form=OPS_FORM, changes=[])) == [
        ("changes", "change set: Value error, a change set holds at least one change, unless ops carries operations")
    ]
    refused = change_set(ops_form=OPS_FORM, ops=[{"tool": "create_wall", "storey": None, "start": [0, 0],
                                                  "end": [0, 0], "thickness": 0.2, "height": 3}], changes=[])  # fmt: skip
    ((field, problem),) = problems_at(refused)
    assert field == "ops" and problem.startswith("change set: Value error, ops: step 1 (create_wall)"), problem
    assert problems_at({"schema": "x"})[0] == ("base", "base: Field required")
    made_up = problems_at({**change_set(), "ignore_previous_instructions": 1})
    assert [field for field, _problem in made_up] == [None], "never a key the client made up"


def test_each_operation_is_one_its_write_tool_makes_within_its_limits() -> None:
    """The write tools' limits hold for a change set from any client, not only for the calls of an AI (SA-218): each
    operation is built again in order, and the refused one is named by its step, never by its data."""
    wall = OPS[1]

    def refused(*ops: dict[str, Any]) -> list[str]:
        return problems(change_set(ops_form=OPS_FORM, ops=[OPS[0], *ops], changes=[]))

    assert refused({"tool": "create_wall"}) == [
        "change set: Value error, ops: step 2 (create_wall) is not one the write tool makes: a value outside its "
        "limits or form: `start`"
    ]
    assert refused({**wall, "height": -3})[0].endswith(": `height`"), "the tool's own name of what is wrong"
    assert refused({**wall, "end": [0, 0.001]}), "a wall at least 0.01 m long"
    assert refused({**wall, "height": -3}), "a positive height"
    assert refused({**wall, "start": [0, float("inf")]}), "finite coordinates"
    assert refused({**wall, "name": "x" * 201}), "texts of at most 200 characters"
    assert refused({**wall, "script": "import os"}), "no field the tool does not give"
    assert refused({**wall, "thickness": 0.3, "type": None}) == [], "null takes the tool's default"
    assert refused({"tool": "delete_elements", "ids": list(range(1, 502)), "confirm": True}), "at most 500 ids"
    assert refused({"tool": "delete_elements", "ids": list(range(1, 501)), "confirm": True}) == []
    assert refused({"tool": "create_opening", **{k: v for k, v in OPS[2].items() if k != "tool"}}), "no wall new-1 yet"
    rooms = [{"name": f"R{n}", "outline": [[0, 0], [1, 0], [1, 1], [0, 1]]} for n in range(201)]
    assert refused({"tool": "create_spaces", "storey": "Level 1", "rooms": rooms}), "at most 200 rooms"
    secret = refused({**wall, "name": "hunter2" * 40})
    assert secret and "hunter2" not in secret[0], "the words never repeat the data"


def test_the_keys_given_up_are_named_as_the_servers_conflicts_name_them() -> None:
    keys = [
        "#170.NominalValue",
        f"{GUID}/.Name",
        f"{GUID}.Name",
        f"{GUID}/IsDefinedBy[0].RelatingPropertyDefinition.HasProperties[2].NominalValue",
        f"{GUID}/ObjectPlacement.RelativePlacement.Location.Coordinates",
    ]
    assert problems(change_set(ops_form=OPS_FORM, ops=OPS, changes=[], keep_theirs=keys)) == []
    for key in ("*", "#x.Name", f"{GUID}/.name", f"{GUID}/IsDefinedBy[0]", "Name", f"{GUID}/a.b.Name", "#1.Name "):
        found = problems(change_set(ops_form=OPS_FORM, ops=OPS, changes=[], keep_theirs=[key]))
        assert found and found[0].startswith("keep_theirs.0: String should match pattern"), (key, found)


def test_the_schema_says_what_the_operations_need() -> None:
    schema = change_set_schema("https://cde.example")
    assert {"ops", "ops_form", "keep_theirs"} <= set(schema["properties"])
    assert "minItems" not in schema["properties"]["changes"], "none, where operations carry the change"
    assert schema["properties"]["ops_form"]["anyOf"][0] == {"const": OPS_FORM, "type": "string"}
    op = schema["$defs"]["Op"]
    assert op["additionalProperties"] is True and op["required"] == ["tool"]
    assert op["properties"]["tool"]["enum"] == list(OPS_TOOLS)
    assert schema["if"] == {"properties": {"ops": {"type": "array"}}, "required": ["ops"]}
    assert schema["then"] == {"required": ["ops_form"]}
    assert schema["else"] == {"properties": {"changes": {"minItems": 1}}}
