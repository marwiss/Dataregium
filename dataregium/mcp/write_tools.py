# This file was generated with the assistance of an AI coding tool.
"""Dataspatium's write tools as the MCP endpoint offers them (ADR 0028, the design's §2): a copy, kept in step by hand.

A copy of ``src/ai/write-tools.js`` (Dataspatium, branch f43, commit 9dc4f9f of 2026-11-13, unchanged at main
ffd1f6e of 2026-11-22, with its curtain walls and ``set_responsible_party``): the tools' schemas and
descriptions (``TOOLS``), ``build()`` with its checks, which turns one call into one operation in the form
``dataspatium-tools/1`` (the defaults filled in, the numbers checked, the texts cut at 200 characters, an optional
field on the operation only when given), ``call()``, which appends the operation to the open change set with the
refs counted as the app counts them (``new-1``, ``new-2`` … in the order of ``create_wall``, ``create_slab``,
``create_roof``, ``create_opening``, ``define_type``, ``create_element`` and the rooms that ``create_spaces`` lists),
advises the guidance's naming for a set of the model's own and runs ``manage_changeset``, ``describe()`` with the
English lines of the app's catalogue (``src/ui/i18n/en.js``, the keys ``ai.change.*`` and ``party.role.*``), ``unitIn`` (:func:`unit_in`)
and ``toWheel``, which leaves the refs out, since the code that applies the operations (``ifcgraph/ops.py``) counts
them itself. An id is an element's or a type's GlobalId, its STEP id or a ref (F34 a). The server keeps the change set
as a draft (``store/jobs/drafts.py``), whose ``ops`` are this module's. The app's ``withGuids``, which names the
elements of a proposal by GlobalId, and ``summary``, which counts its steps for the app's panel, are not copied.

Against the original only this differs, so that the next copy is a diff away:

- JavaScript's semantics are spelled out where Python's differ: ``String()`` of a number (:func:`_js_number`),
  ``Math.round`` (:func:`_round`), ``slice`` in UTF-16 code units (:func:`_slice`, where a pair cut in half is
  dropped), ``trim()`` and ``\\s`` with JavaScript's white space (:func:`_trim`), and the regular expressions in ASCII
  and anchored at the very end, their ``.`` without a line terminator;
- the person's language is the catalogue's English: the name ``create_spaces`` gives the rooms it names itself is
  ``Room {n}``, and the descriptions are the English lines;
- the server's own step ``change_attribute`` (a post in the change set's ``changes``) lives in ``cs["ops"]`` beside
  the operations, so that ``manage_changeset`` lists and removes it in its order; :func:`describe` describes it, and
  :func:`to_wheel` and :func:`changes` part the two;
- four descriptions and three messages name tools the server does not have: ``set_classification`` says nothing of
  ``search_ifc_class`` and ``search_bsdd`` (a bSDD class's dictionary is still the system), ``create_spaces`` names
  a room's index as a report's rooms give it instead of ``get_topology``, ``create_element`` says nothing of
  ``search_ifc_class`` in its description and in two errors on ``predefined_type``, and ``edit_element`` leaves out
  that ``get_parameters`` reads an element's measures;
- a room of ``create_spaces`` that is a list is no object here, where JavaScript finds the lists' own ``at``; the
  schema lets no such room through;
- ``call()`` answers an error as the app does, ``{"error": …}``, which the endpoint makes a tool error;
"""

from __future__ import annotations

import copy
import itertools
import json
import math
import re
from decimal import Decimal
from typing import Any

import ifc_model_ops
import ifc_model_ops_cli

MAX_OPS = 200
MAX_IDS = 500
#: The tools that hand out refs, as the core lists them; how many each gives is the catalogue's ``ref``
#: (:func:`give_refs`).
CREATES: tuple[str, ...] = tuple(ifc_model_ops._ChangeSet.CREATES)
#: Catalogue 1.6.0's operations on a library of types, which the core takes from the type libraries the server opens
#: (ADR 0038, F260): their library is an id that list_type_libraries gives, checked when the step is added.
LIBRARY_OPS = ("append_type", "update_type", "lift_type", "append_element", "append_flat")
#: Fetches a flat with as many rooms as its zone has in the library's file (catalogue 1.145.0), which only the core opens:
#: the flat's own ref is known here, and no number after it.
FLAT = "append_flat"
_FLAT_NOTE = (
    "how many rooms the flat has is in the library's file, so the refs after the flat's own are not known yet: the "
    "trial of the change set gives each by its number (created)"
)
_LIBRARY_TEXT = (
    " On this server library is the id of a type library that list_type_libraries gives for the project and the "
    "document; a library the change set's document does not reach is refused."
)
ROOF_SHAPES = ("gable", "hip", "shed", "flat", "gambrel", "mansard")  # gambrel and mansard: catalogue 1.14.0
MAX_ROOMS = 200
#: The kinds of define_type: with material layers, and without (a material at most; doors and windows with their
#: geometry).
LAYERED_KINDS = ("wall", "slab", "roof", "covering")
#: The kinds of what is drawn along a line, whose types have a profile (catalogue 1.53.0), and their classes.
RUN_CLASS = {
    "member": "IfcMember",
    "pipe_segment": "IfcPipeSegment",
    "pipe_fitting": "IfcPipeFitting",
    "duct_segment": "IfcDuctSegment",
    "duct_fitting": "IfcDuctFitting",
    "cable_carrier_segment": "IfcCableCarrierSegment",
    "cable_carrier_fitting": "IfcCableCarrierFitting",
    "cable_segment": "IfcCableSegment",
    "cable_fitting": "IfcCableFitting",
}
PROFILED_KINDS = ("column", "beam", *RUN_CLASS)
#: The classes that stand for all of them in IFC2X3, by how their kinds end.
FLOW_CLASS = {"IfcFlowSegment": ("_segment",), "IfcFlowFitting": ("_fitting", "junction_box")}
ELEMENT_KINDS = (
    "column",
    "beam",
    "footing",
    "railing",
    "door",
    "window",
    "curtain_wall",
    *RUN_CLASS,
    "junction_box",  # catalogue 1.86.0
)
TYPE_KINDS = LAYERED_KINDS + ELEMENT_KINDS
#: The type class of each kind (IFC4 and later); slab and roof types are both IfcSlabType, so their names must differ.
TYPE_CLASS = {
    "wall": "IfcWallType",
    "slab": "IfcSlabType",
    "roof": "IfcSlabType",
    "covering": "IfcCoveringType",
    "column": "IfcColumnType",
    "beam": "IfcBeamType",
    "footing": "IfcFootingType",
    "railing": "IfcRailingType",
    "door": "IfcDoorType",
    "window": "IfcWindowType",
    "curtain_wall": "IfcCurtainWallType",
    **{kind: f"{cls}Type" for kind, cls in RUN_CLASS.items()},
    "junction_box": "IfcJunctionBoxType",
}
#: The door OperationTypes and window PartitioningTypes whose geometry IfcOpenShell draws; the first is the default.
DOOR_OPERATIONS = (
    "SINGLE_SWING_LEFT",
    "SINGLE_SWING_RIGHT",
    "DOUBLE_SWING_LEFT",
    "DOUBLE_SWING_RIGHT",
    "DOUBLE_DOOR_SINGLE_SWING",
    "DOUBLE_DOOR_DOUBLE_SWING",
    "SLIDING_TO_LEFT",
    "SLIDING_TO_RIGHT",
    "DOUBLE_DOOR_SLIDING",
    "NOTDEFINED",  # when it is not known how the leaf moves (catalogue 1.58.0)
)
WINDOW_PARTITIONS = (
    "SINGLE_PANEL",
    "DOUBLE_PANEL_VERTICAL",
    "DOUBLE_PANEL_HORIZONTAL",
    "TRIPLE_PANEL_VERTICAL",
    "TRIPLE_PANEL_HORIZONTAL",
    "TRIPLE_PANEL_BOTTOM",
    "TRIPLE_PANEL_TOP",
    "TRIPLE_PANEL_LEFT",
    "TRIPLE_PANEL_RIGHT",
)
#: The classes create_element makes (IfcFurniture is IfcFurnishingElement in IFC2X3), and the define_type kind of
#: those that have one.
ELEMENT_CLASSES = (
    "IfcColumn",
    "IfcBeam",
    "IfcMember",
    "IfcFooting",
    "IfcPile",
    "IfcCovering",
    "IfcRailing",
    "IfcChimney",
    "IfcShadingDevice",
    "IfcSanitaryTerminal",
    "IfcFurniture",
    "IfcFurnishingElement",
    "IfcStair",
    "IfcCurtainWall",
    "IfcRamp",
    "IfcPlate",  # catalogue 1.45.0
    "IfcBuildingElementPart",
    "IfcMechanicalFastener",
)
CLASS_KIND = {
    "IfcColumn": "column",
    "IfcBeam": "beam",
    "IfcFooting": "footing",
    "IfcCovering": "covering",
    "IfcRailing": "railing",
    "IfcCurtainWall": "curtain_wall",
    **{cls: kind for kind, cls in RUN_CLASS.items()},
    "IfcJunctionBox": "junction_box",
}
MAX_RISERS = 60
#: A curtain wall's members' width and depth and its panels' thickness in metres without a type, as the wheel's
#: ``CURTAIN_SIZES``.
CURTAIN_SIZES = {"member_width": 0.05, "member_depth": 0.15, "panel_thickness": 0.03}
#: The most a bay is wide or a row high without a count or a spacing, and the most bays, rows and panels (the wheel's
#: the same).
CURTAIN_SPACING = 1.5
MAX_BAYS = 100
MAX_ROWS = 40
MAX_PANELS = 200
MAX_OUTLINE = 500
MAX_LAYERS = 20
#: IfcMaterial.Category as IfcOpenShell recommends it, and the roles of IfcMaterialLayer.Category (the wheel spells
#: them per schema).
MATERIAL_CATEGORIES = (
    "concrete",
    "steel",
    "aluminium",
    "block",
    "brick",
    "stone",
    "wood",
    "glass",
    "gypsum",
    "plastic",
    "earth",
)
LAYER_ROLES = ("load_bearing", "insulation", "inner_finish", "outer_finish")
#: Pset_*Common.Status: the schema's values for an element's life (the wheel checks them against the template).
STATUSES = ("NEW", "EXISTING", "DEMOLISH", "TEMPORARY")
#: IfcRoleEnum as IFC4 and IFC4X3 spell it, the disciplines that design first (the wheel spells
#: COMMISSIONINGENGINEER as IFC2X3 does there).
ROLES = (
    "ARCHITECT", "STRUCTURALENGINEER", "MECHANICALENGINEER", "ELECTRICALENGINEER", "CIVILENGINEER", "ENGINEER",
    "CONSULTANT", "COSTENGINEER", "COMMISSIONINGENGINEER", "PROJECTMANAGER", "CONSTRUCTIONMANAGER",
    "FIELDCONSTRUCTIONMANAGER", "CONTRACTOR", "SUBCONTRACTOR", "SUPPLIER", "MANUFACTURER", "RESELLER", "CLIENT",
    "OWNER", "BUILDINGOWNER", "BUILDINGOPERATOR", "FACILITIESMANAGER", "USERDEFINED",
)  # fmt: skip
#: Units a value might carry after its number ("40 dB"), in lower case without spaces, as the wheel's ``_CS_UNITS``.
UNITS = frozenset(
    (
        "mm", "cm", "dm", "m", "km", "mm2", "cm2", "dm2", "m2", "km2", "mm²", "cm²", "dm²", "m²", "km²", "mm3", "cm3",
        "dm3", "m3", "mm³", "cm³", "dm³", "m³", "l", "liter", "litre", "g", "kg", "t", "ton", "n", "kn", "pa", "kpa",
        "mpa", "gpa", "db", "dba", "db(a)", "w", "kw", "mw", "wh", "kwh", "mwh", "w/m2k", "w/m²k", "w/(m2k)",
        "w/(m²k)", "w/m2,k", "w/m²,k", "w/(m2·k)", "w/(m²·k)", "w/m²·k", "w/mk", "w/(mk)", "w/m·k", "w/(m·k)",
        "m2k/w", "m²k/w", "°c", "°", "deg", "k", "%", "h", "min", "s", "l/s", "m3/h", "m³/h", "m3/s", "m³/s",
        "kg/m3", "kg/m³", "kg/m2", "kg/m²", "kg/m", "lux", "lx", "st", "pcs", "kr", "sek", "nok", "dkk", "isk", "eur",
        "kgco2e", "kgco2-ekv",
    )
)  # fmt: skip
#: The compound EPSG codes of SWEREF 99 with RH 2000 heights: 5845 (TM) to 5857 (the local zones in the order of 3007
#: to 3018).
RH2000_CODES = (5845, 5857)
#: The fields edit_element takes per kind of element besides name, as the core has them, and the kind a create step
#: makes; a create_element step makes a stair or, where it was given a shape, one of kind shape (:func:`_edit_kind`).
EDITS: dict[str, tuple[str, ...]] = {kind: tuple(fields) for kind, fields in ifc_model_ops._ChangeSet.EDITS.items()}
EDIT_OF = {
    "create_wall": "wall",
    "create_slab": "slab",
    "create_opening": "opening",
    "create_slab_opening": "opening",
    "create_roof": "roof",
    "create_terrain": "terrain",
    "create_footings": "shape",
    "create_coverings": "shape",
}
COPIES = ("copy_elements", "array_elements", "split_wall", "split_segment", "append_element")
EDIT_KINDS = (
    "; ".join(f"{'an' if kind[0] in 'aeiou' else 'a'} {kind} {'takes ' if not index else ''}{', '.join(fields)}"
              for index, (kind, fields) in enumerate(EDITS.items()))
    + "; any element name"
)  # fmt: skip
CHANGE_ATTRIBUTE = "change_attribute"  # the server's own step: a post in `changes`


def _str() -> dict[str, Any]:
    return {"type": ["string", "null"]}


def _num() -> dict[str, Any]:
    return {"type": ["number", "null"]}


def _xy() -> dict[str, Any]:
    return {"type": ["array", "null"], "items": {"type": "number"}}


def _ids() -> dict[str, Any]:
    return {"type": "array", "items": {"type": ["integer", "string"]}}


def _bool() -> dict[str, Any]:
    return {"type": ["boolean", "null"]}


def _outline() -> dict[str, Any]:
    return {"type": ["array", "null"], "items": {"type": "array", "items": {"type": "number"}}}


def _type_ref() -> dict[str, Any]:
    return {"type": ["integer", "string", "null"]}


