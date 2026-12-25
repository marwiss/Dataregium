# This file was generated with the assistance of an AI coding tool.
"""The rules over several instances that a merge may break when each side kept them (F288 a, SA-283, SA-284), in a
worker process.

Two users may each give the same walls a ``Pset_WallCommon``: each file holds one, the merged file two. Six such
ties are read per object, each under a key ``<GlobalId>/<property set name or relationship class>``:

* a property or quantity set of one name (``IfcRelDefinesByProperties``);
* a spatial container (``IfcRelContainedInSpatialStructure``);
* a type (``IfcRelDefinesByType``);
* a parent that aggregates or nests it (``IfcRelAggregates``, ``IfcRelNests``);
* an opening's filling (``IfcRelFillsElement``) and the element an opening voids (``IfcRelVoidsElement``);
* a material (``IfcRelAssociatesMaterial``).

A key that holds more than one instance in the merged file and at most one in each side's file is a conflict, in the
412's form: the object's ``step_id``, ``entity`` and ``guid``, and ``theirs`` and ``ours`` the instances the latest
version and the upload brought, ``{step_id, entity, name}``, for a set also ``values``, its first ``MAX_VALUES``
properties as ``"<name> = <value>"`` with ``values_count``. A rule one side already broke is not reported.

    python -m dataregium.ifcgraph.ties MERGED LATEST OURS [--memory-mb N]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ifc_db.worker import keep_stdout_for_the_answer, limit_memory

MAX_TIES = 1000
MAX_VALUES = 5
MAX_TEXT = 200
#: The relationships that may relate an object once, by the attribute that names the object and the one that names
#: what it is tied to.
ONCE = (
    ("IfcRelContainedInSpatialStructure", "RelatedElements", "RelatingStructure"),
    ("IfcRelDefinesByType", "RelatedObjects", "RelatingType"),
    ("IfcRelAggregates", "RelatedObjects", "RelatingObject"),
    ("IfcRelNests", "RelatedObjects", "RelatingObject"),
    ("IfcRelFillsElement", "RelatingOpeningElement", "RelatedBuildingElement"),
    ("IfcRelVoidsElement", "RelatedOpeningElement", "RelatingBuildingElement"),
    ("IfcRelAssociatesMaterial", "RelatedObjects", "RelatingMaterial"),
)
#: A parent is one, whether it aggregates or nests.
PARENT = {"IfcRelNests": "IfcRelAggregates"}


def _many(value: Any) -> list[Any]:
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _named(entity: Any) -> dict[str, Any]:
    name = getattr(entity, "Name", None)
    return {"step_id": entity.id(), "entity": entity.is_a(), "name": str(name)[:MAX_TEXT] if name is not None else None}


def _values(definition: Any) -> dict[str, Any]:
    import ifcopenshell.util.element

    try:
        found = ifcopenshell.util.element.get_property_definition(definition)
    except (AttributeError, TypeError):
        return {"values": [], "values_count": 0}
    items = [f"{name} = {value}"[:MAX_TEXT] for name, value in found.items() if name != "id"]
    return {"values": items[:MAX_VALUES], "values_count": len(items)}


def ties(model: Any) -> dict[str, tuple[dict[str, Any], list[dict[str, Any]]]]:
    """Each key's object and the instances tied to it, where an object has more than one."""
    found: dict[str, tuple[Any, dict[int, Any]]] = {}

    def tie(subject: Any, key: str, instance: Any) -> None:
        if subject is None or instance is None or not getattr(subject, "GlobalId", None):
            return
        found.setdefault(f"{subject.GlobalId}/{key}", (subject, {}))[1][instance.id()] = instance

    for relationship in model.by_type("IfcRelDefinesByProperties"):
        definition = relationship.RelatingPropertyDefinition
        for definition_item in _many(definition):
            if definition_item is None or not getattr(definition_item, "Name", None):
                continue
            for subject in _many(relationship.RelatedObjects):
                tie(subject, str(definition_item.Name), definition_item)
    for name, related, relating in ONCE:
        for relationship in model.by_type(name, include_subtypes=False):
            target = getattr(relationship, relating, None)
            for subject in _many(getattr(relationship, related, None)):
                tie(subject, PARENT.get(name, name), target)
    answer: dict[str, tuple[dict[str, Any], list[dict[str, Any]]]] = {}
    for key, (subject, instances) in found.items():
        if len(instances) > 1:
            tied = []
            for instance in instances.values():
                entry = _named(instance)
                if instance.is_a("IfcPropertySetDefinition"):
                    entry.update(_values(instance))
                tied.append(entry)
            answer[key] = ({"step_id": subject.id(), "entity": subject.is_a(), "guid": subject.GlobalId}, tied)
    return answer


def counts(model: Any) -> dict[str, int]:
    """How many instances each key ties in a side's file, where more than one: a rule the side already broke."""
    return {key: len(instances) for key, (_, instances) in ties(model).items()}


def broken(merged: Path, latest: Path, ours: Path) -> list[dict[str, Any]]:
    """The keys the merged file breaks that neither side broke, in the 412's form."""
    import ifcopenshell

    result = ties(ifcopenshell.open(str(merged)))
    if not result:
        return []
    theirs_model = ifcopenshell.open(str(latest))
    already = set(counts(theirs_model)) | set(counts(ifcopenshell.open(str(ours))))
    rows: list[dict[str, Any]] = []
    for key, (subject, tied) in sorted(result.items()):
        if key in already:
            continue
        theirs = [entry for entry in tied if _same(theirs_model, entry)]
        ours_side = [entry for entry in tied if entry not in theirs]
        rows.append(
            {
                "key": key,
                **subject,
                "attribute": None,
                "op": "tie",
                "reason": "same-tie",
                "base": None,
                "theirs": theirs[0] if theirs else None,
                "ours": ours_side[0] if ours_side else (theirs[1] if len(theirs) > 1 else None),
            }
        )
        if len(rows) >= MAX_TIES:
            break
    return rows


def _same(model: Any, entry: dict[str, Any]) -> bool:
    """Whether the latest version holds the instance at the same id and of the same class: the merge keeps the
    latest version's ids and gives the upload's new instances ids of their own."""
    try:
        return bool(model.by_id(int(entry["step_id"])).is_a() == entry["entity"])
    except RuntimeError:
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dataregium-ties")
    parser.add_argument("merged", type=Path)
    parser.add_argument("latest", type=Path)
    parser.add_argument("ours", type=Path)
    parser.add_argument("--memory-mb", type=int, default=0)
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    try:
        rows = broken(args.merged, args.latest, args.ours)
    except Exception as exc:  # the caller reads the last line of stderr
        sys.stderr.write(json.dumps({"error": f"{type(exc).__name__}: {exc}"[:300]}) + "\n")
        return 2
    sys.stdout.write(json.dumps({"ties": rows}, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    keep_stdout_for_the_answer()
    sys.exit(main())
