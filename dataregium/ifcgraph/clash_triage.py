# This file was generated with the assistance of an AI coding tool.
"""The clashes of a check grouped by the element that has the most of them, with their severity (P-2918).

The rules are Dataspatium's (``src/analysis/clash-triage.js``), so that both answer alike: an element's discipline from
its IFC class, a pipe's by the words of its name and a wall's or a slab's by its model's name; the severity from the
depth; and a beam or a column against another discipline at least major, for the structural engineer to review."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

SEVERITIES = ("critical", "major", "minor")
#: The depths in metres from which a clash is critical or major; a clearance is minor unless the structure is in it.
CRITICAL, MAJOR = 0.1, 0.025

_CLASSES = {
    "str": """IfcBeam IfcColumn IfcFooting IfcPile IfcMember IfcTendon IfcReinforcingBar IfcReinforcingMesh""",
    "shared": """IfcWall IfcWallStandardCase IfcSlab IfcSlabStandardCase IfcPlate""",
    "arc": """IfcDoor IfcWindow IfcRoof IfcStair IfcStairFlight IfcRamp IfcRampFlight IfcRailing IfcCovering
        IfcCurtainWall IfcFurnishingElement IfcFurniture IfcSystemFurnitureElement IfcSpace IfcChimney
        IfcShadingDevice""",
    "hvac": """IfcDuctSegment IfcDuctFitting IfcDuctSilencer IfcAirTerminal IfcAirTerminalBox IfcDamper IfcFan
        IfcAirToAirHeatRecovery IfcUnitaryEquipment IfcCoil IfcFilter IfcHumidifier IfcChiller IfcCoolingTower""",
    "fp": """IfcFireSuppressionTerminal""",
    "ele": """IfcCableCarrierSegment IfcCableCarrierFitting IfcCableSegment IfcCableFitting IfcLightFixture IfcLamp
        IfcElectricAppliance IfcOutlet IfcSwitchingDevice IfcElectricDistributionBoard IfcJunctionBox
        IfcProtectiveDevice IfcTransformer IfcCommunicationsAppliance IfcAudioVisualAppliance IfcSensor IfcAlarm""",
    "pipes": """IfcPipeSegment IfcPipeFitting IfcValve IfcPump IfcTank IfcSanitaryTerminal IfcWasteTerminal
        IfcInterceptor IfcBoiler IfcSpaceHeater IfcFlowMeter IfcStackTerminal""",
}
#: How strongly each discipline speaks for a whole that is told for its parts.
_RANK = ("str", "arc", "drn", "hvac", "plu", "mep", "fp", "ele", "other")
#: Wholes whose class says nothing of who draws what they are made of.
_MADE = frozenset({"IfcRoof", "IfcStair", "IfcRamp"})
_KIND = {name: kind for kind, names in _CLASSES.items() for name in names.split()}
_GENERAL = re.compile(r"IfcFlow|IfcDistribution|IfcEnergyConversion")
_FOLD = re.IGNORECASE | re.ASCII
_DRAIN = re.compile(r"drain|sewer|waste|soil|avlopp|spillvatten|dagvatten|dränering", re.IGNORECASE)
_SPRINKLER = re.compile(r"sprinkl|fire|brand", _FOLD)
_DUCT = re.compile(r"duct|kanal|ventilation|\bluft", _FOLD)
_SUFFIX = re.compile(r"\.(?:ifc|ifczip|ifcxml)\Z", _FOLD)


def _model(words: str, longer: str) -> re.Pattern[str]:
    """A token of a model's name between separators (``PRJ-STR-01``), or a word in it."""
    return re.compile(rf"(?:^|[-_ .])(?:{words})(?:[-_ .]|\Z)|{longer}", re.IGNORECASE)


_MODEL_STR = _model("str|kon|k", "konstruktion|structur|bärande|stomme")
_MODELS = (
    (_model("hvac|v|vent", "ventilation"), "hvac"),
    (_model("vs|plu|plumb", "sanitet|vvs"), "plu"),
    (_model("el|ele|e", "elektr|electric"), "ele"),
    (_model("sp|fp", "sprinkl"), "fp"),
    (_model("arc|ark|a", "arkitekt|architect"), "arc"),
)