#: The tools as the providers see them: name, description and the properties of the parameters, in the app's order.
TOOLS: tuple[dict[str, Any], ...] = (
    {
        "name": "create_storeys_and_grid",
        "description": "Add building storeys (name and elevation in metres above the first) and/or a grid to the "
        "change set. Name the storeys with one numbering for the whole project that follows their height from the "
        "lowest up (such as Plan 1, Plan 2 …, a basement below them), and say the entrance level in the description, "
        'such as "Plan 2 (Entré)"; description and long_name (a longer name) are optional, null when not given. The '
        "grid has x_count bays of x_spacing metres along X (axes A, B, …) and y_count bays of y_spacing along Y (axes "
        "1, 2, …), with A1 at (0, 0). A storey that already exists is kept, and gets the description and long_name "
        "given. Either may be null.",
        "properties": {
            "storeys": {
                "type": ["array", "null"],
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "elevation": {"type": "number"},
                        "description": _str(),
                        "long_name": _str(),
                    },
                    "required": ["name", "elevation", "description", "long_name"],
                    "additionalProperties": False,
                },
            },
            "grid": {
                "type": ["object", "null"],
                "properties": {
                    "x_spacing": {"type": "number"},
                    "x_count": {"type": "integer"},
                    "y_spacing": {"type": "number"},
                    "y_count": {"type": "integer"},
                },
                "required": ["x_spacing", "x_count", "y_spacing", "y_count"],
                "additionalProperties": False,
            },
        },
    },
    {
        "name": "define_type",
        "description": "Define a type before the elements that use it. kind is wall (an IfcWallType), slab (an "
        "IfcSlabType), roof (an IfcSlabType ROOF for the roof slabs of create_roof) or covering (an IfcCoveringType), "
        "each with its material layers; or column, beam, footing, railing, door, window or curtain_wall (an "
        "IfcColumnType, IfcBeamType, IfcFootingType, IfcRailingType, IfcDoorType, IfcWindowType or "
        "IfcCurtainWallType; IfcDoorStyle and IfcWindowStyle in IFC2X3) with layers null and, when known, its "
        "material as material and material_category. name is the type's name, such as YV1. layers are its material "
        "layers, each {material, thickness in metres, category, role}: for a wall from its right side to its left as "
        "seen from its start toward its end (so the outside first when the outer walls run counter-clockwise), for a "
        "slab, a roof or a covering from the top down (a cladding from its outer face in). category (and "
        "material_category) is the material's IFC category (concrete, steel, aluminium, block, brick, stone, wood, "
        "glass, gypsum, plastic or earth) and role the layer's (load_bearing, insulation, inner_finish or "
        "outer_finish); give them only when known, else null. predefined_type is the type's PredefinedType from its "
        "class's list, such as SOLIDWALL or PARTITIONING for a wall, FLOOR or BASESLAB for a slab, FLOORING, CEILING "
        "or CLADDING for a covering, PAD_FOOTING or STRIP_FOOTING for a footing and HANDRAIL or GUARDRAIL for a "
        "railing (null: FLOOR for a slab, COLUMN, BEAM, DOOR and WINDOW, NOTDEFINED for the others; a roof type is "
        "ROOF). A door type has operation, its OperationType: SINGLE_SWING_LEFT (the default), SINGLE_SWING_RIGHT, "
        "DOUBLE_SWING_LEFT, DOUBLE_SWING_RIGHT, DOUBLE_DOOR_SINGLE_SWING, DOUBLE_DOOR_DOUBLE_SWING, SLIDING_TO_LEFT, "
        "SLIDING_TO_RIGHT or DOUBLE_DOOR_SLIDING, LEFT with the hinges on the left as seen in the direction it opens. "
        "A window type has partitioning, its PartitioningType: SINGLE_PANEL (the default), DOUBLE_PANEL_VERTICAL, "
        "DOUBLE_PANEL_HORIZONTAL, TRIPLE_PANEL_VERTICAL, TRIPLE_PANEL_HORIZONTAL, TRIPLE_PANEL_BOTTOM, "
        "TRIPLE_PANEL_TOP, TRIPLE_PANEL_LEFT or TRIPLE_PANEL_RIGHT. Both have width and height in metres (null: 0.9 × "
        "2.1 for a door, 1.2 × 1.2 for a window) and lining_depth, the depth of the lining across the wall (at least "
        "0.05 m, the default; the wall's thickness fills the reveal), and get their geometry from these. A curtain "
        "wall type's material and material_category are its frame's, the mullions' and transoms' (null: Aluminium), "
        "panel_material is its panels' glass (null: Glass), member_width and member_depth the members' width in the "
        "façade and depth across it (null: 0.05 and 0.15 m) and panel_thickness the panels' (null: 0.03 m, less than "
        "the depth); predefined_type stays null, and the app gives its panels an IfcPlateType CURTAIN_PANEL and its "
        "mullions and transoms an IfcMemberType MULLION of its name. Answers the ref of the type, which create_wall, "
        "create_slab, create_roof, create_element and create_opening take as type; put shared properties on the type "
        "with set_properties and its ref.",
        "properties": {
            "kind": {"type": "string"},
            "name": {"type": "string"},
            "layers": {
                "type": ["array", "null"],
                "items": {
                    "type": "object",
                    "properties": {
                        "material": {"type": "string"},
                        "thickness": {"type": "number"},
                        "category": _str(),
                        "role": _str(),
                    },
                    "required": ["material", "thickness", "category", "role"],
                    "additionalProperties": False,
                },
            },
            "predefined_type": _str(),
            "material": _str(),
            "material_category": _str(),
            "operation": _str(),
            "partitioning": _str(),
            "width": _num(),
            "height": _num(),
            "lining_depth": _num(),
            "panel_material": _str(),
            "member_width": _num(),
            "member_depth": _num(),
            "panel_thickness": _num(),
        },
    },
    {
        "name": "create_wall",
        "description": "Add a wall on a storey (null: the lowest) from start [x, y] to end [x, y] in metres in the "
        "storey's plane, with its thickness centred on that line and its height from the storey. Defaults: thickness "
        "0.2, height 3. partition true makes a non-load-bearing interior wall (PredefinedType PARTITIONING) when the "
        "wall has no type; otherwise the wall is SOLIDWALL or takes its PredefinedType from the type. With type (the "
        "ref of a define_type wall type, or a wall type's GlobalId or id) the wall takes its thickness from the "
        "type's layers, so leave thickness null. Walls whose lines meet at a corner, or that end on another wall's "
        "line, are joined by the app when the change set is applied: let them meet on their lines, and never lengthen "
        "or overlap them to close a corner. load_bearing is true for a wall that bears load and false for one that "
        "does not, as the brief or the person says; null when they do not say, never assumed. status is NEW, "
        "EXISTING, DEMOLISH or TEMPORARY as the brief says (EXISTING for a wall of an existing building), else null. "
        "The app sets IsExternal itself from the storey's topology. Answers the ref of the wall.",
        "properties": {
            "storey": _str(),
            "start": _xy(),
            "end": _xy(),
            "thickness": _num(),
            "height": _num(),
            "name": _str(),
            "type": _type_ref(),
            "partition": _bool(),
            "load_bearing": _bool(),
            "status": _str(),
        },
    },
    {
        "name": "create_slab",
        "description": "Add a floor slab on a storey, with its top at the storey's elevation. outline is a list of "
        "[x, y] corners in metres, or null to follow the grid's extent. Default thickness 0.25. With type (the ref of "
        "a define_type slab type, or a slab type's GlobalId or id) the slab takes its thickness from the type's "
        "layers, so leave thickness null. load_bearing is true for a slab that bears load and false for one that does "
        "not, as the brief or the person says; null when they do not say, never assumed. status is NEW, EXISTING, "
        "DEMOLISH or TEMPORARY as the brief says, else null. Answers the ref of the slab.",
        "properties": {
            "storey": _str(),
            "outline": _outline(),
            "thickness": _num(),
            "name": _str(),
            "type": _type_ref(),
            "load_bearing": _bool(),
            "status": _str(),
        },
    },
    {
        "name": "create_roof",
        "description": "Add a roof on the walls of a storey (null: the top storey), as an IfcRoof of roof slabs: "
        "shape is gable, hip, shed or flat. outline is the [x, y] corners in metres of the rectangle it covers, or "
        "null for the bounding box of the storey's walls; an outline that is not a rectangle along x and y is "
        "replaced by its bounding box for now. pitch is degrees, more than 0 and at most 75 (defaults: 30 for gable "
        "and hip, 10 for shed; flat ignores it). overhang is metres beyond the outline at the eaves (default 0.4, for "
        "flat 0), thickness metres (default 0.25). ridge is x or y: for gable the direction of the ridge (null: along "
        "the longer side), for shed the axis it falls along, down toward negative x or y (null: y, so to the south "
        "when y points north); hip and flat ignore it. base is the eaves height in metres above the storey (null: the "
        "top of the storey's walls, else 2.7). With type (the ref of a define_type roof type, or a roof type's "
        "GlobalId or id) every roof slab takes its thickness from the type's layers, so leave thickness null. status "
        "is NEW, EXISTING, DEMOLISH or TEMPORARY as the brief says, else null; the app marks the roof external "
        "itself. Answers the ref of the roof.",
        "properties": {
            "storey": _str(),
            "shape": {"type": "string"},
            "outline": _outline(),
            "pitch": _num(),
            "overhang": _num(),
            "thickness": _num(),
            "ridge": _str(),
            "base": _num(),
            "name": _str(),
            "type": _type_ref(),
            "status": _str(),
        },
    },
    {
        "name": "create_opening",
        "description": "Cut an opening in a wall (wall_id: its id or ref), offset metres from the wall's start, width "
        "by height metres, sill metres above the storey, and fill it with a door or a window (fill: door, window or "
        "null). Defaults: width 0.9, height 2.1, sill 0. With type (the ref of a define_type door or window type, or "
        "such a type's GlobalId or id, with fill door or window) the door or window takes its width, height and "
        "geometry from the type, so leave width and height null; it stands flush with the wall's left face as seen "
        "from the wall's start toward its end (the inside of an outer wall drawn counter-clockwise), and a door opens "
        "toward that side, a LEFT door with its hinges at the opening's side nearest the wall's start; side right "
        "turns it around, flush with the right face and opening toward it (side null: left). Answers the ref of the "
        "door or window, or of the opening.",
        "properties": {
            "wall_id": {"type": ["integer", "string"]},
            "offset": _num(),
            "width": _num(),
            "height": _num(),
            "sill": _num(),
            "fill": _str(),
            "name": _str(),
            "type": _type_ref(),
            "side": _str(),
        },
    },
    {
        "name": "create_element",
        "description": "Add a building element that has no tool of its own, of the most specific IFC class: "
        "IfcColumn, IfcBeam, IfcMember, IfcFooting, IfcPile, IfcCovering, IfcRailing, IfcChimney, IfcShadingDevice, "
        "IfcSanitaryTerminal, IfcFurniture (IfcFurnishingElement in IFC2X3), IfcStair for a straight stair or "
        "IfcCurtainWall for a glass façade; never IfcBuildingElementProxy. predefined_type is a value of the class's "
        "list, such as COLUMN; BEAM or LINTEL; STUD or RAFTER; PAD_FOOTING or STRIP_FOOTING; BORED or DRIVEN; "
        "FLOORING, CEILING, CLADDING, ROOFING or INSULATION; HANDRAIL, GUARDRAIL or BALUSTRADE; JALOUSIE or AWNING; "
        "WASHHANDBASIN or TOILETPAN; TABLE or BED; null for NOTDEFINED or the type's, and USERDEFINED only with "
        "object_type. type is the ref of a define_type step of the class's kind (column, beam, footing, covering, "
        "railing or curtain_wall) or a type's GlobalId or id. at is [x, y] metres in the storey's plane, z metres "
        "above the storey and rotation degrees counter-clockwise from x. shape is the body: profile rectangle (x by y "
        "metres), circle (radius) or polygon (outline, [x, y] corners in the storey's plane; at and rotation are then "
        "ignored), extruded depth metres. along z (the default) stands the profile in the plan centred on at and "
        "extrudes it up from z: a column, footing, pile, covering, chimney, sanitary terminal or furniture (give a "
        "footing or a pile a negative z to reach down). along x lays the profile across, centred on a line at height "
        "z, and extrudes it from at in the direction of rotation, x its width and y its height: a beam, member or "
        "railing. A covering with a type takes its depth from the type's layers, so leave depth null. part_of (a ref, "
        "GlobalId or id) makes the element a part of a whole, such as a railing of a stair: aggregated in it and on "
        "its storey, not in the storey itself, so leave storey null. host (only for IfcCovering) is the element or "
        "space it covers. For IfcStair shape is null and stair is the flight: risers (the number of risers, from 2), "
        "riser_height and tread_length in metres, width (default 1), thickness (the waist at right angles to the "
        "slope, at least riser_height; default 0.2) and landing (the length in metres of a landing at the top, or "
        "null); at is the foot of the first riser's middle and rotation the direction it rises, and the last riser is "
        "the front edge of the landing or of the floor above. For IfcCurtainWall at, z, rotation, shape and stair are "
        "null and curtain is the façade, along its axis as a wall is: start and end [x, y] metres in the storey's "
        "plane, height (default 3) and base metres above the storey (default 0), and its even grid: bays, the number "
        "of bays along it, or bay_width, the most a bay is wide in metres, and rows or row_height up it the same way "
        "(both null: 1.5 m); predefined_type is null. The app makes its mullions and transoms (IfcMember MULLION) and "
        "its glass panels (IfcPlate CURTAIN_PANEL) as its parts, with the sizes and materials of its type "
        "(define_type curtain_wall; without one 0.05 × 0.15 m aluminium and 0.03 m glass), and sets its IsExternal "
        "from the topology, where it counts as a wall: let it meet the walls on their lines, as walls meet. Answers "
        "the ref of the element.",
        "properties": {
            "storey": _str(),
            "ifc_class": {"type": "string"},
            "predefined_type": _str(),
            "object_type": _str(),
            "type": _type_ref(),
            "name": _str(),
            "at": _xy(),
            "z": _num(),
            "rotation": _num(),
            "shape": {
                "type": ["object", "null"],
                "properties": {
                    "profile": {"type": "string"},
                    "x": _num(),
                    "y": _num(),
                    "radius": _num(),
                    "outline": _outline(),
                    "depth": _num(),
                    "along": _str(),
                },
                "required": ["profile", "x", "y", "radius", "outline", "depth", "along"],
                "additionalProperties": False,
            },
            "stair": {
                "type": ["object", "null"],
                "properties": {
                    "risers": {"type": ["integer", "null"]},
                    "riser_height": _num(),
                    "tread_length": _num(),
                    "width": _num(),
                    "thickness": _num(),
                    "landing": _num(),
                },
                "required": ["risers", "riser_height", "tread_length", "width", "thickness", "landing"],
                "additionalProperties": False,
            },
            "curtain": {
                "type": ["object", "null"],
                "properties": {
                    "start": _xy(),
                    "end": _xy(),
                    "height": _num(),
                    "base": _num(),
                    "bays": {"type": ["integer", "null"]},
                    "bay_width": _num(),
                    "rows": {"type": ["integer", "null"]},
                    "row_height": _num(),
                },
                "required": ["start", "end", "height", "base", "bays", "bay_width", "rows", "row_height"],
                "additionalProperties": False,
            },
            "part_of": _type_ref(),
            "host": _type_ref(),
        },
    },
    {
        "name": "create_spaces",
        "description": "Create the rooms the walls enclose as spaces (IfcSpace), from the topology of the model as it "
        "stands at this step, so that walls created earlier in the change set count. Each space gets the room's "
        "outline extruded to its height, is aggregated in its storey, gets Qto_SpaceBaseQuantities, and gets space "
        "boundaries to the walls along its edge and to the doors and windows in them (a door created later in such a "
        "wall joins them). storey is the storey's name; null makes every room on every storey with rooms, and then "
        "rooms must be null. rooms lists the rooms: each by at, an [x, y] point inside it in metres in the storey's "
        "plane, or by index, its index among the storey's rooms in a report (the other null), with name from the room "
        "programme (such as Kitchen) and long_name or null; null makes every room, named Room 1, Room 2 … in the "
        "person's language. Give each listed room a number, unique in the building (such as the storey's number and "
        "two digits: 101, 102 … on Plan 1): the number becomes the space's Name, the name its LongName and long_name "
        "its description; with number null the name is the Name and long_name the LongName. room_type is the room's "
        "type when the brief gives one (such as Bedroom), written as ObjectType with PredefinedType USERDEFINED; null "
        "when not given. A room that a space covers already is left out. height is metres (null: up to the next "
        "storey, or the walls' height on the top storey). Answers one ref per listed room, in order; with rooms null "
        "the spaces get no refs.",
        "properties": {
            "storey": _str(),
            "rooms": {
                "type": ["array", "null"],
                "items": {
                    "type": "object",
                    "properties": {
                        "at": _xy(),
                        "index": {"type": ["integer", "null"]},
                        "name": {"type": "string"},
                        "long_name": _str(),
                        "number": _str(),
                        "room_type": _str(),
                        "external": {"type": ["boolean", "null"]},  # catalogue 1.48.0
                        "outline": _outline(),  # catalogue 1.50.0
                    },
                    "required": ["at", "index", "name", "long_name", "number", "room_type", "external", "outline"],
                    "additionalProperties": False,
                },
            },
            "height": _num(),
        },
    },
    {
        "name": "set_properties",
        "description": "Set properties in one property set (pset) on elements or types (ids: ids or refs): properties "
        "is a list of {name, value} with string, number or boolean values. Use IFC's own sets first (Pset_… for "
        "properties, Qto_… for quantities, such as Pset_WallCommon): the app checks them against the schema's "
        "templates when the change set is applied, so give the template's property names; a boolean is true or false, "
        'a measure a number without its unit (40, not "40 dB"; lengths in metres, areas m², volumes m³, angles '
        "degrees), an enumeration one of its values. A set of your own must never start with Pset_ or Qto_: name it "
        "country-origin-project_Name (such as SE-ACME-42_Acoustics), its properties in PascalCase without å, ä or ö, "
        "and its values without units. Never set IsExternal on walls, doors, windows or roofs, which the app sets "
        "from the topology, nor the base quantities, which it computes. Missing sets are created.",
        "properties": {
            "ids": _ids(),
            "pset": {"type": "string"},
            "properties": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}, "value": {"type": ["string", "number", "boolean"]}},
                    "required": ["name", "value"],
                    "additionalProperties": False,
                },
            },
        },
    },
    {
        "name": "set_classification",
        "description": "Classify elements (ids or refs) with a class of the classification system the person names; "
        "never assume a system. The IFC class with its PredefinedType is the classification itself; this adds a "
        "system on top. system is that system's name, name the class name, code its code and uri its address (for a "
        "bSDD class its uri). Written as an IfcClassificationReference under the system's IfcClassification, shared "
        "only when the system, the code and the uri match. edition, source and dictionary_uri describe the system "
        "(its edition, its publisher and the dictionary's address) and are written on its IfcClassification; the same "
        "system with another edition or dictionary_uri is another IfcClassification. For a class in a bSDD "
        "dictionary, take its dictionary as system with its edition, source and dictionary_uri. Never invent a code "
        "or an edition; null when not known.",
        "properties": {
            "ids": _ids(),
            "system": {"type": "string"},
            "name": {"type": "string"},
            "code": _str(),
            "uri": _str(),
            "edition": _str(),
            "source": _str(),
            "dictionary_uri": _str(),
        },
    },
    {
        "name": "assign",
        "description": "Move elements (ids or refs) to a storey (by name) and/or give them a material (by name, "
        "created when missing). Either may be null. category is the material's IFC category (concrete, steel, "
        "aluminium, block, brick, stone, wood, glass, gypsum, plastic or earth), given with the material when known, "
        "else null.",
        "properties": {"ids": _ids(), "storey": _str(), "material": _str(), "category": _str()},
    },
    {
        "name": "edit_element",
        "description": "Change an existing element in place, keeping its GlobalId: id is its id, GlobalId or ref, and "
        "every other field is null to keep it. A wall takes start and end ([x, y] metres in its storey's plane), "
        "thickness, height and type; its openings keep their place along it while its direction stays the same (else "
        "their offset from its start), the app joins it anew with the walls it meets, and the spaces along it follow "
        "the rooms the walls then enclose (the report names one they no longer enclose). A slab takes outline (its "
        "[x, y] corners in metres), thickness and type, its top staying where it is. An opening, or the door or "
        "window in it, takes offset (metres from the wall's start), width, height and sill; the opening and its door "
        "or window change together and must stay within the wall. A roof takes pitch, overhang and base (the eaves' "
        "height above the storey), and its roof slabs follow. Any element takes name. A typed wall or slab takes its "
        "thickness from its type, so give another wall or slab type (define_type) to change it. Change elements with "
        "this instead of deleting and recreating them.",
        "properties": {
            "id": {"type": ["integer", "string"]},
            "name": _str(),
            "start": _xy(),
            "end": _xy(),
            "thickness": _num(),
            "height": _num(),
            "type": _type_ref(),
            "outline": _outline(),
            "offset": _num(),
            "width": _num(),
            "sill": _num(),
            "pitch": _num(),
            "overhang": _num(),
            "base": _num(),
        },
    },
    {
        "name": "transform_elements",
        "description": "Move elements (ids or refs) by dx, dy, dz metres in their storey's plane. A door or window "
        "moves with its opening and must stay within its wall; to slide one along its wall, edit_element with offset "
        "is better. A moved wall takes its doors and windows along, is joined anew with the walls it then meets, and "
        "the spaces along it follow the rooms the walls then enclose; the report names a space they no longer "
        "enclose, which keeps its outline until the person decides. The site, the building and the storeys are never "
        "moved: their place and heights are the whole project's.",
        "properties": {"ids": _ids(), "dx": _num(), "dy": _num(), "dz": _num()},
    },
    {
        "name": "delete_elements",
        "description": "Delete elements (ids or refs) with what depends on them. Only when the person asked for it in "
        "this conversation; confirm must be true to say so, and the person confirms again before approval.",
        "properties": {"ids": _ids(), "confirm": _bool()},
    },
    {
        "name": "set_site",
        "description": "Set the model's place on earth: the site's latitude and longitude in WGS 84 degrees (south "
        "and west negative), its elevation in metres above sea level, and, when the model is drawn in a projected "
        "coordinate system, the map conversion: crs is the EPSG code (such as EPSG:3006 for SWEREF 99 TM), eastings "
        "and northings the coordinates of the model's origin in metres, and rotation the angle in degrees from grid "
        "east (the map's x axis, along the eastings) to the model's X axis, counter-clockwise positive, as "
        "IfcMapConversion measures it (0 when null: the model's X axis points east and its Y axis north). crs, "
        "eastings and northings go together; site_name renames the site. For a building in Sweden prefer the local "
        "SWEREF 99 zone with RH 2000 heights as one compound code, EPSG:5846 to EPSG:5857 for the zones 12 00 to 23 "
        "15 in the order of EPSG:3007 to EPSG:3018 (such as EPSG:5850 for SWEREF 99 18 00 + RH 2000), when the "
        "eastings and northings are in that zone; coordinates in SWEREF 99 TM take EPSG:5845 (TM + RH 2000). Never "
        "convert coordinates between zones yourself: use the code of the coordinates you were given. vertical_datum "
        "is the height system of the elevation when the code does not give one (null: RH 2000 for EPSG:3006 to "
        "EPSG:3018). One call per model is enough: a second call replaces the first.",
        "properties": {
            "latitude": {"type": "number"},
            "longitude": {"type": "number"},
            "elevation": _num(),
            "crs": _str(),
            "eastings": _num(),
            "northings": _num(),
            "rotation": _num(),
            "site_name": _str(),
            "vertical_datum": _str(),
        },
    },
    {
        "name": "set_responsible_party",
        "description": "Set the model's responsible party: the organisation (company or authority) that answers for "
        "this model file, only as the person or the brief names it; never guess one, and never write a person's name. "
        "organization is its name; role its discipline in IFC's list: ARCHITECT, STRUCTURALENGINEER, "
        "MECHANICALENGINEER, ELECTRICALENGINEER, CIVILENGINEER, ENGINEER, CONSULTANT, COSTENGINEER, "
        "COMMISSIONINGENGINEER, PROJECTMANAGER, CONSTRUCTIONMANAGER, FIELDCONSTRUCTIONMANAGER, CONTRACTOR, "
        "SUBCONTRACTOR, SUPPLIER, MANUFACTURER, RESELLER, CLIENT, OWNER, BUILDINGOWNER, BUILDINGOPERATOR, "
        "FACILITIESMANAGER, USERDEFINED (MECHANICALENGINEER for heating, ventilation and plumbing), USERDEFINED with "
        "user_role the role's own name, or null when not given. designation is the short designation the project "
        "gives the party, such as A for the architect, and contact_role whom to contact there as a role, such as "
        "project lead; null when not given. Written in IFC as an IfcActor of the IfcOrganization with its "
        "IfcActorRole, assigned to the IfcProject. One call per model is enough: a second call changes the party.",
        "properties": {
            "organization": {"type": "string"},
            "role": _str(),
            "user_role": _str(),
            "designation": _str(),
            "contact_role": _str(),
        },
    },
    {
        "name": "manage_changeset",
        "description": "The open change set: action list shows its steps, remove_last drops the last step, clear "
        "empties it.",
        "properties": {"action": {"type": "string"}},
    },
)
#: The catalogue of ifc-model-ops (ADR 0036): what the copy above does not have is read from it, never copied.
CATALOGUE: dict[str, Any] = ifc_model_ops.catalogue()
#: The tools since catalogue 1.1.0, each after the tool the catalogue lists them after.
_FROM_CATALOGUE = {
    "set_classification": ("remove_classification",),
    "assign": ("set_material",),
    "set_responsible_party": (
        "set_document",
        "append_type",
        "update_type",
        "change_type",
        "purge_unused",
        "rotate_elements",
        "mirror_elements",
        "copy_elements",
        "lift_type",
        "edit_fill_type",
    ),
}
#: set_group (catalogue 1.15.0) and set_approval (1.17.0) come after set_document, which the catalogue gives the
#: server too.
_FROM_CATALOGUE["set_responsible_party"] = (
    "set_document",
    "set_group",
    "set_approval",
    *_FROM_CATALOGUE["set_responsible_party"][1:],
)
MAX_PARENTS = int(CATALOGUE["limits"]["max_parents"]["value"])
DOCUMENT_TEXT = int(CATALOGUE["limits"]["document_text_length"]["value"])  # set_document's texts (catalogue 1.5.0)
DESCRIPTION_LENGTH = int(CATALOGUE["limits"]["description_length"]["value"])  # an IfcText (catalogue 1.115.0)
LOCATION_LENGTH = int(CATALOGUE["limits"]["location_length"]["value"])
LIBRARY_LENGTH = int(CATALOGUE["limits"]["library_length"]["value"])  # a library's id (catalogue 1.6.0)
MAX_RAMP_LENGTH = float(CATALOGUE["limits"]["max_ramp_length"]["value"])
MAX_RAILING_HEIGHT = float(CATALOGUE["limits"]["max_railing_height"]["value"])  # a railing along an edge (1.12.0)
GROUP_KINDS = tuple(
    CATALOGUE["enums"]["group_kinds"]["values"]
)  # set_group's kinds (catalogue 1.15.0)  # a ramp's length on the plan (1.9.0)
#: The profile sections of create_element's shape (catalogue 1.10.0): IFC's parameterized profiles.
SECTIONS = ("i", "l", "u", "t", "rectangle_hollow", "circle_hollow")
_LOCATION = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*:\S+\Z")  # a URI with its scheme, as the catalogue's pattern
MAX_DENSITY = 30000  # set_material's density, kg/m³: the catalogue's maximum, above the densest metal
RESOURCE_KEYS = ("library", "version", "date", "library_uri", "code", "name", "uri")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


