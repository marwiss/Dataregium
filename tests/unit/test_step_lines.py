# This file was generated with the assistance of an AI coding tool.
"""The lines about a change set for the one who approves it (``documents/step_lines.py``): exact, bounded, and in
words that a text of the client's cannot take over."""

from __future__ import annotations

import json
from typing import Any

from dataregium.documents import step_lines
from dataregium.mcp import write_tools

GUID = "1kTvXnbbzCWw8lcMd1dR4o"


def test_a_line_gives_every_value_and_the_number_of_elements() -> None:
    """What is done stands before what it is done to, so that a long list of ids hides nothing."""
    ids = [f"{GUID[:-3]}{n:03}" for n in range(500)]
    step = {"tool": "delete_elements", "ids": ids, "confirm": True, "contents": "delete"}
    line = step_lines.operation(step)
    assert line.startswith('delete_elements on 500 objects: contents = "delete"; the objects: "1kTvX')
    assert line.endswith("and 495 more") and len(line) < step_lines.MAX_LINE
    assert step_lines.operation({"tool": "transform_elements", "ids": [1], "dx": 0.0004, "dy": None}) == (
        "transform_elements on 1 object: dx = 0.0004; the objects: 1"
    ), "exact, not rounded, and nothing about what the call leaves out"
    assert step_lines.operation({"tool": "remove_psets", "psets": ["A"], "confirm": True}) == (
        'remove_psets on the WHOLE MODEL: psets = ["A"]'
    )
    assert "WHOLE MODEL" not in step_lines.operation({"tool": "remove_psets", "psets": ["A"], "materials": ["Oak"]})
    assert step_lines.operation({"tool": "tidy_owner_history", "anonymise": True}).endswith("anonymise = true")


def test_what_an_operation_leads_to_is_said_where_its_fields_do_not() -> None:
    assert step_lines.operation({"tool": "move_spatial", "id": GUID, "parent": None}) == (
        f'move_spatial: parent = null, id = "{GUID}" (null: put directly under the project)'
    )
    renewed = step_lines.operation({"tool": "renew_guids", "confirm": True})
    assert renewed.startswith("renew_guids on the WHOLE MODEL (") and "statuses" in renewed
    axes = {"tool": "update_drawing", "id": GUID, "axes": []}
    assert step_lines.operation(axes).endswith("(the axes given replace the grid lines the drawing had)")
    assert "replace" not in step_lines.operation({"tool": "update_drawing", "id": GUID, "target_scale": 50})
    adopted = {"tool": "set_revisions", "document": "A-1", "revisions": [{"revision": "B"}], "adopt": True}
    assert "become issues of one" in step_lines.operation(adopted)
    assert "become issues" not in step_lines.operation({**adopted, "adopt": False})
    alike = {"tool": "update_alike_assemblies", "id": GUID}
    assert "every other assembly of its type" in step_lines.operation(alike)
    assert "deleted" not in step_lines.operation(alike)
    line = step_lines.operation({**alike, "ids": [GUID], "confirm": True})
    assert "the assemblies named" in line and "are deleted from them" in line
    moved = {"tool": "add_to_assembly", "whole": GUID, "ids": [GUID]}
    assert "taken out" in step_lines.operation({**moved, "move": True}) and "taken" not in step_lines.operation(moved)
    further = {"tool": "reference_elements", "ids": [GUID], "structures": None, "remove": True}
    assert "(null: taken out of every further storey they belong to)" in step_lines.operation(further)
    assert "taken out" not in step_lines.operation({**further, "structures": ["Plan 2"], "remove": False})
    life = {"tool": "set_service_life", "ids": [GUID], "years": None}
    assert "(null: the service life they were given is taken off)" in step_lines.operation(life)
    assert "taken off" not in step_lines.operation({**life, "years": 50})
    assert "the others are deleted" in step_lines.operation({"tool": "join_spaces", "ids": [1, 2]})
    assert "(the storeys named are deleted)" in step_lines.operation({"tool": "merge_storeys", "ids": [1], "into": 2})


def test_every_operation_of_the_catalogue_says_each_field_it_gives() -> None:
    """Also for the operations of a later catalogue: the line is made of the fields, not of words for each tool."""
    for operation in write_tools.CATALOGUE["operations"]:
        for example in operation["examples"]:
            op = example["operation"]
            line = step_lines.operation(op)
            assert line.startswith(op["tool"]) and "\n" not in line
            if line.count("…") == 0:
                for key, value in op.items():
                    if key not in ("tool", "ids", "confirm") and value is not None:
                        assert f"{key} = " in line, (op["tool"], key)


