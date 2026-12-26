# This file was generated with the assistance of an AI coding tool.
"""The clash check between two IFC files, in a process of its own (ADR 0019).

``python -m dataregium.ifcgraph.clash A.ifc B.ifc --mode intersection --tolerance 0.002`` lets IfcClash (IfcOpenShell's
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

from dataregium.ifcgraph.clash_sides import CannotCheck, narrowed

TWIN_SECONDS = 60.0  # how long pairs of one class are looked at for parts that are there twice
SHAPED = 10  # how many times the clashes a report keeps are looked at, before a whole's parts become one
MODES = ("intersection", "clearance")
# IfcClash's types, as Dataspatium names them: everything that goes into something is an intersection.
KINDS = {"protrusion": "intersection", "pierce": "intersection", "collision": "intersection", "clearance": "clearance"}
# Elements without a body of their own, left out of a check as Dataspatium leaves them out.
EXCLUDED = ("IfcOpeningElement", "IfcOpeningStandardCase", "IfcVirtualElement", "IfcAnnotation")

_CLASS = re.compile(r"Ifc[A-Za-z0-9]{1,64}")
_RENAMED = ("IfcBuildingElement", "IfcBuiltElement")  # IFC4X3's name for the class of the building's parts

# What is an element of its own also within another, as Dataspatium has it; IfcWall and the others with their subtypes.
ITSELF = (
    "IfcWall",
    "IfcSlab",
    "IfcRoof",
    "IfcCurtainWall",
    "IfcDoor",
    "IfcWindow",
    "IfcStair",
    "IfcRamp",
)
# What is made of slabs when it has no body of its own: a slab right under one is a part of it, not one of ITSELF.
OF_SLABS = ("IfcRoof", "IfcStair", "IfcRamp")
FASTENERS = ("IfcFastener", "IfcMechanicalFastener")
# The representations that are no body, by RepresentationIdentifier.
NO_BODY = {
    "axis",
    "box",
    "footprint",
    "profile",
    "plan",
    "annotation",
    "cog",
    "clearance",
    "lighting",
    "reference",
    "surveypoints",
}


def _classes(ifc: Any, types: list[str]) -> list[str]:
    """The classes as the model's schema writes them. One it does not have fails the check: passed over, a check of
    nothing would answer that there are no clashes."""
    import ifcopenshell

    schema = ifcopenshell.schema_by_name(ifc.schema_identifier)

    def known(name: str) -> str | None:
        try:
            entity = schema.declaration_by_name(name).as_entity()
        except RuntimeError:
            return None
        above = entity
        while above is not None and above.name() != "IfcProduct":
            above = above.supertype()
        return str(entity.name()) if entity is not None and above is not None else None

    named: list[str] = []
    for name in types:
        if (found := known(name)) is None:
            told = name if _CLASS.fullmatch(name) else "what was asked for"
            other = next((new for old, new in (_RENAMED, _RENAMED[::-1]) if old == name and known(new)), None)
            also = f"; it is {other} there" if other else ""
            raise CannotCheck(f"{told} is no class of objects in the model's schema, {ifc.schema_identifier}{also}")
        named.append(found)
    return named


def _selected(ifc: Any, types: list[str]) -> set[Any]:
    """The elements of a file a side of the check covers: the listed classes with their subclasses, or every element with a
    body; never the parts of a type, which say how its occurrences are made, nor what no clash is told of."""
    import ifcopenshell.util.selector

    of_types = _of_types(ifc)
    if types:
        found = set(ifcopenshell.util.selector.filter_elements(ifc, ", ".join(_classes(ifc, types)))) - of_types
        return {element for element in found if element.is_a() not in EXCLUDED}
    elements = set(ifc.by_type("IfcElement")) - set(ifc.by_type("IfcFeatureElement")) - of_types
    return {e for e in elements if not e.is_a("IfcVirtualElement")}


def _of_types(ifc: Any) -> set[Any]:
    """The parts of the types that are made of parts, down to the last."""
    below: dict[int, list[Any]] = {}
    waiting: list[Any] = []
    for relation in ifc.by_type("IfcRelAggregates"):
        parts = list(relation.RelatedObjects or ())
        if relation.RelatingObject is not None:
            below.setdefault(relation.RelatingObject.id(), []).extend(parts)
            if relation.RelatingObject.is_a("IfcTypeObject"):
                waiting += parts
    found: set[Any] = set()
    while waiting:
        part = waiting.pop()
        if part not in found:
            found.add(part)
            waiting += below.get(part.id(), ())
    return found


def _asked(ifc: Any, elements: set[Any], types: list[str] | None) -> str:
    """IfcClash's selector for a side's elements, by the listed classes or one by one (None): with the parts of the
    wholes among them that have no body of their own, or a wall that is built up in parts would be passed over without
    a word."""
    selected = {element.GlobalId for element in elements}
    wholes = _Wholes(ifc)
    parts = {
        part
        for whole, made in (wholes.parts().items() if wholes.bare & selected else ())
        if whole in wholes.bare & selected
        for part in made
    }
    return ", ".join([*(sorted(selected) if types is None else _classes(ifc, types)), *sorted(parts - selected)])


def _clashed(clasher: Any) -> bool:
    """IfcClash run, unless a side has no element with a shape, which it stops at."""
    try:
        clasher.clash()
    except AssertionError:
        return False
    return True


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
    } | _covers(element)


def _covers(element: Any) -> dict[str, Any]:
    """What an insulation lies around, by which its discipline is told: of the installations alone, by
    IfcRelCoversBldgElements or as its part."""
    if not element.is_a("IfcCovering"):
        return {}
    over = [relation.RelatingBuildingElement for relation in getattr(element, "CoversElements", None) or ()]
    over += [relation.RelatingObject for relation in getattr(element, "Decomposes", None) or ()]
    for one in over:
        if one is not None and one.is_a("IfcDistributionElement"):
            return {"covers": {"type": one.is_a(), "name": one.Name}}
    return {}


def _of_one_another(*files: Any) -> set[frozenset[str]]:
    """The pairs that belong in the same place, by GlobalId in either file: a covering and what it covers, such as a
    pipe's insulation, and a whole and its part, however the program related them."""
    pairs = _coverings(*files)
    for ifc in files:
        for kind in ("IfcRelAggregates", "IfcRelNests"):
            for relation in ifc.by_type(kind):
                whole = relation.RelatingObject
                if whole is not None and whole.is_a("IfcElement"):
                    pairs |= {frozenset((whole.GlobalId, part.GlobalId)) for part in relation.RelatedObjects or ()}
    return pairs