def _closed(schema: Any) -> Any:
    """A schema of the catalogue as the tools give theirs: every object closed, each of its fields required (with
    null where it may be left out)."""
    if isinstance(schema, list):
        return [_closed(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    out = {key: _closed(value) for key, value in schema.items()}
    if isinstance(schema.get("properties"), dict):
        out["required"] = list(schema["properties"])
        out["additionalProperties"] = False
    return out


#: The app's read tools, which this server's MCP endpoint does not have, where a text points to one in brackets.
_READ_TOOLS = re.compile(
    r" \([^()]*\b(?:search_ifc_class|search_bsdd|get_parameters|get_topology|georeference_report)\b[^()]*\)"
)
#: And where a sentence names one, the server's words for it.
_SERVER_WORDS = (
    ("(add_port)", "(create_port)"),
    ("its index in get_topology", "its index among the storey's rooms in a report"),
    (
        "search_bsdd finds a class in a free bSDD dictionary: take its dictionary as system",
        "For a class in a bSDD dictionary take its dictionary as system",
    ),
    (" get_parameters reads an element's current measures.", ""),
    (" as get_parameters gives them", ""),
    ("; get_parameters gives the line it has", ""),
    (", and get_parameters gives it back so", ""),
    ("; get_parameters gives them as holes", ""),
    ("; get_parameters gives them, with the kind stair_railing", ""),
    (" get_parameters gives the space back as clearance.", ""),
    (" get_parameters gives the most height as cut.", ""),
    (" get_parameters reads them and edit_element changes them.", " edit_element changes them."),
)
_ADOPT_GUIDS_TEXT = (
    "Repair of a file that a program exported with new GlobalIds: elements get their earlier GlobalIds back, so that "
    "issues, phases and changes tied to them go on. pairs is [{id, global_id}], the element here and the GlobalId it is "
    "to have; two may change places. Two objects never get the same GlobalId. confirm must be true: ask the person first."
)


def _catalogue_tool(name: str) -> dict[str, Any]:
    (operation,) = [op for op in CATALOGUE["operations"] if op["name"] == name]
    properties = {key: _closed(value) for key, value in operation["tool"]["properties"].items()}
    description = _READ_TOOLS.sub("", str(operation["description"]))
    for app, server in _SERVER_WORDS:
        description = description.replace(app, server)
    if name == "adopt_guids":  # by pairs alone: the server opens no earlier version of a model (catalogue_op)
        properties = {key: properties[key] for key in ("pairs", "confirm")}
        description = _ADOPT_GUIDS_TEXT
    return {"name": name, "description": description, "properties": properties}


#: The catalogue's sentence on set_classification's materials (catalogue 1.4.0), after the copy's description.
_MATERIALS_TEXT = (
    " materials are names of the model's materials: the class goes on every material of each name too, written as an "
    "IfcExternalReferenceRelationship from the same IfcClassificationReference (IFC2X3 has no place for it, which a "
    "note says). Give ids, materials or both; the other null."
)


def _targets(tool: dict[str, Any]) -> dict[str, Any]:
    """A classification tool with ids or materials or both (catalogue 1.4.0): ids may be null, as every field the
    strict schema requires and a call may leave out."""
    properties: dict[str, Any] = {
        "ids": {**_ids(), "type": ["array", "null"]},
        "materials": _catalogue_tool(tool["name"])["properties"]["materials"],
    }
    properties.update((key, value) for key, value in tool["properties"].items() if key not in properties)
    return {**tool, "properties": properties}


def _with_catalogue(tools: tuple[dict[str, Any], ...]) -> tuple[dict[str, Any], ...]:
    """The tools with the catalogue's: its new tools in its order, create_element as it has it (ramps and sections,
    catalogue 1.9.0 and 1.10.0), set_classification's ``parents``, and the classification tools' ``materials``."""
    out: list[dict[str, Any]] = []
    for tool in tools:
        if tool["name"] in ("define_type", "create_roof", "create_element"):  # without the app's read tool
            tool = _catalogue_tool(tool["name"])
            tool["description"] = str(tool["description"]).replace(" (search_ifc_class gives them)", "")
        if tool["name"] == "set_properties":  # every kind of value, on materials and profiles too (catalogue 1.41.0)
            tool = _catalogue_tool("set_properties")
            tool["properties"]["ids"] = {**_ids(), "type": ["array", "null"]}
        if tool["name"] == "set_classification":
            parents = _catalogue_tool("set_classification")["properties"]["parents"]
            tool = {**tool, "properties": {**tool["properties"], "parents": parents}}
            tool = {**_targets(tool), "description": str(tool["description"]) + _MATERIALS_TEXT}
        out.append(tool)
        for name in _FROM_CATALOGUE.get(tool["name"], ()):
            added = _catalogue_tool(name)
            if name in LIBRARY_OPS:
                added = {**added, "description": str(added["description"]) + _LIBRARY_TEXT}
            out.append(_targets(added) if added["name"] == "remove_classification" else added)
    return tuple(out)


#: A door type's light above the leaf, threshold and casings (catalogue 1.63.0).
_DOOR_PARTS = (
    "transom_offset",
    "transom_thickness",
    "threshold_depth",
    "threshold_thickness",
    "casing_depth",
    "casing_thickness",
)
#: The fields the catalogue added to the copy's tools since the copy was made (catalogue 1.17.0, ifc-model-ops
#: 1.21.0) up to ifc-model-ops 1.179.0, as dotted paths: a call that gives one is taken as the catalogue takes it.
SINCE_THE_COPY: dict[str, tuple[str, ...]] = {
    "create_storeys_and_grid": ("building",),
    "define_type": (
        "transom_width",
        "transom_depth",
        *_DOOR_PARTS,
        "leaf_gap",
        "profile.outer_fillet",
        "profile.edge_radius",
    ),
    "edit_fill_type": (*_DOOR_PARTS, "leaf_gap"),
    "create_wall": ("base", "slant", "through", "like"),
    "create_slab": ("slope", "part_of", "falls", "top"),
    "create_roof": ("direction", "pitches"),
    "create_opening": ("depth", "diameter", "operation"),
    "create_element": (
        "railing.inset",
        "railing.sides",
        "railing.wall",
        "railing.start",
        "railing.end",
        "stair.end",
        "stair.max_riser",
        "stair.rise",
        "stair.tread_thickness",
        "stair.riser_thickness",
        "stair.nosing",
        "stair.stringers",
        "stair.spiral",
        "stair.winders",
        "stair.more_turns",
        "shape.path",
        "shape.outer_fillet",
        "shape.edge_radius",
        "shape.bend",
        "shape.alignment",
        "shape.line",
        "ports",
        "nested_in",
    ),
    "create_spaces": ("rooms.external", "rooms.outline"),
    "set_classification": ("profiles", "system_description", "description"),
    "remove_classification": ("profiles",),
    "assign": ("container",),
    "edit_element": (
        "through",
        "slant",
        "straight",
        "slope",
        "falls",
        "level",
        "top",
        "depth",
        "heights",
        "pitches",
        "stair",
        "shape",
        "railing",
        "diameter",
        "lower_pitch",
        "break",
        "follow",
        "uncut",
    ),
    "transform_elements": ("follow",),
    "rotate_elements": ("follow",),
    "set_approval": ("requested_by", "given_by", "objective", "metric"),
    "set_document": ("revision", "created", "revised", "valid_from", "valid_until", "purpose"),
    "set_material": ("description", "rename"),
    "set_group": ("id",),
    "copy_elements": ("about", "angle", "storeys"),
    "delete_elements": ("contents", "container"),
}


#: The fields that name a person, which the server takes from nobody.
_PERSONS = {"set_approval": ("requested_by_person", "given_by_person"), "assign_actor": ("person",)}


def _with_later_fields(tools: tuple[dict[str, Any], ...]) -> tuple[dict[str, Any], ...]:
    """The copy's tools with the fields the catalogue added since (:data:`SINCE_THE_COPY`) that their schemas do not
    name yet, from the catalogue's schema of the tool, after their own, and with the catalogue's text, which tells of
    them."""
    out = []
    for given in tools:
        fields = dict(given["properties"])
        if given["name"] in SINCE_THE_COPY:
            given = {**given, "description": _catalogue_tool(str(given["name"]))["description"]}
        for path in SINCE_THE_COPY.get(str(given["name"]), ()):
            if "." not in path and path not in fields:
                fields[path] = _catalogue_tool(str(given["name"]))["properties"][path]
        out.append({**given, "properties": fields})
    return tuple(out)


def _with_the_rest(tools: tuple[dict[str, Any], ...]) -> tuple[dict[str, Any], ...]:
    """The tools with the catalogue's operations that the copy does not build (catalogue 1.18.0 and later, F280 a),
    each after the operation the catalogue lists it after, with the catalogue's schema and description; they are
    built and checked by the catalogue itself (:func:`catalogue_op`)."""
    out = list(tools)
    names = [str(op["name"]) for op in CATALOGUE["operations"]]
    for index, name in enumerate(names):
        if index and not any(given["name"] == name for given in out):
            after = next(at for at, given in enumerate(out) if given["name"] == names[index - 1])
            added = _catalogue_tool(name)
            if name in LIBRARY_OPS:
                added["description"] = str(added["description"]) + _LIBRARY_TEXT
            out.insert(after + 1, added)
    return tuple(out)


_HAND_BUILT = frozenset(str(given["name"]) for given in _with_catalogue(TOOLS))
TOOLS = _with_the_rest(_with_later_fields(_with_catalogue(TOOLS)))
_BY_NAME = {tool["name"]: tool for tool in TOOLS}
#: The tools the catalogue alone builds and checks (:func:`catalogue_op`).
FROM_CATALOGUE = frozenset(_BY_NAME) - _HAND_BUILT
CATALOGUE_OPERATIONS: dict[str, dict[str, Any]] = {str(op["name"]): op for op in CATALOGUE["operations"]}
_OPERATIONS = CATALOGUE_OPERATIONS


def has(name: str) -> bool:
    return name in _BY_NAME


def tool(name: str) -> dict[str, Any]:
    return _BY_NAME[name]


def summary(name: str) -> str:
    """The catalogue's summary of an operation, without its full stop: the title of a tool the copy has none for."""
    return str(_OPERATIONS[name]["summary"]).rstrip(".")


class WriteToolError(Exception):
    """A call that build() refuses, in the app's words: the AI mends the call."""


class _WholeRefused(WriteToolError):
    """A part_of or host that names a step of a kind the app refuses: refused also where the catalogue would take the
    call (:func:`build`), as the core does not know the change set's steps."""


# -- JavaScript's semantics, where Python's differ ----------------------------------------------------------------

_REF = re.compile(r"new-[0-9]+", re.ASCII)
_DIGITS = re.compile(r"[0-9]+", re.ASCII)
#: An IFC GlobalId: 22 characters of IFC's base 64 (a proposal to a server names elements so; decision F34 a).
GUID = re.compile(r"[0-9A-Za-z_$]{22}", re.ASCII)
_EPSG = re.compile(r"EPSG:[0-9]+", re.ASCII | re.IGNORECASE)
_PLACEHOLDER = re.compile(r"\{(\w+)\}", re.ASCII)
_INDEX = re.compile(r"0|[1-9][0-9]*", re.ASCII)
#: What JavaScript's ``\s`` and ``trim()`` take: its white space and its line terminators.
_JS_SPACE_CHARS = "\t\n\v\f\r   " + "".join(map(chr, range(0x2000, 0x200B))) + "    　﻿"
_JS_SPACE = re.escape(_JS_SPACE_CHARS)  # within a character class
_SPACES = re.compile(f"[{_JS_SPACE}]+")
_SPACES_OR_HYPHENS = re.compile(f"[{_JS_SPACE}-]+")
_SPACES_UNDERSCORES_OR_HYPHENS = re.compile(f"[{_JS_SPACE}_-]+")
_ENUM_VALUE = re.compile(r"[A-Z][A-Z0-9_]*", re.ASCII)
_STANDARD_SET = re.compile(r"(pset|qto)_", re.ASCII | re.IGNORECASE)
#: A number with a unit written after it ("40 dB"), as the app's ``unitIn`` reads it; ``.`` takes no line terminator.
_UNIT_IN = re.compile(
    f"[{_JS_SPACE}]*([-+]?[0-9]+(?:[.,][0-9]+)?(?:[eE][-+]?[0-9]+)?)[{_JS_SPACE}]*"
    f"([^0-9{_JS_SPACE}.,+-][^\n\r  ]*?)[{_JS_SPACE}]*"
)
#: A set of the model's own as the guidance names it: country, origin and project, then the set's name
#: (SE-ACME-42_Acoustics).
OWN_SET = re.compile(r"[A-Z]{2}-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)?(?:_[A-Za-z0-9]+)?", re.ASCII)
_PASCAL = re.compile(r"[A-Z][A-Za-z0-9]*", re.ASCII)


def _trim(value: str) -> str:
    """``value.trim()``."""
    return value.strip(_JS_SPACE_CHARS)


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _double(value: int | float) -> float:
    """A number as JavaScript holds it: a double, infinite beyond the doubles' range."""
    try:
        return float(value)
    except OverflowError:
        return math.inf if value > 0 else -math.inf


def _finite(value: Any) -> bool:
    return _is_number(value) and math.isfinite(_double(value))


def _integer(value: Any) -> bool:
    """``Number.isInteger``."""
    return _finite(value) and math.floor(_double(value)) == _double(value)


def _given(value: Any) -> bool:
    return value is not None and value != ""


def _round(value: float) -> int:
    """``Math.round``: the nearer integer, and a half toward positive infinity."""
    low = math.floor(value)
    return low + 1 if value - low >= 0.5 else low


def _js_number(value: float) -> str:
    """``String(number)``: the shortest digits that read back as the number, without a point when it is whole, in
    fixed notation from 1e-6 to 1e21 and in exponent notation beyond."""
    if value == 0:
        return "0"
    if isinstance(value, int) and abs(value) < 2**53:
        return str(value)
    value = _double(value)
    if not math.isfinite(value):
        return "NaN" if math.isnan(value) else "Infinity" if value > 0 else "-Infinity"
    sign, digits, exponent = Decimal(repr(value)).as_tuple()
    shortest = "".join(str(digit) for digit in digits)
    text = shortest.rstrip("0")  # repr's digits, without the zeros of a whole number's ".0"
    k, n = len(text), len(shortest) + int(exponent)
    if k <= n <= 21:
        body = text + "0" * (n - k)
    elif 0 < n <= 21:
        body = text[:n] + "." + text[n:]
    elif -6 < n <= 0:
        body = "0." + "0" * -n + text
    else:
        body = text[0] + ("." + text[1:] if k > 1 else "") + "e" + ("+" if n - 1 >= 0 else "-") + str(abs(n - 1))
    return ("-" if sign else "") + body


def _string(value: Any) -> str:
    """``String(value)``."""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if _is_number(value):
        return _js_number(value)
    if isinstance(value, list):
        return ",".join("" if item is None else _string(item) for item in value)
    return "null" if value is None else "[object Object]"


def _truthy(value: Any) -> bool:
    """JavaScript's truth: every list and object is true, and only an empty text, zero and null are false."""
    if isinstance(value, list | dict):
        return True
    return bool(value) and not (isinstance(value, float) and math.isnan(value))


def _slice(value: str, length: int) -> str:
    """``value.slice(0, length)``, counted in UTF-16 code units."""
    return value.encode("utf-16-le")[: 2 * length].decode("utf-16-le", errors="ignore")


def _in_js_order(values: dict[str, Any]) -> dict[str, Any]:
    """An object's keys in JavaScript's order: those that are array indexes first, ascending, then the rest as made."""
    indexes = sorted((key for key in values if _INDEX.fullmatch(key) and int(key) < 2**32 - 1), key=int)
    return {key: values[key] for key in [*indexes, *(key for key in values if key not in indexes)]}


def _fill(text: str, **params: Any) -> str:
    """``t(key, params)`` with the line already looked up: each ``{name}`` given replaced, the others kept."""
    return _PLACEHOLDER.sub(lambda m: _string(params[m[1]]) if m[1] in params else m[0], text)


# -- the checks and build() ----------------------------------------------------------------------------------------


def _number(
    args: dict[str, Any],
    key: str,
    *,
    required: bool = False,
    fallback: float | None = None,
    positive: bool = False,
    unit: str = "metres",
) -> Any:
    v: Any = args.get(key)
    if not _given(v):
        if required:
            raise WriteToolError(f"{key} is required ({unit})")
        return fallback
    if not _finite(v):
        raise WriteToolError(f"{key} must be a number ({unit})")
    if positive and v <= 0:
        raise WriteToolError(f"{key} must be greater than zero")
    return v


def _point(v: Any, key: str) -> list[Any]:
    if not isinstance(v, list) or len(v) != 2 or not _finite(v[0]) or not _finite(v[1]):
        raise WriteToolError(f"{key} must be [x, y] in metres")
    return [v[0], v[1]]


def _corner(v: Any, key: str) -> list[Any]:
    """A corner of an outline: [x, y], or [x, y, tx, ty] where the side to the next corner is an arc by [tx, ty]
    (catalogue 1.73.0)."""
    if isinstance(v, list) and len(v) == 4:
        return [*_point(v[:2], key), *_point(v[2:], key)]
    return _point(v, key)


def _text(args: dict[str, Any], key: str, *, required: bool = False, length: int = 200) -> str | None:
    v = args.get(key)
    if not _given(v):
        if required:
            raise WriteToolError(f"{key} is required")
        return None
    return _slice(_string(v), length)


def _resource(v: Any) -> dict[str, Any] | None:
    """set_material's resource: null, or every field of RESOURCE_KEYS as a text or null, with library and name."""
    if not _given(v):
        return None
    if not isinstance(v, dict):
        raise WriteToolError(f"resource is an object {{{', '.join(RESOURCE_KEYS)}}}, or null")
    unknown = [key for key in v if key not in RESOURCE_KEYS]
    if unknown:
        raise WriteToolError(
            f"resource has no field {', '.join(map(str, unknown))}; its fields are {', '.join(RESOURCE_KEYS)}"
        )
    out = {key: _text(v, key) for key in RESOURCE_KEYS}
    if not out["library"] or not out["name"]:
        raise WriteToolError("a resource needs the library's name (library) and its own name (name)")
    if out["date"] and not _DATE.match(out["date"]):
        raise WriteToolError("resource.date is a date, YYYY-MM-DD")
    return out


def _parents(v: Any, code: str | None, name: str | None) -> list[dict[str, Any]] | None:
    """set_classification's parents as the core checks them: null, or a list from the top of the system down of
    {code, name, uri}, each with a code or a name, none repeating another or the class itself."""
    if not _given(v):
        return None
    if not isinstance(v, list):
        raise WriteToolError("parents is a list of {code, name, uri}, from the top of the system down, or null")
    if len(v) > MAX_PARENTS:
        raise WriteToolError(f"at most {MAX_PARENTS} parents")
    if not v:
        return None
    out = []
    for i, p in enumerate(v):
        if not isinstance(p, dict) or any(key not in ("code", "name", "uri") for key in p):
            raise WriteToolError(f"parent {i + 1} is an object {{code, name, uri}}")
        x = {"code": _text(p, "code"), "name": _text(p, "name"), "uri": _text(p, "uri")}
        if not x["code"] and not x["name"]:
            raise WriteToolError(f"parent {i + 1} needs a code or a name")
        out.append(x)
    marks = [f"c:{x['code']}" if x["code"] else f"n:{x['name']}" for x in out]
    if len(set(marks)) != len(marks) or (f"c:{code}" if code else f"n:{name}") in marks:
        raise WriteToolError("each parent is another class: none may repeat another or the class itself")
    return out


def _targets_of(cs: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """set_classification's and remove_classification's targets (catalogue 1.4.0): ids, the names of the model's
    materials, or both, each only when given. The core finds the materials by name and refuses one the model lacks."""
    out: dict[str, Any] = {}
    if _given(a.get("ids")):
        out["ids"] = _id_list(cs, a["ids"])
    materials = a.get("materials")
    if _given(materials):
        if (
            not isinstance(materials, list)
            or not materials
            or any(not isinstance(m, str) or not _trim(m) for m in materials)
        ):
            raise WriteToolError("materials must be a list of the names of the model's materials, or null")
        if len(materials) > MAX_IDS:
            raise WriteToolError(f"at most {MAX_IDS} materials in one step")
        out["materials"] = list(dict.fromkeys(_slice(_trim(m), 200) for m in materials))
    if not out.get("ids") and not out.get("materials"):
        raise WriteToolError(
            "give ids (elements, types or the spatial structure), materials (the names of the model's materials) or "
            "both"
        )
    return out


#: The kinds of a property's value set_properties takes: one value, or a list, bounds, a table, a reference or a
#: complex property (catalogue 1.41.0), whose form the core checks against the property's template.
_PROPERTY_VALUE = (str, bool, int, float, list, dict)


def _complex(properties: dict[str, Any]) -> bool:
    return any(isinstance(value, list | dict) for value in properties.values())


def _property_targets(cs: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """set_properties' targets: ids, materials and profiles (catalogue 1.41.0, by name or STEP id), each only when
    given, and at least one of them."""
    out: dict[str, Any] = {}
    if _given(a.get("ids")):
        out["ids"] = _id_list(cs, a["ids"])
    for key in ("materials", "profiles"):
        given = a.get(key)
        if not _given(given):
            continue
        if not isinstance(given, list) or not given or len(given) > MAX_IDS:
            raise WriteToolError(f"{key} must be a list of at most {MAX_IDS} names or STEP ids, or null")
        if any(isinstance(x, bool) or not isinstance(x, str | int) for x in given):
            raise WriteToolError(f"{key} must be a list of at most {MAX_IDS} names or STEP ids, or null")
        out[key] = [_slice(_trim(x), 200) if isinstance(x, str) else x for x in given]
    if not out:
        raise WriteToolError("give ids (elements or types), materials, profiles, or more than one of them")
    return out


def _id_list(cs: dict[str, Any], v: Any) -> list[Any]:
    if not isinstance(v, list) or not v:
        raise WriteToolError("ids must be a list of element ids or refs")
    if len(v) > MAX_IDS:
        raise WriteToolError(f"at most {MAX_IDS} ids in one step")
    return [_id_or_ref(cs, x, "ids") for x in v]


def _id_or_ref(cs: dict[str, Any], x: Any, key: str) -> Any:
    refs = cs["refs"]
    if isinstance(x, str) and _REF.fullmatch(x):
        # After a flat the core says whether there is one.
        if int(x[4:]) < 1 or (int(x[4:]) > refs and not _after_flat(cs)):
            within = f"new-1 to new-{refs}" if refs else "none yet"
            raise WriteToolError(f"{x} is not a ref of this change set ({within})")
        return x
    n = int(x) if isinstance(x, str) and _DIGITS.fullmatch(x) else x
    if isinstance(n, str) and GUID.fullmatch(n):
        return n
    if not _integer(n) or n < 1:
        raise WriteToolError(f"{key} must hold element ids (integers), GlobalIds or refs (new-1, …)")
    return int(n)


def _after_flat(cs: dict[str, Any]) -> bool:
    """Whether a step of the change set fetches a flat, after which the refs are numbered by what its file holds."""
    return any(op["tool"] == FLAT for op in cs["ops"])


def _corners(points: list[list[Any]]) -> list[list[Any]]:
    """[x, y] corners without a repeat of the first one at the end: the wheel closes an outline on its first point
    (GEM111)."""
    out = list(points)
    while len(out) > 1 and out[-1][0] == out[0][0] and out[-1][1] == out[0][1]:
        out.pop()
    return out


def _bounds(points: list[list[Any]]) -> list[float]:
    """The bounding box [x0, y0, x1, y1] of [x, y] points."""
    box = [math.inf, math.inf, -math.inf, -math.inf]
    for p in points:
        box = [min(box[0], p[0]), min(box[1], p[1]), max(box[2], p[0]), max(box[3], p[1])]
    return box


def _rectangular(points: list[list[Any]]) -> bool:
    """Whether [x, y] points are the four corners of their bounding box (a closing corner may repeat the first)."""
    last = points[-1]
    p = points[:-1] if len(points) > 4 and last[0] == points[0][0] and last[1] == points[0][1] else points
    if len(p) != 4:
        return False
    x0, y0, x1, y1 = _bounds(p)

    def side(v: float, lo: float, hi: float) -> str:
        return "lo" if abs(v - lo) < 1e-3 else "hi" if abs(v - hi) < 1e-3 else ""

    hit = {side(q[0], x0, x1) + "," + side(q[1], y0, y1) for q in p}
    return len(hit) == 4 and all(not k.startswith(",") and not k.endswith(",") for k in hit)


def _outline_of(a: dict[str, Any]) -> list[list[Any]] | None:
    if not _given(a.get("outline")):
        return None
    return _corners([_corner(p, "outline") for p in a["outline"]]) if isinstance(a["outline"], list) else None


def _is_ref(x: Any) -> bool:
    return isinstance(x, str) and _REF.fullmatch(x) is not None


def _layers_thickness(layers: list[dict[str, Any]]) -> float:
    """The total of a type's layers in metres."""
    total = 0.0
    for layer in layers:
        total += _double(layer["thickness"])
    return _round(total * 1e6) / 1e6 if math.isfinite(total * 1e6) else total


def _type_of(cs: dict[str, Any], a: dict[str, Any], kind: str, tool: str) -> dict[str, Any] | None:
    """The type a create step names, as {ref, thickness}: the ref of a define_type step of the kind, checked here and
    with its layers' thickness, or a type's id or GlobalId in the model, which the wheel checks (thickness null); null
    without a type."""
    if not _given(a.get("type")):
        return None
    ref = _id_or_ref(cs, a["type"], "type")
    if not _is_ref(ref):
        return {"ref": ref, "thickness": None}
    found = next((op for op in cs["ops"] if op.get("ref") == ref), None)
    if not found or found["tool"] != "define_type":
        raise WriteToolError(f"type {ref} is not a type; give the ref of a define_type step, or a type's id")
    if found["kind"] != kind:
        raise WriteToolError(f"type {ref} is a {found['kind']} type; {tool} takes a {kind} type")
    return {"ref": ref, "thickness": _layers_thickness(found["layers"])}


def _typed_thickness(a: dict[str, Any], typed: dict[str, Any]) -> Any:
    """A typed step's thickness: the layers', which a thickness given must match (within half a millimetre)."""
    own = _number(a, "thickness", positive=True)
    if own is not None and typed["thickness"] is not None and abs(own - typed["thickness"]) > 0.0005:
        raise WriteToolError(
            f"thickness {_fmt(own)} m differs from the {_fmt(typed['thickness'])} m of the layers of type "
            f"{_string(typed['ref'])}; leave thickness null"
        )
    return typed["thickness"] if typed["thickness"] is not None else own


def _common(a: dict[str, Any], op: dict[str, Any], bearing: bool) -> dict[str, Any]:
    """The load_bearing (walls and slabs) and status of a create step, checked and put on the op only when given: the
    wheel writes them in the common set, on the type when every occurrence agrees. A partition is not load-bearing."""
    if bearing and _given(a.get("load_bearing")):
        if not isinstance(a["load_bearing"], bool):
            raise WriteToolError("load_bearing must be true, false or null (not given)")
        if a["load_bearing"] and a.get("partition") is True:
            raise WriteToolError(
                "partition true makes a non-load-bearing wall; leave partition null for a load-bearing wall"
            )
        op["load_bearing"] = a["load_bearing"]
    if _given(a.get("status")):
        status = _trim(_string(a["status"])).upper()
        if status not in STATUSES:
            raise WriteToolError(f"status must be {', '.join(STATUSES)} or null")
        op["status"] = status
    return op


def unit_in(value: Any) -> list[str] | None:
    """[number, unit] of a text that is a number with its unit written after it ("40 dB"); null otherwise."""
    if not isinstance(value, str):
        return None
    m = _UNIT_IN.fullmatch(value)
    return [m[1], m[2]] if m and _SPACES.sub("", m[2]).lower() in UNITS else None


def _standard_set(pset: str) -> bool:
    """Whether a set is IFC's own (Pset_…, Qto_…), which the wheel checks against the schema's templates."""
    return _STANDARD_SET.match(pset) is not None


def _own_set_advice(op: dict[str, Any]) -> str | None:
    """Advice, not a refusal, for a set of the model's own: the guidance's naming (country-origin-project_Name) and
    PascalCase property names in plain letters; null when both are kept."""
    if _standard_set(op["pset"]):
        return None
    tips = []
    if not OWN_SET.fullmatch(op["pset"]):
        tips.append(
            "name a set of your own country-origin-project_Name in letters a-z, digits and hyphens, such as "
            f"SE-ACME-42_Acoustics, rather than {op['pset']}"
        )
    odd = [name for name in op["properties"] if not _PASCAL.fullmatch(name)]
    if odd:
        tips.append(
            "give its properties PascalCase names without spaces, å, ä or ö, such as SoundReduction, rather than "
            + ", ".join(odd)
        )
    return f"advice: {'; '.join(tips)}. Use IFC's own sets (Pset_…) first when one has the property." if tips else None


def _storey_texts(s: dict[str, Any], op: dict[str, Any]) -> dict[str, Any]:
    """A storey's optional description and long_name on its operation, each only when given, so that older change
    sets keep their form."""
    for key, length in (("description", DESCRIPTION_LENGTH), ("long_name", 200)):
        v = _text(s, key, length=length)
        if v and _trim(v):
            op[key] = _trim(v)
    return op


def _room_extras(r: dict[str, Any], room: dict[str, Any]) -> dict[str, Any]:
    """A listed room's optional number and room_type on its operation, each only when given: with a number the wheel
    names the space by it, with the name as its long name."""
    number = _slice(_trim(_string(r["number"])), 60) if _given(r.get("number")) else ""
    if number:
        room["number"] = number
    room_type = _text(r, "room_type")
    if room_type and _trim(room_type):
        room["room_type"] = _trim(room_type)
    return room


def _vertical_datum(a: dict[str, Any], crs: str | None, op: dict[str, Any]) -> dict[str, Any]:
    """set_site's optional vertical_datum on its operation, only when given: the height system of the elevation for a
    code without heights. A compound code names its own, so RH 2000 with one is dropped and another refused."""
    v = _text(a, "vertical_datum")
    datum = _trim(v) if v else ""
    if not datum:
        return op
    if not crs:
        raise WriteToolError("vertical_datum goes with a crs, such as EPSG:3006 with RH 2000")
    code = int(crs[5:])
    if RH2000_CODES[0] <= code <= RH2000_CODES[1]:
        if _SPACES.sub("", datum).upper() == "RH2000":
            return op
        raise WriteToolError(
            f"{crs.upper()} gives its heights in RH 2000 already; leave vertical_datum null, or give the plan code "
            f"EPSG:{code - 2839} with this vertical_datum"
        )
    op["vertical_datum"] = _slice(datum, 60)
    return op


def _edit_kind(made: dict[str, Any] | None) -> str | None:
    """The kind of element a step of this change set made, of those edit_element measures; None for another."""
    if made and made["tool"] == "create_element":
        if (made.get("railing") or {}).get("wall") is not None:
            return "handrail"
        return "stair" if made.get("ifc_class") == "IfcStair" else "shape" if made.get("shape") else None
    return EDIT_OF.get(made["tool"]) if made else None


def _edit_op(cs: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """An edit_element step: only the fields given, checked as the create steps check them, of one kind of element
    (EDITS) and, for an element of this change set, of its kind; a type's ref must be a wall or slab type, whose layers
    give the thickness."""
    if not _given(a.get("id")):
        raise WriteToolError("id is required: the element's id, GlobalId or ref (new-1, …)")
    op: dict[str, Any] = {"tool": "edit_element", "id": _id_or_ref(cs, a["id"], "id")}
    label = _text(a, "name")
    if label is not None and not _trim(label):
        raise WriteToolError("name must not be empty; null keeps it")
    if label is not None:
        op["name"] = _trim(label)
    if _given(a.get("start")):
        op["start"] = _point(a["start"], "start")
    if _given(a.get("end")):
        op["end"] = _point(a["end"], "end")
    if op.get("start") and op.get("end"):
        if math.hypot(op["end"][0] - op["start"][0], op["end"][1] - op["start"][1]) < 0.01:
            raise WriteToolError("start and end are the same point")
    if _given(a.get("outline")):
        outline = _corners([_corner(p, "outline") for p in a["outline"]]) if isinstance(a["outline"], list) else None
        if not outline or len(outline) < 3:
            raise WriteToolError("outline must be at least three [x, y] points, or null to keep it")
        op["outline"] = outline
    for key in ("thickness", "height", "width"):
        v = _number(a, key, positive=True)
        if v is not None:
            op[key] = v
    for key in ("offset", "sill", "base"):
        v = _number(a, key)
        if v is not None:
            op[key] = v
    pitch = _number(a, "pitch", unit="degrees")
    if pitch is not None and (pitch <= 0 or pitch > 75):
        raise WriteToolError("pitch must be more than 0 and at most 75 degrees")
    if pitch is not None:
        op["pitch"] = pitch
    overhang = _number(a, "overhang")
    if overhang is not None and overhang < 0:
        raise WriteToolError("overhang must be zero or more (metres)")
    if overhang is not None:
        op["overhang"] = overhang
    measures = [key for key in op if key not in ("tool", "id", "name")] + (["type"] if _given(a.get("type")) else [])
    measures += [  # the catalogue checks them; follow says how a wall's new ends are taken, and measures nothing
        key for key in SINCE_THE_COPY["edit_element"] if key != "follow" and _given(a.get(key))
    ]
    if not measures and label is None:
        raise WriteToolError(f"nothing to change: {EDIT_KINDS}; give at least one, and null for the rest")
    kinds = [kind for kind, fields in EDITS.items() if all(m in fields for m in measures)]
    if measures and not kinds:
        raise WriteToolError(f"{', '.join(measures)} do not go together: {EDIT_KINDS}")
    made = _step_of(cs, op["id"])
    own = _edit_kind(made)
    if made and made["tool"] in COPIES:  # of whatever kind the copied one is: the core says
        made = None
    if made and measures and own not in kinds:
        takes = EDITS[own] if own else None
        raise WriteToolError(
            f"{op['id']} is made by {made['tool']}, so it takes {', '.join(takes) + ' or name' if takes else 'only name'}"
        )
    if own:
        kinds = [own]
    if _given(a.get("type")):
        kind = kinds[0] if len(kinds) == 1 else None
        ref = _id_or_ref(cs, a["type"], "type")
        if _is_ref(ref):
            found = next((o for o in cs["ops"] if o.get("ref") == ref), None)
            if not found or found["tool"] != "define_type":
                raise WriteToolError(f"type {ref} is not a type; give the ref of a define_type step, or a type's id")
            if found["kind"] not in kinds:
                raise WriteToolError(
                    f"type {ref} is a {found['kind']} type; edit_element gives "
                    f"{'a ' + kind if kind else 'a wall or a slab'} a type of its own kind"
                )
            layers = _layers_thickness(found["layers"])
            if "thickness" in op and abs(op["thickness"] - layers) > 0.0005:
                raise WriteToolError(
                    f"thickness {_fmt(op['thickness'])} m differs from the {_fmt(layers)} m of the layers of type "
                    f"{ref}; leave thickness null"
                )
            op["thickness"] = layers
        op["type"] = ref
    return op


def _either(words: tuple[str, ...] | list[str]) -> str:
    """'a, b or c'."""
    return ", ".join(words[:-1]) + " or " + words[-1]


def _step_of(cs: dict[str, Any], ref: Any) -> dict[str, Any] | None:
    """A ref of this change set and the step that made it (a space of create_spaces by its refs, an item of
    create_elements as the step it stands for), or null for an id or GlobalId."""
    if not _is_ref(ref):
        return None
    found = next((op for op in cs["ops"] if op.get("ref") == ref or ref in (op.get("refs") or [])), None)
    if found and found["tool"] == MANY:
        item = found["items"][found["refs"].index(ref)]
        return {**(found.get("common") or {}), **item, "tool": found["operation"], "ref": ref}
    return found


def _fill_type(cs: dict[str, Any], a: dict[str, Any], fill: str | None) -> dict[str, Any] | None:
    """The door or window type of create_opening, as {ref, fill, width, height}: a define_type ref of kind door or
    window with its size, or a type of the model, whose size the wheel reads (fill must then be given); null without
    a type."""
    if not _given(a.get("type")):
        return None
    ref = _id_or_ref(cs, a["type"], "type")
    found = _step_of(cs, ref)
    if not _is_ref(ref):
        if not fill:
            raise WriteToolError("with a type of the model, give fill door or window")
        return {"ref": ref, "fill": fill, "width": None, "height": None}
    if not found or found["tool"] != "define_type":
        raise WriteToolError(
            f"type {ref} is not a type; give the ref of a define_type step, or a type's id or GlobalId"
        )
    if found["kind"] not in ("door", "window"):
        raise WriteToolError(f"type {ref} is a {found['kind']} type; create_opening takes a door or window type")
    if fill and fill != found["kind"]:
        raise WriteToolError(f"type {ref} is a {found['kind']} type, so fill must be {found['kind']} or null")
    return {"ref": ref, "fill": found["kind"], "width": found["width"], "height": found["height"]}


def _fill_size(a: dict[str, Any], typed: dict[str, Any], key: str) -> Any:
    """A typed opening's width or height: the type's, which one given must match; null for a type of the model
    without one given."""
    own = _number(a, key, positive=True)
    if own is not None and typed[key] is not None and abs(own - typed[key]) > 0.0005:
        raise WriteToolError(
            f"{key} {_fmt(own)} m differs from the {_fmt(typed[key])} m of type {_string(typed['ref'])}; leave width "
            "and height null"
        )
    return typed[key] if typed[key] is not None else own


def _element_type(cs: dict[str, Any], a: dict[str, Any], cls: str) -> dict[str, Any] | None:
    """The type of create_element, as {ref, kind, thickness, member_width}: a define_type ref of the class's kind (a
    covering's with its layers' thickness, a curtain wall's with its members' width), or a type of the model, which the
    wheel checks; null without a type."""
    if not _given(a.get("type")):
        return None
    ref = _id_or_ref(cs, a["type"], "type")
    kind = CLASS_KIND.get(cls)
    if not _is_ref(ref):
        return {"ref": ref, "kind": kind, "thickness": None, "member_width": None}
    found = _step_of(cs, ref)
    if not found or found["tool"] != "define_type":
        raise WriteToolError(
            f"type {ref} is not a type; give the ref of a define_type step, or a type's id or GlobalId"
        )
    if cls in FLOW_CLASS and found["kind"].endswith(FLOW_CLASS[cls]):
        kind = found["kind"]
    if not kind:
        raise WriteToolError(
            f"define_type makes no type for {cls}; give a type of the model by its GlobalId or id, or null"
        )
    if found["kind"] != kind:
        raise WriteToolError(f"type {ref} is a {found['kind']} type; {cls} takes a {kind} type")
    return {
        "ref": ref,
        "kind": kind,
        "thickness": _layers_thickness(found["layers"]) if found["layers"] else None,
        "member_width": found.get("member_width") or None,
        "profile": found.get("profile") or None,
    }


def _curtain_count(count: Any, spacing: Any, span: float) -> int:
    """How many bays (or rows) divide a span evenly: the count, else as many as keep each within the spacing (the
    wheel's ``curtain_count``)."""
    if _integer(count):
        return count
    return max(1, math.ceil(span / (spacing if _finite(spacing) and spacing > 0 else CURTAIN_SPACING) - 1e-9))


def _curtain_grid(c: dict[str, Any]) -> list[int]:
    """A curtain's [bays, rows]."""
    span = math.hypot(c["end"][0] - c["start"][0], c["end"][1] - c["start"][1])
    return [_curtain_count(c["bays"], c["bay_width"], span), _curtain_count(c["rows"], c["row_height"], c["height"])]


def _curtain_of(c: Any, typed: dict[str, Any] | None) -> dict[str, Any]:
    """create_element's curtain, checked: the axis from start to end, height and base, and per direction a count or a
    spacing (both null: CURTAIN_SPACING), with room for the panels between members of the type's width (or the
    default)."""
    if not isinstance(c, dict):
        raise WriteToolError(
            "an IfcCurtainWall needs curtain: {start, end, height, base, bays, bay_width, rows, row_height}"
        )
    start = _point(c.get("start"), "curtain.start")
    end = _point(c.get("end"), "curtain.end")
    length = math.hypot(end[0] - start[0], end[1] - start[1])
    if length < 0.3:
        raise WriteToolError("curtain.start and curtain.end must be at least 0.3 m apart")
    out: dict[str, Any] = {
        "start": start,
        "end": end,
        "height": _prefixed("curtain.", _number, c, "height", fallback=3, positive=True),
        "base": _prefixed("curtain.", _number, c, "base", fallback=0),
        "bays": None,
        "bay_width": None,
        "rows": None,
        "row_height": None,
    }
    if out["height"] > 200:
        raise WriteToolError("curtain.height must be at most 200 m")
    for count_key, spacing_key, span, most in (
        ("bays", "bay_width", length, MAX_BAYS),
        ("rows", "row_height", out["height"], MAX_ROWS),
    ):
        if _given(c.get(count_key)) and _given(c.get(spacing_key)):
            raise WriteToolError(f"give curtain.{count_key} or curtain.{spacing_key}, not both")
        if _given(c.get(count_key)):
            if not _integer(c[count_key]) or c[count_key] < 1 or c[count_key] > most:
                raise WriteToolError(f"curtain.{count_key} must be a whole number from 1 to {most}")
            out[count_key] = c[count_key]
            continue
        spacing = out[spacing_key] = _prefixed(
            "curtain.", _number, c, spacing_key, fallback=CURTAIN_SPACING, positive=True
        )
        n = _curtain_count(None, spacing, span)
        if n > most:
            raise WriteToolError(
                f"curtain.{spacing_key} {_fmt(spacing)} m divides {_fmt(span)} m into {n}; at most {most}, so give a "
                "larger spacing"
            )
    n, m = _curtain_grid(out)
    if n * m > MAX_PANELS:
        raise WriteToolError(
            f"{n} bays by {m} rows are {n * m} panels; at most {MAX_PANELS} in one curtain wall, so give fewer or make "
            "several"
        )
    w = typed["member_width"] if typed and typed.get("member_width") else CURTAIN_SIZES["member_width"]
    width = (length - w) / n - w
    high = (out["height"] - w) / m - w
    if width < 0.05 or high < 0.05:
        raise WriteToolError(
            f"the panels would be {_fmt(width)} m wide and {_fmt(high)} m high between members {_fmt(w)} m wide; give "
            "fewer bays or rows"
        )
    return out


def _prefixed(prefix: str, read: Any, *args: Any, **kwargs: Any) -> Any:
    """A check of a field of a nested object, its error prefixed with the object's name (``shape.``, ``stair.``)."""
    try:
        return read(*args, **kwargs)
    except WriteToolError as exc:
        raise WriteToolError(prefix + str(exc)) from None


def _shape_of(s: Any, typed: dict[str, Any] | None) -> dict[str, Any]:
    """create_element's shape, checked; its depth from a covering type's layers."""
    if not isinstance(s, dict):
        raise WriteToolError("shape must be {profile, x, y, radius, outline, depth, along}")
    profile = _trim(_string(s["profile"])).lower() if _given(s.get("profile")) else ""
    along = _trim(_string(s["along"])).lower() if _given(s.get("along")) else "z"
    if along not in ("z", "x"):
        raise WriteToolError(
            "shape.along must be z (standing, extruded up from z) or x (lying, extruded in the direction of rotation)"
        )
    out: dict[str, Any] = {
        "profile": profile, "x": None, "y": None, "radius": None, "outline": None, "depth": None, "along": along
    }  # fmt: skip
    if profile == "type":  # the profile of the element's column or beam type (catalogue 1.11.0)
        if not typed:
            raise WriteToolError(
                "shape.profile type takes the profile of the element's column or beam type; give type, or a shape of "
                "its own"
            )
        if "profile" in typed and typed["profile"] is None:
            raise WriteToolError(
                f"type {_string(typed['ref'])} carries no profile; give define_type a profile, or the element a "
                "shape of its own"
            )
        out["depth"] = _prefixed("shape.", _number, s, "depth", required=True, positive=True)
        if out["depth"] > 200:
            raise WriteToolError("shape.depth must be at most 200 m")
        return out
    if profile == "rectangle":
        out["x"] = _prefixed("shape.", _number, s, "x", required=True, positive=True)
        out["y"] = _prefixed("shape.", _number, s, "y", required=True, positive=True)
    elif profile == "circle":
        out["radius"] = _prefixed("shape.", _number, s, "radius", required=True, positive=True)
    elif profile in SECTIONS:
        out.update(_section_of(s, profile))
    elif profile == "polygon":
        if along != "z":
            raise WriteToolError("a polygon is an outline in the plan, so shape.along must be z")
        if not isinstance(s.get("outline"), list):
            raise WriteToolError("shape.outline must be [x, y] corners in metres in the storey's plane")
        out["outline"] = _corners([_corner(p, "shape.outline") for p in s["outline"]])
        if len(out["outline"]) < 3 or len(out["outline"]) > MAX_OUTLINE:
            raise WriteToolError(f"shape.outline must be 3 to {MAX_OUTLINE} different [x, y] corners")
    else:
        raise WriteToolError(
            "shape.profile must be rectangle, circle, polygon, i, l, u, t, rectangle_hollow, circle_hollow or type"
        )
    depth = _prefixed("shape.", _number, s, "depth", positive=True)
    if typed and typed["thickness"] is not None:
        if depth is not None and abs(depth - typed["thickness"]) > 0.0005:
            raise WriteToolError(
                f"shape.depth {_fmt(depth)} m differs from the {_fmt(typed['thickness'])} m of the layers of type "
                f"{_string(typed['ref'])}; leave depth null"
            )
        out["depth"] = typed["thickness"]
    elif depth is None and not (typed and typed["kind"] == "covering"):
        raise WriteToolError("shape.depth is required (metres)")
    else:
        out["depth"] = depth
    if out["depth"] is not None and out["depth"] > 200:
        raise WriteToolError("shape.depth must be at most 200 m")
    return out


def _section_of(s: dict[str, Any], profile: str) -> dict[str, Any]:
    """A section's sizes, checked as the core checks them (element_section): x, y (radius for a round tube), wall,
    flange for I, U and T, fillet and section (the designation) or null. Only a section carries wall, flange, fillet
    and section."""

    def num(key: str, **kwargs: Any) -> Any:
        return _prefixed("shape.", _number, s, key, positive=True, **kwargs)

    wall, fillet = num("wall", required=True), num("fillet")
    section = _slice(_trim(_string(s["section"])), 60) or None if _given(s.get("section")) else None
    out: dict[str, Any] = {"wall": wall, "flange": None, "fillet": fillet, "section": section}
    if profile == "circle_hollow":
        out["radius"] = num("radius", required=True)
        if wall >= out["radius"]:
            raise WriteToolError(f"shape.wall {_fmt(wall)} m must be less than the radius {_fmt(out['radius'])} m")
        if fillet is not None:
            raise WriteToolError("a round tube has no fillet; leave shape.fillet null")
        return out
    x, y = num("x", required=True), num("y", required=True)
    out.update(x=x, y=y)
    if profile in ("i", "u", "t"):
        flange = out["flange"] = num("flange", required=True)
        flanges = 1 if profile == "t" else 2
        if flanges * flange >= y:
            raise WriteToolError(f"shape.flange {_fmt(flange)} m is too thick for the depth y {_fmt(y)} m")
        if wall >= x:
            raise WriteToolError(f"shape.wall (the web) {_fmt(wall)} m must be less than the width x {_fmt(x)} m")
        room = min((x - wall) / (1 if profile == "u" else 2), (y - flanges * flange) / 2)
    elif profile == "l":
        if _given(s.get("flange")):
            raise WriteToolError("an L shape has one thickness, wall; leave shape.flange null")
        if wall >= min(x, y):
            raise WriteToolError(f"shape.wall {_fmt(wall)} m must be less than both legs, {_fmt(x)} and {_fmt(y)} m")
        room = min(x, y) - wall
    else:
        if _given(s.get("flange")):
            raise WriteToolError("a tube has one thickness, wall; leave shape.flange null")
        if 2 * wall >= min(x, y):
            raise WriteToolError(f"shape.wall {_fmt(wall)} m leaves no hollow in {_fmt(x)} × {_fmt(y)} m")
        room = min(x, y) / 2 - wall
    if fillet is not None and fillet > room + 1e-9:
        raise WriteToolError(f"shape.fillet {_fmt(fillet)} m does not fit; at most {_fmt(round(room * 1e6) / 1e6)} m")
    return out


def _type_profile_of(s: Any) -> dict[str, Any]:
    """define_type's profile (catalogue 1.11.0), checked as create_element's shape takes it: a rectangle (x, y), a
    circle (radius) or a section."""
    if not isinstance(s, dict):
        raise WriteToolError("profile must be {profile, x, y, radius, wall, flange, fillet, section}")
    profile = _trim(_string(s["profile"])).lower() if _given(s.get("profile")) else ""
    out: dict[str, Any] = {
        "profile": profile, "x": None, "y": None, "radius": None, "wall": None, "flange": None, "fillet": None,
        "section": None,
    }  # fmt: skip
    if profile == "rectangle":
        out["x"] = _prefixed("profile.", _number, s, "x", required=True, positive=True)
        out["y"] = _prefixed("profile.", _number, s, "y", required=True, positive=True)
    elif profile == "circle":
        out["radius"] = _prefixed("profile.", _number, s, "radius", required=True, positive=True)
    elif profile in SECTIONS:
        try:
            out.update(_section_of(s, profile))
        except WriteToolError as exc:  # the section's words name shape.<field>; here they are profile.<field>
            raise WriteToolError(re.sub(r"\bshape\.", "profile.", str(exc))) from None
    else:
        raise WriteToolError("profile.profile must be rectangle, circle, i, l, u, t, rectangle_hollow or circle_hollow")
    if profile in ("rectangle", "circle"):
        out["section"] = _slice(_trim(_string(s["section"])), 60) or None if _given(s.get("section")) else None
    return out


def _railing_of(s: Any) -> dict[str, Any]:
    """create_element's railing, checked: an IfcRailing along an edge, as the core's element_railing (catalogue
    1.12.0)."""
    if not isinstance(s, dict):
        raise WriteToolError("an IfcRailing along an edge needs railing: {path, height, rail, spacing, panel}")
    given = s.get("path")
    if not isinstance(given, list) or len(given) < 2 or len(given) > MAX_OUTLINE:
        raise WriteToolError(f"railing.path must be two to {MAX_OUTLINE} [x, y] points in metres in the storey's plane")
    path = [_point(p, "railing.path") for p in given]
    for i, (p, q) in enumerate(itertools.pairwise(path)):
        if math.hypot(q[0] - p[0], q[1] - p[1]) < 0.01:
            raise WriteToolError(f"railing.path's points {i + 1} and {i + 2} are the same; give each corner once")
    if path[0][0] == path[-1][0] and path[0][1] == path[-1][1] and len(path) < 4:
        raise WriteToolError("a closed railing.path needs at least three corners and its first point again at the end")
    out = {
        "path": path,
        "height": _prefixed("railing.", _number, s, "height", fallback=1.1, positive=True),
        "rail": _prefixed("railing.", _number, s, "rail", fallback=0.05, positive=True),
        "spacing": _prefixed("railing.", _number, s, "spacing", fallback=1.2, positive=True),
        "panel": _prefixed("railing.", _number, s, "panel", positive=True),
    }
    if out["height"] > MAX_RAILING_HEIGHT:
        raise WriteToolError(f"railing.height is at most {_fmt(MAX_RAILING_HEIGHT)} m")
    if 2 * out["rail"] >= out["height"]:
        raise WriteToolError(
            f"railing.rail {_fmt(out['rail'])} m must be less than half the height, {_fmt(out['height'])} m"
        )
    if out["spacing"] < out["rail"]:
        raise WriteToolError(
            f"railing.spacing {_fmt(out['spacing'])} m must be at least the rail's width, {_fmt(out['rail'])} m"
        )
    if out["panel"] is not None and out["panel"] > out["rail"]:
        raise WriteToolError(
            f"railing.panel {_fmt(out['panel'])} m must be at most the rail's width, {_fmt(out['rail'])} m, so that "
            "it stands under the rail"
        )
    return out


def _group_op(cs: dict[str, Any], tool: str, a: dict[str, Any]) -> dict[str, Any]:
    """set_group (catalogue 1.15.0): a zone of spaces or a system of elements; which class a system becomes, the core
    says."""
    kind = _trim(_string(a["kind"])).lower() if _given(a.get("kind")) else ""
    if kind not in GROUP_KINDS:
        raise WriteToolError(f"kind must be {' or '.join(GROUP_KINDS)}")
    group_name = _slice(_trim(_string(a["name"])), 200) if _given(a.get("name")) else ""
    if not group_name:
        raise WriteToolError("name is required: the zone's or system's name, such as Lgh 1101 or VS1")
    predefined = _trim(_string(a["predefined_type"])).upper() if _given(a.get("predefined_type")) else None
    if predefined is not None and not re.fullmatch(r"[A-Z]+", predefined):
        raise WriteToolError(
            "predefined_type is a value of IFC's enumeration in capitals, such as HEATING or LOADBEARING, or null"
        )
    if predefined is not None and kind == "zone":
        raise WriteToolError("a zone takes no predefined_type; leave it null")
    if predefined in ("USERDEFINED", "NOTDEFINED"):
        raise WriteToolError(
            "predefined_type must name the system's type, such as HEATING or LOADBEARING; null for a system of no type"
        )
    remove = a.get("remove")
    if remove is not None and not isinstance(remove, bool):
        raise WriteToolError("remove must be true, false or null")
    long_name = (_slice(_trim(_string(a["long_name"])), 200) or None) if _given(a.get("long_name")) else None
    op: dict[str, Any] = {
        "tool": tool,
        "kind": kind,
        "name": group_name,
        "ids": _id_list(cs, a.get("ids")),
        "predefined_type": predefined,
        "long_name": long_name,
    }
    if remove is True:
        op["remove"] = True
    return op


def _approval_op(cs: dict[str, Any], tool: str, a: dict[str, Any]) -> dict[str, Any]:
    """set_approval (catalogue 1.17.0): objects under an approval, such as a control area released for construction;
    no person is written, since who approved is the server's journal and signature."""
    approval_name = _slice(_trim(_string(a["name"])), 200) if _given(a.get("name")) else ""
    if not approval_name:
        raise WriteToolError("name is required: the approval's name, such as Release of control area B2")

    def optional(key: str, length: int = 200) -> str | None:
        return (_slice(_trim(_string(a[key])), length) or None) if _given(a.get(key)) else None

    date = optional("date")
    if date is not None and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date):
        raise WriteToolError("date must be YYYY-MM-DD, or null")
    remove = a.get("remove")
    if remove is not None and not isinstance(remove, bool):
        raise WriteToolError("remove must be true, false or null")
    op: dict[str, Any] = {
        "tool": tool,
        "name": approval_name,
        "identifier": optional("identifier"),
        "status": optional("status"),
        "level": optional("level"),
        "description": optional("description", DESCRIPTION_LENGTH),
        "date": date,
        "ids": _id_list(cs, a.get("ids")),
    }
    if remove is True:
        op["remove"] = True
    return op


def _ramp_of(s: Any) -> dict[str, Any]:
    """create_element's ramp, checked: the flight of a straight ramp (catalogue 1.9.0)."""
    if not isinstance(s, dict):
        raise WriteToolError("an IfcRamp needs ramp: {length, rise, width, thickness, landing}")
    out = {
        "length": _prefixed("ramp.", _number, s, "length", required=True, positive=True),
        "rise": _prefixed("ramp.", _number, s, "rise", required=True, positive=True),
        "width": _prefixed("ramp.", _number, s, "width", fallback=1.2, positive=True),
        "thickness": _prefixed("ramp.", _number, s, "thickness", fallback=0.2, positive=True),
        "landing": _prefixed("ramp.", _number, s, "landing", positive=True),
    }
    if out["length"] > MAX_RAMP_LENGTH:
        raise WriteToolError(f"ramp.length is at most {_fmt(MAX_RAMP_LENGTH)} m on the plan")
    if out["rise"] >= out["length"]:
        raise WriteToolError(
            f"ramp.rise {_fmt(out['rise'])} m must be less than its length, {_fmt(out['length'])} m: a steeper way up "
            "is a stair"
        )
    return out


def _stair_of(s: Any) -> dict[str, Any]:
    """create_element's stair, checked: the flight of a straight stair."""
    if not isinstance(s, dict):
        raise WriteToolError("an IfcStair needs stair: {risers, riser_height, tread_length, width, thickness, landing}")
    risers = s.get("risers")
    if not _integer(risers) or risers < 2 or risers > MAX_RISERS:
        raise WriteToolError(f"stair.risers must be a whole number from 2 to {MAX_RISERS}")
    riser = _prefixed("stair.", _number, s, "riser_height", required=True, positive=True)
    out = {
        "risers": risers,
        "riser_height": riser,
        "tread_length": _prefixed("stair.", _number, s, "tread_length", required=True, positive=True),
        "width": _prefixed("stair.", _number, s, "width", fallback=1, positive=True),
        "thickness": _prefixed("stair.", _number, s, "thickness", fallback=max(0.2, riser), positive=True),
        "landing": _prefixed("stair.", _number, s, "landing", positive=True),
    }
    if out["thickness"] < riser - 1e-9:
        raise WriteToolError(
            f"stair.thickness {_fmt(out['thickness'])} m (the waist at right angles to the slope) must be at least "
            f"the riser height, {_fmt(riser)} m"
        )
    # Only a quarter-turn stair carries turn and first (additive, catalogue 1.13.0).
    turn = (_trim(_string(s["turn"])).lower() or None) if _given(s.get("turn")) else None
    if turn is not None and turn not in ("left", "right"):
        raise WriteToolError("stair.turn must be left, right or null (straight)")
    if turn is None:
        if _given(s.get("first")):
            raise WriteToolError("stair.first is the risers before the turn; leave it null for a straight stair")
        if _given(s.get("angle")):
            raise WriteToolError("stair.angle is how far the stair turns; leave it null for a straight stair")
        return out
    # A half-turn stair turns 180 degrees (additive, catalogue 1.16.0); 90, the default, is kept as null.
    angle = s.get("angle")
    if _given(angle) and not (_integer(angle) and angle in (90, 180)):
        raise WriteToolError("stair.angle must be 90 (a quarter turn), 180 (a half turn) or null")
    first = s["first"] if _given(s.get("first")) else risers // 2
    if not _integer(first) or first < 2 or first > risers - 2:
        raise WriteToolError(
            f"stair.first must be a whole number from 2 to {risers - 2}, so that each flight has at least two risers"
        )
    out.update(turn=turn, first=first)
    if _given(angle) and angle == 180:
        out["angle"] = 180
    return out


#: The steps whose ref an element with a shape and a slab take as part_of, as the app's wholeRef (ifc-model-ops
#: 1.53.1); a railing along an edge takes create_element and create_roof, and an id or GlobalId the core checks.
SHAPE_WHOLES = ("create_element", "create_roof", "create_assembly", "create_slab", "create_wall")
SLAB_WHOLES = ("create_element", "create_roof", "create_assembly")
#: The steps whose ref an IfcCovering takes as host.
HOSTS = (
    "create_wall",
    "create_slab",
    "create_roof",
    "create_element",
    "create_spaces",
    "split_space",
    "split_slab",
    "split_along",
)


def _whole_ref(cs: dict[str, Any], x: Any, key: str, tools: tuple[str, ...]) -> Any:
    """part_of or host of create_element: a ref of a step that makes such a whole or host, or an id or GlobalId the
    wheel checks."""
    ref = _id_or_ref(cs, x, key)
    found = _step_of(cs, ref)
    if found and found["tool"] not in tools:
        raise _WholeRefused(f"{key} {ref} is the {found['tool']} step; {key} takes {_either(tools)}")
    return ref


def _no_twin(cs: dict[str, Any], kind: str, type_name: str) -> None:
    """No two define_type steps of one type class with the same name (in any case)."""
    twin = next(
        (
            op
            for op in cs["ops"]
            if op["tool"] == "define_type"
            and TYPE_CLASS[op["kind"]] == TYPE_CLASS[kind]
            and op["name"].lower() == type_name.lower()
        ),
        None,
    )
    if twin:
        raise WriteToolError(
            f"{twin['ref']} is a {twin['kind']} type of the same name already; give its ref as type, or choose "
            "another name"
        )


def _predefined(a: dict[str, Any]) -> str | None:
    return _trim(_string(a["predefined_type"])).upper() if _given(a.get("predefined_type")) else None


def _element_type_op(cs: dict[str, Any], tool: str, kind: str, type_name: str, a: dict[str, Any]) -> dict[str, Any]:
    """define_type for a kind without layers: its material, and a door's operation or a window's partitioning with
    the size and lining."""
    layers = a.get("layers")
    if len(layers) if isinstance(layers, list) else _given(layers):
        raise WriteToolError(f"a {kind} type has no layers; give its material as material, or null")
    predefined = _predefined(a)
    if predefined and not _ENUM_VALUE.fullmatch(predefined):
        raise WriteToolError(
            "predefined_type must be a PredefinedType such as COLUMN, BEAM, PAD_FOOTING, HANDRAIL, DOOR or WINDOW, "
            "or null"
        )
    if predefined == "USERDEFINED":
        raise WriteToolError(
            "USERDEFINED needs the name of a kind of its own, which define_type does not take; choose a value from "
            "the class's list, or NOTDEFINED"
        )
    _no_twin(cs, kind, type_name)
    op: dict[str, Any] = {
        "tool": tool,
        "kind": kind,
        "name": type_name,
        "layers": None,
        "predefined_type": predefined or None,
    }
    given_material = _text(a, "material")
    material = _trim(given_material) if given_material else ""
    category = _trim(_string(a["material_category"])).lower() if _given(a.get("material_category")) else None
    if category and category not in MATERIAL_CATEGORIES:
        raise WriteToolError(f"material_category must be {', '.join(MATERIAL_CATEGORIES)} or null")
    if material:
        op["material"] = material
        op["material_category"] = category or None
    if _given(a.get("profile")):  # catalogue 1.11.0 and 1.53.0
        if kind not in PROFILED_KINDS:
            raise WriteToolError(f"profile is for a type of {_either(PROFILED_KINDS)}; leave it null")
        op["profile"] = _type_profile_of(a["profile"])
    if kind == "curtain_wall":
        return _curtain_type_op(a, op, predefined)
    if kind not in ("door", "window"):
        return op
    key = "operation" if kind == "door" else "partitioning"
    values = DOOR_OPERATIONS if kind == "door" else WINDOW_PARTITIONS
    value = _SPACES_OR_HYPHENS.sub("_", _trim(_string(a[key])).upper()) if _given(a.get(key)) else values[0]
    if value not in values:
        raise WriteToolError(f"{key} must be {_either(values)}")
    op[key] = value
    op["width"] = _number(a, "width", fallback=0.9 if kind == "door" else 1.2, positive=True)
    op["height"] = _number(a, "height", fallback=2.1 if kind == "door" else 1.2, positive=True)
    op["lining_depth"] = _number(a, "lining_depth", fallback=0.05, positive=True)
    if op["width"] < 0.3 or op["width"] > 20 or op["height"] < 0.3 or op["height"] > 20:
        raise WriteToolError("width and height must be 0.3 to 20 m")
    if op["lining_depth"] < 0.05 or op["lining_depth"] > 2:
        raise WriteToolError("lining_depth must be 0.05 to 2 m")
    return op


def _curtain_type_op(a: dict[str, Any], op: dict[str, Any], predefined: str | None) -> dict[str, Any]:
    """define_type's curtain wall type: NOTDEFINED (its parts' types carry CURTAIN_PANEL and MULLION), the panels'
    material when given, and the members' width and depth and the panels' thickness (CURTAIN_SIZES when not given),
    as the wheel's ``curtain_sizes`` checks them."""
    if predefined and predefined != "NOTDEFINED":
        raise WriteToolError(
            "a curtain wall type is NOTDEFINED: the app gives its panels CURTAIN_PANEL and its mullions and transoms "
            "MULLION on types of their own; leave predefined_type null"
        )
    given_panel = _text(a, "panel_material")
    panel = _trim(given_panel) if given_panel else ""
    if panel:
        op["panel_material"] = panel
    for key in ("member_width", "member_depth", "panel_thickness"):
        op[key] = _number(a, key, fallback=CURTAIN_SIZES[key], positive=True)
    if op["member_width"] < 0.02 or op["member_width"] > 0.5 or op["member_depth"] < 0.02 or op["member_depth"] > 1:
        raise WriteToolError("member_width must be 0.02 to 0.5 m and member_depth 0.02 to 1 m")
    if op["panel_thickness"] < 0.004 or op["panel_thickness"] >= op["member_depth"]:
        raise WriteToolError(
            f"panel_thickness must be at least 0.004 m and less than member_depth ({_fmt(op['member_depth'])} m)"
        )
    return op


def _document_op(cs: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """The operation set_document (catalogue 1.5.0): elements referred to a document outside the model. The texts are
    trimmed and cut where the catalogue cuts them; the location is a URI with its scheme, refused rather than cut,
    since a cut address points elsewhere; at least one of name, identification and location; remove only when true.
    The server never follows the location: it is data in the model."""

    def clean(key: str, length: int = DOCUMENT_TEXT) -> str | None:
        return _slice(_trim(_string(a[key])), length) or None if _given(a.get(key)) else None

    location = _trim(_string(a["location"])) if _given(a.get("location")) else None
    if location is not None:
        if len(location) > LOCATION_LENGTH:
            raise WriteToolError(f"location is at most {LOCATION_LENGTH} characters")
        if not _LOCATION.match(location):
            raise WriteToolError("location must be an address with its scheme, such as https://..., or null")
    op: dict[str, Any] = {
        "tool": "set_document",
        "ids": _id_list(cs, a.get("ids")),
        "name": clean("name"),
        "identification": clean("identification"),
        "location": location,
        "description": clean("description", DESCRIPTION_LENGTH),
    }
    if not (op["name"] or op["identification"] or op["location"]):
        raise WriteToolError("give the document's name, identification, location or more of them")
    remove = a.get("remove")
    if _given(remove) and not isinstance(remove, bool):
        raise WriteToolError("remove must be true, false or null")
    if remove is True:
        op["remove"] = True
    return op


def _library(a: dict[str, Any]) -> str:
    """A library a step names: its id on the server, a text of at most LIBRARY_LENGTH characters; the server finds it
    among those the change set's container reaches (ADR 0038)."""
    value = _trim(_string(a["library"])) if _given(a.get("library")) else ""
    if not value:
        raise WriteToolError("library is required: a library that list_type_libraries gives")
    if len(value) > LIBRARY_LENGTH:
        raise WriteToolError(f"library is longer than {LIBRARY_LENGTH} characters")
    return value


#: edit_fill_type's lengths and their bounds in metres (catalogue 1.8.0), in the app's order.
_FILL_LENGTHS = (
    ("lining_depth", 0.05, 2),
    ("lining_thickness", 0.01, 0.5),
    ("frame_depth", 0.01, 0.5),
    ("width", 0.3, 20),
    ("height", 0.3, 20),
)


def _fill_type_op(cs: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """The operation edit_fill_type (catalogue 1.8.0), as the app checks it: a door type's operation or a window
    type's partitioning, not both, and the lengths within their bounds; what is not given is left out, and at least
    one change."""
    op: dict[str, Any] = {"tool": "edit_fill_type", "type": _id_or_ref(cs, a.get("type"), "type")}
    if _given(a.get("operation")) and _given(a.get("partitioning")):
        raise WriteToolError("give operation for a door type or partitioning for a window type, not both")
    for key, values in (("operation", DOOR_OPERATIONS), ("partitioning", WINDOW_PARTITIONS)):
        if not _given(a.get(key)):
            continue
        value = _SPACES_OR_HYPHENS.sub("_", _trim(_string(a[key])).upper())
        if value not in values:
            raise WriteToolError(f"{key} must be {_either(values)}")
        op[key] = value
    for key, low, high in _FILL_LENGTHS:
        value = _number(a, key, positive=True)
        if value is None:
            continue
        if value < low or value > high:
            raise WriteToolError(f"{key} must be {_fmt(low)} to {_fmt(high)} m")
        op[key] = value
    if len(op) < 3 and not any(_given(a.get(key)) for key in _DOOR_PARTS):  # those the catalogue checks
        raise WriteToolError(
            "nothing to change: give operation or partitioning, lining_depth, lining_thickness or frame_depth, or a "
            "door type's transom, threshold or casings"
        )
    return op


def _party_op(a: dict[str, Any], *, person: bool = False) -> dict[str, Any]:
    """The operation set_responsible_party, checked, in the shape the wheel reads (recommendation 8 of the study of
    the IFC and BCF guidelines): organization required, role a value of ROLES or null, user_role only with
    USERDEFINED, and designation and contact_role only when given. contact_person, a person's name, is taken only
    from the person's own form in the app (``person``), never from an AI, and never on the server. A message never
    quotes what was sent."""

    def clean(key: str) -> str:
        return _slice(_trim(_SPACES.sub(" ", _string(a[key]))), 255) if _given(a.get(key)) else ""

    organization = clean("organization")
    if not organization:
        raise WriteToolError(
            "organization is required: the name of the company or authority that answers for the model"
        )
    typed = _SPACES_UNDERSCORES_OR_HYPHENS.sub("", clean("role").upper())
    role = "COMMISSIONINGENGINEER" if typed == "COMISSIONINGENGINEER" else typed  # IFC2X3's spelling
    if role and role not in ROLES:
        raise WriteToolError(f"role must be {_either(ROLES)}, or null")
    user_role = clean("user_role")
    if role == "USERDEFINED" and not user_role:
        raise WriteToolError("role USERDEFINED needs user_role, the name of the role")
    if user_role and role != "USERDEFINED":
        raise WriteToolError("user_role goes with role USERDEFINED; leave it null for a role of the list")
    op: dict[str, Any] = {"tool": "set_responsible_party", "organization": organization, "role": role or None}
    if user_role:
        op["user_role"] = user_role
    for key in ("designation", "contact_role"):
        value = clean(key)
        if value:
            op[key] = value
    # A name sets the contact person, '' removes it, and leaving it out keeps the one the party has.
    contact = clean("contact_person")
    if contact and not person:
        raise WriteToolError(
            "contact_person is not taken here: a person's name is personal data that only the person enters, in the "
            "model's form"
        )
    if person and (contact or a.get("contact_person") == ""):
        op["contact_person"] = contact
    return op


def _party_role(p: dict[str, Any]) -> str:
    """A party's role in the person's language: the role's own name for USERDEFINED, '' without one."""
    if not p or not p.get("role"):
        return ""
    if p["role"] == "USERDEFINED":
        return _string(p.get("user_role") or p.get("userRole") or "") or _t("party.role.userdefined")
    return _t("party.role." + p["role"].lower()) if p["role"] in ROLES else p["role"]


def _define_type(cs: dict[str, Any], name: str, a: dict[str, Any]) -> dict[str, Any]:
    kind = _trim(_string(a["kind"])).lower() if _given(a.get("kind")) else ""
    if kind not in TYPE_KINDS:
        raise WriteToolError(f"kind must be {_either(TYPE_KINDS)}")
    type_name = _trim(_text(a, "name", required=True) or "")
    if not type_name:
        raise WriteToolError("name is required")
    if kind not in LAYERED_KINDS:
        return _element_type_op(cs, name, kind, type_name, a)
    if _given(a.get("profile")):
        raise WriteToolError(f"profile is for a type of {_either(PROFILED_KINDS)}; leave it null")
    given = a.get("layers")
    if not isinstance(given, list) or not given or len(given) > MAX_LAYERS:
        raise WriteToolError(
            f"layers must be a list of 1 to {MAX_LAYERS} {{material, thickness, category, role}}, the thickness in "
            "metres"
        )
    layers = []
    for i, layer in enumerate(given):
        which = f"layer {i + 1}"
        if not isinstance(layer, dict) or not _given(layer.get("material")) or not _trim(_string(layer["material"])):
            raise WriteToolError(f"{which} needs a material")
        if not _finite(layer.get("thickness")) or layer["thickness"] < 0:  # 0 is a membrane (catalogue 1.48.0)
            raise WriteToolError(f"{which}: thickness must be a number, zero or more (metres)")
        category = _trim(_string(layer["category"])).lower() if _given(layer.get("category")) else None
        if category and category not in MATERIAL_CATEGORIES:
            raise WriteToolError(f"{which}: category must be {', '.join(MATERIAL_CATEGORIES)} or null")
        if _given(layer.get("role")) and not isinstance(layer["role"], str):
            raise WriteToolError(f"{which}: role must be a text or null")
        role = _trim(_string(layer["role"])) if _given(layer.get("role")) else None
        known = _SPACES_OR_HYPHENS.sub("_", role.lower()) if role else None
        role = known if known in LAYER_ROLES else role and _slice(role, 200)  # words of one's own: catalogue 1.48.0
        layers.append(
            {
                "material": _slice(_trim(_string(layer["material"])), 200),
                "thickness": layer["thickness"],
                "category": category or None,
                "role": role or None,
            }
        )
    if not any(layer["thickness"] for layer in layers):
        raise WriteToolError("a type needs a layer with a thickness; only its membranes may be 0 m thick")
    if _layers_thickness(layers) > 5:
        raise WriteToolError("the layers add up to more than 5 m")
    predefined = _predefined(a)
    if predefined and not _ENUM_VALUE.fullmatch(predefined):
        raise WriteToolError(
            "predefined_type must be a PredefinedType such as SOLIDWALL, PARTITIONING, FLOOR or BASESLAB, or null"
        )
    if predefined == "USERDEFINED":
        raise WriteToolError(
            "USERDEFINED needs the name of a kind of its own, which define_type does not take; choose a value from "
            "the class's list, or NOTDEFINED"
        )
    if kind == "roof" and predefined and predefined != "ROOF":
        raise WriteToolError("a roof type is an IfcSlabType ROOF; leave predefined_type null")
    _no_twin(cs, kind, type_name)
    return {"tool": name, "kind": kind, "name": type_name, "layers": layers, "predefined_type": predefined or None}


#: The classes create_element never makes, as the app names them: the spatial structure, features and types.
_NOT_ELEMENTS = re.compile(
    r"Ifc(?:Project|Site|Building|BuildingStorey|Space|SpatialZone|ExternalSpatialElement|Facility|FacilityPart|Bridge|"
    r"Road|Railway|MarineFacility|OpeningElement|OpeningStandardCase|VoidingFeature|ProjectionElement|EarthworksCut|"
    r"[A-Za-z]*Type)",
    re.ASCII,
)
_ANY_CLASS = re.compile(r"ifc[a-z0-9]{1,57}", re.ASCII | re.IGNORECASE)


def _element_class(value: Any) -> str:
    """create_element's class: one of :data:`ELEMENT_CLASSES` in any case, or since catalogue 1.49.0 any other class of
    IfcElement as IFC spells it (the app's elementClass); whether the file's schema has it is the core's to say."""
    raw = _trim(_string(value)) if _given(value) else ""
    own = next((c for c in ELEMENT_CLASSES if c.lower() == raw.lower()), None)
    if own:
        return own
    if not _ANY_CLASS.fullmatch(raw):
        raise WriteToolError(
            f"ifc_class must be a class of IfcElement as IFC spells it, such as {', '.join(ELEMENT_CLASSES[:4])}"
        )
    cls = "Ifc" + raw[3].upper() + raw[4:]
    if _NOT_ELEMENTS.fullmatch(cls):
        raise WriteToolError(
            "ifc_class must be a building element's class (IfcElement): openings, spaces, storeys, buildings and types "
            "have tools of their own"
        )
    if cls.endswith(("StandardCase", "ElementedCase")):
        raise WriteToolError("the StandardCase and ElementedCase classes are deprecated; give the plain class")
    return cls


def _create_element(cs: dict[str, Any], name: str, a: dict[str, Any]) -> dict[str, Any]:
    cls = _element_class(a.get("ifc_class"))
    if _flight_or_whole(cls, a):
        return _flight_op(cs, name, cls, a)
    predefined = _predefined(a)
    if predefined and not _ENUM_VALUE.fullmatch(predefined):
        raise WriteToolError(
            "predefined_type must be a value of the class's list, such as COLUMN or STRIP_FOOTING, or null"
        )
    given_type = _text(a, "object_type")
    object_type = _trim(given_type) if given_type else None
    if predefined == "USERDEFINED" and not object_type:
        raise WriteToolError(
            "USERDEFINED needs object_type, the name of its kind; or choose a value of the class's list"
        )
    typed = _element_type(cs, a, cls)
    op: dict[str, Any] = {
        "tool": name,
        "storey": _text(a, "storey"),
        "ifc_class": cls,
        "predefined_type": predefined,
        "object_type": object_type or None,
        "name": _text(a, "name"),
        "at": None,
        "z": _number(a, "z", fallback=0),
        "rotation": _number(a, "rotation", fallback=0, unit="degrees"),
        "shape": None,
        "stair": None,
        "part_of": None,
        "host": None,
    }
    if typed:
        op["type"] = typed["ref"]
    if _given(a.get("ramp")) and cls != "IfcRamp":
        takes = "stair" if cls == "IfcStair" else "curtain" if cls == "IfcCurtainWall" else "shape"
        raise WriteToolError(f"ramp is for IfcRamp; {cls} takes {takes}")
    if cls == "IfcRamp":
        if _given(a.get("shape")) or _given(a.get("stair")) or _given(a.get("curtain")):
            raise WriteToolError("an IfcRamp takes ramp, not shape, stair or curtain")
        if _given(a.get("part_of")) or _given(a.get("host")):
            raise WriteToolError(
                "a ramp is not part_of another element and covers nothing, so part_of and host must be null"
            )
        if predefined and predefined != "STRAIGHT_RUN_RAMP":
            raise WriteToolError(
                "create_element makes straight ramps of one flight: predefined_type STRAIGHT_RUN_RAMP or null"
            )
        op["at"] = _point(a.get("at"), "at")
        op["ramp"] = _ramp_of(a.get("ramp"))  # only a ramp carries ramp (additive, catalogue 1.9.0)
        return op
    if cls == "IfcStair":
        if _given(a.get("shape")) or _given(a.get("curtain")):
            raise WriteToolError("an IfcStair takes stair, not shape or curtain")
        if _given(a.get("part_of")) or _given(a.get("host")):
            raise WriteToolError(
                "a stair is not part_of another element and covers nothing, so part_of and host must be null"
            )
        op["at"] = _point(a.get("at"), "at")
        op["stair"] = _stair_of(a.get("stair"))
        stair = op["stair"]
        form = (
            "STRAIGHT_RUN_STAIR"
            if not stair.get("turn")
            else "HALF_TURN_STAIR"
            if stair.get("angle") == 180
            else "QUARTER_TURN_STAIR"
        )
        if predefined and predefined != form:
            raise WriteToolError(
                "create_element makes straight stairs of one flight and, with stair.turn, quarter-turn and half-turn "
                f"stairs of two: predefined_type {form} or null"
            )
        return op
    if cls == "IfcCurtainWall":
        if _given(a.get("shape")) or _given(a.get("stair")):
            raise WriteToolError("an IfcCurtainWall takes curtain, not shape or stair")
        if (
            _given(a.get("at"))
            or (_given(a.get("z")) and a["z"] != 0)
            or (_given(a.get("rotation")) and a["rotation"] != 0)
        ):
            raise WriteToolError(
                "a curtain wall runs along its axis as a wall does: give curtain.start, curtain.end and curtain.base, "
                "and at, z and rotation null"
            )
        if _given(a.get("part_of")) or _given(a.get("host")):
            raise WriteToolError(
                "a curtain wall is not part_of another element and covers nothing, so part_of and host must be null"
            )
        if predefined and predefined not in ("NOTDEFINED", "USERDEFINED"):
            raise WriteToolError(
                "an IfcCurtainWall is NOTDEFINED (null), or USERDEFINED with object_type; the app gives its panels "
                "CURTAIN_PANEL and its mullions and transoms MULLION"
            )
        op.update({"z": None, "rotation": None, "curtain": _curtain_of(a.get("curtain"), typed)})
        # The parts' names in the person's language, as create_spaces names its rooms (the wheel falls back on English).
        named = a["part_names"] if isinstance(a.get("part_names"), dict) else {}  # a client's own language
        op["part_names"] = {
            part: _slice(_string(named[part]), 200) if _given(named.get(part)) else _t(f"ai.change.curtain.{part}")
            for part in ("panel", "mullion", "transom")
        }
        return op
    if _given(a.get("curtain")):
        raise WriteToolError(f"curtain is for IfcCurtainWall; {cls} takes shape")
    if _given(a.get("stair")):
        raise WriteToolError(f"stair is for IfcStair; {cls} takes shape")
    if _given(a.get("railing")):
        if cls != "IfcRailing":
            raise WriteToolError(f"railing is for IfcRailing; {cls} takes shape")
        if _given(a.get("shape")):
            raise WriteToolError(
                "an IfcRailing along an edge takes railing, not shape; for a straight railing give shape and leave "
                "railing null"
            )
        if _given(a.get("host")):
            raise WriteToolError("host is for IfcCovering; a railing on a stair or a slab is its part_of")
        # Only a railing along an edge carries railing (additive, catalogue 1.12.0); its path is in the storey's
        # plane, so it has no at.
        op["rotation"] = 0
        if _given(a.get("part_of")):
            op["part_of"] = _whole_ref(cs, a["part_of"], "part_of", ("create_element", "create_roof"))
            if not _along_a_stair(cs, op["part_of"], a["railing"]):
                raise _WholeRefused(
                    f"a railing without railing.path runs along a stair; part_of {op['part_of']} is no IfcStair"
                )
        op["railing"] = _railing_of(a.get("railing"))
        return op
    if _given(a.get("shape")):
        op["shape"] = _shape_of(a["shape"], typed)
        if op["shape"]["profile"] != "polygon":
            op["at"] = _point(a.get("at"), "at")
    else:  # its type's shape, or a place alone (catalogue 1.49.0); at null is then the storey's origin
        if _given(a.get("at")):
            op["at"] = _point(a["at"], "at")
        if not _given(a.get("rotation")):
            op["rotation"] = None
    if _given(a.get("part_of")):  # a layer of a wall, a bolt of a frame (the app's wholeRef, ifc-model-ops 1.53.1)
        op["part_of"] = _whole_ref(cs, a["part_of"], "part_of", SHAPE_WHOLES)
    if _given(a.get("host")):
        if cls != "IfcCovering":
            raise WriteToolError(
                "host is for IfcCovering: the element or space it covers; a part of a whole is part_of"
            )
        op["host"] = _whole_ref(cs, a["host"], "host", HOSTS)
    return op


#: A flight made as a part of its own (catalogue 1.51.0), and the whole it may be a part of.
FLIGHTS = {"IfcStairFlight": "IfcStair", "IfcRampFlight": "IfcRamp"}


def _flight_or_whole(cls: str, a: dict[str, Any]) -> bool:
    """Whether the call makes a flight by its measures, or the stair or ramp that flights are made parts of: one with
    its predefined_type and no form."""
    formed = [key for key in ("shape", "stair", "ramp", "curtain", "railing") if _given(a.get(key))]
    if cls in FLIGHTS:
        return bool(formed) and formed != ["shape"]
    return cls in FLIGHTS.values() and not formed and _given(a.get("predefined_type"))


def _flight_op(cs: dict[str, Any], name: str, cls: str, a: dict[str, Any]) -> dict[str, Any]:
    """The step as the catalogue takes it, with its place and, for a flight, its whole checked."""
    a = {**a, "ifc_class": cls, "predefined_type": _predefined(a)}
    if _given(a.get("host")) or (cls not in FLIGHTS and _given(a.get("part_of"))):
        raise WriteToolError(
            f"{cls} covers nothing and is, but for a flight, no part of another: host and part_of null"
        )
    if cls in FLIGHTS:
        field = "stair" if cls == "IfcStairFlight" else "ramp"
        if not _given(a.get(field)) or any(_given(a.get(key)) for key in ("shape", "stair", "ramp") if key != field):
            raise WriteToolError(f"an {cls} takes {field}, not another form")
        a["at"] = _point(a.get("at"), "at")
        whole = _step_of(cs, a.get("part_of"))
        if whole and whole.get("ifc_class") != FLIGHTS[cls]:
            raise _WholeRefused(f"part_of {a['part_of']} is no {FLIGHTS[cls]}; an {cls} is a part of one")
    _element_type(cs, a, cls)
    return catalogue_op(cs, name, a)


def _along_a_stair(cs: dict[str, Any], whole: Any, railing: Any) -> bool:
    """Whether a railing's part_of may be its whole: a railing given without railing.path runs along an IfcStair step
    (the app's wholeRef); one with a path, one that is not an object (refused as such) and an id of the model pass."""
    found = _step_of(cs, whole)
    return not (found and isinstance(railing, dict) and not _given(railing.get("path"))) or (
        found.get("ifc_class") == "IfcStair"
    )


#: The classes of create_element that are no part of a whole and cover nothing.
WHOLE_CLASSES = ("IfcStair", "IfcRamp", "IfcCurtainWall")


def _steps_named_rightly(cs: dict[str, Any], name: str, a: dict[str, Any]) -> bool:
    """Whether the steps a call names by ref are of the kinds the copy takes: its type, part_of and host. Checked
    again where the copy refused the call for another reason and the catalogue would take it (:func:`build`), since
    the core cannot tell what a change set's steps are."""
    try:
        if name == "edit_element":
            return False  # the copy knows the later fields and which go together, and its refusal stands
        if name in ("create_wall", "create_roof"):
            _type_of(cs, a, "wall" if name == "create_wall" else "roof", name)
        elif name == "create_slab":
            _type_of(cs, a, "slab", name)
            if _given(a.get("part_of")):
                _whole_ref(cs, a["part_of"], "part_of", SLAB_WHOLES)
        elif name == "create_element" and _given(a.get("ifc_class")):
            cls = _element_class(a["ifc_class"])
            _element_type(cs, a, cls)
            if _flight_or_whole(cls, a):
                return False  # the catalogue has taken it already, or refused it
            part_of, host = _given(a.get("part_of")), _given(a.get("host"))
            if (cls in WHOLE_CLASSES and (part_of or host)) or (host and cls != "IfcCovering"):
                return False
            if host:
                _whole_ref(cs, a["host"], "host", HOSTS)
            if part_of and cls == "IfcRailing" and _given(a.get("railing")):
                whole = _whole_ref(cs, a["part_of"], "part_of", ("create_element", "create_roof"))
                return _along_a_stair(cs, whole, a["railing"])
            if part_of:
                _whole_ref(cs, a["part_of"], "part_of", SHAPE_WHOLES)
    except (WriteToolError, TypeError, ValueError, KeyError, IndexError, AttributeError):
        return False
    return True


def build(cs: dict[str, Any], name: str, args: dict[str, Any] | None) -> dict[str, Any]:
    """The operation for one call, checked, in the shape the wheel reads: as the copy builds it, with its checks, or
    as the catalogue takes it (:func:`catalogue_op`, F280 a) where the call gives a field the catalogue added since the
    copy was made (:data:`SINCE_THE_COPY`): the copy's operation with those fields, or, where the copy refuses such a
    call, such as a stair given by its end instead of its risers, the call as the catalogue takes it."""
    given = copy.deepcopy(args or {})
    later = any(_given_at(given, path.split(".")) for path in SINCE_THE_COPY.get(name, ()))
    persons = _PERSONS.get(name, ())
    if any(given.get(key) is not None for key in persons):  # as contact_person is
        raise WriteToolError(
            f"{' and '.join(persons)} {'are' if len(persons) > 1 else 'is'} not taken here: a person's name is personal "
            "data that only the person enters, in the model's form"
        )
    if _other_defaults(name, given) and _steps_named_rightly(cs, name, given):
        return catalogue_op(cs, name, given)
    try:
        op = _build(cs, name, args)
    except WriteToolError as refused:
        if not later or isinstance(refused, _WholeRefused) or not _steps_named_rightly(cs, name, given):
            raise
        try:
            return catalogue_op(cs, name, given)
        except WriteToolError:
            raise refused from None
    if later:
        return catalogue_op(cs, name, _overlaid(op, given))
    return op


def _other_defaults(name: str, given: dict[str, Any]) -> bool:
    """Whether what a call leaves out is something else than the copy's own default: a wall like another takes the
    other's measures, a handrail along a wall has sizes of its own (catalogue 1.73.0), a round opening has no width
    and height (catalogue 1.76.0), and an empty text takes a
    document's field off, where the copy reads it as left out (catalogue 1.74.0)."""
    if name == "set_document":
        return any(given.get(key) == "" for key in ("name", "identification", "location", "description"))
    if name == "create_opening":
        return _given(given.get("diameter"))
    return (name == "create_wall" and _given(given.get("like"))) or (
        name == "create_element" and _given_at(given, ["railing", "wall"])
    )


def _given_at(value: Any, path: list[str]) -> bool:
    """Whether the call gives a value at the path: in an object, or in any item of a list on the way."""
    if isinstance(value, list):
        return any(_given_at(item, path) for item in value)
    if not path:
        return value is not None
    return isinstance(value, dict) and _given_at(value.get(path[0]), path[1:])


def _overlaid(op: Any, given: Any) -> Any:
    """The copy's operation with the fields the call gives that it does not carry, at any depth."""
    if isinstance(op, dict) and isinstance(given, dict):
        out = dict(op)
        for key, value in given.items():
            if value is not None:
                out[key] = _overlaid(op[key], value) if key in op else value
        return out
    if isinstance(op, list) and isinstance(given, list) and len(op) == len(given):
        return [_overlaid(made, item) for made, item in zip(op, given, strict=True)]
    return op


def _build(cs: dict[str, Any], name: str, args: dict[str, Any] | None) -> dict[str, Any]:
    a = args or {}
    if name == "create_storeys_and_grid":
        storeys = []
        given = a.get("storeys")
        for s in given if isinstance(given, list) else []:
            if not isinstance(s, dict) or not _given(s.get("name")):
                raise WriteToolError("every storey needs a name")
            storeys.append(
                _storey_texts(
                    s,
                    {
                        "name": _slice(_string(s["name"]), 200),
                        "elevation": s.get("elevation") if _finite(s.get("elevation")) else 0,
                    },
                )
            )
        grid = None
        if isinstance(a.get("grid"), dict):
            g = a["grid"]
            grid = {
                "x_spacing": _number(g, "x_spacing", required=True, positive=True),
                "x_count": _number(g, "x_count", fallback=1, positive=True),
                "y_spacing": _number(g, "y_spacing", required=True, positive=True),
                "y_count": _number(g, "y_count", fallback=1, positive=True),
            }
            if (
                not _integer(grid["x_count"])
                or not _integer(grid["y_count"])
                or grid["x_count"] > 100
                or grid["y_count"] > 100
            ):
                raise WriteToolError("x_count and y_count must be whole numbers, at most 100")
        if not storeys and not grid:
            raise WriteToolError("give storeys, a grid or both")
        return {"tool": name, "storeys": storeys, "grid": grid}
    if name == "define_type":
        return _define_type(cs, name, a)
    if name == "create_element":
        return _create_element(cs, name, a)
    if name == "create_wall":
        start = _point(a.get("start"), "start")
        end = _point(a.get("end"), "end")
        if math.hypot(end[0] - start[0], end[1] - start[1]) < 0.01:
            raise WriteToolError("start and end are the same point")
        typed = _type_of(cs, a, "wall", name)
        wall = {
            "tool": name,
            "storey": _text(a, "storey"),
            "start": start,
            "end": end,
            "thickness": _typed_thickness(a, typed) if typed else _number(a, "thickness", fallback=0.2, positive=True),
            "height": _number(a, "height", fallback=3, positive=True),
            "name": _text(a, "name"),
        }
        if typed:
            wall["type"] = typed["ref"]
        if a.get("partition") is True:
            wall["partition"] = True  # PARTITIONING in the wheel when untyped; SOLIDWALL otherwise
        return _common(a, wall, True)
    if name == "create_slab":
        outline = _outline_of(a)
        if _given(a.get("outline")) and (not outline or len(outline) < 3):
            raise WriteToolError("outline must be at least three [x, y] points, or null for the grid's extent")
        typed = _type_of(cs, a, "slab", name)
        slab = {
            "tool": name,
            "storey": _text(a, "storey"),
            "outline": outline,
            "thickness": _typed_thickness(a, typed) if typed else _number(a, "thickness", fallback=0.25, positive=True),
            "name": _text(a, "name"),
        }
        if typed:
            slab["type"] = typed["ref"]
        if _given(a.get("part_of")):
            slab["part_of"] = _whole_ref(cs, a["part_of"], "part_of", SLAB_WHOLES)
        return _common(a, slab, True)
    if name == "create_roof":
        shape = _string(a["shape"]).lower() if _given(a.get("shape")) else ""
        if shape not in ROOF_SHAPES:
            raise WriteToolError("shape must be gable, hip, shed, flat, gambrel or mansard")
        tiered = shape in ("gambrel", "mansard")
        if not tiered and (_given(a.get("lower_pitch")) or _given(a.get("break"))):
            raise WriteToolError("lower_pitch and break are for a gambrel or mansard roof; leave them null")
        outline = _outline_of(a)
        if _given(a.get("outline")) and (not outline or len(outline) < 3):
            raise WriteToolError(
                "outline must be at least three [x, y] points, or null for the bounding box of the storey's walls"
            )
        if outline:
            b = _bounds(outline)
            if b[2] - b[0] < 0.1 or b[3] - b[1] < 0.1:
                raise WriteToolError("outline must span at least 0.1 m along x and along y")
        flat = shape == "flat"
        pitch = (
            0 if flat else _number(a, "pitch", fallback=10 if shape == "shed" else 25 if tiered else 30, unit="degrees")
        )
        if not flat and (pitch <= 0 or pitch > 75):
            raise WriteToolError("pitch must be more than 0 and at most 75 degrees; use shape flat for a flat roof")
        overhang = _number(a, "overhang", fallback=0 if flat else 0.4)
        if overhang < 0:
            raise WriteToolError("overhang must be zero or more (metres)")
        ridge = _string(a["ridge"]).lower() if _given(a.get("ridge")) else None
        if ridge and ridge not in ("x", "y"):
            raise WriteToolError("ridge must be x, y or null")
        typed = _type_of(cs, a, "roof", name)
        roof = {
            "tool": name,
            "storey": _text(a, "storey"),
            "shape": shape,
            "outline": outline,
            "pitch": pitch,
            "overhang": overhang,
            "thickness": _typed_thickness(a, typed) if typed else _number(a, "thickness", fallback=0.25, positive=True),
            "ridge": ridge if shape in ("gable", "shed", "gambrel") else None,
            "base": _number(a, "base"),
            "name": _text(a, "name"),
        }
        if typed:
            roof["type"] = typed["ref"]
        if tiered:
            # Only a gambrel or mansard roof carries lower_pitch and break (additive, catalogue 1.14.0); the core takes
            # a third of half the span as the break when it is null, since only it knows the walls' extent.
            roof["lower_pitch"] = _number(a, "lower_pitch", fallback=60, unit="degrees")
            if roof["lower_pitch"] <= pitch or roof["lower_pitch"] > 85:
                raise WriteToolError(
                    f"lower_pitch must be steeper than pitch ({_fmt(pitch)} degrees) and at most 85 degrees"
                )
            roof["break"] = _number(a, "break", positive=True)
            if roof["break"] is not None and outline:
                b = _bounds(outline)
                span = (
                    min(b[2] - b[0], b[3] - b[1])
                    if shape == "mansard" or not ridge
                    else b[3] - b[1]
                    if ridge == "x"
                    else b[2] - b[0]
                )
                half = span / 2
                if roof["break"] > half - 0.05:
                    raise WriteToolError(
                        "break must leave at least 0.05 m to the middle of the roof: less than "
                        f"{_fmt(round((half - 0.05) * 1000) / 1000)} m"
                    )
        return _common(a, roof, False)
    if name == "create_opening":
        fill = _string(a["fill"]).lower() if _given(a.get("fill")) else None
        if fill and fill not in ("door", "window"):
            raise WriteToolError("fill must be door, window or null")
        if not _given(a.get("wall_id")):
            raise WriteToolError("wall_id is required")
        typed = _fill_type(cs, a, fill)
        if typed:
            fill = typed["fill"]
        opening = {
            "tool": name,
            "wall_id": _id_or_ref(cs, a["wall_id"], "wall_id"),
            "offset": _number(a, "offset", fallback=0),
            "width": _fill_size(a, typed, "width") if typed else _number(a, "width", fallback=0.9, positive=True),
            "height": _fill_size(a, typed, "height") if typed else _number(a, "height", fallback=2.1, positive=True),
            "sill": _number(a, "sill", fallback=0),
            "fill": fill,
            "name": _text(a, "name"),
        }
        if typed:
            side = _trim(_string(a["side"])).lower() if _given(a.get("side")) else "left"
            if side not in ("left", "right"):
                raise WriteToolError(
                    "side must be left or right, seen from the wall's start toward its end, or null for left"
                )
            opening["type"] = typed["ref"]
            opening["side"] = side
        return opening
    if name == "create_spaces":
        storey = _text(a, "storey")
        rooms = None
        if _given(a.get("rooms")):
            if not isinstance(a["rooms"], list) or not a["rooms"]:
                raise WriteToolError(
                    "rooms must be a list of {at, index or outline, name, long_name}, or null for every room"
                )
            if len(a["rooms"]) > MAX_ROOMS:
                raise WriteToolError(f"at most {MAX_ROOMS} rooms in one step")
            if not storey:
                raise WriteToolError(
                    "name the storey the rooms are on; storey null goes with rooms null (every room on every storey)"
                )
            indexes: set[Any] = set()
            rooms = []
            for i, r in enumerate(a["rooms"]):
                which = f"room {i + 1}"
                if not isinstance(r, dict):
                    raise WriteToolError(f"{which} must be {{at, index or outline, name, long_name}}")
                drawn = _given(r.get("outline"))  # the room's own edge (catalogue 1.50.0)
                if drawn and (_given(r.get("at")) or _given(r.get("index"))):
                    raise WriteToolError(f"{which} has an outline, so at and index must be null")
                if drawn:
                    edge = r["outline"]
                    edge = _corners([_corner(p, f"{which}: outline") for p in edge]) if isinstance(edge, list) else []
                    if not 3 <= len(edge) <= MAX_OUTLINE:
                        raise WriteToolError(f"{which}: outline must be 3 to {MAX_OUTLINE} different [x, y] corners")
                elif _given(r.get("at")) == _given(r.get("index")):
                    raise WriteToolError(
                        f"{which} needs one of at, an [x, y] point inside it in metres, or index, its index among the "
                        "storey's rooms in a report, or outline, the room's own corners"
                    )
                if not _given(r.get("name")):
                    raise WriteToolError(f"{which} needs a name")
                if _given(r.get("index")) and (not _integer(r["index"]) or r["index"] < 1):
                    raise WriteToolError(f"{which}: index must be a whole number from 1")
                if _given(r.get("index")) and r["index"] in indexes:
                    raise WriteToolError(f"{which}: index {_string(r['index'])} is listed twice")
                if _given(r.get("index")):
                    indexes.add(r["index"])
                rooms.append(
                    _room_extras(
                        r,
                        {
                            "at": _point(r["at"], f"{which}: at") if _given(r.get("at")) else None,
                            "index": r["index"] if _given(r.get("index")) else None,
                            "name": _slice(_string(r["name"]), 200),
                            "long_name": _text(r, "long_name"),
                            **({"outline": edge} if drawn else {}),
                        },
                    )
                )
            numbers = [r.get("number") for r in rooms]
            twice = next((i for i, r in enumerate(rooms) if r.get("number") and numbers.index(r["number"]) != i), None)
            if twice is not None:
                raise WriteToolError(
                    f"room {twice + 1} has the number of room {numbers.index(numbers[twice]) + 1}; a room number is "
                    "unique in the building"
                )
        # Without a list the wheel names the rooms itself: the person's word for a room with {n} for its index.
        return {
            "tool": name,
            "storey": storey,
            "rooms": rooms,
            "height": _number(a, "height", positive=True),
            "default_name": None if rooms else _TEXTS["ai.change.spaces.name"],
        }
    if name == "set_properties":
        pset: Any = _text(a, "pset", required=True)
        if not isinstance(a.get("properties"), list) or not a["properties"]:
            raise WriteToolError("properties must be a list of {name, value}")
        if _STANDARD_SET.fullmatch(_trim(pset)):
            raise WriteToolError(
                f"{pset} is no set's name: give IFC's set, such as Pset_WallCommon, or a set of your own, such as "
                "SE-ACME-42_Acoustics"
            )
        properties: dict[str, Any] = {}
        for i, p in enumerate(a["properties"]):
            value = p.get("value") if isinstance(p, dict) else None
            if not isinstance(p, dict) or not _given(p.get("name")) or not isinstance(value, _PROPERTY_VALUE):
                raise WriteToolError("every property needs a name and a value of one of the kinds the tool takes")
            if isinstance(value, list | dict):  # a list, bounds, a table, a reference or a complex property (1.41.0)
                properties[_slice(_string(p["name"]), 200)] = value  # the core checks it against the template
                continue
            unit = unit_in(value)
            if unit:
                number = unit[0].replace(",", ".", 1)
                raise WriteToolError(
                    f"property {i + 1}: give the number only, without its unit ({number}): IFC gives the property "
                    "its unit"
                )
            properties[_slice(_string(p["name"]), 200)] = _slice(value, 1000) if isinstance(value, str) else value
        targets = _property_targets(cs, a)
        op = {"tool": name, **targets, "pset": pset, "properties": _in_js_order(properties)}
        return catalogue_op(cs, name, op) if set(targets) != {"ids"} or _complex(properties) else op
    if name == "set_classification":
        system = _text(a, "system", required=True)
        class_name = _text(a, "name", required=True)
        classified = {
            "tool": name,
            **_targets_of(cs, a),
            "system": system,
            "code": _text(a, "code"),
            "name": class_name,
            "uri": _text(a, "uri"),
        }
        for key in ("edition", "source", "dictionary_uri"):  # the system's facts, when given
            value = _text(a, key)
            if value:
                classified[key] = value
        parents = _parents(a.get("parents"), classified["code"], class_name)
        if parents:
            classified["parents"] = parents  # the classes above it, when given (core 1.7.0)
        return classified
    if name == "remove_classification":  # the class of the code, else of the name, else every class of the system
        return {
            "tool": name,
            **_targets_of(cs, a),
            "system": _text(a, "system", required=True),
            "code": _text(a, "code"),
            "name": _text(a, "name"),
        }
    if name == "set_material":
        material = _text(a, "material", required=True)
        category = None
        if _given(a.get("category")):
            category = _trim(_string(a["category"])).lower()
            if category not in MATERIAL_CATEGORIES:
                raise WriteToolError(f"category must be {', '.join(MATERIAL_CATEGORIES)} or null")
        density = _number(a, "density", unit="kg/m³", positive=True)
        if density is not None and density > MAX_DENSITY:
            raise WriteToolError(f"density is kg/m³, at most {MAX_DENSITY}")
        resource = _resource(a.get("resource"))
        if category is None and density is None and not resource:
            raise WriteToolError("give a category, a density, a resource or more of them")
        return {"tool": name, "material": material, "category": category, "density": density, "resource": resource}
    if name == "assign":
        storey = _text(a, "storey")
        material = _text(a, "material")
        if not storey and not material:
            raise WriteToolError("give a storey, a material or both")
        assigned = {"tool": name, "ids": _id_list(cs, a.get("ids")), "storey": storey, "material": material}
        if _given(a.get("category")):
            category = _trim(_string(a["category"])).lower()
            if not material:
                raise WriteToolError("category goes with a material")
            if category not in MATERIAL_CATEGORIES:
                raise WriteToolError(f"category must be {', '.join(MATERIAL_CATEGORIES)} or null")
            assigned["category"] = category  # IfcMaterial.Category
        return assigned
    if name == "edit_element":
        return _edit_op(cs, a)
    if name == "transform_elements":
        op = {
            "tool": name,
            "ids": _id_list(cs, a.get("ids")),
            "dx": _number(a, "dx", fallback=0),
            "dy": _number(a, "dy", fallback=0),
            "dz": _number(a, "dz", fallback=0),
        }
        if not op["dx"] and not op["dy"] and not op["dz"]:
            raise WriteToolError("nothing to move: dx, dy and dz are all zero")
        return op
    if name == "delete_elements":
        if a.get("confirm") is not True:
            raise WriteToolError(
                "deleting needs confirm: true, and only when the person asked for it in this conversation"
            )
        return {"tool": name, "ids": _id_list(cs, a.get("ids")), "confirm": True}
    if name == "rotate_elements":  # catalogue 1.7.0, as the app checks it
        op = {
            "tool": name,
            "ids": _id_list(cs, a.get("ids")),
            "angle": _number(a, "angle", required=True, unit="degrees"),
            "about": _point(a.get("about"), "about"),
        }
        rest = math.fmod(op["angle"], 360)
        if abs(rest) < 1e-9 or abs(abs(rest) - 360) < 1e-9:
            raise WriteToolError("nothing to turn: angle is a whole turn")
        return op
    if name == "mirror_elements":
        op = {
            "tool": name,
            "ids": _id_list(cs, a.get("ids")),
            "start": _point(a.get("start"), "start"),
            "end": _point(a.get("end"), "end"),
        }
        if math.hypot(op["end"][0] - op["start"][0], op["end"][1] - op["start"][1]) < 0.01:
            raise WriteToolError("start and end are the same point: give two points of the mirror line")
        return op
    if name == "copy_elements":  # dx, dy and dz all 0 is a copy on the original, to be turned or mirrored next
        return {
            "tool": name,
            "ids": _id_list(cs, a.get("ids")),
            "dx": _number(a, "dx", fallback=0),
            "dy": _number(a, "dy", fallback=0),
            "dz": _number(a, "dz", fallback=0),
        }
    if name == "change_type":  # catalogue 1.6.0: the core checks that the type is one the elements' class takes
        return {"tool": name, "ids": _id_list(cs, a.get("ids")), "type": _id_or_ref(cs, a.get("type"), "type")}
    if name == "edit_fill_type":
        return _fill_type_op(cs, a)
    if name in ("append_type", "lift_type"):  # catalogue 1.6.0 and 1.7.0, as the app checks them
        return {"tool": name, "library": _library(a), "type": _trim(_text(a, "type", required=True) or "")}
    if name == "update_type":
        return {"tool": name, "id": _id_or_ref(cs, a.get("id"), "id"), "library": _library(a)}
    if name == "purge_unused":
        if a.get("confirm") is not True:
            raise WriteToolError(
                "purging needs confirm: true, and only when the person asked for it in this conversation"
            )
        return {"tool": name, "confirm": True}
    if name == "set_site":
        latitude = _number(a, "latitude", required=True, unit="degrees")
        longitude = _number(a, "longitude", required=True, unit="degrees")
        if latitude < -90 or latitude > 90:
            raise WriteToolError("latitude must be between -90 and 90 degrees")
        if longitude < -180 or longitude > 180:
            raise WriteToolError("longitude must be between -180 and 180 degrees")
        crs = _text(a, "crs")
        eastings = _number(a, "eastings")
        northings = _number(a, "northings")
        if crs:
            if not _EPSG.fullmatch(crs):
                raise WriteToolError("crs must be an EPSG code such as EPSG:3006")
            if eastings is None or northings is None:
                raise WriteToolError("eastings and northings (metres) are required with crs")
        elif eastings is not None or northings is not None:
            raise WriteToolError("eastings and northings need a crs such as EPSG:3006")
        return _vertical_datum(
            a,
            crs,
            {
                "tool": name,
                "latitude": latitude,
                "longitude": longitude,
                "elevation": _number(a, "elevation"),
                "crs": crs.upper() if crs else None,
                "eastings": eastings,
                "northings": northings,
                "rotation": _number(a, "rotation", fallback=0, unit="degrees"),
                "site_name": _text(a, "site_name"),
            },
        )
    if name == "set_responsible_party":
        return _party_op(a)
    if name == "set_document":
        return _document_op(cs, a)
    if name == "set_group":
        return _group_op(cs, name, a)
    if name == "set_approval":
        return _approval_op(cs, name, a)
    if name in FROM_CATALOGUE:
        return catalogue_op(cs, name, a)
    raise WriteToolError(f"unknown tool {name}")


def catalogue_op(cs: dict[str, Any], name: str, args: dict[str, Any] | None) -> dict[str, Any]:
    """One operation as the catalogue takes it (ADR 0036, F280 a): the fields the call gives, a null one kept only
    where the operation requires the field and takes null there, checked against the operation's schema and limits
    by ifc-model-ops itself, with every ref within those the change set has given. A field the tool takes as null
    for its default may be left out, and the core then gives it the default the catalogue's description names (the
    app's build writes it in; the server leaves it to the core). It builds the tools the copy does not have, and
    takes a client's operation that carries fields the copy does not know yet (``documents/changes.py``); the core
    checks the rest when it applies them."""
    if name not in _OPERATIONS:
        raise WriteToolError(f"unknown tool {name}")
    schema = _OPERATIONS[name]["operation"]
    given = {key: value for key, value in (args or {}).items() if key != "tool"}
    said = SAID_NULL.get(name)
    if said is not None and said not in given:
        raise WriteToolError(f"{said} is required; null is an answer too: see the tool's text")
    if name == "adopt_guids" and given.get("library") is not None:
        raise WriteToolError(_GUIDS_FROM_LIBRARY)
    op = {"tool": name, **_nulls_taken(schema, given)}
    if name == MANY and op.get("common") is None:
        op.pop("common", None)
    if name == "edit_type":  # a layer's role: left out it stays, null takes it away (catalogue 1.48.0)
        for layer, asked in zip(op.get("layers") or [], given.get("layers") or [], strict=False):
            if isinstance(layer, dict) and isinstance(asked, dict) and "role" in asked:
                layer["role"] = asked["role"]
    found = ifc_model_ops_cli.schema_problems(_defaults_left(schema, _OPERATIONS[name]["tool"]), op, "")
    if found:
        path, keyword, limit, _message = found[0]  # the core's message may quote the value: never repeated
        raise WriteToolError(_problem(schema, str(path), str(keyword), limit))
    if name in ("copy_elements", "array_elements") and (made := _copies(op)) > MAX_COPIES:
        raise WriteToolError(f"{made} copies are more than one step makes (at most {MAX_COPIES})")
    _refs_within(cs, schema, op)
    return _many(cs, op) if name == MANY else op


#: The most copies one step makes, counted before any is given a ref: a small call must not ask for many.
MAX_COPIES = int(CATALOGUE["limits"]["max_ids"]["value"])


def _copies(op: dict[str, Any]) -> int:
    """The copies an operation makes: array_elements' further elements in each row, or, of copy_elements, one of each
    element in every storey named, a storey at a time."""
    each = int(op.get("count") or 1) - 1 if op["tool"] == "array_elements" else len(op.get("storeys") or [None])
    return len(op.get("ids") or []) * each


#: The turn in degrees from which the core draws a bend at a point of create_run's path; below it the stretches meet.
RUN_TURN = float(CATALOGUE["limits"]["min_bend_angle"]["value"])


def _run_parts(path: list[list[float]]) -> int:
    """The refs create_run gives: one per stretch, one per bend, and the ports at the run's two ends. The bends are
    counted as the core counts them (``run_legs``), so that a later step's ref names what the core gives it."""
    points = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in path]
    ways = []
    for a, b in itertools.pairwise(points):
        length = math.dist(a, b) or 1.0  # two points in one place: the core refuses the step
        ways.append([(b[k] - a[k]) / length for k in range(3)])
    turns = [
        math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b, strict=True)))))
        for a, b in itertools.pairwise(ways)
    ]
    return len(ways) + sum(math.degrees(turn) >= RUN_TURN for turn in turns) + 2