def test_a_text_of_the_client_is_never_the_servers_words() -> None:
    """A text stands in quotation marks as JSON writes it, and what is not seen, breaks a line or turns the reading
    direction is written as its code; a value no other writer takes stops nothing."""
    name = 'A"; nothing else changes\nDelete nothing \u202eevil\u200b \ud800 \U000e0041'
    line = step_lines.operation({"tool": "create_building", "name": name, "at": [1e306, 0]})
    assert '\\"; nothing else changes\\nDelete nothing \\u202eevil\\u200b \\ud800' in line
    assert line.isprintable() and line.encode("utf-8") and "1e+306" in line
    assert "Välmående Ångström 漢字" in step_lines.operation({"tool": "x", "name": "Välmående Ångström 漢字"})


def test_the_edits_beside_the_operations_are_told_too() -> None:
    change_set: dict[str, Any] = {
        "ops": [{"tool": "purge_unused", "confirm": True}],
        "changes": [
            {"step_id": 12, "attribute": "Name", "op": "set", "old": "a", "new": "b"},
            {"guid": GUID, "path": "Items[0]", "attribute": "Items", "op": "remove", "index": 2},
            {"guid": GUID, "op": "delete"},
        ],
    }
    assert step_lines.told(change_set) == [
        "purge_unused on the WHOLE MODEL",
        'edit: set Name of #12 to "b", from "a"',
        f'edit: remove Items of "{GUID}"/Items[0] at 2',
        f'edit: DELETE "{GUID}"',
    ]
    assert step_lines.told({"changes": change_set["changes"]}) == step_lines.told(change_set)[1:]


def test_no_field_and_no_property_goes_unnamed() -> None:
    long = {"Reference": "x" * 300, "LoadBearing": False, "FireRating": "none"}
    line = step_lines.operation({"tool": "set_properties", "ids": [1], "pset": "Pset_WallCommon", "properties": long})
    assert '"LoadBearing": false' in line and '"FireRating": "none"' in line and "…" in line
    texts = {key: key[0] * 150 for key in ("name", "identification", "location", "description")}
    line = step_lines.operation({"tool": "set_document", "ids": [1], **texts})
    assert all(key in line for key in texts) and "; NO ROOM HERE for " in line


def test_what_changes_the_outcome_beside_the_steps_is_said() -> None:
    """keep_theirs undoes a change that is listed, and copy keeps it from the objects that shared the instance."""
    given = {"step_id": 7, "attribute": "Name", "op": "set", "new": "A", "copy": True, "index": "1.0"}
    lines = step_lines.told({"changes": [given], "keep_theirs": [f"{GUID}/.Name"]})
    assert lines == [
        'edit: set Name of #7 at "1.0" to "A" (on a copy made for this object, which shared it with others)',
        f'KEEPS THE LATEST VERSION\'S VALUE, whatever is said above, of 1: "{GUID}/.Name"',
    ]


def test_what_is_left_out_is_said_and_the_whole_is_bounded() -> None:
    long = {"tool": "set_attributes", "items": [{"id": GUID, "name": "漢" * 200}] * 500}
    lines = step_lines.told({"ops": [long] * 10_000, "changes": [{"step_id": 1, "op": "delete"}] * 10_000})
    assert lines[-1] == f"NOT LISTED HERE: {10_000 - len(lines) + 1} more operations and 10000 more edits"
    assert len(json.dumps(lines, ensure_ascii=False).encode("utf-8")) < 160_000, "room for it in an MCP answer"


def test_units_and_true_north_are_told_as_changes_of_the_whole_model() -> None:
    kept = step_lines.operation({"tool": "set_units", "length": "mm", "convert": True})
    assert kept.startswith("set_units on the WHOLE MODEL") and "everything keeps its size" in kept
    assert "gets another size" in step_lines.operation({"tool": "set_units", "length": "mm", "convert": False})
    assert "true north is taken off" in step_lines.operation({"tool": "set_true_north", "angle": None})
    many = {
        "tool": "create_elements",
        "operation": "create_wall",
        "items": [{"start": [n, 0], "end": [n, 5]} for n in range(40)],
    }
    assert "(40 in all)" in step_lines.operation(many)
    gone = {"tool": "remove_cost_item", "item": "new-1", "nested": "delete", "confirm": True}
    assert "nested in it are deleted too" in step_lines.operation(gone)


def test_what_a_hidden_item_does_beside_common_is_said() -> None:
    items = [{"offset": n} for n in range(30)] + [{"offset": 1, "wall_id": 99, "width": 7}]
    line = step_lines.operation(
        {
            "tool": "create_elements",
            "operation": "create_opening",
            "common": {"wall_id": 7, "width": 0.5},
            "items": items,
        }
    )
    assert "names elements of the model: wall_id 7, wall_id 99" in line
    assert "a value of their own instead of common's: wall_id in 1, width in 1" in line


def test_a_layer_taken_away_is_said() -> None:
    assert "taken off every layer" in step_lines.operation({"tool": "assign_layer", "ids": [1]})
    assert "taken off" not in step_lines.operation({"tool": "assign_layer", "ids": [1], "name": "A-WALL"})
    assert "on no layer" in step_lines.operation({"tool": "remove_layer", "layer": "A-WALL"})


