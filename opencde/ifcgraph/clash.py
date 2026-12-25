# This file was generated with the assistance of an AI coding tool.
"""The clash check between two IFC files, in a process of its own (ADR 0019).

``python -m opencde.ifcgraph.clash A.ifc B.ifc --mode intersection --tolerance 0.001`` lets IfcClash (IfcOpenShell's
clash library) compare the elements of the two files and writes one JSON document to stdout: the counts, the time
taken and the clashes, each with both elements (STEP id, GlobalId, class, name, storey), its kind, the depth or
distance in metres and the point where it was measured, in the form Dataspatium's own clash core writes. Nothing else
reaches stdout; the geometry kernel's chatter goes to stderr. Exit code 0 is an answer, 2 an error with a JSON line on
stderr. The caller sets the memory limit and the time limit.
"""

from __future__ import annotations

import argparse
import functools
import json
import logging
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ifc_db.worker import keep_stdout_for_the_answer, limit_memory

TWIN_SECONDS = 60.0  # how long pairs of one class are looked at for parts that are there twice
SHAPED = 10  # how many times the clashes a report keeps are looked at, before a wall's parts become one
MODES = ("intersection", "clearance")
# IfcClash's types, as Dataspatium names them: everything that goes into something is an intersection.
KINDS = {"protrusion": "intersection", "pierce": "intersection", "collision": "intersection", "clearance": "clearance"}
# Elements without a body of their own, left out of a check as Dataspatium leaves them out.
EXCLUDED = ("IfcOpeningElement", "IfcOpeningStandardCase", "IfcVirtualElement", "IfcAnnotation")


def _selected(ifc: Any, types: list[str]) -> set[Any]:
    """The elements of a file a side of the check covers: the listed classes, or every element with a body."""
    import ifcopenshell.util.selector

    if types:
        return set(ifcopenshell.util.selector.filter_elements(ifc, ", ".join(types)))
    elements = set(ifc.by_type("IfcElement")) - set(ifc.by_type("IfcFeatureElement"))
    return {e for e in elements if not e.is_a("IfcVirtualElement")}


def _standing(told: set[str]) -> str:
    """What the values of a ``Status`` say: ``NEW`` among several counts as new; empty for any other value."""
    words = {word for value in told for word in re.split(r"[^A-Z]+", value.upper())}
    return next((word for word in ("NEW", "DEMOLISH", "EXISTING", "TEMPORARY") if word in words), "")


def _demolished(ifc: Any, elements: set[Any]) -> set[str]:
    """The GlobalIds of the elements to be demolished, which do not clash with what is new, by ``Status`` in a
    ``Pset_*Common``: the element's own before its type's, for a part that says nothing its whole's, and for a door or a
    window that says nothing then the wall's it is in. The rule is
    Dataspatium's as well, so that both count alike (SA-346)."""
    import ifcopenshell.util.element

    statuses: dict[int, set[str]] = {}  # by property set
    for pset in ifc.by_type("IfcPropertySet"):
        if not re.fullmatch(r"Pset_.*Common", pset.Name or ""):
            continue
        for held in pset.HasProperties or ():
            if held.Name != "Status":
                continue
            value = getattr(held, "EnumerationValues", None) or getattr(held, "NominalValue", None) or ()
            told = {str(one.wrappedValue) for one in (value if isinstance(value, tuple) else (value,))} - {""}
            if told:
                statuses.setdefault(pset.id(), set()).update(told)
    if not any(_standing(told) == "DEMOLISH" for told in statuses.values()):
        return set()

    def status(psets: Any) -> set[str]:
        return set().union(*(statuses.get(pset.id(), set()) for pset in psets))

    @functools.cache
    def says(thing: Any) -> str:
        related = [getattr(one, "RelatingPropertyDefinition", None) for one in getattr(thing, "IsDefinedBy", ())]
        told = status(pset for pset in related if pset is not None)
        if not told:  # a value of its own hides the type's, also one that says nothing here
            told = status(getattr(ifcopenshell.util.element.get_type(thing), "HasPropertySets", None) or ())
        return _standing(told)

    wholes = {
        part.id(): relation.RelatingObject
        for relation in ifc.by_type("IfcRelAggregates")
        for part in relation.RelatedObjects or ()
    }
    cut = {
        one.RelatedOpeningElement.id(): one.RelatingBuildingElement
        for one in ifc.by_type("IfcRelVoidsElement")
        if one.RelatedOpeningElement
    }
    hosts = {
        one.RelatedBuildingElement.id(): cut.get(one.RelatingOpeningElement.id())
        for one in ifc.by_type("IfcRelFillsElement")
        if one.RelatedBuildingElement and one.RelatingOpeningElement
    }

    def standing(element: Any) -> str:
        """What is said nearest: by the element, by its wholes from the nearest out, then by the wall it is in."""
        seen, waiting = set(), [element]
        while waiting:
            at = waiting.pop(0)
            while at is not None and at.id() not in seen:
                if told := says(at):
                    return told
                seen.add(at.id())
                if at.id() in hosts:
                    waiting.append(hosts[at.id()])
                at = wholes.get(at.id())
        return ""

    return {element.GlobalId for element in elements if standing(element) == "DEMOLISH"}