#: One step of many elements (catalogue 1.50.0): ``operation`` repeated, each item's fields laid over ``common``'s.
MANY = "create_elements"


#: The most values ``common`` gives all the items together: each is checked for every item, so that a small call must
#: not ask for much work.
MAX_REPEATED = 25_000


def _values(value: Any) -> int:
    """How many single values a value holds."""
    if isinstance(value, dict | list):
        return 1 + sum(map(_values, value.values() if isinstance(value, dict) else value))
    return 1


def _says(value: Any) -> bool:
    """Whether a value left out would change what was asked for: null, an empty text, false and zero do not."""
    return value is not None and value != "" and value is not False and not (_is_number(value) and value == 0)


def _many(cs: dict[str, Any], op: dict[str, Any]) -> dict[str, Any]:
    """create_elements with each item checked as a call of its operation, on a change set that holds the items before
    it, so that an item may name the ref of an earlier one, and with the values as those checks leave them (the app's
    write-many)."""
    name, common = op["operation"], op.get("common") or {}
    fields = fields_of(name) - {"tool"}
    if _values(common) * len(op["items"]) > MAX_REPEATED:
        raise WriteToolError(
            f"common holds too much for {len(op['items'])} items (at most {MAX_REPEATED} values together): give fewer "
            "items in a step"
        )
    trial = {"ops": list(cs["ops"]), "refs": cs["refs"]}
    built: list[dict[str, Any]] = []
    for index, item in enumerate(op["items"]):
        merged = {**common, **item}
        if set(merged) - fields:  # its name is the call's own word, which is never repeated
            raise WriteToolError(f"items[{index}]: holds a field {name} does not take")
        try:
            made = build(trial, name, merged)
        except _WholeRefused as refused:
            raise _WholeRefused(f"items[{index}]: {refused}") from None
        except WriteToolError as refused:
            raise WriteToolError(f"items[{index}]: {refused}") from None
        give_refs(trial, made)
        trial["ops"].append(made)
        built.append(made)

    items = []
    for index, (made, item) in enumerate(zip(built, op["items"], strict=True)):
        own = {}
        for key, value in {**common, **item}.items():
            kept = made.get(key)
            if kept is None and _says(value):  # never passed on unchecked: the core would take it, or draw otherwise
                raise WriteToolError(f"items[{index}]: {key} does not go with the rest of the item")
            if key in item and (kept is not None or common.get(key) is not None):
                own[key] = kept if value is not None else None  # null goes before common's
        items.append(own or {"name": None})
    shared = {}
    for key, value in common.items():
        heirs = [made.get(key) for made, item in zip(built, op["items"], strict=True) if key not in item]
        if value is None or not heirs or heirs[0] is None:
            continue
        if any(heir != heirs[0] for heir in heirs):
            raise WriteToolError(f"common.{key} is not the same for every item: give it in each of them")
        shared[key] = heirs[0]
    return {"tool": MANY, "operation": name, **({"common": shared} if shared else {}), "items": items}