def _coverings(*files: Any) -> set[frozenset[str]]:
    """Each covering and what it covers, by GlobalId in either file."""
    pairs: set[frozenset[str]] = set()
    for ifc in files:
        for covers in ifc.by_type("IfcRelCoversBldgElements"):
            covered = covers.RelatingBuildingElement
            pairs |= {frozenset((covered.GlobalId, one.GlobalId)) for one in covers.RelatedCoverings or () if covered}
    return pairs


def _sharing_faces(
    clasher: Any,
    found: list[Any],
    ordered: Callable[[str, str], tuple[str, str]],
    ifc_a: Any,
    ifc_b: Any,
    tolerance: float,
    most: int,
    together: set[frozenset[str]],
    gone_a: set[str],
    gone_b: set[str],
) -> list[dict[str, Any]]:
    """The pairs in the same place, or that overlap between faces they share, which IfcClash's intersection misses
    (``dataregium.ifcgraph.overlap``): at most ``most``, in IfcClash's form."""
    import ifcopenshell.geom

    from dataregium.ifcgraph.overlap import overlap, triangles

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
        first, second = ordered(first, second)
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


class _Wholes:
    """What a file's elements are made of (IfcRelAggregates), by GlobalId, for the rule that a whole and its parts count
    once (SA-356, Dataspatium's as well)."""

    def __init__(self, ifc: Any) -> None:
        self.above: dict[str, str] = {}
        self.kinds: dict[str, Any] = {}
        for relation in ifc.by_type("IfcRelAggregates"):
            whole = relation.RelatingObject
            if whole is None or not whole.is_a("IfcElement"):
                continue
            self.kinds[whole.GlobalId] = whole
            for part in relation.RelatedObjects or ():
                self.above[part.GlobalId], self.kinds[part.GlobalId] = whole.GlobalId, part
        self.bare = {whole for whole in set(self.above.values()) if not _drawn(self.kinds[whole])}
        self.belongs = functools.cache(self._belongs)

    def over(self, guid: str) -> list[str]:
        """Every whole over an element, the nearest first."""
        found: list[str] = []
        while (above := self.above.get(guid)) is not None and above not in found:
            found.append(guid := above)
        return found

    def _itself(self, guid: str) -> bool:
        if guid not in self.kinds or not any(self.kinds[guid].is_a(name) for name in ITSELF):
            return False
        above = self.above.get(guid)
        made_of_slabs = above in self.bare and any(self.kinds[above].is_a(name) for name in OF_SLABS)
        return not (made_of_slabs and self.kinds[guid].is_a("IfcSlab"))

    def _belongs(self, guid: str) -> list[str]:
        """The wholes it is a part of, the nearest first: up to the first of ``ITSELF``, else to the outermost. One of
        ``ITSELF`` is a part of nothing: a door is no part of its wall, but a slab is one of a roof without a body."""
        found: list[str] = []
        if not self._itself(guid):
            for whole in self.over(guid):
                found.append(whole)
                if self._itself(whole):
                    break
        return found

    def home(self, guid: str) -> str:
        return (self.belongs(guid) or [guid])[-1]

    def told_as(self, guid: str, asked: set[str]) -> str:
        """The outermost whole without a body it is a part of, among those asked for, else itself."""
        return next((one for one in reversed(self.belongs(guid)) if one in self.bare and one in asked), guid)

    def parts(self) -> dict[str, set[str]]:
        """The parts of each whole that have a body, down to the last."""
        found: dict[str, set[str]] = {}
        for part in self.above:
            if part not in self.bare and _drawn(self.kinds[part]):
                for whole in self.belongs(part):
                    found.setdefault(whole, set()).add(part)
        return found

    def fastens(self, guid: str) -> bool:
        return guid in self.kinds and any(self.kinds[guid].is_a(name) for name in FASTENERS)