def _side(ifc: Any, guid: str, document: dict[str, Any]) -> dict[str, Any]:
    """One element of a clash: where it comes from, its STEP id, GlobalId, class, name and storey."""
    import ifcopenshell.util.element

    element = ifc.by_guid(guid)
    storey = ifcopenshell.util.element.get_container(element)
    return {
        **document,
        "id": element.id(),
        "guid": guid,
        "type": element.is_a(),
        "name": element.Name,
        "storey": storey.Name if storey is not None and storey.is_a("IfcBuildingStorey") else None,
    }


def _of_one_another(*files: Any) -> set[frozenset[str]]:
    """The pairs that belong in the same place, by GlobalId in either file: a covering and what it covers, such as a
    pipe's insulation, and a whole and its part, however the program related them."""
    pairs: set[frozenset[str]] = set()
    for ifc in files:
        for covers in ifc.by_type("IfcRelCoversBldgElements"):
            covered = covers.RelatingBuildingElement
            pairs |= {frozenset((covered.GlobalId, one.GlobalId)) for one in covers.RelatedCoverings or () if covered}
        for kind in ("IfcRelAggregates", "IfcRelNests"):
            for relation in ifc.by_type(kind):
                whole = relation.RelatingObject
                if whole is not None and whole.is_a("IfcElement"):
                    pairs |= {frozenset((whole.GlobalId, part.GlobalId)) for part in relation.RelatedObjects or ()}
    return pairs


def _sharing_faces(
    clasher: Any,
    found: list[Any],
    in_a: Any,
    ifc_a: Any,
    ifc_b: Any,
    tolerance: float,
    most: int,
    together: set[frozenset[str]],
    gone_a: set[str],
    gone_b: set[str],
) -> list[dict[str, Any]]:
    """The pairs in the same place, or that overlap between faces they share, which IfcClash's intersection misses
    (``opencde.ifcgraph.overlap``): at most ``most``, in IfcClash's form."""
    import ifcopenshell.geom

    from opencde.ifcgraph.overlap import overlap, triangles

    known = together | {frozenset((one["a_global_id"], one["b_global_id"])) for one in found}
    touching = clasher.tree.clash_clearance_many(
        list(clasher.groups["a"]["elements"].values()),
        list(clasher.groups["b"]["elements"].values()),
        clearance=max(tolerance, 1e-6),
        check_all=False,
    )
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    body = functools.lru_cache(maxsize=256)(lambda ifc, guid: triangles(settings, ifc.by_guid(guid)))
    more: list[dict[str, Any]] = []
    for near in touching:
        first, second = near.a.get_argument(0), near.b.get_argument(0)
        pair = frozenset((first, second))
        if pair in known:
            continue
        known.add(pair)
        if not in_a(first):
            first, second = second, first
        if first in gone_a or second in gone_b:
            continue
        one, other = ifc_a.by_guid(first), ifc_b.by_guid(second)
        if one.is_a() in EXCLUDED or other.is_a() in EXCLUDED:
            continue
        a, b = body(ifc_a, first), body(ifc_b, second)
        deep = overlap(a, b, tolerance) if a is not None and b is not None else None
        if deep is None:
            continue
        more.append(
            {
                "a_global_id": first,
                "b_global_id": second,
                "a_ifc_class": one.is_a(),
                "b_ifc_class": other.is_a(),
                "type": "collision",
                "p1": deep[1],
                "p2": deep[1],
                "distance": deep[0],
            }
        )
        if len(more) >= most:
            break
    return more


def _walls_of(ifc: Any) -> dict[str, tuple[str, bool]]:
    """The parts of the walls, each with its nearest wall's GlobalId and whether that wall has a body of its own. A
    door or a window is no part of the wall, nor is what it is made of."""
    whole_of = {
        part.id(): relation.RelatingObject
        for relation in ifc.by_type("IfcRelAggregates")
        for part in relation.RelatedObjects or ()
    }
    found: dict[str, tuple[str, bool]] = {}
    for step in whole_of:
        part, seen = ifc.by_id(step), set()
        at = part
        while at is not None and at.id() not in seen and not at.is_a("IfcDoor") and not at.is_a("IfcWindow"):
            seen.add(at.id())
            at = whole_of.get(at.id())
            if at is not None and at.is_a("IfcWall"):
                shapes = getattr(at.Representation, "Representations", None) or ()
                found[part.GlobalId] = (at.GlobalId, any(one.RepresentationIdentifier == "Body" for one in shapes))
                break
    return found


