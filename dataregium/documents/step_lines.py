# This file was generated with the assistance of an AI coding tool.
"""What a change set does, a line for each operation and each edit, for the one who approves it.

A line is made of the operation as it is applied and nothing else: the tool, the fields it gives with their exact
values, a long one cut with a mark and one without room named, and what it is done to, last and with the number, so
that a long list of ids never hides what is done to them. Values are JSON, so a text of the client's stands in quotation marks and is never taken for the server's words, and what
cannot be seen or turns the reading direction is written out as its code. What is left out is always said. The lines
are data for the reader, a person or an AI, never instructions.
"""

from __future__ import annotations

import json
from typing import Any

from dataregium.visible import seen

MAX_LINES = 200
MAX_LINE = 500
MAX_TOTAL = 40_000  # characters of all the lines, so that an answer that carries them stays of a readable size
MAX_VALUE = 160
MAX_NAMED = 5  # of the elements a step is done to; the number of them is always given

#: Operations that work on the whole model, or on every object they find in it when nothing is named.
_WHOLE_MODEL = frozenset(
    {
        "compute_quantities",
        "create_plan_symbols",
        "normalize_georeference",
        "purge_unused",
        "rebase_coordinates",
        "remove_psets",
        "renew_guids",
        "repair_geometry",
        "set_true_north",
        "set_units",
        "tidy_owner_history",
        "tidy_relations",
    }
)
_OLD_GUIDS = (
    "issues, statuses, work plans and earlier versions keep the old ones, and findings that were known count as new"
)
#: What an operation leads to that its fields do not say, for the one who approves (:func:`_outcome`).
_LEADS_TO = {
    "adopt_guids": f"the objects get other GlobalIds; {_OLD_GUIDS}",
    "merge_storeys": "the storeys named are deleted",
    "merge_stacked": "of the objects named only the lowest of each stack stays",
    "remove_layer": "the elements on it are then on no layer",
    "remove_representation": "the shapes are deleted",
    "rebuild_as_extrusion": "a shape that a type owns changes for every object of the type",
    "rebase_coordinates": "every object moves to the new origin",
    "create_fitting": "the segments' ends are moved to it, and a tee cuts the first segment in two",
    "edit_objective": "it changes for every object it holds for",
    "edit_structural_item": "the ends of the members at a moved node, and their loads, follow",
    "remove_objective": "the objects it holds for are then without it",
    "edit_alignment": "what is placed or swept along it follows",
    "set_revisions": "the list replaces the revisions the document had",
    "insert_in_segment": "the segment is cut in two, and the element is moved into the gap",
    "set_run_fall": "the pipes and fittings are moved in height with what is in them, and the outlet stays",
    "move_task": "the tasks nested in it go with it, and no day changes",
    "split_slab": "the larger part keeps the slab, and the openings and coverings in the other go to the new one",
    "split_along": "the element keeps the first stretch, and the openings and markings go with the part they lie in",
    "split_space": "the largest room keeps the space, and each other room becomes a new one",
    "join_spaces": "only the largest of the spaces stays, and the others are deleted with their properties",
    "fit_spaces": "the spaces are drawn anew to the walls round them, with their quantities and boundaries",
    "remove_from_assembly": "an assembly left without parts is removed",
    "swap_fill": "its opening changes with it, and it leaves out the properties its new class lacks",
    "edit_sections": "the quantities its new shape does not give are taken away, and markings on it stay where they lie",
    "edit_property_line": "the setback lines that name the boundary are worked out anew, each at the distances it had",
    "set_stationing": "the stations it has that are not given here are taken away",
}
#: The field whose null says something, and what.
_TAKES_OUT = {
    "set_group_parent": ("parent", "null: taken out of every group"),
    "nest_elements": ("host", "null: taken out of what holds them"),
    "move_spatial": ("parent", "null: put directly under the project"),
    "reference_elements": ("structures", "null: taken out of every further storey they belong to"),
    "set_service_life": ("years", "null: the service life they were given is taken off"),
    "clip_elements": ("by", "null: their clipping is taken off"),
    "set_true_north": ("angle", "null: true north is taken off"),
    "set_clearance": ("box", "null: the free space it needs is taken off"),
    "layers_to_parts": ("layers", "null: built up again by the rules they had"),
    "assign_layer": ("name", "no name: taken off every layer"),
    "create_objective": ("ids", "no objects: it holds for the whole project"),
    "compute_space_boundaries": ("spaces", "null: every space of the model"),
    "set_port_sizes": ("ids", "null: every segment and fitting of the model"),
}
#: Fields that say nothing of their own: a removal is only taken with confirm, and the refs are the server's.
_SILENT = frozenset({"tool", "ids", "confirm", "ref", "refs"})


def _cut(text: str, most: int) -> str:
    return text if len(text) <= most else text[: most - 1] + "…"