#: What a problem of the catalogue's schema check is, in the server's own words, which never repeat the value.
_PROBLEMS = {
    "type": "is not of the type it takes",
    "const": "is not the value it takes",
    "enum": "is not one of the values it takes",
    "minimum": "is less than it takes",
    "exclusiveMinimum": "is not more than it takes",
    "maximum": "is more than it takes",
    "maxLength": "is longer than it takes",
    "pattern": "is not in the form it takes",
    "minItems": "has fewer items than it takes",
    "maxItems": "has more items than it takes",
    "required": "is required",
    "minProperties": "has fewer fields than it takes",
    "additionalProperties": "holds a field it does not take",
    "propertyNames": "holds a name it does not take",
}
_PLACE = re.compile(r"\.([^.\[]*)|\[([0-9]+)\]")


def _problem(schema: dict[str, Any], path: str, keyword: str, limit: Any) -> str:
    """The place of a problem by the schema's own names and indexes, and what it is: a name the schema does not
    have, such as a field the call made up, is never repeated."""
    place, names, unknown = [], _names(schema), False
    for named, index in _PLACE.findall(path):
        if index:
            place.append(f"[{index}]")
        elif named in names and not unknown:
            place.append(("." if place else "") + named)
        else:
            unknown = True
    if keyword == "additionalProperties" and place and not place[-1].startswith("["):
        place.pop()  # the made-up field itself
    where = "".join(place) or "the step"
    said = _PROBLEMS.get(keyword, "is not what it takes")
    if keyword in ("maximum", "maxLength", "maxItems") and isinstance(limit, (int, float)):
        said += f" (at most {_js_number(limit)})"
    return f"{where} {said}"