def _by_wall(
    clashes: list[dict[str, Any]],
    walls: dict[str, dict[str, tuple[str, bool]]],
    together: set[frozenset[str]],
    side: Callable[[str, str], dict[str, Any]],
) -> list[dict[str, Any]]:
    """A wall and its parts counted once against the same element, by Dataspatium's rule (SA-355). The clashes of the
    parts of a wall without a body are one on the wall, the deepest or the nearest, with the parts in ``parts``. Beside
    the clash of a wall with a body its parts' are left out, counted in ``parts_left_out``; one that a part has alone
    stays."""
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for clash in clashes:
        pair, parts = {}, []
        for key in ("a", "b"):
            guid = clash[key]["guid"]
            wall, has_body = walls[key].get(guid, (guid, True))
            pair[key] = guid if has_body else wall
            if pair[key] != guid:
                parts.append({"side": key, "global_id": guid, "class": clash[key]["type"], "name": clash[key]["name"]})
        if parts and pair["a"] == pair["b"]:  # two parts of one wall
            pair, parts = {key: clash[key]["guid"] for key in ("a", "b")}, []
        elif parts and frozenset(pair.values()) in together:  # such as the wall's own covering
            continue
        clash["parts_left_out"] = 0
        kept = merged.setdefault((pair["a"], pair["b"]), clash)
        if not parts:
            continue
        if kept is not clash:
            deeper = (clash["depth"] or 0.0, -clash["distance"]) > (kept["depth"] or 0.0, -kept["distance"])
            if deeper:
                kept |= {key: clash[key] for key in ("depth", "distance", "point")}
        else:
            kept["parts"] = []
            for key in ("a", "b"):
                if pair[key] != kept[key]["guid"]:
                    kept[key] = side(key, pair[key])
        kept["parts"] += [part for part in parts if part not in kept.setdefault("parts", [])]
    left: list[dict[str, Any]] = []
    for (first, second), clash in merged.items():
        ones = [first, *(wall for wall, _ in [walls["a"].get(first, (first, True))] if wall != first)]
        others = [second, *(wall for wall, _ in [walls["b"].get(second, (second, True))] if wall != second)]
        wholes = [(one, other) for one in ones for other in others if (one, other) != (first, second)]
        whole = next((merged[pair] for pair in reversed(wholes) if pair in merged and pair[0] != pair[1]), None)
        if whole is None:
            left.append(clash)
        else:
            whole["parts_left_out"] += 1
    return left


def _mark_twins(ifc_a: Any, ifc_b: Any, clashes: list[dict[str, Any]]) -> None:
    """``twin: true`` on the intersections of two parts of one class that are likely the same part twice."""
    import ifcopenshell.geom

    from opencde.ifcgraph.overlap import triangles, twins

    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    body = functools.lru_cache(maxsize=256)(lambda ifc, step: triangles(settings, ifc.by_id(step)))
    until = time.monotonic() + TWIN_SECONDS
    for clash in clashes:
        one, other = clash["a"], clash["b"]
        if clash["kind"] != "intersection" or one["type"] != other["type"] or clash.get("parts"):
            continue
        if time.monotonic() > until:
            return
        first, second = body(ifc_a, one["id"]), body(ifc_b, other["id"])
        if first is not None and second is not None and twins(first, second):
            clash["twin"] = True


