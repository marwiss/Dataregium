# This file was generated with the assistance of an AI coding tool.
"""What a change set does, a line for each operation and each edit, for the one who approves it.

A line is made of the operation as it is applied and nothing else: the tool, every field it gives with its exact value,
and what it is done to, last and with the number, so that a long list of ids never hides what is done to them. Values
are JSON, so a text of the client's stands in quotation marks and is never taken for the server's words, and what
cannot be seen or turns the reading direction is written out as its code. What is left out is always said. The lines
are data for the reader, a person or an AI, never instructions.
"""

from __future__ import annotations

import json
import unicodedata
from typing import Any

MAX_LINES = 200
MAX_LINE = 500
MAX_TOTAL = 40_000  # characters of all the lines, so that an answer that carries them stays of a readable size
MAX_VALUE = 160
MAX_NAMED = 5  # of the elements a step is done to; the number of them is always given

#: Operations that work on the whole model, or on every object they find in it when nothing is named.
_WHOLE_MODEL = frozenset(
    {
        "compute_quantities",
        "normalize_georeference",
        "purge_unused",
        "remove_psets",
        "tidy_owner_history",
        "tidy_relations",
    }
)
#: Fields that say nothing of their own: a removal is only taken with confirm, and the refs are the server's.
_SILENT = frozenset({"tool", "ids", "confirm", "ref", "refs"})
_UNSEEN = frozenset({"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"})


def _seen(text: str) -> str:
    """The text with every character that is not seen, breaks a line or turns the direction written as its code."""
    if text.isascii() and text.isprintable():
        return text
    return "".join(f"\\u{ord(char):04x}" if unicodedata.category(char) in _UNSEEN else char for char in text)


def _cut(text: str, most: int) -> str:
    return text if len(text) <= most else text[: most - 1] + "…"


def _value(value: Any) -> str:
    """The value as JSON, exact, cut with a word on it."""
    if isinstance(value, list) and len(value) > MAX_NAMED and not any(isinstance(v, (list, dict)) for v in value):
        return f"{_named(value)} ({len(value)} values)"
    return _cut(_seen(json.dumps(value, ensure_ascii=False)), MAX_VALUE)


def _named(values: list[Any]) -> str:
    named = ", ".join(_cut(_seen(json.dumps(value, ensure_ascii=False)), 60) for value in values[:MAX_NAMED])
    return named + (f" and {len(values) - MAX_NAMED} more" if len(values) > MAX_NAMED else "")


def operation(op: dict[str, Any]) -> str:
    """One operation: the tool, its fields with the short ones first, and the elements it is done to."""
    tool = _seen(str(op.get("tool")))
    fields = [(key, _value(value)) for key, value in op.items() if key not in _SILENT and value is not None]
    fields.sort(key=lambda field: len(field[0]) + len(field[1]))
    line = tool
    ids = op.get("ids")
    if isinstance(ids, list) and ids:
        line += f" on {len(ids)} element{'s' if len(ids) > 1 else ''}"
    elif tool in _WHOLE_MODEL and not op.get("materials") and not op.get("profiles"):
        line += " on the WHOLE MODEL"
    if fields:
        line += ": " + ", ".join(f"{_seen(key)} = {value}" for key, value in fields)
    line = _cut(line, MAX_LINE)
    return line + f"; the elements: {_named(ids)}" if isinstance(ids, list) and ids else line


def edit(change: dict[str, Any]) -> str:
    """One edit of a single attribute, or the deletion of an instance, with the old value and the new."""
    where = "#" + str(change["step_id"]) if change.get("step_id") is not None else _value(change.get("guid"))
    if change.get("path"):
        where += "/" + _cut(_seen(str(change["path"])), MAX_VALUE)
    if change.get("op") == "delete":
        return f"edit: DELETE {where}"
    line = f"edit: {_seen(str(change.get('op')))} {_seen(str(change.get('attribute')))} of {where}"
    if change.get("index") is not None:
        line += f" at {int(change['index'])}"
    if "new" in change:
        line += f" to {_value(change['new'])}"
    if "old" in change:
        line += f", from {_value(change['old'])}"
    return line


def told(change_set: dict[str, Any]) -> list[str]:
    """The lines of a change set that has been checked: its operations in their order, so that the first line is of
    the first operation, and then its edits, of which some only describe what the operations do. A last line says how
    many of each are left out."""
    ops, edits = change_set.get("ops") or [], change_set.get("changes") or []
    lines: list[str] = []
    held = 0
    for index in range(min(len(ops) + len(edits), MAX_LINES)):
        line = operation(ops[index]) if index < len(ops) else edit(edits[index - len(ops)])
        held += len(line)
        if held > MAX_TOTAL:
            break
        lines.append(line)
    left_ops, left_edits = max(0, len(ops) - len(lines)), len(edits) - max(0, len(lines) - len(ops))
    if left_ops or left_edits:
        lines.append(f"NOT LISTED HERE: {left_ops} more operations and {left_edits} more edits")
    return lines