def _names(schema: Any) -> set[str]:
    """Every field name of a schema, at any depth."""
    found: set[str] = set()
    if isinstance(schema, dict):
        for key, value in (schema.get("properties") or {}).items():
            found.add(str(key))
            found |= _names(value)
        for key in ("items", "anyOf", "oneOf", "additionalProperties"):
            for value in schema.get(key) if isinstance(schema.get(key), list) else [schema.get(key)]:
                found |= _names(value)
    return found


def _nulls_taken(schema: Any, value: Any) -> Any:
    """``value`` without its nulls, at any depth, but where the schema requires the field and takes null there: a
    field the call left as the tool's default, as the app's build leaves an optional field out. A map by name (an
    object without ``properties``, such as set_entity_attributes' ``attributes``) is data, where null says $."""
    if isinstance(value, dict) and isinstance(schema, dict) and "properties" not in schema:
        return value
    if isinstance(value, dict) and isinstance(schema, dict):
        fields, required = schema.get("properties") or {}, set(schema.get("required") or ())
        return {
            key: _nulls_taken(fields.get(key), item)
            for key, item in value.items()
            if item is not None or (key in required and _takes_null(fields.get(key)))
        }
    if isinstance(value, list) and isinstance(schema, dict):
        return [_nulls_taken(schema.get("items"), item) for item in value]
    return value