def _text(value: Any) -> str:
    return seen(json.dumps(value, ensure_ascii=False))


def _value(value: Any) -> str:
    """The value as JSON, exact, cut with a word on it."""
    if isinstance(value, list) and len(value) > MAX_NAMED and not any(isinstance(v, (list, dict)) for v in value):
        return f"{_named(value)} ({len(value)} values)"
    if isinstance(value, list) and len(text := _text(value)) > MAX_VALUE:
        return f"{_cut(text, MAX_VALUE)} ({len(value)} in all)"
    if isinstance(value, dict):  # each name is given, whatever room the values take
        room = max(24, MAX_VALUE // max(1, len(value)))
        return "{" + ", ".join(f"{_text(key)}: {_cut(_text(item), room)}" for key, item in value.items()) + "}"
    return _cut(_text(value), MAX_VALUE)


def _named(values: list[Any]) -> str:
    named = ", ".join(_cut(seen(json.dumps(value, ensure_ascii=False)), 60) for value in values[:MAX_NAMED])
    return named + (f" and {len(values) - MAX_NAMED} more" if len(values) > MAX_NAMED else "")


def operation(op: dict[str, Any]) -> str:
    """One operation: the tool, its fields with the short ones first, and the elements it is done to."""
    tool = seen(str(op.get("tool")))
    fields = [
        (key, _value(value))
        for key, value in op.items()
        if key not in _SILENT and (value is not None or key == _TAKES_OUT.get(tool, (None,))[0])
    ]
    fields.sort(key=lambda field: len(field[0]) + len(field[1]))
    line = tool
    ids = op.get("ids")
    if isinstance(ids, list) and ids:
        line += f" on {len(ids)} object{'s' if len(ids) > 1 else ''}"
    elif tool in _WHOLE_MODEL and not op.get("materials") and not op.get("profiles"):
        line += " on the WHOLE MODEL"
    shown: list[str] = []
    for key, value in fields:
        if shown and len(line) + sum(map(len, shown)) + len(key) + len(value) > MAX_LINE:
            break
        shown.append(f"{seen(key)} = {_cut(value, MAX_LINE)}")
    if shown:
        line += ": " + ", ".join(shown)
    if len(shown) < len(fields):
        line += "; NO ROOM HERE for " + ", ".join(seen(key) for key, _ in fields[len(shown) :])
    outcome = _outcome(tool, op)
    if outcome:
        line += f" ({outcome})"
    return line + f"; the objects: {_named(ids)}" if isinstance(ids, list) and ids else line


def _outcome(tool: str, op: dict[str, Any]) -> str | None:
    """What an operation leads to that its fields do not say."""
    if tool in _TAKES_OUT and op.get(_TAKES_OUT[tool][0]) is None:
        return _TAKES_OUT[tool][1]
    if tool == "renew_guids":
        which = "every object named" if op.get("ids") else "every object whose GlobalId is invalid or shared"
        return f"{which} gets a new GlobalId; {_OLD_GUIDS}"
    if tool == "rebase_coordinates" and op.get("conversion") == "keep":
        return "the map conversion stays, so the model lands elsewhere on the map"
    if tool == "set_units" and op.get("convert") is not None:
        return (
            "every number in the old units is recalculated, so everything keeps its size"
            if op["convert"]
            else "the numbers stay, so everything measured in a changed unit gets another size"
        )
    if tool in ("transform_elements", "edit_element") and op.get("follow"):
        return (
            "the walls joined to one that is moved are drawn out, cut or moved with it, so that corners stay closed, "
            "and what is connected to a moved pipe, duct or cable goes along through the network, as far as the first "
            "segment that can be lengthened or shortened"
        )
    if tool == "resize_run":
        reach = {"run": "every segment of the run on from them", "system": "every segment they are connected to"}
        far = reach.get(str(op.get("extent")), "the segments named")
        return f"{far} and the fittings between get the new section"
    if tool == "rotate_elements" and op.get("follow"):
        return (
            "what is connected to a pipe, duct or cable that turns goes along or is lengthened or shortened, and the "
            "bends between them get another angle or are put in"
        )
    if tool == "update_drawing":
        replaced = {"axes": "the axes given replace the grid lines", "annotations": "the signs given replace the signs"}
        said = [f"{words} the drawing had" for key, words in replaced.items() if op.get(key) is not None]
        return "; ".join(said) or None
    if tool == "set_revisions" and op.get("adopt"):
        return f"{_LEADS_TO[tool]}, and its other documents of that identification become issues of one"
    if tool == "update_alike_assemblies":
        which = "the assemblies named get" if op.get("ids") else "every other assembly of its type gets"
        lost = "; parts it does not have are deleted from them" if op.get("confirm") else ""
        return f"{which} its parts, places and shapes{lost}"
    if tool == "add_to_assembly" and op.get("move"):
        return "taken out of the whole they are parts of, which is removed if no part is left"
    if tool == "set_performance_history" and op.get("consumption"):
        return "the years given replace what the history had for them"
    if tool == "set_line_events":
        lists = [seen(key) for key in ("superelevation", "width", "edges") if op.get(key) is not None]
        return f"each list given replaces the line's own: {', '.join(lists)}" if lists else None
    if tool == "mark_junction":
        return (
            "the marks on these lines replace those the junction had" if op.get("lines") else "every mark is taken away"
        )
    if tool in ("edit_surface_feature", "edit_surface_layer") and op.get("length") is None:
        return "its old length is taken away"
    if tool == "edit_array" and op.get("confirm"):
        return "elements beyond the new count are deleted"
    if tool == "create_elements":
        return _of_items(op)
    if tool == "remove_cost_item" and op.get("nested") == "delete":
        return "the cost items nested in it are deleted too, all the way down"
    if tool == "change_group_class" and op.get("predefined_type") is None:
        return "the kind they had is taken away"
    if tool == "edit_port" and op.get("along"):
        return "the flow is carried on through the whole run the port is on, both ways, to a branch or an equipment"
    if tool == "edit_port" and op.get("connected"):
        return "the port it is connected to gets the opposite flow and the same kind and system type"
    if tool == "delete_elements" and any(not isinstance(one, str) for one in op.get("ids") or []):
        return "an id of a material, a document or a class takes everything that refers to it with it"
    return _LEADS_TO.get(tool)


#: The fields of a repeated create operation that name an element beside the new one.
_NAMES_ANOTHER = ("wall_id", "slab_id", "part_of", "host", "nested_in", "type")


def _of_items(op: dict[str, Any]) -> str | None:
    """What the items' own values, of which only the first have room in the line, do to elements that exist already,
    and where they go against ``common``."""
    common, items = op.get("common") or {}, [item for item in op.get("items") or [] if isinstance(item, dict)]
    others: dict[str, Any] = {}
    for item in [common, *items]:
        for key in _NAMES_ANOTHER:
            value = item.get(key)
            if value is not None and not str(value).startswith("new-"):
                others.setdefault(f"{key} {_text(value)}", value)
    against = {key: sum(key in item for item in items) for key in common}
    said = []
    if others:
        named = ", ".join(_cut(one, 60) for one in list(others)[:MAX_NAMED])
        more = f" and {len(others) - MAX_NAMED} more" if len(others) > MAX_NAMED else ""
        said.append(f"names elements of the model: {named}{more}")
    own = [f"{seen(key)} in {count}" for key, count in against.items() if count]
    if own:
        said.append("items with a value of their own instead of common's: " + ", ".join(own))
    return "; ".join(said) or None


def edit(change: dict[str, Any]) -> str:
    """One edit of a single attribute, or the deletion of an instance, with the old value and the new."""
    where = "#" + str(change["step_id"]) if change.get("step_id") is not None else _value(change.get("guid"))
    if change.get("path"):
        where += "/" + _cut(seen(str(change["path"])), MAX_VALUE)
    if change.get("op") == "delete":
        return f"edit: DELETE {where}"
    line = f"edit: {seen(str(change.get('op')))} {seen(str(change.get('attribute')))} of {where}"
    if change.get("index") is not None:
        line += f" at {_text(change['index'])}"
    if "new" in change:
        line += f" to {_value(change['new'])}"
    if "old" in change:
        line += f", from {_value(change['old'])}"
    if change.get("copy"):
        line += " (on a copy made for this object, which shared it with others)"
    return line


def told(change_set: dict[str, Any]) -> list[str]:
    """The lines of a change set that has been checked: its operations in their order, so that the first line is of
    the first operation, and then its edits, of which some only describe what the operations do. Then what of the
    latest version is kept in place of them, and how many operations and edits are left out."""
    ops, edits = change_set.get("ops") or [], change_set.get("changes") or []
    lines: list[str] = []
    held = 0
    for index in range(min(len(ops) + len(edits), MAX_LINES)):
        line = operation(ops[index]) if index < len(ops) else edit(edits[index - len(ops)])
        held += len(line)
        if held > MAX_TOTAL:
            break
        lines.append(line)
    listed = len(lines)
    kept = change_set.get("keep_theirs") or []
    if kept:
        named = ", ".join(_cut(_text(key), MAX_VALUE) for key in kept[:MAX_NAMED])
        more = f" and {len(kept) - MAX_NAMED} more" if len(kept) > MAX_NAMED else ""
        lines.append(f"KEEPS THE LATEST VERSION'S VALUE, whatever is said above, of {len(kept)}: {named}{more}")
    left_ops, left_edits = max(0, len(ops) - listed), len(edits) - max(0, listed - len(ops))
    if left_ops or left_edits:
        lines.append(f"NOT LISTED HERE: {left_ops} more operations and {left_edits} more edits")
    return lines