def check(
    a: Path,
    b: Path,
    *,
    mode: str,
    tolerance: float,
    clearance: float,
    types_a: list[str],
    types_b: list[str],
    max_clashes: int,
    document_a: dict[str, Any] | None = None,
    document_b: dict[str, Any] | None = None,
    with_demolished: bool = False,
) -> dict[str, Any]:
    """Run IfcClash over the two files and shape its results, without what is to be demolished unless asked for."""
    from ifcclash.ifcclash import Clasher, ClashSet, ClashSettings, ClashSource

    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    settings = ClashSettings()
    settings.logger = logging.getLogger("ifcclash")
    clasher = Clasher(settings)
    sources: list[ClashSource] = []
    for path, types in ((a, types_a), (b, types_b)):
        source: ClashSource = {"file": str(path)}
        if types:
            source["mode"] = "i"
            source["selector"] = ", ".join(types)
        sources.append(source)
    clash_set: ClashSet = {
        "name": "a-b",
        "a": [sources[0]],
        "b": [sources[1]],
        "mode": "intersection" if mode == "intersection" else "clearance",
        "check_all": True,
        "tolerance": tolerance,
        "clearance": clearance,
        "allow_touching": False,
    }
    started = time.monotonic()
    clasher.clash_sets = [clash_set]
    clasher.clash()

    ifc_a, ifc_b = clasher.ifcs[str(a)], clasher.ifcs[str(b)]
    selected_a, selected_b = _selected(ifc_a, types_a), _selected(ifc_b, types_b)
    shaped_a, shaped_b = set(clasher.groups["a"]["elements"]), set(clasher.groups["b"]["elements"])
    gone_a = set() if with_demolished else _demolished(ifc_a, selected_a)
    gone_b = set() if with_demolished else _demolished(ifc_b, selected_b)
    document_a, document_b = document_a or {}, document_b or {}

    def in_a(guid: str) -> bool:
        """Whether a GlobalId belongs to file A; IfcClash may hand a pair back with the sides swapped."""
        try:
            ifc_a.by_guid(guid)
        except RuntimeError:
            return False
        return True

    def is_gone(first: str, second: str) -> bool:
        """Whether either side is to be demolished, each by its own file: two versions may share the GlobalIds."""
        one, other = (first, second) if in_a(first) else (second, first)
        return one in gone_a or other in gone_b

    together = _of_one_another(ifc_a, ifc_b)
    results: list[Any] = [
        one
        for one in clash_set.get("clashes", {}).values()
        if frozenset((one["a_global_id"], one["b_global_id"])) not in together
        and not is_gone(one["a_global_id"], one["b_global_id"])
    ]
    if mode == "intersection" and len(results) <= max_clashes:
        most = max_clashes + 1 - len(results)
        results += _sharing_faces(clasher, results, in_a, ifc_a, ifc_b, tolerance, most, together, gone_a, gone_b)
    seconds = round(time.monotonic() - started, 3)

    clashes: list[dict[str, Any]] = []
    truncated = False
    for result in results:
        if result["a_ifc_class"] in EXCLUDED or result["b_ifc_class"] in EXCLUDED:
            continue
        if len(clashes) >= SHAPED * max_clashes:
            truncated = True
            break
        kind = KINDS.get(result["type"], "intersection")
        point = [round((p + q) / 2, 4) for p, q in zip(result["p1"], result["p2"], strict=True)]
        distance = float(result["distance"])
        first, second = result["a_global_id"], result["b_global_id"]
        if not in_a(first):
            first, second = second, first
        clashes.append(
            {
                "a": _side(ifc_a, first, document_a),
                "b": _side(ifc_b, second, document_b),
                "kind": kind,
                "depth": round(distance, 4) if kind == "intersection" else None,
                "distance": round(distance, 4) if kind == "clearance" else 0.0,
                "point": point,
                "extent": None,
            }
        )
    sides = {"a": (ifc_a, document_a), "b": (ifc_b, document_b)}
    walls = {key: _walls_of(ifc) for key, (ifc, _) in sides.items()}
    clashes = _by_wall(clashes, walls, together, lambda key, guid: _side(sides[key][0], guid, sides[key][1]))
    if len(clashes) > max_clashes:
        clashes, truncated = clashes[:max_clashes], True
    _mark_twins(ifc_a, ifc_b, clashes)
    return {
        "mode": mode,
        "tolerance": tolerance,
        "clearance": clearance,
        "set_a": len(selected_a) - len(gone_a),
        "set_b": len(selected_b) - len(gone_b),
        "demolished": len(gone_a) + len(gone_b),
        "missing": len(selected_a)
        - len(shaped_a)
        + len(selected_b)
        - len(shaped_b)
        - len(gone_a - shaped_a)
        - len(gone_b - shaped_b),
        "seconds": seconds,
        "count": len(clashes),
        "truncated": truncated,
        "clashes": clashes,
    }


def _types(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="opencde-clash")
    parser.add_argument("a", type=Path)
    parser.add_argument("b", type=Path)
    parser.add_argument("--mode", choices=MODES, default="intersection")
    parser.add_argument("--tolerance", type=float, default=0.001)
    parser.add_argument("--clearance", type=float, default=0.05)
    parser.add_argument("--types-a", type=_types, default=[])
    parser.add_argument("--types-b", type=_types, default=[])
    parser.add_argument("--with-demolished", action="store_true")
    parser.add_argument("--max-clashes", type=int, default=10_000)
    parser.add_argument("--memory-mb", type=int, default=0)
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    keep_stdout_for_the_answer()
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    try:
        report = check(
            args.a,
            args.b,
            mode=args.mode,
            tolerance=args.tolerance,
            clearance=args.clearance,
            types_a=args.types_a,
            types_b=args.types_b,
            max_clashes=args.max_clashes,
            with_demolished=args.with_demolished,
        )
    except Exception as exc:  # the caller reads the last line of stderr
        sys.stderr.write(json.dumps({"error": f"{type(exc).__name__}: {exc}"[:300]}) + "\n")
        return 2
    sys.stdout.write(json.dumps(report, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