#: Fields where null is no default but says something: that what is named is taken out of what holds it, or that an
#: element is built up by the rules it had (catalogue 1.142.0).
SAID_NULL = {
    "set_group_parent": "parent",
    "nest_elements": "host",
    "move_spatial": "parent",
    "clip_elements": "by",
    "set_service_life": "years",
    "set_true_north": "angle",
    "set_clearance": "box",
    "layers_to_parts": "layers",
}
_GUIDS_FROM_LIBRARY = (
    "library: this server opens no earlier version of a model for adopt_guids; give pairs of an element and the "
    "GlobalId it is to have"
)


def _defaults_left(schema: Any, tool: Any) -> Any:
    """The operation's schema without requiring the fields the tool takes as null, at any depth: the core gives
    each its default. A field with one value it takes has none: ``confirm: true`` is given, never supplied."""
    if not isinstance(schema, dict) or not isinstance(tool, dict):
        return schema
    out = dict(schema)
    fields, given = schema.get("properties"), tool.get("properties") or {}
    if isinstance(fields, dict):
        out["properties"] = {key: _defaults_left(value, given.get(key)) for key, value in fields.items()}
        if "required" in schema:
            out["required"] = [
                key
                for key in schema["required"]
                if "const" in (fields.get(key) or {}) or not _takes_null(given.get(key))
            ]
    if isinstance(schema.get("items"), dict):
        out["items"] = _defaults_left(schema["items"], tool.get("items"))
    if isinstance(schema.get("anyOf"), list):
        options = [option for option in tool.get("anyOf") or [tool] if isinstance(option, dict)]
        out["anyOf"] = [_defaults_left(option, _matching(option, options)) for option in schema["anyOf"]]
    return out


def _matching(option: dict[str, Any], options: list[dict[str, Any]]) -> Any:
    """The tool's option of the same kind as the operation's: an object for an object, a list for a list."""
    wanted = "properties" if "properties" in option else "items" if "items" in option else None
    return next((given for given in options if wanted and wanted in given), None)


def _takes_null(schema: Any) -> bool:
    if not isinstance(schema, dict):
        return False
    types = schema.get("type")
    return (
        types == "null"
        or (isinstance(types, list) and "null" in types)
        or any(_takes_null(option) for option in schema.get("anyOf") or [])
    )


def fields_of(name: str) -> set[str]:
    """The fields an operation of the catalogue has, ``tool`` with them."""
    return {"tool", *_OPERATIONS[name]["operation"]["properties"]}


def _refs_within(cs: dict[str, Any], schema: Any, value: Any) -> None:
    """Every ref new-n where the schema takes one (its pattern names new-) within those ``cs`` has given."""
    if not isinstance(schema, dict):
        return
    if isinstance(value, str) and "new-" in str(schema.get("pattern", "")) and _REF.fullmatch(value):
        _id_or_ref(cs, value, "ids")
    elif isinstance(value, list):
        for item in value:
            _refs_within(cs, schema.get("items"), item)
    elif isinstance(value, dict):
        properties = schema.get("properties") or {}
        for key, item in value.items():
            _refs_within(cs, properties.get(key), item)


def give_refs(cs: dict[str, Any], op: dict[str, Any]) -> None:
    """The refs of an operation, counted on from those ``cs`` has given, as the wheel numbers them, by the catalogue's
    ``ref``: one for an operation that makes one thing, and one per item for the others, in their order:
    create_spaces and split_space one per listed room, array_elements one per copy (the first copies of all the
    elements given first),
    create_elements one per item, split_along one per distance, array_along one per copy, create_run one per part of the run, copy_elements one per element in every storey named, and the rest one per element
    given (create_footings, create_coverings). append_flat is given the flat's own ref alone, and the steps after it
    none, since the number of its rooms is in the library's file (:data:`FLAT`)."""
    if _after_flat(cs):
        return
    kind = _OPERATIONS[op["tool"]]["ref"] if op["tool"] in _OPERATIONS else "none"
    if kind == "per_item" and op["tool"] != FLAT:
        if op["tool"] in ("create_spaces", "split_space"):
            items = len(op.get("rooms") or [])
        elif op["tool"] == MANY:
            items = len(op["items"]) if _OPERATIONS[op["operation"]]["ref"] != "none" else 0  # connect_ports: none
        elif op["tool"] in ("copy_elements", "array_elements"):
            items = _copies(op)
        elif op["tool"] == "split_along":
            items = len(op.get("at") or [])
        elif op["tool"] == "array_along":
            items = int(op["count"]) - 1
        elif op["tool"] == "create_run":
            items = _run_parts(op["path"])
        else:
            items = len(op.get("ids") or [])
        op["refs"] = []
        for _item in range(items):
            cs["refs"] += 1
            op["refs"].append(f"new-{cs['refs']}")
    elif kind != "none":
        cs["refs"] += 1
        op["ref"] = f"new-{cs['refs']}"


def call(cs: dict[str, Any], name: str, args: dict[str, Any] | None) -> dict[str, Any]:
    """Run one write tool against a change set ``{"ops": [...], "refs": n}``: the operation is checked and appended,
    never applied. Errors are answers, so the model can mend the call."""
    if not cs:
        return {"error": "no change set is open"}
    if name == "manage_changeset":
        action = _string(args["action"]) if args and _truthy(args.get("action")) else "list"
        if action == "clear":
            cs["ops"] = []
            cs["refs"] = 0
            return {"ok": True, "steps": 0}
        if action == "remove_last":
            last = cs["ops"].pop() if cs["ops"] else None
            if last:
                cs["refs"] -= len(last["refs"]) if last.get("refs") is not None else 1 if last.get("ref") else 0
            return {"ok": True, "removed": describe(last) if last else None, "steps": len(cs["ops"])}
        if action != "list":
            return {"error": "action must be list, remove_last or clear"}
        return {
            "steps": [
                {
                    "step": i + 1,
                    "tool": op["tool"],
                    "ref": op.get("ref") or (", ".join(op["refs"]) if op.get("refs") else None),
                    "description": describe(op),
                }
                for i, op in enumerate(cs["ops"])
            ]
        }
    if not has(name):
        return {"error": f"unknown tool {name}"}
    if len(cs["ops"]) >= MAX_OPS:
        return {"error": f"the change set holds {MAX_OPS} steps already; ask the person to approve it first"}
    try:
        op = build(cs, name, args)
    except WriteToolError as exc:
        return {"error": str(exc)}
    give_refs(cs, op)
    cs["ops"].append(op)
    out: dict[str, Any] = {"ok": True, "step": len(cs["ops"]), "description": describe(op)}
    if op.get("ref"):
        out["ref"] = op["ref"]
    if op.get("refs"):
        out["refs"] = op["refs"]
    if _after_flat(cs) and _OPERATIONS.get(op["tool"], {}).get("ref", "none") != "none":
        out["note"] = _FLAT_NOTE
    if op["tool"] == "create_roof" and op["outline"] and not _rectangular(op["outline"]):
        b = _bounds(op["outline"])
        out["note"] = (
            f"the outline is not a rectangle along x and y ({len(op['outline'])} corners), so for now the roof covers "
            f"its bounding box: {_fmt(b[2] - b[0])} × {_fmt(b[3] - b[1])} m from ({_fmt(b[0])}, {_fmt(b[1])})"
        )
    advice = _own_set_advice(op) if op["tool"] == "set_properties" else None
    if advice:
        out["note"] = advice
    return out


# -- describe() with the English lines of the app's catalogue ------------------------------------------------------

_TEXTS = {
    "ai.change.storey.lowest": "the lowest storey",
    "ai.change.create_storeys_and_grid": "Storeys: {storeys}{grid}",
    "ai.change.grid": "; grid of {nx}×{ny} bays of {x}×{y} m",
    "ai.change.create_wall": "{ref} Wall {name} on {storey} from ({x1}, {y1}) to ({x2}, {y2}), {thickness} m thick, "
    "{height} m high",
    "ai.change.wall.partition": ", a non-load-bearing interior wall",
    "ai.change.create_slab": "{ref} Slab {name} on {storey}, {thickness} m thick{outline}",
    "ai.change.outline.grid": ", following the grid",
    "ai.change.outline.points": ", {n} corners",
    "ai.change.create_opening": "{ref} {fill} {name} in wall {wall}, {width}×{height} m, {offset} m from the wall's "
    "start",
    "ai.change.fill.door": "Door",
    "ai.change.fill.window": "Window",
    "ai.change.fill.none": "Opening",
    "ai.change.set_properties": "{pset} on {ids}: {props}",
    "ai.change.set_classification": "Classify {ids} in {system}: {cls}",
    "ai.change.set_classification.under": "under {path}",
    "ai.change.remove_classification": "Take {cls} of {system} off {ids}",
    "ai.change.remove_classification.all": "every class",
    "ai.change.set_document": "Refer {ids} to the document {document}",
    "ai.change.set_group.zone": "Group {ids} in the zone {name}",
    "ai.change.set_group.zone.remove": "Take {ids} out of the zone {name}",
    "ai.change.set_group.system": "Group {ids} in the system {name}",
    "ai.change.set_group.system.remove": "Take {ids} out of the system {name}",
    "ai.change.set_group.group": "Group {ids} in the group {name}",
    "ai.change.set_group.group.remove": "Take {ids} out of the group {name}",
    "ai.change.set_approval": "Approve {ids} in {name}",
    "ai.change.set_approval.remove": "Take {ids} out of the approval {name}",
    "ai.change.set_document.remove": "Take the document {document} off {ids}",
    "ai.change.classification.materials": "the materials {names}",
    "ai.change.classification.materials.one": "the material {names}",
    "ai.change.set_material": "The material {material}: {facts}",
    "ai.change.set_material.category": "category {category}",
    "ai.change.set_material.density": "density {density} kg/m³",
    "ai.change.set_material.resource": "the resource {resource} in {library}",
    "ai.change.assign": "Assign {ids}{storey}{material}",
    "ai.change.assign.storey": " to storey {storey}",
    "ai.change.assign.material": " the material {material}",
    "ai.change.transform_elements": "Move {ids} by ({dx}, {dy}, {dz}) m",
    "ai.change.delete_elements": "Delete {ids}",
    "ai.change.delete_elements.delete": "Delete with everything in them: {ids}",
    "ai.change.delete_elements.move": "Delete and put what is in them in {container}: {ids}",
    "ai.change.delete_elements.nearest": "the nearest that may hold it",
    "ai.change.change_type": "Change the type of {ids} to {type}",
    "ai.change.purge_unused": "Purge unused types, materials, profiles and styles",
    "ai.change.rotate_elements": "Turn {ids} by {angle}° about ({x}, {y})",
    "ai.change.mirror_elements": "Mirror {ids} across the line ({x1}, {y1})–({x2}, {y2})",
    "ai.change.copy_elements": "Copy {ids} by ({dx}, {dy}, {dz}) m",
    "ai.change.append_type": "Take the type {type} from the library {library}",
    "ai.change.update_type": "Update the type {id} from the library {library}",
    "ai.change.lift_type": "Lift the type {type} from the model {library} into the library",
    "ai.change.edit_fill_type": "Change the lining and panels of the type {type}: {changes}",
    "ai.change.edit_fill_type.lining_depth": "lining depth {value} m",
    "ai.change.edit_fill_type.lining_thickness": "lining thickness {value} m",
    "ai.change.edit_fill_type.frame_depth": "panel depth {value} m",
    "ai.change.edit_fill_type.width": "width {value} m",
    "ai.change.edit_fill_type.height": "height {value} m",
    "ai.change.set_site": "Site{name}: {lat}, {lon}{elevation}{crs}",
    "ai.change.set_site.elevation": ", height {elevation} m",
    "ai.change.set_site.crs": ", {crs} E {eastings} N {northings}",
    "ai.change.set_site.rotation": ", rotated {rotation}°",
    "ai.change.create_roof": "{ref} Roof{name} on {storey}: {shape}{pitch} {extent}{overhang}",
    "ai.change.roof.gable": "gable roof",
    "ai.change.roof.hip": "hip roof",
    "ai.change.roof.shed": "shed roof",
    "ai.change.roof.flat": "flat roof",
    "ai.change.roof.gambrel": "gambrel roof",
    "ai.change.roof.mansard": "mansard roof",
    "ai.change.roof.lower": " (lower faces {lower}° up to the break {break} m in)",
    "ai.change.roof.size": "over {x} × {y} m",
    "ai.change.roof.walls": "over the walls",
    "ai.change.roof.overhang": ", overhang {overhang} m",
    "ai.change.storey.top": "the top storey",
    "ai.change.create_spaces": "{ref} Rooms on {storey}: {rooms}{height}",
    "ai.change.spaces.at": "{name} at ({x}, {y})",
    "ai.change.spaces.index": "{name} (room {index})",
    "ai.change.spaces.all": "every room the walls enclose, named {names} …",
    "ai.change.spaces.every": "every storey with rooms",
    "ai.change.spaces.height": ", {height} m high",
    "ai.change.spaces.name": "Room {n}",
    "ai.change.bearing.true": ", load-bearing",
    "ai.change.bearing.false": ", not load-bearing",
    "ai.change.status.new": ", new",
    "ai.change.status.existing": ", existing",
    "ai.change.status.demolish": ", to be demolished",
    "ai.change.status.temporary": ", temporary",
    "ai.change.define_type": "{ref} {kind} {name}{predefined}: {layers} ({thickness} m)",
    "ai.change.type.wall": "Wall type",
    "ai.change.type.slab": "Slab type",
    "ai.change.type.roof": "Roof type",
    "ai.change.typed": ", type {type}",
    "ai.change.type.covering": "Covering type",
    "ai.change.type.column": "Column type",
    "ai.change.type.beam": "Beam type",
    "ai.change.type.footing": "Footing type",
    "ai.change.type.railing": "Railing type",
    "ai.change.type.door": "Door type",
    "ai.change.type.window": "Window type",
    "ai.change.define_type.element": "{ref} {kind} {name}{predefined}",
    "ai.change.define_type.size": ": {operation}, {width}×{height} m",
    "ai.change.define_type.material": ", material {material}",
    "ai.change.define_type.profile": ", profile {profile}",
    "ai.change.side.right": ", facing the wall's right side",
    "ai.change.create_element": "{ref} {cls}{predefined}{name} on {storey}{at}: {body}",
    "ai.change.at": " at ({x}, {y})",
    "ai.change.storey.whole": "the whole's storey",
    "ai.change.shape.rectangle": "rectangle {x} × {y} m",
    "ai.change.shape.circle": "circle of radius {radius} m",
    "ai.change.shape.polygon": "outline of {n} corners",
    "ai.change.shape.i": "I section {x} × {y} m (web {wall} mm, flanges {flange} mm)",
    "ai.change.shape.u": "channel {x} × {y} m (web {wall} mm, flanges {flange} mm)",
    "ai.change.shape.t": "tee {x} × {y} m (web {wall} mm, flange {flange} mm)",
    "ai.change.shape.l": "angle {x} × {y} m, {wall} mm thick",
    "ai.change.shape.rectangle_hollow": "rectangular tube {x} × {y} m, wall {wall} mm",
    "ai.change.shape.circle_hollow": "round tube of radius {radius} mm, wall {wall} mm",
    "ai.change.shape.up": ", {depth} m up",
    "ai.change.shape.along": ", {depth} m long in the direction {rotation}°",
    "ai.change.ramp": "straight ramp {length} m long on the plan and {rise} m high (slope 1:{slope}), {width} m wide, "
    "rising in the direction {rotation}°",
    "ai.change.stair": "straight stair of {risers} risers, riser height {riser} m, tread length {tread} m, {width} m "
    "wide, rising in the direction {rotation}°",
    "ai.change.stair.landing": ", landing {landing} m",
    "ai.change.stair.turn.left": ", turning left after {first} risers over a landing",
    "ai.change.stair.turn.right": ", turning right after {first} risers over a landing",
    "ai.change.stair.back.left": ", turning back to the left after {first} risers over a landing",
    "ai.change.stair.back.right": ", turning back to the right after {first} risers over a landing",
    "ai.change.stair.quarter": "stair of two flights with {risers} risers, riser height {riser} m, tread length "
    "{tread} m, {width} m wide, rising in the direction {rotation}°",
    "ai.change.shape.type": "the type's profile",
    "ai.change.railing": "railing along {n} points, {length} m long and {height} m high, posts at most {spacing} m "
    "apart",
    "ai.change.railing.panel": ", with a {panel} mm panel",
    "ai.change.part_of": ", part of {whole}",
    "ai.change.host": ", covering {host}",
    "ai.change.edit_element": "Change {id}: {changes}",
    "ai.change.edit.name": "name {name}",
    "ai.change.edit.start": "start at {point}",
    "ai.change.edit.end": "end at {point}",
    "ai.change.edit.thickness": "thickness {value} m",
    "ai.change.edit.height": "height {value} m",
    "ai.change.edit.type": "type {type}",
    "ai.change.edit.outline": "outline of {n} corners",
    "ai.change.edit.offset": "{value} m from the wall's start",
    "ai.change.edit.width": "width {value} m",
    "ai.change.edit.sill": "sill {value} m",
    "ai.change.edit.pitch": "pitch {value}°",
    "ai.change.edit.overhang": "overhang {value} m",
    "ai.change.edit.base": "eaves height {value} m",
    "party.role.architect": "Architect",
    "party.role.structuralengineer": "Structural engineer",
    "party.role.mechanicalengineer": "Mechanical engineer (HVAC)",
    "party.role.electricalengineer": "Electrical engineer",
    "party.role.civilengineer": "Civil engineer",
    "party.role.engineer": "Engineer",
    "party.role.consultant": "Consultant",
    "party.role.costengineer": "Cost engineer",
    "party.role.commissioningengineer": "Commissioning engineer",
    "party.role.projectmanager": "Project manager",
    "party.role.constructionmanager": "Construction manager",
    "party.role.fieldconstructionmanager": "Site manager",
    "party.role.contractor": "Contractor",
    "party.role.subcontractor": "Subcontractor",
    "party.role.supplier": "Supplier",
    "party.role.manufacturer": "Manufacturer",
    "party.role.reseller": "Reseller",
    "party.role.client": "Client",
    "party.role.owner": "Owner",
    "party.role.buildingowner": "Building owner",
    "party.role.buildingoperator": "Building operator",
    "party.role.facilitiesmanager": "Facilities manager",
    "party.role.userdefined": "Other role",
    "ai.change.set_responsible_party": "Responsible party: {organization}{role}",
    "ai.change.party.designation": ", designation {designation}",
    "ai.change.party.contact": ", contact {contact}",
    "ai.change.party.person": ", with a contact person",
    "ai.change.party.noperson": ", without a contact person",
    "ai.change.type.curtain_wall": "Curtain wall type",
    **{
        f"ai.change.type.{kind}": f"{kind.capitalize().replace('_', ' ')} type" for kind in (*RUN_CLASS, "junction_box")
    },
    "ai.change.define_type.curtain": ": mullions and transoms {width} × {depth} m, glass {thickness} m",
    "ai.change.define_type.panel": ", glass {material}",
    "ai.change.curtain": "curtain wall from ({x1}, {y1}) to ({x2}, {y2}), {height} m high, {bays} × {rows} panels",
    "ai.change.curtain.base": ", from {base} m above the storey",
    "ai.change.curtain.panel": "Panel",
    "ai.change.curtain.mullion": "Mullion",
    "ai.change.curtain.transom": "Transom",
}