def discipline_of(element: dict[str, Any], model_name: str) -> str:
    """An element's discipline; the insulation of a pipe or a duct (``covers``) has that of what it covers."""
    if element.get("covers"):
        return discipline_of(element["covers"], model_name)
    name, model = str(element.get("name") or ""), _SUFFIX.sub("", model_name)
    ifc_class = str(element.get("type") or "")
    kind = _KIND.get(ifc_class)
    if kind == "shared":
        return "str" if _MODEL_STR.search(model) else "arc"
    if kind is not None and kind != "pipes":
        return kind
    if kind is None and _GENERAL.match(ifc_class):
        return "mep"
    if _SPRINKLER.search(name):
        return "fp"
    if _DRAIN.search(name):
        return "drn"
    if kind == "pipes":
        return "plu"
    if _DUCT.search(name):  # a proxy, or a class not listed: the words of its name, then its model's name
        return "hvac"
    if _MODEL_STR.search(model):
        return "str"
    return next((discipline for words, discipline in _MODELS if words.search(model)), "other")


def _speakers(clash: dict[str, Any], side: str) -> list[dict[str, Any]]:
    """What says whose a side is: the parts hit of a roof, a stair, a ramp or a whole that its class and name say
    nothing of, before its model's name does; else the element itself."""
    element = clash[side]
    parts = [
        {"type": part.get("class"), "name": part.get("name")}
        for part in clash.get("parts") or ()
        if part.get("side") == side
    ]
    made = element.get("type") in _MADE or discipline_of(element, "") == "other"
    return parts if parts and made and not element.get("covers") else [element]


def severity_of(clash: dict[str, Any], names: dict[str, str]) -> str:
    """``critical``, ``major`` or ``minor``; ``names`` are the two models' by side."""
    depth = float(clash.get("depth") or 0)
    if clash.get("kind") == "clearance":
        severity = "minor"
    else:
        severity = "critical" if depth >= CRITICAL else "major" if depth >= MAJOR else "minor"
    said = {side: _speakers(clash, side) for side in ("a", "b")}
    a, b = (
        min((discipline_of(one, names.get(side, "")) for one in speakers), key=_RANK.index)
        for side, speakers in said.items()
    )
    structure = [any(_KIND.get(str(one.get("type"))) == "str" for one in speakers) for speakers in said.values()]
    if severity == "minor" and a != b and ((structure[0] and b != "str") or (structure[1] and a != "str")):
        return "major"
    return severity


def _key(element: dict[str, Any]) -> tuple[Any, ...]:
    """An element's own key: its file and its GlobalId, or its STEP id, since two files may hold the same."""
    return element.get("document_id"), element.get("version_index"), element.get("guid") or element.get("id")


def grouped(
    clashes: list[dict[str, Any]], names: dict[str, str], most: int
) -> tuple[list[dict[str, Any]], int, list[int | None]]:
    """The groups, at most ``most`` of them, how many there are in all, and each clash's place among those given.

    A clash belongs to the one of its two elements that has the most clashes, side a's when they have as many, and a
    group's side is the one its element stands on in most of them. The order is the severity, the number of clashes,
    the deepest of them and the element's GlobalId; those without one last, by their STEP id."""
    counts = Counter(_key(clash[side]) for clash in clashes for side in ("a", "b"))
    groups: dict[tuple[Any, ...], dict[str, Any]] = {}
    of: list[tuple[Any, ...]] = []
    for clash in clashes:
        side = "b" if counts[_key(clash["b"])] > counts[_key(clash["a"])] else "a"
        key = _key(clash[side])
        group = groups.setdefault(
            key, {"element": clash[side], "b": 0, "count": 0, "severity": SEVERITIES[-1], "deepest": 0.0}
        )
        group["count"] += 1
        group["b"] += side == "b"
        group["severity"] = min(group["severity"], severity_of(clash, names), key=SEVERITIES.index)
        group["deepest"] = max(group["deepest"], float(clash.get("depth") or 0))
        of.append(key)
    order = sorted(
        groups,
        key=lambda key: (
            SEVERITIES.index(groups[key]["severity"]),
            -groups[key]["count"],
            -groups[key]["deepest"],
            not groups[key]["element"].get("guid"),
            str(groups[key]["element"].get("guid") or ""),
            int(groups[key]["element"].get("id") or 0),
        ),
    )
    place = {key: index for index, key in enumerate(order[:most])}
    said = [
        {
            "element": groups[key]["element"],
            "side": "b" if 2 * groups[key]["b"] > groups[key]["count"] else "a",
            "count": groups[key]["count"],
            "severity": groups[key]["severity"],
        }
        for key in order[:most]
    ]
    return said, len(groups), [place.get(key) for key in of]