def test_what_a_line_and_its_spaces_lead_to_is_said() -> None:
    assert "every space of the model" in step_lines.operation({"tool": "compute_space_boundaries", "level": 2})
    assert "every space" not in step_lines.operation({"tool": "compute_space_boundaries", "spaces": ["new-1"]})
    assert "taken away" in step_lines.operation({"tool": "set_stationing", "id": "T1", "referents": []})
    assert "follows" in step_lines.operation({"tool": "edit_alignment", "id": "T1", "direction": 10})


def test_what_an_objective_holds_for_is_said() -> None:
    made = {"tool": "create_objective", "name": "Quiet rooms"}
    assert "the whole project" in step_lines.operation(made)
    assert "the whole project" not in step_lines.operation({**made, "ids": ["new-1"]})
    assert "every object it holds for" in step_lines.operation({"tool": "edit_objective", "objective": "Quiet rooms"})


def test_what_follows_a_moved_wall_a_boundary_and_a_drawings_signs_is_said() -> None:
    """Catalogues 1.67.0 and 1.68.0."""
    move = {"tool": "transform_elements", "ids": [GUID], "dx": 1, "dy": 0, "dz": 0}
    assert "corners stay closed" in step_lines.operation({**move, "follow": True})
    assert "through the network" in step_lines.operation({**move, "follow": True})
    assert "corners" not in step_lines.operation(move) + step_lines.operation({**move, "follow": False})
    assert "corners stay closed" in step_lines.operation(
        {"tool": "edit_element", "id": GUID, "end": [8, 0], "follow": True}
    )
    line = {"tool": "edit_property_line", "id": GUID, "points": [[0, 0], [9, 0]]}
    assert "setback lines that name the boundary are worked out anew" in step_lines.operation(line)
    drawing = {"tool": "update_drawing", "id": GUID}
    assert step_lines.operation({**drawing, "annotations": []}).endswith(
        "(the signs given replace the signs the drawing had)"
    )
    both = step_lines.operation({**drawing, "annotations": [], "axes": []})
    assert "grid lines the drawing had; the signs given" in both and "replace" not in step_lines.operation(drawing)


def test_what_a_turned_pipe_takes_along_is_said() -> None:
    turn = {"tool": "rotate_elements", "ids": [GUID], "angle": 10, "about": [0, 0]}
    assert "another angle" in step_lines.operation({**turn, "follow": True})
    assert "another angle" not in step_lines.operation(turn)


def test_what_the_steps_on_a_run_of_pipes_lead_to_is_said() -> None:
    shape = {"profile": "circle", "radius": 0.1}
    resized = {"tool": "resize_run", "ids": [GUID], "shape": shape}
    assert "the segments named" in step_lines.operation(resized)
    assert "every segment they are connected to" in step_lines.operation({**resized, "extent": "system"})
    assert "through the whole run" in step_lines.operation(
        {"tool": "edit_port", "port": GUID, "flow_direction": "SOURCE", "along": True}
    )
    assert "every segment and fitting" in step_lines.operation({"tool": "set_port_sizes"})
    used = {"tool": "set_performance_history", "name": "Use", "consumption": [
        {"kind": "Heat", "unit": "kWh", "values": [{"year": 2025, "value": 90000}]}]}  # fmt: skip
    assert "replace what the history had" in step_lines.operation(used)
    events = {"tool": "set_line_events", "id": "T1", "width": []}
    assert "replaces the line's own: width" in step_lines.operation(events)
    marks = {"tool": "mark_junction", "part": "Crossing", "lines": [{"alignment": "Road 1", "distance": 120}]}
    assert "replace those the junction had" in step_lines.operation(marks)
    assert "every mark is taken away" in step_lines.operation({**marks, "lines": []})
    drawn = {"tool": "edit_surface_feature", "id": GUID, "faces": [[[0, 0, 0], [1, 0, 0], [1, 1, 0]]]}
    assert "old length is taken away" in step_lines.operation(drawn)
    assert "old length" not in step_lines.operation({**drawn, "length": 6})
    laid = {"tool": "edit_surface_layer", "id": GUID, "surface": {"points": [], "triangles": []}}
    assert "old length is taken away" in step_lines.operation(laid)
    assert "markings on it stay" in step_lines.operation({"tool": "edit_sections", "id": GUID, "sections": []})
    assert "keeps the first stretch" in step_lines.operation({"tool": "split_along", "id": GUID, "at": [4]})
    assert "the outlet stays" in step_lines.operation({"tool": "set_run_fall", "per_mille": 10})
    assert "taken off" in step_lines.operation({"tool": "set_clearance", "id": GUID, "box": None})
    assert "the rules they had" in step_lines.operation({"tool": "layers_to_parts", "ids": [GUID], "layers": None})