def _drawn(element: Any) -> bool:
    """Whether it has a body of its own, and not only an axis, a box or a symbol on the plan."""
    shapes = getattr(getattr(element, "Representation", None), "Representations", None) or ()
    return any((one.RepresentationIdentifier or "").lower() not in NO_BODY for one in shapes)


def _shaped(ifc: Any, elements: set[Any]) -> set[str]:
    """The GlobalIds of the elements that can be tried: with a body of their own or, for a whole, of their parts."""
    parts = _Wholes(ifc).parts()
    return {one.GlobalId for one in elements if _drawn(one) or one.GlobalId in parts}


def _untried(ifc: Any, elements: set[Any], shaped: set[str], gone: set[str]) -> set[str]:
    """The GlobalIds of what cannot be tried: elements without a shape, and such parts of the elements."""
    wholes = _Wholes(ifc)
    made, asked = wholes.parts(), {one.GlobalId for one in elements}
    bare = {
        part
        for part in wholes.above
        if part not in made and not _drawn(wholes.kinds[part]) and asked & set(wholes.belongs(part)) - gone
    }
    return (asked - shaped | bare) - gone


def _once(
    clashes: list[dict[str, Any]],
    wholes: dict[str, _Wholes],
    asked: dict[str, set[str]],
    coverings: set[frozenset[str]],
    side: Callable[[str, str], dict[str, Any]],
) -> list[dict[str, Any]]:
    """A whole and its parts counted once against the same element. The clashes of the parts of a whole without a body
    are one on the whole, the deepest or the nearest, with the parts in ``parts``. Beside the clash of a whole with a
    body its parts' are left out, counted in ``parts_left_out``; one that a part has alone stays. A whole does not clash
    with its own parts or covering, nor a fastener with what it joins; two parts of one whole are never made one."""
    a, b = wholes["a"], wholes["b"]
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    twins: dict[tuple[str, str], list[tuple[str, str]]] = {}
    inside: list[dict[str, Any]] = []
    for clash in clashes:
        first, second = clash["a"]["guid"], clash["b"]["guid"]
        firsts, seconds = [first, *a.over(first)], [second, *b.over(second)]
        if first != second and (first in seconds or second in firsts):
            continue
        if any(frozenset((one, second)) in coverings for one in firsts) or any(
            frozenset((first, one)) in coverings for one in seconds
        ):
            continue
        clash["parts_left_out"] = 0
        if a.home(first) == b.home(second) and first != second:  # two parts of one whole
            fastened = not clash.get("twin") and (a.fastens(first) or b.fastens(second))
            if clash["kind"] != "clearance" and not fastened and first in asked["a"] and second in asked["b"]:
                inside.append(clash)
            continue
        pair = (a.told_as(first, asked["a"]), b.told_as(second, asked["b"]))
        parts = [
            {"side": key, "global_id": guid, "class": clash[key]["type"], "name": clash[key]["name"]}
            for key, guid, told in (("a", first, pair[0]), ("b", second, pair[1]))
            if guid != told
        ]
        if parts and clash.pop("twin", False):
            twins.setdefault(pair, []).append((first, second))
        kept = merged.setdefault(pair, clash)
        if kept is not clash:
            if (clash["depth"] or 0.0, -clash["distance"]) > (kept["depth"] or 0.0, -kept["distance"]):
                kept |= {key: clash[key] for key in ("depth", "distance", "point")}
        else:
            for key, told in zip(("a", "b"), pair, strict=True):
                if told != clash[key]["guid"]:
                    clash[key] = side(key, told)
        if parts:
            kept["parts"] = kept.get("parts", []) + [part for part in parts if part not in kept.get("parts", [])]
    if twins:
        made = {key: wholes[key].parts() for key in ("a", "b")}
        for pair, found in twins.items():  # a whole is there twice when every part of both is
            met = [{one[at] for one in found} for at in (0, 1)]
            parts = [made[key].get(pair[at], set()) for at, key in enumerate(("a", "b"))]
            if all(parts) and parts[0] <= met[0] and parts[1] <= met[1]:
                merged[pair]["twin"] = True
    left: list[dict[str, Any]] = []
    for pair, clash in merged.items():
        outer = (
            (one, other)
            for one in [*reversed(a.belongs(pair[0])), pair[0]]
            for other in [*reversed(b.belongs(pair[1])), pair[1]]
        )
        whole = next(one for one in outer if one in merged)
        if whole == pair:
            left.append(clash)
        else:
            merged[whole]["parts_left_out"] += 1
    return left + inside


