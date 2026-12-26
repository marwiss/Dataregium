# This file was generated with the assistance of an AI coding tool.
"""What a side of the clash check is narrowed to beside its classes (P-2918): what stands on a storey, belongs to a
system, or has a property, with any value, with one of its values or without it. All the conditions hold at once. A
name the model does not have is refused with some that it has, or no clash would be taken for a clean model."""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

NAMED = 10  # the names a refusal gives
SHOWN = 40  # the characters of each
ROOM = 180  # and of them all, since a check keeps 300 characters of why it failed


class CannotCheck(ValueError):
    """A side that names what its model does not have."""


def _said(what: str, has: Iterable[Any]) -> CannotCheck:
    """The refusal, which an assistant may read: it does not repeat the name that was asked for."""
    names = sorted({str(name) for name in has if name})
    told: list[str] = []
    for name in names[:NAMED]:
        if len(", ".join([*told, name[:SHOWN]])) > ROOM:
            break
        told.append(name[:SHOWN])
    more = f" and {len(names) - len(told)} more" if len(names) > len(told) else ""
    return CannotCheck(f"the model has no {what} of that name; it has {', '.join(told) or 'none'}{more}")


def _same(held: Any, asked: Any) -> bool:
    """A text as it is, a number as a number in the file's unit, and a boolean as a boolean."""
    if isinstance(held, list | tuple):
        return any(_same(one, asked) for one in held)
    if isinstance(held, bool) or isinstance(asked, bool):
        return isinstance(held, bool) and isinstance(asked, bool) and held is asked
    if isinstance(held, int | float) and isinstance(asked, int | float):
        return math.isclose(held, asked, rel_tol=1e-9, abs_tol=1e-12)
    return isinstance(held, str) and held == asked


def _on_storey(ifc: Any, elements: set[Any], name: str) -> set[Any]:
    import ifcopenshell.util.element

    if not any(storey.Name == name for storey in ifc.by_type("IfcBuildingStorey")):
        raise _said("storey", (storey.Name for storey in ifc.by_type("IfcBuildingStorey")))
    kept = set()
    for element in elements:
        storey = ifcopenshell.util.element.get_container(element)
        while storey is not None and not storey.is_a("IfcBuildingStorey"):  # a room, or a part of a storey
            storey = ifcopenshell.util.element.get_aggregate(storey)
        if storey is not None and storey.Name == name:
            kept.add(element)
    return kept


def _in_system(ifc: Any, elements: set[Any], name: str) -> set[Any]:
    systems = [one for one in ifc.by_type("IfcSystem") if not one.is_a("IfcZone")]
    asked = [one for one in systems if one.Name == name]
    if not asked:
        raise _said("system", (one.Name for one in systems))
    inside = {one for system in asked for relation in system.IsGroupedBy or () for one in relation.RelatedObjects or ()}
    return elements & inside


def _with_property(ifc: Any, elements: set[Any], asked: dict[str, Any]) -> set[Any]:
    import ifcopenshell.util.element

    held: dict[Any, Any] = {}
    seen: dict[str, set[str]] = {}
    for element in elements:
        for pset, values in ifcopenshell.util.element.get_psets(element).items():  # its own before its type's
            seen.setdefault(pset, set()).update(name for name in values if name != "id")
            value = values.get(asked["name"]) if pset == asked["set"] else None
            if value is not None and value != "" and value != []:
                held[element] = value
    if asked["set"] not in seen:
        raise _said("property set", seen)
    if asked["name"] not in seen[asked["set"]]:
        raise _said("property", seen[asked["set"]])
    if asked.get("missing"):
        return elements - set(held)
    wanted = asked.get("value")
    return {element for element, value in held.items() if wanted is None or _same(value, wanted)}


def narrowed(ifc: Any, elements: set[Any], where: dict[str, Any] | None) -> set[Any]:
    """The elements that meet a side's conditions: ``{storey, system, property: {set, name, value, missing}}``, each of
    them null for none."""
    for key, meets in (("storey", _on_storey), ("system", _in_system), ("property", _with_property)):
        if where and where.get(key):
            elements = elements & meets(ifc, elements, where[key])
    return elements
