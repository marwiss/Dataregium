# This file was generated with the assistance of an AI coding tool.
"""The merge's conflicts in the form the approval's 412 gives them (SA-99, ADR 0030, UL-48, fas 5.3).

An attribute is named by the schema's name for its place (counted from 1), and a conflict gets the key
``#<step>.<attribute>``, or ``#<step>`` when an instance was deleted on one side or changed its class, which
``keep_theirs`` reads as it reads the approval's keys, and ``entity`` the instance's class as the schema spells it. ``base``, ``theirs`` and ``ours`` are what the base version,
the latest version and the upload hold, read by the apply worker in the change set's value form; where that cannot be
read, the merge's STEP text stands. A deleted instance that the other side still refers to is given as itself: its
class and its own line in each file (SA-279). ``reason`` is the merge's kind of conflict, so that the two kinds of
delete can be told apart. The words of the merge's report are never passed on: they quote the files.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import anyio

if TYPE_CHECKING:
    from dataregium.ifcgraph.service import IfcGraphService

MAX_CONFLICTS = 1000
DELETED = ("entity_deleted_and_modified", "required_entity_deleted")
REFERRED = "required_entity_deleted"  # a deleted instance the other side still refers to: read from the files
MAX_LINE = 4000  # the most of an instance's own line a conflict gives
_LINE = re.compile(rb"^\s*#([0-9]+)\s*=\s*([A-Za-z0-9_]+)\s*\(")


def records(path: Path, wanted: set[int]) -> dict[int, tuple[str, str]]:
    """The class and the own line of each instance of ``wanted`` that the file at ``path`` has, read as text; a line
    is cut at ``MAX_LINE``. Blocking: run it in a thread."""
    found: dict[int, tuple[str, str]] = {}
    if not wanted:
        return found
    with path.open("rb") as stream:
        for line in stream:
            head = _LINE.match(line)
            if head is None or len(head.group(1)) > 18 or int(head.group(1)) not in wanted:
                continue
            text = line.decode("utf-8", "replace").strip()
            found[int(head.group(1))] = (head.group(2).decode("ascii"), text[:MAX_LINE])
            if len(found) == len(wanted):
                break
    return found


def attribute_name(schema: str, entity_class: str, index: int) -> str | None:
    """The schema's name of an entity's attribute at ``index`` (from 1), or None."""
    import ifcopenshell.ifcopenshell_wrapper as wrapper

    try:
        declaration: Any = wrapper.schema_by_name(schema).declaration_by_name(entity_class)  # an entity's, here
        attributes = declaration.all_attributes()
    except (RuntimeError, AttributeError, IndexError):
        return None
    return attributes[index - 1].name() if 0 < index <= len(attributes) else None


def entity_name(schema: str, entity_class: str) -> str | None:
    """The schema's spelling of an entity's class (``IFCWALL`` is ``IfcWall``), or None when it has no such entity."""
    import ifcopenshell.ifcopenshell_wrapper as wrapper

    try:
        return str(wrapper.schema_by_name(schema).declaration_by_name(entity_class).name())
    except (RuntimeError, AttributeError, IndexError):
        return None


def _change(conflict: dict[str, Any], schema: str) -> dict[str, Any]:
    step_id = int(conflict.get("entity_id") or 0)
    kind = str(conflict.get("type") or "")
    entity_class = str(conflict.get("entity_class") or "")
    entity = entity_name(schema, entity_class) if entity_class else None
    if kind in DELETED:
        return {"key": f"#{step_id}", "step_id": step_id, "entity": entity, "attribute": None, "op": "delete"}
    if kind == "class_changed":
        return {"key": f"#{step_id}", "step_id": step_id, "entity": entity, "attribute": None, "op": "class"}
    if kind == "duplicate_global_id":  # IFC Three-Way Merge's rule 9.6: two records would share a GlobalId
        return {"key": f"#{step_id}", "step_id": step_id, "entity": entity, "attribute": None, "op": "duplicate"}
    index = int(conflict.get("attribute_index") or 0)
    named = conflict.get("attribute_name")  # IFC Three-Way Merge names it from the schema itself
    name = named if isinstance(named, str) else attribute_name(schema, entity_class, index)
    name = name or str(index)
    return {"key": f"#{step_id}.{name}", "step_id": step_id, "entity": entity, "attribute": name, "op": "set"}


async def details(
    ifcgraph: IfcGraphService,
    conflicts: list[dict[str, Any]],
    *,
    schema: str,
    files: tuple[tuple[str, str], tuple[str, str], tuple[str, str]],
    guids: dict[int, str],
    latest_index: int,
    upload_ids: bool = True,
) -> tuple[list[str], list[dict[str, Any]]]:
    """The keys of ``conflicts`` and their details; ``files`` are the base's, the latest version's and the upload's
    storage key and file name, and ``guids`` the rooted entities' GlobalIds by STEP id. Without ``upload_ids``
    the conflicts name the ids of an upload aligned to base (B-102), which the stored upload does not have, so
    its values are the merge's own."""
    changes = [_change(conflict, schema) for conflict in conflicts[:MAX_CONFLICTS]]
    readable = [change for change in changes if change["op"] == "set"]
    values: list[list[dict[str, Any]] | None] = []
    for index, (storage_key, file_name) in enumerate(files):
        if index == 2 and not upload_ids:
            values.append(None)
            continue
        try:
            values.append(await ifcgraph.values_of(storage_key, file_name, readable) if readable else [])
        except RuntimeError:
            values.append(None)
    raw = {"base": "base_value", "theirs": "local_value", "ours": "remote_value"}
    referred = {
        change["step_id"]
        for change, conflict in zip(changes, conflicts, strict=False)
        if conflict.get("type") == REFERRED
    }
    lines: list[dict[int, tuple[str, str]]] = []
    for index, (storage_key, _) in enumerate(files):
        if not referred or (index == 2 and not upload_ids):
            lines.append({})
            continue
        try:
            lines.append(await anyio.to_thread.run_sync(records, ifcgraph.storage.path(storage_key), referred))
        except OSError:
            lines.append({})
    keys: list[str] = []
    listed: list[dict[str, Any]] = []
    for conflict, change in zip(conflicts, changes, strict=False):
        place = readable.index(change) if change in readable else None
        detail = {
            "key": change["key"],
            "guid": guids.get(change["step_id"]),
            "path": None,
            "step_id": change["step_id"],
            "entity": change["entity"],
            "attribute": change["attribute"],
            "op": change["op"],
            "reason": conflict.get("type"),
            "version_index": latest_index,
        }
        for side, read in zip(("base", "theirs", "ours"), values, strict=True):
            got = read[place] if read is not None and place is not None and place < len(read) else None
            detail[side] = got["value"] if got and "value" in got else conflict.get(raw[side])
        if conflict.get("type") == REFERRED:  # the deleted instance's own class and line in each file
            own = [found.get(change["step_id"]) for found in lines]
            detail.update(zip(("base", "theirs", "ours"), (line[1] if line else None for line in own), strict=True))
            named = next((line[0] for line in own if line), None)
            detail["entity"] = entity_name(schema, named.upper()) if named else None
        if change["op"] == "delete" and conflict.get("duplicate_if_kept"):  # IFC Three-Way Merge's F415 a
            detail["duplicate_if_kept"] = conflict["duplicate_if_kept"]
        if change["key"] not in keys:
            keys.append(change["key"])
        listed.append(detail)
    return keys, listed