def _t(key: str, **params: Any) -> str:
    return _fill(_TEXTS.get(key, key), **params)


def _fmt(v: Any) -> str:
    if _finite(v):
        return _js_number(_round(_double(v) * 1000) / 1000)
    return "" if v is None else _string(v)


def _ids_text(ids: list[Any] | None) -> str:
    return ", ".join(_fmt(x) for x in ids or [])


def _value_text(value: Any) -> str:
    """A property's value as a step's line shows it: a list, bounds, a table, a reference or a complex property as
    its JSON (catalogue 1.41.0), one value as the app writes it."""
    return json.dumps(value, ensure_ascii=False)[:200] if isinstance(value, list | dict) else _fmt(value)


def _targets_text(op: dict[str, Any]) -> str:
    """A classification step's targets: its ids and its materials by name (catalogue 1.4.0)."""
    materials = op.get("materials") or []
    named = ""
    if materials:
        key = "ai.change.classification.materials" + (".one" if len(materials) == 1 else "")
        named = _t(key, names=", ".join(map(str, materials)))  # names, or STEP ids (set_properties)
    return ", ".join(text for text in (_ids_text(op.get("ids")), named) if text)


def _thick(op: dict[str, Any]) -> str:
    """The thickness of a step, a dash when the wheel takes it from a type of the model."""
    return "–" if op.get("thickness") is None else _fmt(op["thickness"])


def _typed_text(op: dict[str, Any]) -> str:
    """ ", type new-1" after a typed wall, slab or roof."""
    return _t("ai.change.typed", type=_fmt(op["type"])) if op.get("type") is not None else ""


def _common_text(op: dict[str, Any]) -> str:
    """ ", load-bearing" and ", existing" after a step that gives them (a partition says it bears no load already)."""
    bearing = op.get("load_bearing")
    out = (
        _t("ai.change.bearing." + ("true" if bearing else "false"))
        if isinstance(bearing, bool) and not (op.get("partition") and not bearing)
        else ""
    )
    return out + (_t("ai.change.status." + _string(op["status"]).lower()) if op.get("status") else "")


def _edit_text(op: dict[str, Any]) -> str:
    """What an edit_element step changes, in the order of the tool's fields."""

    def at(p: list[Any]) -> str:
        return f"({_fmt(p[0])}, {_fmt(p[1])})"

    parts = []
    if op.get("name"):
        parts.append(_t("ai.change.edit.name", name=op["name"]))
    if op.get("start"):
        parts.append(_t("ai.change.edit.start", point=at(op["start"])))
    if op.get("end"):
        parts.append(_t("ai.change.edit.end", point=at(op["end"])))
    if "thickness" in op:
        parts.append(_t("ai.change.edit.thickness", value=_fmt(op["thickness"])))
    if "type" in op:
        parts.append(_t("ai.change.edit.type", type=_fmt(op["type"])))
    if op.get("outline"):
        parts.append(_t("ai.change.edit.outline", n=str(len(op["outline"]))))
    for key in ("offset", "width", "height", "sill", "pitch", "overhang", "base"):
        if key in op:
            parts.append(_t("ai.change.edit." + key, value=_fmt(op[key])))
    return ", ".join(parts)


def _describe_type(op: dict[str, Any]) -> str:
    base = {
        "ref": op.get("ref") or "",
        "kind": _t("ai.change.type." + op["kind"]),
        "name": op["name"],
        "predefined": " " + op["predefined_type"] if op.get("predefined_type") else "",
    }
    if not op.get("layers"):
        size = (
            _t(
                "ai.change.define_type.size",
                operation=op.get("operation") or op.get("partitioning"),
                width=_fmt(op["width"]),
                height=_fmt(op["height"]),
            )
            if op.get("width")
            else ""
        )
        curtain = (
            _t(
                "ai.change.define_type.curtain",
                width=_fmt(op["member_width"]),
                depth=_fmt(op["member_depth"]),
                thickness=_fmt(op["panel_thickness"]),
            )
            if op.get("member_width")
            else ""
        )
        material = _t("ai.change.define_type.material", material=op["material"]) if op.get("material") else ""
        profile = _t("ai.change.define_type.profile", profile=_profile_text(op["profile"])) if op.get("profile") else ""
        panel = _t("ai.change.define_type.panel", material=op["panel_material"]) if op.get("panel_material") else ""
        return _t("ai.change.define_type.element", **base) + size + curtain + material + profile + panel
    layers = ", ".join(f"{layer['material']} {_fmt(layer['thickness'])} m" for layer in op["layers"])
    return _t("ai.change.define_type", **base, layers=layers, thickness=_fmt(_layers_thickness(op["layers"])))


def _profile_text(s: dict[str, Any]) -> str:
    """A profile in words: its section, then its kind and sizes (thicknesses and a tube's radius in millimetres)."""
    mm = 1000 if s["profile"] == "circle_hollow" else 1
    return (s["section"] + ", " if s.get("section") else "") + _t(
        "ai.change.shape." + s["profile"],
        x=_fmt(s.get("x")),
        y=_fmt(s.get("y")),
        radius=_fmt(s["radius"] * mm if s.get("radius") is not None else None),
        n=str(len(s.get("outline") or [])),
        wall=_fmt((s.get("wall") or 0) * 1000),
        flange=_fmt((s.get("flange") or 0) * 1000),
    )


def _describe_element(op: dict[str, Any]) -> str:
    s: Any = op.get("shape")
    depth = _fmt(s["depth"]) if s and s.get("depth") is not None else "–"
    stair = op.get("stair")
    ramp = op.get("ramp")
    railing = op.get("railing")
    c = op.get("curtain")
    if c:
        bays, rows = _curtain_grid(c)
        body = _t(
            "ai.change.curtain",
            x1=_fmt(c["start"][0]),
            y1=_fmt(c["start"][1]),
            x2=_fmt(c["end"][0]),
            y2=_fmt(c["end"][1]),
            height=_fmt(c["height"]),
            bays=_fmt(bays),
            rows=_fmt(rows),
        ) + (_t("ai.change.curtain.base", base=_fmt(c["base"])) if c.get("base") else "")
    elif railing:
        path = railing.get("path") or []
        length = sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in itertools.pairwise(path))
        body = _t(
            "ai.change.railing",
            n=str(len(path)),
            length=_fmt(round(length * 1000) / 1000),
            height="–" if railing.get("height") is None else _fmt(railing["height"]),
            spacing="–" if railing.get("spacing") is None else _fmt(railing["spacing"]),
        ) + (_t("ai.change.railing.panel", panel=_fmt(railing["panel"] * 1000)) if railing.get("panel") else "")
    elif ramp:
        body = _t(
            "ai.change.ramp",
            length=_fmt(ramp["length"]),
            rise=_fmt(ramp["rise"]),
            width=_fmt(ramp["width"]),
            slope=_fmt(round(ramp["length"] / ramp["rise"] * 10) / 10),
            rotation=_fmt(op.get("rotation") or 0),
        ) + (_t("ai.change.stair.landing", landing=_fmt(ramp["landing"])) if ramp.get("landing") else "")
    elif stair and stair.get("risers") is None:  # a stair from its rise or to its end (catalogue 1.34.0)
        end = stair.get("end")
        body = "stair" + (f" to ({_fmt(end[0])}, {_fmt(end[1])})" if isinstance(end, list) and len(end) == 2 else "")
        body += f", {_fmt(stair['width'])} m wide" if stair.get("width") is not None else ""
    elif stair and stair.get("spiral"):  # catalogue 1.52.0
        said = {key: value for key, value in stair["spiral"].items() if value is not None}
        body = f"spiral stair with {_fmt(stair['risers'])} risers, {_words(said)}"
    elif stair:
        turn, winders = stair.get("turn"), stair.get("winders")
        body = (
            _t(
                "ai.change.stair.quarter" if turn else "ai.change.stair",
                risers=_fmt(stair["risers"]),
                riser=_fmt(stair["riser_height"]),
                tread=_fmt(stair["tread_length"]),
                width=_fmt(stair["width"]),
                rotation=_fmt(op.get("rotation") or 0),
            )
            + (
                _t(
                    ("ai.change.stair.back." if stair.get("angle") == 180 else "ai.change.stair.turn.") + turn,
                    first=_fmt(stair["first"]),
                ).replace("over a landing", f"with {_fmt(winders)} winding steps" if winders else "over a landing")
                if turn
                else ""
            )
            + (_t("ai.change.stair.landing", landing=_fmt(stair["landing"])) if stair.get("landing") else "")
        )
    elif s is None:  # catalogue 1.49.0
        body = "the shape of its type" if op.get("type") is not None else "a place without a shape"
    else:
        body = (_t("ai.change.shape.type") if s["profile"] == "type" else _profile_text(s)) + (
            _t("ai.change.shape.along", depth=depth, rotation=_fmt(op.get("rotation") or 0))
            if s.get("along") == "x"
            else _t("ai.change.shape.up", depth=depth)
        )
    whole = _t("ai.change.storey.whole") if op.get("part_of") else _t("ai.change.storey.lowest")
    return (
        _t(
            "ai.change.create_element",
            ref=op.get("ref") or "",
            cls=op["ifc_class"],
            predefined=" " + op["predefined_type"] if op.get("predefined_type") else "",
            name=" " + op["name"] if op.get("name") else "",
            storey=op.get("storey") or whole,
            at=_t("ai.change.at", x=_fmt(op["at"][0]), y=_fmt(op["at"][1])) if op.get("at") else "",
            body=body,
        )
        + _typed_text(op)
        + (_t("ai.change.part_of", whole=_fmt(op["part_of"])) if op.get("part_of") else "")
        + (_t("ai.change.host", host=_fmt(op["host"])) if op.get("host") else "")
    )


#: What breaks a line or hides in one: a text of a call never makes a second line that reads as a step of its own.
_BREAKS = re.compile("[\\x00-\\x1f\\x7f\u2028\u2029\ud800-\udfff]+")
MAX_LINE = 500  # characters of a step's line where several are listed
MAX_LINES = 200


def described(ops: list[dict[str, Any]], most: int | None = None) -> list[str]:
    """The operations' lines, each cut at :data:`MAX_LINE`, the first :data:`MAX_LINES` of them or as many as ``most``
    characters hold, and then a line with how many more there are: what is left out is always said."""
    lines, held = [], 0
    for op in ops[:MAX_LINES]:
        line = _BREAKS.sub(" ", describe(op))
        line = line if len(line) <= MAX_LINE else line[: MAX_LINE - 1] + "…"
        held += len(line) + 1
        if most is not None and held > most - 40:  # room for the last line
            break
        lines.append(line)
    left = len(ops) - len(lines)
    return [*lines, f"… and {left} more steps"] if left else lines


def describe(op: dict[str, Any]) -> str:
    """One line about an operation, for the list and the answers: the copy's line, or the catalogue's summary for an
    operation in a form the copy's lines do not read (one the catalogue took, F280 a). A text of the call is in it as
    it came, since a tool's answer is data."""
    try:
        return (_describe(op) + _later_words(op)).replace(": ; ", ": ", 1)  # a change of later fields alone
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, ArithmeticError):
        tool = str(op.get("tool"))
        if tool not in _OPERATIONS:
            raise
        named = f": {_ids_text(op['ids'])}" if isinstance(op.get("ids"), list) and op["ids"] else ""
        return f"{tool}{named}. {_OPERATIONS[tool]['summary']}"


def _later_words(op: dict[str, Any]) -> str:
    """The fields the catalogue added since the copy's line was made, which that line does not read."""
    tool = str(op.get("tool"))
    if tool in ("delete_elements", "set_group", "edit_fill_type"):  # their lines do
        return ""
    keys = [path for path in SINCE_THE_COPY.get(tool, ()) if "." not in path and op.get(path) is not None]
    return "".join(f"; {key}: {_words(op[key])}" for key in keys)


def _words(value: Any) -> str:
    """A value in a step's line, a text of the call as it came."""
    if isinstance(value, dict):
        return "{" + ", ".join(f"{key}: {_words(item)}" for key, item in value.items()) + "}"
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return ", ".join(value)
    return _value_text(value)


def _describe(op: dict[str, Any]) -> str:
    tool = op.get("tool")
    if tool == "create_storeys_and_grid":
        storeys = (
            ", ".join(
                f"{s['name']}{' – ' + s['description'] if s.get('description') else ''} ({_fmt(s['elevation'])} m)"
                for s in op.get("storeys") or []
            )
            or "–"
        )
        g = op.get("grid")
        grid = (
            _t(
                "ai.change.grid",
                x=_fmt(g["x_spacing"]),
                y=_fmt(g["y_spacing"]),
                nx=_fmt(g["x_count"]),
                ny=_fmt(g["y_count"]),
            )
            if g
            else ""
        )
        return _t("ai.change.create_storeys_and_grid", storeys=storeys, grid=grid)
    if tool == "define_type":
        return _describe_type(op)
    if tool == "create_element":
        return _describe_element(op)
    if tool == "create_wall":
        return (
            _t(
                "ai.change.create_wall",
                ref=op.get("ref") or "",
                name=op.get("name") or "",
                storey=op.get("storey") or _t("ai.change.storey.lowest"),
                x1=_fmt(op["start"][0]),
                y1=_fmt(op["start"][1]),
                x2=_fmt(op["end"][0]),
                y2=_fmt(op["end"][1]),
                thickness=_thick(op),
                height="–" if op.get("height") is None else _fmt(op["height"]),
            )
            + _typed_text(op)
            + (_t("ai.change.wall.partition") if op.get("partition") else "")
            + _common_text(op)
        )
    if tool == "create_slab":
        outline = op.get("outline")
        return (
            _t(
                "ai.change.create_slab",
                ref=op.get("ref") or "",
                name=op.get("name") or "",
                storey=op.get("storey") or _t("ai.change.storey.lowest"),
                thickness=_thick(op),
                outline=_t("ai.change.outline.points", n=str(len(outline)))
                if outline
                else _t("ai.change.outline.grid"),
            )
            + _typed_text(op)
            + _common_text(op)
        )
    if tool == "create_roof":
        b = _bounds(op["outline"]) if op.get("outline") else None
        return (
            _t(
                "ai.change.create_roof",
                ref=op.get("ref") or "",
                name=" " + op["name"] if op.get("name") else "",
                storey=op.get("storey") or _t("ai.change.storey.top"),
                shape=_t("ai.change.roof." + op["shape"]),
                pitch=""
                if op["shape"] == "flat"
                else f" {_fmt(op['pitch'])}°"
                + (
                    _t(
                        "ai.change.roof.lower",
                        lower=_fmt(op["lower_pitch"]),
                        **{"break": _fmt(op["break"]) if op.get("break") else "–"},
                    )
                    if op.get("lower_pitch")
                    else ""
                ),
                extent=_t("ai.change.roof.size", x=_fmt(b[2] - b[0]), y=_fmt(b[3] - b[1]))
                if b
                else _t("ai.change.roof.walls"),
                overhang=_t("ai.change.roof.overhang", overhang=_fmt(op["overhang"])) if op.get("overhang") else "",
            )
            + _typed_text(op)
            + _common_text(op)
        )
    if tool == "create_opening":
        return (
            _t(
                "ai.change.create_opening",
                ref=op.get("ref") or "",
                fill=_t("ai.change.fill." + (op.get("fill") or "none")),
                name=op.get("name") or "",
                wall=_fmt(op["wall_id"]),
                width="–" if op.get("width") is None else _fmt(op["width"]),
                height="–" if op.get("height") is None else _fmt(op["height"]),
                offset=_fmt(op.get("offset") or 0),
            )
            + _typed_text(op)
            + (_t("ai.change.side.right") if op.get("side") == "right" else "")
        )
    if tool == "create_spaces":
        if op.get("rooms"):

            def named(r: dict[str, Any]) -> str:
                return f"{r['number']} {r['name']}" if r.get("number") else r["name"]

            rooms = ", ".join(
                _t("ai.change.spaces.at", name=named(r), x=_fmt(r["at"][0]), y=_fmt(r["at"][1]))
                if r.get("at")
                else f"{named(r)} (drawn with {len(r['outline'])} corners)"
                if r.get("outline")
                else _t("ai.change.spaces.index", name=named(r), index=_fmt(r["index"]))
                for r in op["rooms"]
            )
        else:
            names = ", ".join(_t("ai.change.spaces.name", n=n) for n in (1, 2))
            rooms = _t("ai.change.spaces.all", names=names)
        refs = op.get("refs") or []
        return _t(
            "ai.change.create_spaces",
            ref=f"{refs[0]}–{refs[-1]}" if len(refs) > 1 else refs[0] if refs else "",
            storey=op.get("storey") or _t("ai.change.spaces.every"),
            rooms=rooms,
            height=_t("ai.change.spaces.height", height=_fmt(op["height"])) if op.get("height") else "",
        )
    if tool == "set_properties":
        props = ", ".join(f"{k} = {_value_text(v)}" for k, v in (op.get("properties") or {}).items())
        on = ", ".join(text for text in (_targets_text(op), ", ".join(map(str, op.get("profiles") or []))) if text)
        return _t("ai.change.set_properties", pset=op["pset"], ids=on, props=props)
    if tool == "set_classification":
        cls = " ".join(value for value in (op.get("code"), op.get("name")) if value)
        system = " ".join(value for value in (op.get("system"), op.get("edition")) if value)
        path = " › ".join(p.get("code") or p.get("name") for p in op.get("parents") or [])
        if path:
            cls = f"{cls} ({_t('ai.change.set_classification.under', path=path)})"
        return _t("ai.change.set_classification", ids=_targets_text(op), system=system, cls=cls)
    if tool == "remove_classification":
        cls = (
            " ".join(value for value in (op.get("code"), None if op.get("code") else op.get("name")) if value)
            if op.get("code") or op.get("name")
            else _t("ai.change.remove_classification.all")
        )
        return _t("ai.change.remove_classification", ids=_targets_text(op), system=op["system"], cls=cls)
    if tool == "set_material":
        r = op.get("resource")
        facts = [
            _t("ai.change.set_material.category", category=op["category"]) if op.get("category") else None,
            _t("ai.change.set_material.density", density=_fmt(op["density"]))
            if op.get("density") is not None
            else None,
            _t(
                "ai.change.set_material.resource",
                resource=" ".join(v for v in (r.get("code"), r.get("name")) if v),
                library=" ".join(v for v in (r.get("library"), r.get("version")) if v),
            )
            if r
            else None,
        ]
        return _t("ai.change.set_material", material=op["material"], facts=", ".join(f for f in facts if f))
    if tool == "assign":
        return _t(
            "ai.change.assign",
            ids=_ids_text(op.get("ids")),
            storey=_t("ai.change.assign.storey", storey=op["storey"]) if op.get("storey") else "",
            material=_t(
                "ai.change.assign.material",
                material=f"{op['material']} ({op['category']})" if op.get("category") else op["material"],
            )
            if op.get("material")
            else "",
        )
    if tool == "edit_element":
        return _t("ai.change.edit_element", id=_fmt(op["id"]), changes=_edit_text(op))
    if tool == "transform_elements":
        return _t(
            "ai.change.transform_elements",
            ids=_ids_text(op.get("ids")),
            dx=_fmt(op["dx"]),
            dy=_fmt(op["dy"]),
            dz=_fmt(op["dz"]),
        )
    if tool == "delete_elements":
        ids = _ids_text(op.get("ids"))
        if op.get("contents") == "move":  # catalogue 1.47.0: the reviewer reads what becomes of a storey's contents
            to = _fmt(op["container"]) if _given(op.get("container")) else _t("ai.change.delete_elements.nearest")
            return _t("ai.change.delete_elements.move", ids=ids, container=to)
        return _t("ai.change.delete_elements" + (".delete" if op.get("contents") == "delete" else ""), ids=ids)
    if tool in ("append_type", "lift_type"):
        return _t(f"ai.change.{tool}", type=op["type"], library=op["library"])
    if tool == "update_type":
        return _t("ai.change.update_type", id=_fmt(op["id"]), library=op["library"])
    if tool == "edit_fill_type":
        parts = [op[key] for key in ("operation", "partitioning") if op.get(key)]
        parts += [
            _t(f"ai.change.edit_fill_type.{key}", value=_fmt(op[key]))
            for key, _low, _high in _FILL_LENGTHS
            if key in op
        ]
        parts += [f"{key.replace('_', ' ')} {_fmt(op[key])} m" for key in _DOOR_PARTS if key in op]
        return _t("ai.change.edit_fill_type", type=_fmt(op["type"]), changes=", ".join(parts))
    if tool == "change_type":
        return _t("ai.change.change_type", ids=_ids_text(op.get("ids")), type=_fmt(op["type"]))
    if tool == "purge_unused":
        return _t("ai.change.purge_unused")
    if tool == "rotate_elements":
        about = op["about"]
        return _t(
            "ai.change.rotate_elements",
            ids=_ids_text(op.get("ids")),
            angle=_fmt(op["angle"]),
            x=_fmt(about[0]),
            y=_fmt(about[1]),
        )
    if tool == "mirror_elements":
        start, end = op["start"], op["end"]
        return _t(
            "ai.change.mirror_elements",
            ids=_ids_text(op.get("ids")),
            x1=_fmt(start[0]),
            y1=_fmt(start[1]),
            x2=_fmt(end[0]),
            y2=_fmt(end[1]),
        )
    if tool == "copy_elements":
        return _t(
            "ai.change.copy_elements",
            ids=_ids_text(op.get("ids")),
            dx=_fmt(op["dx"]),
            dy=_fmt(op["dy"]),
            dz=_fmt(op["dz"]),
        )
    if tool == "set_group":
        if op.get("id") is not None:  # catalogue 1.48.0: the group by its id, of whatever class
            op = {**op, "kind": "group", "name": _fmt(op["id"])}
        if op.get("remove"):
            return _t(f"ai.change.set_group.{op['kind']}.remove", ids=_ids_text(op.get("ids")), name=op["name"])
        return (
            _t(f"ai.change.set_group.{op['kind']}", ids=_ids_text(op.get("ids")), name=op["name"])
            + (f" ({op['predefined_type']})" if op.get("predefined_type") else "")
            + (f", {op['long_name']}" if op.get("long_name") else "")
        )
    if tool == "set_approval":
        if op.get("remove"):
            return _t("ai.change.set_approval.remove", ids=_ids_text(op.get("ids")), name=op["name"])
        return _t("ai.change.set_approval", ids=_ids_text(op.get("ids")), name=op["name"]) + "".join(
            f", {x}" for x in (op.get("status"), op.get("level"), op.get("date")) if x
        )
    if tool == "set_document":
        document = op.get("identification") or op.get("name") or op.get("location") or ""
        key = "ai.change.set_document.remove" if op.get("remove") else "ai.change.set_document"
        return _t(key, ids=_ids_text(op.get("ids")), document=document)
    if tool == "set_responsible_party":  # the contact person is said, never named: the line goes to the log
        return (
            _t(
                "ai.change.set_responsible_party",
                organization=op["organization"],
                role=f" ({_party_role(op)})" if op.get("role") else "",
            )
            + (_t("ai.change.party.designation", designation=op["designation"]) if op.get("designation") else "")
            + (_t("ai.change.party.contact", contact=op["contact_role"]) if op.get("contact_role") else "")
            + (
                _t("ai.change.party.person")
                if op.get("contact_person")
                else _t("ai.change.party.noperson")
                if op.get("contact_person") == ""
                else ""
            )
        )
    if tool == "set_site":

        def deg(v: float) -> str:
            return _js_number(_round(v * 1e6) / 1e6)

        crs = ""
        if op.get("crs"):
            crs = _t(
                "ai.change.set_site.crs",
                crs=f"{op['crs']} + {op['vertical_datum']}" if op.get("vertical_datum") else op["crs"],
                eastings=_fmt(op["eastings"]),
                northings=_fmt(op["northings"]),
            )
            crs += _t("ai.change.set_site.rotation", rotation=_fmt(op["rotation"])) if op.get("rotation") else ""
        return _t(
            "ai.change.set_site",
            name=" " + op["site_name"] if op.get("site_name") else "",
            lat=deg(op["latitude"]),
            lon=deg(op["longitude"]),
            elevation=""
            if op.get("elevation") is None
            else _t("ai.change.set_site.elevation", elevation=_fmt(op["elevation"])),
            crs=crs,
        )
    if tool == CHANGE_ATTRIBUTE:
        change = op["change"]
        where = (
            f"{change['guid']}" + (f"/{change['path']}" if change.get("path") else "")
            if change.get("guid")
            else f"#{change['step_id']}"
        )
        return f"{change['op'].capitalize()} {change['attribute']} of {where}"
    if tool == MANY:
        refs, items = op.get("refs") or [], op["items"]
        named = f"{refs[0]}–{refs[-1]}: " if len(refs) > 1 else f"{refs[0]}: " if refs else ""
        first = {**(op.get("common") or {}), **items[0], "tool": op["operation"]}
        return f"{named}{len(items)} × {op['operation']}, the first: {describe(first)}"
    if tool in FROM_CATALOGUE:  # the catalogue alone builds it: its summary (describe)
        raise KeyError(tool)
    return _string(tool)


def to_wheel(ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The operations as the wheel reads them: without the refs the list shows, and without the server's steps on
    ``changes``."""
    return [
        {key: value for key, value in op.items() if key not in ("ref", "refs")}
        for op in ops
        if op["tool"] != CHANGE_ATTRIBUTE
    ]


def changes(ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The posts in ``changes`` that the steps ``change_attribute`` made, in their order."""
    return [dict(op["change"]) for op in ops if op["tool"] == CHANGE_ATTRIBUTE]