def _mark_twins(ifc_a: Any, ifc_b: Any, clashes: list[dict[str, Any]]) -> None:
    """``twin: true`` on the intersections of two parts of one class that are likely the same part twice."""
    import ifcopenshell.geom

    from dataregium.ifcgraph.overlap import triangles, twins

    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    body = functools.lru_cache(maxsize=256)(lambda ifc, step: triangles(settings, ifc.by_id(step)))
    until = time.monotonic() + TWIN_SECONDS
    for clash in clashes:
        one, other = clash["a"], clash["b"]
        if clash["kind"] != "intersection" or one["type"] != other["type"]:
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
    where: dict[str, Any] | None = None,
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
    sides_asked: list[set[Any]] = []
    for path, types, only in ((a, types_a, (where or {}).get("a")), (b, types_b, (where or {}).get("b"))):
        ifc = clasher.load_ifc(str(path))
        elements = narrowed(ifc, _selected(ifc, types), only)
        source: ClashSource = {"file": str(path)}
        if types or only:
            source["mode"] = "i"
            source["selector"] = _asked(ifc, elements, None if only else types)
        sources.append(source)
        sides_asked.append(elements)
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
    ifc_a, ifc_b = clasher.ifcs[str(a)], clasher.ifcs[str(b)]
    selected_a, selected_b = sides_asked
    shaped_a, shaped_b = _shaped(ifc_a, selected_a), _shaped(ifc_b, selected_b)
    tried = bool(shaped_a and shaped_b) and _clashed(clasher)
    if shaped_a and shaped_b and not tried:  # no shape could be made of a side: of A, unless it came as far as B
        (shaped_b if clasher.groups["a"]["elements"] else shaped_a).clear()
    gone_a = set() if with_demolished else _demolished(ifc_a, selected_a)
    gone_b = set() if with_demolished else _demolished(ifc_b, selected_b)
    document_a, document_b = document_a or {}, document_b or {}

    def ordered(first: str, second: str) -> tuple[str, str]:
        """A pair with side A's element first, by what each side was asked to try, which holds within one model too:
        IfcClash may hand it back with the sides swapped."""
        in_a, in_b = clasher.groups["a"]["elements"], clasher.groups["b"]["elements"]
        swapped = second in in_a and first in in_b and not (first in in_a and second in in_b)
        return (second, first) if swapped else (first, second)

    def is_gone(first: str, second: str) -> bool:
        """Whether either side is to be demolished, each by its own file: two versions may share the GlobalIds."""
        one, other = ordered(first, second)
        return one in gone_a or other in gone_b

    together = _of_one_another(ifc_a, ifc_b)
    results: list[Any] = [
        one
        for one in clash_set.get("clashes", {}).values()
        if frozenset((one["a_global_id"], one["b_global_id"])) not in together
        and not is_gone(one["a_global_id"], one["b_global_id"])
    ]
    if tried and mode == "intersection" and len(results) <= max_clashes:
        most = max_clashes + 1 - len(results)
        results += _sharing_faces(clasher, results, ordered, ifc_a, ifc_b, tolerance, most, together, gone_a, gone_b)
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
        first, second = ordered(result["a_global_id"], result["b_global_id"])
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
    _mark_twins(ifc_a, ifc_b, clashes)
    clashes = _once(
        clashes,
        {key: _Wholes(ifc) for key, (ifc, _) in sides.items()},
        {"a": {one.GlobalId for one in selected_a}, "b": {one.GlobalId for one in selected_b}},
        _coverings(ifc_a, ifc_b),
        lambda key, guid: _side(sides[key][0], guid, sides[key][1]),
    )
    untried_a = _untried(ifc_a, selected_a, shaped_a, gone_a)
    untried_b = _untried(ifc_b, selected_b, shaped_b, gone_b)
    if len(clashes) > max_clashes:
        clashes, truncated = clashes[:max_clashes], True
    return {
        "mode": mode,
        "tolerance": tolerance,
        "clearance": clearance,
        "set_a": len(shaped_a - gone_a),
        "set_b": len(shaped_b - gone_b),
        "demolished": len(gone_a) + len(gone_b),
        "missing": len(untried_a | untried_b) if a == b else len(untried_a) + len(untried_b),
        "seconds": seconds,
        "count": len(clashes),
        "truncated": truncated,
        "clashes": clashes,
    }


def _types(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dataregium-clash")
    parser.add_argument("a", type=Path)
    parser.add_argument("b", type=Path)
    parser.add_argument("--mode", choices=MODES, default="intersection")
    parser.add_argument("--tolerance", type=float, default=0.002)
    parser.add_argument("--clearance", type=float, default=0.05)
    parser.add_argument("--types-a", type=_types, default=[])
    parser.add_argument("--types-b", type=_types, default=[])
    parser.add_argument("--where", type=Path, help="JSON: what each side is narrowed to beside its classes")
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
            where=json.loads(args.where.read_text(encoding="utf-8")) if args.where else None,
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
