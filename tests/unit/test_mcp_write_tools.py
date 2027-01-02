# This file was generated with the assistance of an AI coding tool.
"""The copy of Dataspatium's write tools (``dataregium/mcp/write_tools.py``) against what the app's own code answers.

The calls below are the examples of the app's tests (``tests/ai-change``, ``ai-roof``, ``ai-spaces`` and ``ai-site``
at Dataspatium's f43), with the fields commit 64e116e added (a partition wall, a classification's system, an outline
that repeats its first corner), and the answers and operations are what ``src/ai/write-tools.js`` at 64e116e gave for
them, run with Node from a copy of the file: the port must answer the same, refs and errors included, and hand the
wheel the same operations. The tools and fields of commit 437982f (``define_type``, ``create_element``,
``edit_element``, a typed wall, slab, roof and opening, load_bearing and status, a storey's description, a room's
number and type, a material's category and the vertical datum) are tried by the calls in
``fixtures/write_tools_9dc4f9f.json``, one sequence that builds and one that is refused, and so are the tools and
fields of commit 9dc4f9f (a curtain wall of ``create_element`` with its type, and ``set_responsible_party``), with
the answers and operations that the app's file at 9dc4f9f gave for them; at 9dc4f9f the app still answers the
examples below as it did at 64e116e. JavaScript's own ways with numbers, texts and objects are tried one by one below.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

import pytest

from dataregium.documents.changes import ops_problem
from dataregium.mcp import write_tools
from tests.conftest import FIXTURES_DIR

GUID = "1kTvXnbbzCWw8lcMd1dR4o"

#: What the app's write-tools.js at 9dc4f9f answered: per sequence the calls with their answers, and the wheel's list.
AT_9DC4F9F = json.loads((FIXTURES_DIR / "write_tools_9dc4f9f.json").read_text(encoding="utf-8"))
#: The server's words where the app's name a tool the server does not offer, or quote a text of the call (the
#: module's docstring).
SERVER_WORDS = (
    ("SLIDING_TO_RIGHT or DOUBLE_DOOR_SLIDING", "SLIDING_TO_RIGHT, DOUBLE_DOOR_SLIDING or NOTDEFINED"),  # catalogue 1.58.0
    (" (search_ifc_class gives them)", ""),
    (" (search_ifc_class)", ""),
    (" type named YV1 already", " type of the same name already"),
    (" type named BJ1 already", " type of the same name already"),
    ("room number 101 is listed twice", "room 2 has the number of room 1"),
    ('Pset_WallCommon.AcousticRating: give the number only, without its unit (40, not "40 dB")', "property 1: give "
     "the number only, without its unit (40)"),
    ('Pset_WallCommon.ThermalTransmittance: give the number only, without its unit (0.18, not " 0,18 W/m²K ")',
     "property 1: give the number only, without its unit (0.18)"),
    (" with vertical_datum NN 1900", " with this vertical_datum"),
    (  # catalogue 1.48.0: the core's own table, with a stair and a terrain
        "a wall takes start, end, thickness, height and type; a slab outline, thickness and type; an opening, door or "
        "window offset, width, height and sill; a roof pitch, overhang and base; any element name",
        write_tools.EDIT_KINDS,
    ),
    ("so it takes start, end, thickness, height, type or", "so it takes start, end, through, thickness, height, slant, "
     "base, straight, type or"),
    ("so it takes outline, thickness, type or", "so it takes outline, thickness, slope, falls, level, top, type or"),
    ("so it takes offset, width, height, sill or", "so it takes offset, width, height, sill, outline, depth or"),
    ("so it takes pitch, overhang, base or", "so it takes outline, pitch, pitches, overhang, base or"),
    ("IfcStair or IfcCurtainWall;", "IfcStair, IfcCurtainWall or IfcRamp;"),  # catalogue 1.9.0
    ("IfcCurtainWall or IfcRamp;", "IfcCurtainWall, IfcRamp, IfcPlate, IfcBuildingElementPart or "
     "IfcMechanicalFastener;"),  # catalogue 1.45.0
    ("rectangle, circle or polygon", "rectangle, circle, polygon, i, l, u, t, rectangle_hollow, circle_hollow or type"),
    ("stairs of one flight: predefined_type", "stairs of one flight and, with stair.turn, quarter-turn and half-turn "
     "stairs of two: predefined_type"),  # catalogue 1.13.0
)  # fmt: skip

# The calls, the client's answer to each, and the operations its toWheel gave at the end.
THE_CHANGE_TEST = [
    (
        "create_storeys_and_grid",
        {
            "storeys": [{"name": "Plan 1", "elevation": 0}, {"name": "Plan 2", "elevation": 3}],
            "grid": {"x_spacing": 6, "x_count": 1, "y_spacing": 4, "y_count": 1},
        },
        {"ok": True, "step": 1, "description": "Storeys: Plan 1 (0 m), Plan 2 (3 m); grid of 1×1 bays of 6×4 m"},
    ),
    (
        "create_wall",
        {"storey": "Plan 1", "start": [0, 0], "end": [6, 0], "thickness": None, "height": None, "name": "Vägg S"},
        {
            "ok": True,
            "step": 2,
            "description": "new-1 Wall Vägg S on Plan 1 from (0, 0) to (6, 0), 0.2 m thick, 3 m high",
            "ref": "new-1",
        },
    ),
    (
        "create_slab",
        {"storey": "Plan 1", "outline": None, "thickness": None, "name": None},
        {
            "ok": True,
            "step": 3,
            "description": "new-2 Slab  on Plan 1, 0.25 m thick, following the grid",
            "ref": "new-2",
        },
    ),
    (
        "create_opening",
        {"wall_id": "new-1", "offset": 1, "width": None, "height": None, "sill": None, "fill": "door", "name": "Dörr"},
        {
            "ok": True,
            "step": 4,
            "description": "new-3 Door Dörr in wall new-1, 0.9×2.1 m, 1 m from the wall's start",
            "ref": "new-3",
        },
    ),
    (
        "create_opening",
        {"wall_id": "new-9", "offset": 1, "width": None, "height": None, "sill": None, "fill": None, "name": None},
        {"error": "new-9 is not a ref of this change set (new-1 to new-3)"},
    ),
    (
        "create_wall",
        {"storey": None, "start": [0, 0], "end": [0, 0], "thickness": 0.2, "height": 3, "name": None},
        {"error": "start and end are the same point"},
    ),
    (
        "create_wall",
        {"storey": None, "start": [0, 0], "end": [1, 0], "thickness": -1, "height": 3, "name": None},
        {"error": "thickness must be greater than zero"},
    ),
    (
        "set_properties",
        {
            "ids": ["new-1", 12],
            "pset": "Pset_WallCommon",
            "properties": [{"name": "IsExternal", "value": True}, {"name": "FireRating", "value": "EI60"}],
        },
        {"ok": True, "step": 5, "description": "Pset_WallCommon on new-1, 12: IsExternal = true, FireRating = EI60"},
    ),
    ("assign", {"ids": [12], "storey": None, "material": None}, {"error": "give a storey, a material or both"}),
    (
        "transform_elements",
        {"ids": [12], "dx": 0, "dy": None, "dz": 0},
        {"error": "nothing to move: dx, dy and dz are all zero"},
    ),
    (
        "delete_elements",
        {"ids": [12], "confirm": None},
        {"error": "deleting needs confirm: true, and only when the person asked for it in this conversation"},
    ),
    (
        "delete_elements",
        {"ids": ["1Xezbq735AdBO_4DerG66G"], "confirm": True},
        {"ok": True, "step": 6, "description": "Delete 1Xezbq735AdBO_4DerG66G"},
    ),
    (
        "manage_changeset",
        {"action": "list"},
        {
            "steps": [
                {
                    "step": 1,
                    "tool": "create_storeys_and_grid",
                    "ref": None,
                    "description": "Storeys: Plan 1 (0 m), Plan 2 (3 m); grid of 1×1 bays of 6×4 m",
                },
                {
                    "step": 2,
                    "tool": "create_wall",
                    "ref": "new-1",
                    "description": "new-1 Wall Vägg S on Plan 1 from (0, 0) to (6, 0), 0.2 m thick, 3 m high",
                },
                {
                    "step": 3,
                    "tool": "create_slab",
                    "ref": "new-2",
                    "description": "new-2 Slab  on Plan 1, 0.25 m thick, following the grid",
                },
                {
                    "step": 4,
                    "tool": "create_opening",
                    "ref": "new-3",
                    "description": "new-3 Door Dörr in wall new-1, 0.9×2.1 m, 1 m from the wall's start",
                },
                {
                    "step": 5,
                    "tool": "set_properties",
                    "ref": None,
                    "description": "Pset_WallCommon on new-1, 12: IsExternal = true, FireRating = EI60",
                },
                {"step": 6, "tool": "delete_elements", "ref": None, "description": "Delete 1Xezbq735AdBO_4DerG66G"},
            ]
        },
    ),
    (
        "manage_changeset",
        {"action": "remove_last"},
        {"ok": True, "removed": "Delete 1Xezbq735AdBO_4DerG66G", "steps": 5},
    ),
    ("manage_changeset", {"action": "undo"}, {"error": "action must be list, remove_last or clear"}),
]
THE_CHANGE_TEST_WHEEL = [
    {
        "tool": "create_storeys_and_grid",
        "storeys": [{"name": "Plan 1", "elevation": 0}, {"name": "Plan 2", "elevation": 3}],
        "grid": {"x_spacing": 6, "x_count": 1, "y_spacing": 4, "y_count": 1},
    },
    {
        "tool": "create_wall",
        "storey": "Plan 1",
        "start": [0, 0],
        "end": [6, 0],
        "thickness": 0.2,
        "height": 3,
        "name": "Vägg S",
    },
    {"tool": "create_slab", "storey": "Plan 1", "outline": None, "thickness": 0.25, "name": None},
    {
        "tool": "create_opening",
        "wall_id": "new-1",
        "offset": 1,
        "width": 0.9,
        "height": 2.1,
        "sill": 0,
        "fill": "door",
        "name": "Dörr",
    },
    {
        "tool": "set_properties",
        "ids": ["new-1", 12],
        "pset": "Pset_WallCommon",
        "properties": {"IsExternal": True, "FireRating": "EI60"},
    },
]
THE_ROOF_TEST = [
    (
        "create_roof",
        {
            "storey": "Plan 3",
            "shape": "gable",
            "outline": [[0, 0], [12, 0], [12, 8], [0, 8]],
            "pitch": None,
            "overhang": None,
            "thickness": None,
            "ridge": None,
            "base": None,
            "name": None,
        },
        {
            "ok": True,
            "step": 1,
            "description": "new-1 Roof on Plan 3: gable roof 30° over 12 × 8 m, overhang 0.4 m",
            "ref": "new-1",
        },
    ),
    (
        "create_roof",
        {
            "storey": "Plan 3",
            "shape": "flat",
            "outline": None,
            "pitch": 80,
            "overhang": None,
            "thickness": None,
            "ridge": "y",
            "base": None,
            "name": None,
        },
        {"ok": True, "step": 2, "description": "new-2 Roof on Plan 3: flat roof over the walls", "ref": "new-2"},
    ),
    (
        "create_roof",
        {
            "storey": None,
            "shape": "SHED",
            "outline": [[0, 0], [6, 0], [6, 4], [3, 6], [0, 4]],
            "pitch": 12.5,
            "overhang": 0.6,
            "thickness": 0.3,
            "ridge": "X",
            "base": 5.4,
            "name": "Huvudtak",
        },
        {
            "ok": True,
            "step": 3,
            "description": "new-3 Roof Huvudtak on the top storey: shed roof 12.5° over 6 × 6 m, overhang 0.6 m",
            "ref": "new-3",
            "note": "the outline is not a rectangle along x and y (5 corners), so for now the roof covers its bounding box: 6 × 6 m from (0, 0)",
        },
    ),
    (
        "create_roof",
        {
            "storey": None,
            "shape": "gable",
            "outline": None,
            "pitch": 80,
            "overhang": None,
            "thickness": None,
            "ridge": None,
            "base": None,
            "name": None,
        },
        {"error": "pitch must be more than 0 and at most 75 degrees; use shape flat for a flat roof"},
    ),
]
THE_ROOF_TEST_WHEEL = [
    {
        "tool": "create_roof",
        "storey": "Plan 3",
        "shape": "gable",
        "outline": [[0, 0], [12, 0], [12, 8], [0, 8]],
        "pitch": 30,
        "overhang": 0.4,
        "thickness": 0.25,
        "ridge": None,
        "base": None,
        "name": None,
    },
    {
        "tool": "create_roof",
        "storey": "Plan 3",
        "shape": "flat",
        "outline": None,
        "pitch": 0,
        "overhang": 0,
        "thickness": 0.25,
        "ridge": None,
        "base": None,
        "name": None,
    },
    {
        "tool": "create_roof",
        "storey": None,
        "shape": "shed",
        "outline": [[0, 0], [6, 0], [6, 4], [3, 6], [0, 4]],
        "pitch": 12.5,
        "overhang": 0.6,
        "thickness": 0.3,
        "ridge": "x",
        "base": 5.4,
        "name": "Huvudtak",
    },
]
THE_SPACES_TEST = [
    (
        "create_storeys_and_grid",
        {
            "storeys": [{"name": "Plan 3", "elevation": 6}],
            "grid": {"x_spacing": 6, "x_count": 2, "y_spacing": 8, "y_count": 1},
        },
        {"ok": True, "step": 1, "description": "Storeys: Plan 3 (6 m); grid of 2×1 bays of 6×8 m"},
    ),
    (
        "create_wall",
        {"storey": "Plan 3", "start": [0, 0], "end": [12, 0], "thickness": 0.2, "height": 3, "name": "Syd"},
        {
            "ok": True,
            "step": 2,
            "description": "new-1 Wall Syd on Plan 3 from (0, 0) to (12, 0), 0.2 m thick, 3 m high",
            "ref": "new-1",
        },
    ),
    (
        "create_wall",
        {"storey": "Plan 3", "start": [12, 0], "end": [12, 8], "thickness": 0.2, "height": 3, "name": "Öst"},
        {
            "ok": True,
            "step": 3,
            "description": "new-2 Wall Öst on Plan 3 from (12, 0) to (12, 8), 0.2 m thick, 3 m high",
            "ref": "new-2",
        },
    ),
    (
        "create_wall",
        {"storey": "Plan 3", "start": [12, 8], "end": [0, 8], "thickness": 0.2, "height": 3, "name": "Norr"},
        {
            "ok": True,
            "step": 4,
            "description": "new-3 Wall Norr on Plan 3 from (12, 8) to (0, 8), 0.2 m thick, 3 m high",
            "ref": "new-3",
        },
    ),
    (
        "create_wall",
        {"storey": "Plan 3", "start": [0, 8], "end": [0, 0], "thickness": 0.2, "height": 3, "name": "Väst"},
        {
            "ok": True,
            "step": 5,
            "description": "new-4 Wall Väst on Plan 3 from (0, 8) to (0, 0), 0.2 m thick, 3 m high",
            "ref": "new-4",
        },
    ),
    (
        "create_wall",
        {"storey": "Plan 3", "start": [6, 0], "end": [6, 8], "thickness": 0.2, "height": 3, "name": "Mitt"},
        {
            "ok": True,
            "step": 6,
            "description": "new-5 Wall Mitt on Plan 3 from (6, 0) to (6, 8), 0.2 m thick, 3 m high",
            "ref": "new-5",
        },
    ),
    (
        "create_opening",
        {"wall_id": "new-5", "offset": 3, "width": 0.9, "height": 2.1, "sill": 0, "fill": "door", "name": "Dörr"},
        {
            "ok": True,
            "step": 7,
            "description": "new-6 Door Dörr in wall new-5, 0.9×2.1 m, 3 m from the wall's start",
            "ref": "new-6",
        },
    ),
    (
        "create_spaces",
        {
            "storey": "Plan 3",
            "rooms": [
                {"at": [3, 4], "index": None, "name": "Kök", "long_name": None},
                {"at": [9, 4], "index": None, "name": "Vardagsrum", "long_name": "Vardagsrum med matplats"},
            ],
            "height": None,
        },
        {
            "ok": True,
            "step": 8,
            "description": "new-7–new-8 Rooms on Plan 3: Kök at (3, 4), Vardagsrum at (9, 4)",
            "refs": ["new-7", "new-8"],
        },
    ),
    (
        "set_properties",
        {"ids": ["new-8"], "pset": "Pset_SpaceCommon", "properties": [{"name": "IsExternal", "value": False}]},
        {"ok": True, "step": 9, "description": "Pset_SpaceCommon on new-8: IsExternal = false"},
    ),
    (
        "manage_changeset",
        {"action": "remove_last"},
        {"ok": True, "removed": "Pset_SpaceCommon on new-8: IsExternal = false", "steps": 8},
    ),
    (
        "manage_changeset",
        {"action": "remove_last"},
        {"ok": True, "removed": "new-7–new-8 Rooms on Plan 3: Kök at (3, 4), Vardagsrum at (9, 4)", "steps": 7},
    ),
    (
        "create_spaces",
        {"storey": None, "rooms": None, "height": 2.6},
        {
            "ok": True,
            "step": 8,
            "description": " Rooms on every storey with rooms: every room the walls enclose, named Room 1, Room 2 …, 2.6 m high",
        },
    ),
    (
        "create_spaces",
        {"storey": None, "rooms": [{"at": None, "index": 1, "name": "A", "long_name": None}], "height": None},
        {"error": "name the storey the rooms are on; storey null goes with rooms null (every room on every storey)"},
    ),
]
THE_SPACES_TEST_WHEEL = [
    {
        "tool": "create_storeys_and_grid",
        "storeys": [{"name": "Plan 3", "elevation": 6}],
        "grid": {"x_spacing": 6, "x_count": 2, "y_spacing": 8, "y_count": 1},
    },
    {
        "tool": "create_wall",
        "storey": "Plan 3",
        "start": [0, 0],
        "end": [12, 0],
        "thickness": 0.2,
        "height": 3,
        "name": "Syd",
    },
    {
        "tool": "create_wall",
        "storey": "Plan 3",
        "start": [12, 0],
        "end": [12, 8],
        "thickness": 0.2,
        "height": 3,
        "name": "Öst",
    },
    {
        "tool": "create_wall",
        "storey": "Plan 3",
        "start": [12, 8],
        "end": [0, 8],
        "thickness": 0.2,
        "height": 3,
        "name": "Norr",
    },
    {
        "tool": "create_wall",
        "storey": "Plan 3",
        "start": [0, 8],
        "end": [0, 0],
        "thickness": 0.2,
        "height": 3,
        "name": "Väst",
    },
    {
        "tool": "create_wall",
        "storey": "Plan 3",
        "start": [6, 0],
        "end": [6, 8],
        "thickness": 0.2,
        "height": 3,
        "name": "Mitt",
    },
    {
        "tool": "create_opening",
        "wall_id": "new-5",
        "offset": 3,
        "width": 0.9,
        "height": 2.1,
        "sill": 0,
        "fill": "door",
        "name": "Dörr",
    },
    {"tool": "create_spaces", "storey": None, "rooms": None, "height": 2.6, "default_name": "Room {n}"},
]
THE_SITE_TEST = [
    (
        "set_site",
        {
            "latitude": 59.3293,
            "longitude": 18.0686,
            "elevation": 12.5,
            "crs": "epsg:3006",
            "eastings": 674032,
            "northings": 6580822,
            "rotation": 15,
            "site_name": "Kvarteret",
        },
        {
            "ok": True,
            "step": 1,
            "description": "Site Kvarteret: 59.3293, 18.0686, height 12.5 m, EPSG:3006 E 674032 N 6580822, rotated 15°",
        },
    ),
    (
        "set_site",
        {
            "latitude": -33.9,
            "longitude": -70.6,
            "elevation": None,
            "crs": None,
            "eastings": None,
            "northings": None,
            "rotation": None,
            "site_name": None,
        },
        {"ok": True, "step": 2, "description": "Site: -33.9, -70.6"},
    ),
    (
        "set_site",
        {
            "latitude": 91,
            "longitude": 18,
            "elevation": None,
            "crs": None,
            "eastings": None,
            "northings": None,
            "rotation": None,
            "site_name": None,
        },
        {"error": "latitude must be between -90 and 90 degrees"},
    ),
    (
        "set_site",
        {
            "latitude": 59,
            "longitude": 18,
            "elevation": None,
            "crs": "EPSG:3006",
            "eastings": None,
            "northings": 1,
            "rotation": None,
            "site_name": None,
        },
        {"error": "eastings and northings (metres) are required with crs"},
    ),
    (
        "set_classification",
        {
            "ids": ["2O2Fr$t4X7Zf8NOew3FLOH", "7"],
            "system": "Uniclass 2015",
            "name": "Walls",
            "code": "EF_25_10",
            "uri": None,
        },
        {"ok": True, "step": 3, "description": "Classify 2O2Fr$t4X7Zf8NOew3FLOH, 7 in Uniclass 2015: EF_25_10 Walls"},
    ),
    (
        "assign",
        {"ids": ["2O2Fr$t4X7Zf8NOew3FLOH"], "storey": "Plan 2", "material": "Concrete"},
        {"ok": True, "step": 4, "description": "Assign 2O2Fr$t4X7Zf8NOew3FLOH to storey Plan 2 the material Concrete"},
    ),
    (
        "transform_elements",
        {"ids": ["2O2Fr$t4X7Zf8NOew3FLOH"], "dx": 0.25, "dy": None, "dz": -0.1},
        {"ok": True, "step": 5, "description": "Move 2O2Fr$t4X7Zf8NOew3FLOH by (0.25, 0, -0.1) m"},
    ),
    (
        "manage_changeset",
        {"action": "list"},
        {
            "steps": [
                {
                    "step": 1,
                    "tool": "set_site",
                    "ref": None,
                    "description": "Site Kvarteret: 59.3293, 18.0686, height 12.5 m, EPSG:3006 E 674032 N 6580822, rotated 15°",
                },
                {"step": 2, "tool": "set_site", "ref": None, "description": "Site: -33.9, -70.6"},
                {
                    "step": 3,
                    "tool": "set_classification",
                    "ref": None,
                    "description": "Classify 2O2Fr$t4X7Zf8NOew3FLOH, 7 in Uniclass 2015: EF_25_10 Walls",
                },
                {
                    "step": 4,
                    "tool": "assign",
                    "ref": None,
                    "description": "Assign 2O2Fr$t4X7Zf8NOew3FLOH to storey Plan 2 the material Concrete",
                },
                {
                    "step": 5,
                    "tool": "transform_elements",
                    "ref": None,
                    "description": "Move 2O2Fr$t4X7Zf8NOew3FLOH by (0.25, 0, -0.1) m",
                },
            ]
        },
    ),
    ("manage_changeset", {"action": "clear"}, {"ok": True, "steps": 0}),
]
THE_SITE_TEST_WHEEL = []
THE_FIELDS_OF_64E116E = [
    (
        "create_wall",
        {
            "storey": "Plan 1",
            "start": [0, 0],
            "end": [4, 0],
            "thickness": 0.1,
            "height": 2.7,
            "name": "Mellanvägg",
            "partition": True,
        },
        {
            "ok": True,
            "step": 1,
            "description": "new-1 Wall Mellanvägg on Plan 1 from (0, 0) to (4, 0), 0.1 m thick, 2.7 m high, a non-load-bearing interior wall",
            "ref": "new-1",
        },
    ),
    (
        "create_wall",
        {
            "storey": "Plan 1",
            "start": [0, 0],
            "end": [0, 4],
            "thickness": None,
            "height": None,
            "name": None,
            "partition": False,
        },
        {
            "ok": True,
            "step": 2,
            "description": "new-2 Wall  on Plan 1 from (0, 0) to (0, 4), 0.2 m thick, 3 m high",
            "ref": "new-2",
        },
    ),
    (
        "create_slab",
        {
            "storey": "Plan 1",
            "outline": [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0], [0, 0]],
            "thickness": None,
            "name": None,
        },
        {"ok": True, "step": 3, "description": "new-3 Slab  on Plan 1, 0.25 m thick, 4 corners", "ref": "new-3"},
    ),
    (
        "create_roof",
        {
            "storey": None,
            "shape": "gable",
            "outline": [[0, 0], [12, 0], [12, 8], [0, 8], [0, 0]],
            "pitch": None,
            "overhang": None,
            "thickness": None,
            "ridge": None,
            "base": None,
            "name": None,
        },
        {
            "ok": True,
            "step": 4,
            "description": "new-4 Roof on the top storey: gable roof 30° over 12 × 8 m, overhang 0.4 m",
            "ref": "new-4",
        },
    ),
    (
        "create_slab",
        {"storey": None, "outline": [[1, 1], [2, 2], [1, 1]], "thickness": None, "name": None},
        {"error": "outline must be at least three [x, y] points, or null for the grid's extent"},
    ),
    (
        "set_classification",
        {
            "ids": ["new-1"],
            "system": "CCI Construction",
            "name": "Innervägg",
            "code": "AAB",
            "uri": "https://identifier.buildingsmart.org/uri/molio/cciconstruction/1.0/class/AAB",
            "edition": "1.0",
            "source": "Molio",
            "dictionary_uri": "https://identifier.buildingsmart.org/uri/molio/cciconstruction/1.0",
        },
        {"ok": True, "step": 5, "description": "Classify new-1 in CCI Construction 1.0: AAB Innervägg"},
    ),
    (
        "set_classification",
        {
            "ids": ["new-2"],
            "system": "Uniclass 2015",
            "name": "Walls",
            "code": None,
            "uri": None,
            "edition": None,
            "source": "",
            "dictionary_uri": None,
        },
        {"ok": True, "step": 6, "description": "Classify new-2 in Uniclass 2015: Walls"},
    ),
]
THE_FIELDS_OF_64E116E_WHEEL = [
    {
        "tool": "create_wall",
        "storey": "Plan 1",
        "start": [0, 0],
        "end": [4, 0],
        "thickness": 0.1,
        "height": 2.7,
        "name": "Mellanvägg",
        "partition": True,
    },
    {
        "tool": "create_wall",
        "storey": "Plan 1",
        "start": [0, 0],
        "end": [0, 4],
        "thickness": 0.2,
        "height": 3,
        "name": None,
    },
    {
        "tool": "create_slab",
        "storey": "Plan 1",
        "outline": [[0, 0], [4, 0], [4, 4], [0, 4]],
        "thickness": 0.25,
        "name": None,
    },
    {
        "tool": "create_roof",
        "storey": None,
        "shape": "gable",
        "outline": [[0, 0], [12, 0], [12, 8], [0, 8]],
        "pitch": 30,
        "overhang": 0.4,
        "thickness": 0.25,
        "ridge": None,
        "base": None,
        "name": None,
    },
    {
        "tool": "set_classification",
        "ids": ["new-1"],
        "system": "CCI Construction",
        "code": "AAB",
        "name": "Innervägg",
        "uri": "https://identifier.buildingsmart.org/uri/molio/cciconstruction/1.0/class/AAB",
        "edition": "1.0",
        "source": "Molio",
        "dictionary_uri": "https://identifier.buildingsmart.org/uri/molio/cciconstruction/1.0",
    },
    {
        "tool": "set_classification",
        "ids": ["new-2"],
        "system": "Uniclass 2015",
        "code": None,
        "name": "Walls",
        "uri": None,
    },
]


@pytest.mark.parametrize(
    ("calls", "wheel"),
    [
        (THE_CHANGE_TEST, THE_CHANGE_TEST_WHEEL),
        (THE_ROOF_TEST, THE_ROOF_TEST_WHEEL),
        (THE_SPACES_TEST, THE_SPACES_TEST_WHEEL),
        (THE_SITE_TEST, THE_SITE_TEST_WHEEL),
        (THE_FIELDS_OF_64E116E, THE_FIELDS_OF_64E116E_WHEEL),
    ],
    ids=["change", "roof", "spaces", "site", "64e116e"],
)
def test_the_port_answers_the_apps_examples_as_the_app_does(calls: list[Any], wheel: list[Any]) -> None:
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    for name, arguments, answer in calls:
        assert write_tools.call(cs, name, arguments) == answer, name
    assert write_tools.to_wheel(cs["ops"]) == wheel, "the operations the server tries"


#: The calls of 9dc4f9f the app answers otherwise since, by sequence and index: the new part_of and the answer. A part
#: of a wall step was refused, and is taken since ifc-model-ops 1.53.1 (the app's wholeRef); a type step still is.
_LAYER = {"material": "Betong", "thickness": 0.2, "category": None, "role": None}
SINCE_9DC4F9F = {
    ("refused", 4): (  # the kinds of catalogue 1.53.0
        {},
        {"error": f"kind must be {', '.join(write_tools.TYPE_KINDS[:-1])} or junction_box"},
    ),
    ("refused", 37): (
        {},
        {"error": "type new-1 is a wall type; IfcMember takes a member type"},
    ),
    ("refused", 8): (  # a layer 0 m thick is taken since catalogue 1.48.0; a negative one is not
        {"layers": [{**_LAYER, "thickness": -0.1}]},
        {"error": "layer 1: thickness must be a number, zero or more (metres)"},
    ),
    ("refused", 10): (  # a layer's role in words of one's own is taken; one without a material is not
        {"layers": [{**_LAYER, "material": " ", "role": "structure"}]},
        {"error": "layer 1 needs a material"},
    ),
    ("refused", 51): (
        {"part_of": "new-1"},
        {"error": "part_of new-1 is the define_type step; part_of takes create_element, create_roof, create_assembly, "
                  "create_slab or create_wall"},
    ),
    ("refused", 34): (  # any class of IfcElement (catalogue 1.49.0), a proxy too, but never a type
        {"ifc_class": "IfcDoorType"},
        {"error": "ifc_class must be a building element's class (IfcElement): openings, spaces, storeys, buildings and "
                  "types have tools of their own"},
    ),
    ("refused", 40): (  # without a shape it is a place alone (catalogue 1.49.0)
        {"shape": "rectangle"},
        {"error": "shape must be {profile, x, y, radius, outline, depth, along}"},
    ),
}  # fmt: skip


@pytest.mark.parametrize("sequence", list(AT_9DC4F9F))
def test_the_port_answers_the_calls_of_9dc4f9f_as_the_app_does(sequence: str) -> None:
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    for index, (name, given, recorded) in enumerate(AT_9DC4F9F[sequence]["calls"]):
        changed, answer = SINCE_9DC4F9F.get((sequence, index), ({}, recorded))
        arguments = {**given, **changed}
        if "error" in answer:
            for app, server in SERVER_WORDS:
                answer["error"] = answer["error"].replace(app, server)
        assert write_tools.call(cs, name, arguments) == answer, name
    assert write_tools.to_wheel(cs["ops"]) == AT_9DC4F9F[sequence]["wheel"], "the operations the server tries"


def test_the_sequences_give_every_new_tool_and_field() -> None:
    """Every tool that 437982f and 9dc4f9f added and every field they added to a tool is given, not null, in a call
    the app took."""
    given: dict[str, set[str]] = {}
    for name, arguments, answer in AT_9DC4F9F["built"]["calls"] + AT_9DC4F9F["curtains_and_parties"]["calls"]:
        if not answer.get("ok"):
            continue
        fields = {key for key, value in arguments.items() if value not in (None, "", [])}
        for key in ("storeys", "rooms"):
            fields |= {f"{key}.{sub}" for item in arguments.get(key) or [] for sub, v in item.items() if v}
        for key in ("shape", "stair", "curtain"):  # the objects of create_element; a roof's shape is a word
            nested = arguments.get(key) if isinstance(arguments.get(key), dict) else {}
            fields |= {f"{key}.{sub}" for sub, v in nested.items() if v is not None}
        given.setdefault(name, set()).update(fields)
    added = {
        "define_type": {"kind", "name", "layers", "predefined_type", "material", "material_category", "operation",
                        "partitioning", "width", "height", "lining_depth", "panel_material", "member_width",
                        "member_depth", "panel_thickness"},
        "create_element": {"storey", "ifc_class", "predefined_type", "object_type", "type", "name", "at", "z",
                           "rotation", "shape", "stair", "part_of", "host", "shape.profile", "shape.x", "shape.y",
                           "shape.radius", "shape.outline", "shape.depth", "shape.along", "stair.risers",
                           "stair.riser_height", "stair.tread_length", "stair.width", "stair.landing", "curtain",
                           "curtain.start", "curtain.end", "curtain.height", "curtain.base", "curtain.bays",
                           "curtain.bay_width", "curtain.rows", "curtain.row_height"},
        "set_responsible_party": {"organization", "role", "user_role", "designation", "contact_role"},
        "edit_element": {"id", "name", "end", "thickness", "height", "type", "offset", "width", "sill", "pitch",
                         "overhang", "base"},
        "create_wall": {"type", "partition", "load_bearing", "status"},
        "create_slab": {"type", "load_bearing", "status"},
        "create_roof": {"type", "status"},
        "create_opening": {"type", "side"},
        "assign": {"category"},
        "set_site": {"vertical_datum"},
        "create_storeys_and_grid": {"storeys.description", "storeys.long_name"},
        "create_spaces": {"rooms.number", "rooms.room_type"},
    }  # fmt: skip
    for name, fields in added.items():
        assert fields <= given[name], (name, fields - given[name])


def test_the_server_names_no_tool_it_does_not_offer() -> None:
    """The app's create_element points at search_ifc_class and its edit_element at get_parameters, read tools of the
    app that the server's MCP endpoint does not have: the server's words leave them out and keep the rest."""
    offered = {tool["name"] for tool in write_tools.TOOLS}
    for tool in write_tools.TOOLS:
        for name in ("search_ifc_class", "search_bsdd", "get_parameters", "get_topology"):
            assert name not in tool["description"] or name in offered, (tool["name"], name)
    element = write_tools.tool("create_element")["description"]
    assert "predefined_type is a value of the class's list, such as COLUMN;" in element
    assert (
        "type (define_type) to change it. Change elements with this instead of deleting and recreating them."
        in write_tools.tool("edit_element")["description"]
    )
    column = {"ifc_class": "IfcColumn", "predefined_type": "USERDEFINED", "at": [0, 0]}
    assert write_tools.call({"ops": [], "refs": 0}, "create_element", column) == {
        "error": "USERDEFINED needs object_type, the name of its kind; or choose a value of the class's list"
    }


def test_a_unit_in_a_value_is_read_as_the_app_reads_it() -> None:
    """``unitIn``: a number with a unit of the list after it, in JavaScript's white space; a line break inside the
    unit is no unit, as JavaScript's ``.`` takes none, and the digits are ASCII digits."""
    assert write_tools.unit_in("40 dB") == ["40", "dB"]
    assert write_tools.unit_in(" -1,5e3　kN﻿") == ["-1,5e3", "kN"]
    assert write_tools.unit_in("0.18 W/(m² K)") == ["0.18", "W/(m² K)"], "spaces inside the unit are left out"
    assert write_tools.unit_in("40 parsecs") is None and write_tools.unit_in("dB 40") is None
    assert write_tools.unit_in("40\ndB") == ["40", "dB"] and write_tools.unit_in("40 d\nB") is None
    assert write_tools.unit_in(40) is None and write_tools.unit_in("٤٠ dB") is None


def test_texts_are_trimmed_of_javascripts_white_space() -> None:
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    layer = {"material": "﻿Betong ", "thickness": 0.2, "category": " Concrete", "role": None}
    out = write_tools.call(cs, "define_type", {"kind": " wall\n", "name": "　YV1\x85", "layers": [layer]})
    assert out["description"] == "new-1 Wall type YV1\x85: Betong 0.2 m (0.2 m)", "U+0085 is no white space in JS"
    assert cs["ops"][0]["layers"][0] == {"material": "Betong", "thickness": 0.2, "category": "concrete", "role": None}


def test_the_tools_and_their_parameters_are_the_apps_in_its_order() -> None:
    assert [tool["name"] for tool in write_tools.TOOLS] == [
        "create_storeys_and_grid",
        "define_type",
        "create_wall",
        "create_slab",
        "create_roof",
        "create_opening",
        "create_element",
        "create_spaces",
        *(rooms := ("split_space", "join_spaces", "fit_spaces")),  # the catalogue lists them beside create_spaces
        "set_properties",
        "set_classification",
        "remove_classification",
        "assign",
        "set_material",
        "edit_element",
        "transform_elements",
        "delete_elements",
        "set_site",
        "set_responsible_party",
        "set_document",
        "set_group",
        "set_approval",
        "append_type",
        "update_type",
        "change_type",
        "purge_unused",
        "rotate_elements",
        "mirror_elements",
        "copy_elements",
        "lift_type",
        "edit_fill_type",
        *sorted(
            set(write_tools.FROM_CATALOGUE) - {*rooms},
            key=[op["name"] for op in write_tools.CATALOGUE["operations"]].index,
        ),
        "manage_changeset",
    ], "the copy's tools, then those the catalogue alone builds (F280 a), in its order"
    assert len(write_tools.FROM_CATALOGUE) == 172, "with append_flat of 1.145.0"
    assert {"create_wall", "create_slab", "create_roof", "create_line", "array_elements"} <= {*write_tools.CREATES}
    assert list(write_tools.tool("create_wall")["properties"]) == [
        "storey", "start", "end", "thickness", "height", "name", "type", "partition", "load_bearing", "status", "base",
        "slant", "through", "like"
    ]  # fmt: skip
    assert list(write_tools.tool("define_type")["properties"]) == [
        "kind", "name", "layers", "predefined_type", "material", "material_category", "operation", "partitioning",
        "width", "height", "transom_offset", "transom_thickness", "threshold_depth", "threshold_thickness",
        "casing_depth", "casing_thickness", "leaf_gap", "lining_depth", "panel_material", "member_width",
        "member_depth", "transom_width", "transom_depth", "panel_thickness", "profile"
    ]  # fmt: skip
    assert list(write_tools.tool("create_element")["properties"]) == [
        "storey", "ifc_class", "predefined_type", "object_type", "type", "name", "at", "z", "rotation", "shape",
        "stair", "curtain", "ramp", "railing", "part_of", "host", "nested_in", "ports"
    ]  # fmt: skip
    assert list(write_tools.tool("edit_element")["properties"]) == [
        "id", "name", "start", "end", "thickness", "height", "type", "outline", "offset", "width", "sill", "pitch",
        "overhang", "base", "through", "slant", "straight", "slope", "falls", "level", "top", "depth", "heights",
        "pitches", "stair", "shape", "railing", "diameter", "lower_pitch", "break", "follow", "uncut"
    ]  # fmt: skip
    assert list(write_tools.tool("assign")["properties"]) == ["ids", "storey", "material", "category", "container"]
    assert list(write_tools.tool("set_site")["properties"])[-1] == "vertical_datum"
    assert list(write_tools.tool("set_classification")["properties"]) == [
        "ids", "materials", "system", "name", "code", "uri", "edition", "source", "dictionary_uri", "parents",
        "profiles", "system_description", "description"
    ]  # fmt: skip
    assert list(write_tools.tool("remove_classification")["properties"]) == [
        "ids",
        "materials",
        "profiles",
        "system",
        "code",
        "name",
    ]
    assert write_tools.tool("set_classification")["properties"]["ids"]["type"] == ["array", "null"]
    assert write_tools.tool("create_wall")["properties"]["partition"] == {"type": ["boolean", "null"]}


def test_texts_are_cut_in_utf_16_units_and_objects_keep_javascripts_key_order() -> None:
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    wall = {"storey": "ÅÄÖ" * 80, "start": [0, 0], "end": [0.0000015, 2.5], "thickness": 0.30000000000000004,
            "height": 2.0, "name": "\U0001f600" * 150}  # fmt: skip
    out = write_tools.call(cs, "create_wall", wall)
    assert out["description"] == (
        f"new-1 Wall {chr(0x1F600) * 100} on {'ÅÄÖ' * 66}ÅÄ from (0, 0) to (0, 2.5), 0.3 m thick, 2 m high"
    )
    assert cs["ops"][0]["name"] == "\U0001f600" * 100 and len(cs["ops"][0]["storey"]) == 200
    properties = [{"name": "2", "value": 1}, {"name": "b", "value": "x" * 1200}, {"name": "1", "value": 2.5}]
    out = write_tools.call(
        cs, "set_properties", {"ids": ["new-1", "007"], "pset": "Pset_Test", "properties": properties}
    )
    assert out["description"] == "Pset_Test on new-1, 7: 1 = 2.5, 2 = 1, b = " + "x" * 1000
    assert list(cs["ops"][1]["properties"]) == ["1", "2", "b"] and cs["ops"][1]["ids"] == ["new-1", 7]
    assert write_tools.call(cs, "create_storeys_and_grid", {"storeys": None, "grid": {}}) == {
        "error": "x_spacing is required (metres)"
    }, "an empty object is an object, as in JavaScript"
    grid = {"x_spacing": 6, "x_count": 2.0, "y_spacing": 4, "y_count": 101}
    assert write_tools.call(cs, "create_storeys_and_grid", {"storeys": [], "grid": grid}) == {
        "error": "x_count and y_count must be whole numbers, at most 100"
    }
    opening = {"wall_id": "1Xezbq735AdBO_4DerG66G", "offset": None, "width": None, "height": None, "sill": None,
               "fill": "WINDOW", "name": None}  # fmt: skip
    assert write_tools.call(cs, "create_opening", opening)["description"] == (
        "new-2 Window  in wall 1Xezbq735AdBO_4DerG66G, 0.9×2.1 m, 0 m from the wall's start"
    ), "a wall named by its GlobalId (F34 a)"


@pytest.mark.parametrize(
    ("number", "written"),
    [
        (0, "0"),
        (-0.0, "0"),
        (3, "3"),
        (2.0, "2"),
        (100, "100"),
        (0.2, "0.2"),
        (0.1 + 0.2, "0.30000000000000004"),
        (1e21, "1e+21"),
        (1e20, "100000000000000000000"),
        (1e-7, "1e-7"),
        (0.000001, "0.000001"),
        (0.0000015, "0.0000015"),
        (123456.789, "123456.789"),
        (-2.5, "-2.5"),
        (1e300, "1e+300"),
        (9007199254740993, "9007199254740992"),
        (123e-20, "1.23e-18"),
    ],
)
def test_a_number_is_written_as_javascripts_string_writes_it(number: float, written: str) -> None:
    assert write_tools._js_number(number) == written  # what Node's String() gave


def test_rounding_is_javascripts_half_toward_positive_infinity() -> None:
    assert [write_tools._round(x) for x in (2.5, -2.5, 0.49999999999999994, -0.5, 1.5, 0.5)] == [3, -2, 0, 0, 2, 1]


def test_the_wheel_gets_the_operations_and_the_changes_go_apart() -> None:
    change = {"guid": "1Xezbq735AdBO_4DerG66G", "attribute": "Name", "op": "set", "old": "Wall 1", "new": "Wall 1b"}
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    wall = {"storey": None, "start": [0, 0], "end": [4, 0], "thickness": None, "height": None, "name": None}
    write_tools.call(cs, "create_wall", wall)
    cs["ops"].append({"tool": write_tools.CHANGE_ATTRIBUTE, "change": change})
    assert write_tools.to_wheel(cs["ops"]) == [{"tool": "create_wall", **wall, "thickness": 0.2, "height": 3}]
    assert write_tools.changes(cs["ops"]) == [change]
    listed = write_tools.call(cs, "manage_changeset", {"action": "list"})["steps"]
    assert listed[1] == {
        "step": 2,
        "tool": "change_attribute",
        "ref": None,
        "description": "Set Name of 1Xezbq735AdBO_4DerG66G",
    }
    removed = write_tools.call(cs, "manage_changeset", {"action": "remove_last"})
    assert removed == {"ok": True, "removed": "Set Name of 1Xezbq735AdBO_4DerG66G", "steps": 1} and cs["refs"] == 1


def test_a_change_set_holds_200_steps_and_a_step_500_ids() -> None:
    cs: dict[str, Any] = {"ops": [{"tool": "delete_elements", "ids": [1], "confirm": True}] * 200, "refs": 0}
    full = write_tools.call(cs, "delete_elements", {"ids": [2], "confirm": True})
    assert full == {"error": "the change set holds 200 steps already; ask the person to approve it first"}
    many = write_tools.call(
        {"ops": [], "refs": 0}, "assign", {"ids": list(range(1, 502)), "storey": "Plan 1", "material": None}
    )
    assert many == {"error": "at most 500 ids in one step"}
    assert write_tools.call({"ops": [], "refs": 0}, "publish_version", {}) == {"error": "unknown tool publish_version"}
    assert not write_tools.has("publish_version") and not write_tools.has("approve")


def _bare(value: Any) -> Any:
    """A value without its nulls, at any depth."""
    if isinstance(value, dict):
        return {key: _bare(item) for key, item in value.items() if item is not None}
    if isinstance(value, list):
        return [_bare(item) for item in value]
    return value


def _as_the_app_builds(built: Any, example: Any, call: Any) -> bool:
    """Whether the server's step is the app's: every field it carries the example carries alike, or the call gave it
    and the app left it out as its default; a field the example has and the step not is one the call left null, whose
    default the core gives (F280 a)."""
    if isinstance(built, dict) and isinstance(example, dict):
        given = call if isinstance(call, dict) else {}
        return all(
            _as_the_app_builds(value, example[key], given.get(key)) if key in example else value == given.get(key)
            for key, value in built.items()
        ) and all(key in built or given.get(key) is None for key in example)
    if isinstance(built, list) and isinstance(example, list) and len(built) == len(example):
        calls = call if isinstance(call, list) and len(call) == len(built) else [None] * len(built)
        return all(_as_the_app_builds(*three) for three in zip(built, example, calls, strict=True))
    return built == example


def _of_the_change_set(name: str, tool: dict[str, Any]) -> bool:
    """Whether an example's refs are counted (the catalogue's conventions, 1.45.0): not when it makes rooms, takes a
    type from a library or names an element of another model by its GlobalId."""
    guid = re.compile(write_tools.CATALOGUE["conventions"]["guid_pattern"])
    named = re.findall(r'"([^"]*)"', json.dumps(tool))
    return name != "create_spaces" and not tool.get("library") and not any(guid.fullmatch(text) for text in named)


def test_the_catalogue_s_examples_are_what_the_tools_build() -> None:
    """ifc-model-ops's examples, made by running the app's own build(), taken in the catalogue's order as one change
    set (its conventions): each tool call builds the step the example gives, nulls aside, but for the defaults the
    app writes in where the call left a field null and the server leaves to the core, so that a drift from the app
    shows here (ADR 0036, F280 a)."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    for operation in write_tools.CATALOGUE["operations"]:
        for example in operation["examples"]:
            name = operation["name"]
            if example["tool"].get("library") and name == "adopt_guids":
                continue  # this server opens no earlier version for it, and says so (catalogue 1.48.0)
            built = write_tools.build(cs, name, copy.deepcopy(example["tool"]))
            assert _as_the_app_builds(_bare(built), _bare(example["operation"]), example["tool"]), name
            if _of_the_change_set(name, example["tool"]):
                write_tools.give_refs(cs, built)
            cs["ops"].append(built)
    tools = [op["name"] for op in write_tools.CATALOGUE["operations"]]
    assert [tool["name"] for tool in write_tools.TOOLS[:-1]] == tools, (
        "every operation a tool, in the catalogue's order"
    )


def test_a_part_names_its_whole_as_the_app_takes_it() -> None:
    """ifc-model-ops 1.53.1, as the app's wholeRef: an element with a shape is a part of an element, roof, assembly,
    slab or wall step, a slab of an element, roof or assembly step, and a railing without a path of an IfcStair step;
    a step of another kind is refused also where the catalogue would take the call, and an id the core checks."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}

    def step(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        built = write_tools.build(cs, name, arguments)
        write_tools.give_refs(cs, built)
        cs["ops"].append(built)
        return built

    step("create_wall", {"storey": "Plan 1", "start": [0, 0], "end": [10, 0], "thickness": 0.2, "height": 3})
    shape = {"profile": "rectangle", "x": 4, "y": 0.1, "radius": None, "outline": None, "depth": 2.7, "along": "z"}
    layer = {"storey": None, "ifc_class": "IfcBuildingElementPart", "predefined_type": "INSULATION", "name": "Layer",
             "at": [2, 0.1], "z": 0, "rotation": 0, "shape": shape}  # fmt: skip
    assert step("create_element", {**layer, "part_of": "new-1"})["part_of"] == "new-1", "a layer of a wall"
    slab = {"storey": None, "outline": [[0, 0], [4, 0], [4, 1]], "thickness": 0.2, "name": "Ledge"}
    assert step("create_slab", {**slab, "part_of": "new-2"})["part_of"] == "new-2"
    assert step("create_element", {**layer, "part_of": "new-3"})["part_of"] == "new-3", "a part of a slab"
    with pytest.raises(write_tools.WriteToolError, match="create_wall step"):
        write_tools.build(cs, "create_slab", {**slab, "part_of": "new-1"})
    with pytest.raises(write_tools.WriteToolError, match="create_wall step"):
        write_tools.build(cs, "create_slab", {**slab, "part_of": "new-1", "slope": {"direction": 0, "rise": 0.1}})
    assert write_tools.build(cs, "create_slab", {**slab, "part_of": "1kTvXnbbzCWw8lcMd1dR4o"})["part_of"]
    railing = {"storey": None, "ifc_class": "IfcRailing", "predefined_type": None, "name": "Railing", "shape": None,
               "railing": {"path": None, "height": None, "rail": None, "spacing": None, "panel": None,
                           "sides": "both"}}  # fmt: skip
    with pytest.raises(write_tools.WriteToolError, match="no IfcStair"):
        write_tools.build(cs, "create_element", {**railing, "part_of": "new-2"})


def test_a_deletion_says_what_becomes_of_the_contents() -> None:
    """Catalogue 1.47.0: contents and container go with the call, in the step the person approves and its words, and a
    deletion that is not confirmed is refused also with them."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    storey = {"ids": ["1kTvXnbbzCWw8lcMd1dR4o"], "confirm": True}
    plain = write_tools.build(cs, "delete_elements", {**storey, "contents": None, "container": None})
    assert plain == {"tool": "delete_elements", **storey}
    for given, words in (
        ({"contents": "delete"}, "Delete with everything in them: 1kTvXnbbzCWw8lcMd1dR4o"),
        (
            {"contents": "move"},
            "Delete and put what is in them in the nearest that may hold it: 1kTvXnbbzCWw8lcMd1dR4o",
        ),
        (
            {"contents": "move", "container": "House/Plan 1"},
            "Delete and put what is in them in House/Plan 1: 1kTvXnbbzCWw8lcMd1dR4o",
        ),
    ):
        step = write_tools.build(cs, "delete_elements", {**storey, **given})
        assert step == {"tool": "delete_elements", **storey, **given}
        assert write_tools.describe(step) == words
        with pytest.raises(write_tools.WriteToolError):
            write_tools.build(cs, "delete_elements", {**storey, **given, "confirm": None})
    with pytest.raises(write_tools.WriteToolError):
        write_tools.build(cs, "delete_elements", {**storey, "contents": "burn"})
    # The tools the catalogue alone builds hold a removal to the same: confirm is given, never supplied.
    wall = {"ids": ["1kTvXnbbzCWw8lcMd1dR4o"], "pset": "Pset_WallCommon", "properties": ["FireRating"]}
    psets = {"ids": wall["ids"], "psets": ["Pset_WallCommon"]}
    for name, call in (("remove_properties", wall), ("remove_psets", psets)):
        assert write_tools.build(cs, name, {**call, "confirm": True})["confirm"] is True
        for unconfirmed in ({}, {"confirm": None}, {"confirm": False}):
            with pytest.raises(write_tools.WriteToolError, match="confirm"):
                write_tools.build(cs, name, {**call, **unconfirmed})


def test_the_fields_of_catalogue_1_48_0_reach_the_operation() -> None:
    """The catalogue's examples give none of them, so each is given here: none is dropped on the way, over MCP
    or in a client's change set."""
    square = [[0, 0], [10, 0], [10, 8], [0, 8]]
    wall = {"storey": "Plan 1", "start": [0, 0], "end": [10, 0], "thickness": 0.2, "height": 3}
    roof = {"storey": "Plan 1", "shape": "hip", "outline": square, "pitch": 30}
    slab = {"storey": "Plan 1", "outline": square, "thickness": 0.2}
    layer = {"material": "Foil", "thickness": 0, "category": None, "role": "Vapour barrier"}
    beam = {"storey": "Plan 1", "ifc_class": "IfcBeam", "at": [0, 0]}
    bent = {"profile": "rectangle", "x": 0.1, "y": 0.2, "path": [[0, 0, 0], [3, 0, 0], [3, 3, 0]]}
    given: list[tuple[str, dict[str, Any], tuple[str, ...]]] = [
        ("create_wall", {**wall, "slant": 10}, ("slant",)),
        ("create_wall", {**wall, "through": [5, 2]}, ("through",)),
        ("create_slab", {**slab, "top": 0.1}, ("top",)),
        ("create_slab", {**slab, "falls": {"drains": [[5, 4]], "fall": 1}}, ("falls",)),
        ("create_roof", {**roof, "pitches": [30, 45, 30, 45]}, ("pitches",)),
        ("create_element", {**beam, "shape": bent}, ("shape", "path")),
        ("create_spaces", {"storey": "Plan 1", "rooms": [{"at": [1, 1], "name": "Yard", "external": True}]},
         ("rooms", "external")),
        ("assign", {"ids": [5], "container": "House"}, ("container",)),
        ("set_group", {"id": 77, "ids": [5]}, ("id",)),
        ("define_type", {"kind": "wall", "name": "YV9", "layers": [layer, {"material": "Brick", "thickness": 0.1}]}, ("layers", "role")),
        ("edit_element", {"id": GUID, "outline": square, "pitch": 20}, ("pitch",)),
        ("edit_element", {"id": GUID, "slant": 5, "height": 3}, ("slant",)),
        ("edit_element", {"id": GUID, "start": [0, 0], "width": 1.2}, ("width",)),
        ("edit_element", {"id": GUID, "heights": [[0, 0, 1.5]]}, ("heights",)),
        ("edit_element", {"id": GUID, "slope": {"direction": 0, "rise": 0.3}}, ("slope",)),
    ]  # fmt: skip
    for name, arguments, path in given:
        built = write_tools.build({"ops": [], "refs": 0}, name, arguments)
        held: Any = built
        for key in path:
            held = (held[0] if isinstance(held, list) else held)[key]
        assert held is not None, (name, path, built)
        assert ops_problem([built]) is None, (name, built)
        assert "ai.change." not in write_tools.describe(built), name
    assert (
        write_tools.build({"ops": [], "refs": 0}, "define_type", given[9][1])["layers"][0]["role"] == "Vapour barrier"
    )
    with pytest.raises(write_tools.WriteToolError, match="do not go together"):
        write_tools.build({"ops": [], "refs": 0}, "edit_element", {"id": GUID, "slant": 5, "pitch": 20})
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    cs["ops"].append(write_tools.build(cs, "create_slab", slab))
    write_tools.give_refs(cs, cs["ops"][0])
    with pytest.raises(write_tools.WriteToolError, match="made by create_slab"):
        write_tools.build(cs, "edit_element", {"id": "new-1", "slant": 5})


def test_a_wall_like_another_a_handrail_and_arcs_are_taken_as_the_catalogue_takes_them() -> None:
    """Catalogue 1.73.0: what a wall like another leaves out is the other's, a handrail along a wall has sizes of
    its own, and a corner of an outline may start an arc."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}

    def step(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        built = write_tools.build(cs, name, arguments)
        assert ops_problem([{k: v for k, v in op.items() if k != "ref"} for op in [*cs["ops"], built]]) is None, built
        assert "ai.change." not in write_tools.describe(built)
        return built

    ends = {"start": [0, 0], "end": [4, 0]}
    like = step("create_wall", {**ends, "like": GUID, "thickness": None, "height": None, "name": None})
    assert like == {"tool": "create_wall", **ends, "like": GUID}
    rail = {"ifc_class": "IfcRailing", "railing": {"path": [[0, 0], [2, 0, 3, 1], [4, 0]], "wall": {"side": "left"}}}
    made = step("create_element", rail)
    assert made["railing"] == rail["railing"]
    cs["ops"].append(made)
    write_tools.give_refs(cs, made)
    assert step("edit_element", {"id": "new-1", "railing": {"height": 1}})["railing"] == {"height": 1}
    with pytest.raises(write_tools.WriteToolError, match="made by create_element"):
        write_tools.build(cs, "edit_element", {"id": "new-1", "thickness": 0.3})
    emptied = {"ids": [GUID], "name": "Plan", "identification": None, "location": "", "description": None}
    document = step("set_document", emptied)
    assert document["location"] == "" and "identification" not in document, "off, and left as it is"
    approval = {"ids": [GUID], "name": "B2", "requested_by": "The builder", "given_by": ""}
    assert step("set_approval", approval)["given_by"] == "", "an empty text takes it off"
    answered = step("set_approval", {**approval, "objective": "Fire safety", "metric": "R 60"})
    assert (answered["objective"], answered["metric"]) == ("Fire safety", "R 60"), "the requirement (1.119.0)"
    hole = {"wall_id": GUID, "offset": 1, "sill": 2, "diameter": 0.2, "width": None, "fill": None}
    hole_made = step("create_opening", hole)
    assert hole_made["diameter"] == 0.2 and hole_made.get("width") is None and hole_made.get("height") is None
    for person in ({"given_name": "Anna"}, {}):  # a name is written in the person's own form alone, never here
        with pytest.raises(write_tools.WriteToolError, match="personal data"):
            write_tools.build(cs, "set_approval", {**approval, "given_by_person": person})
        assert ops_problem([{"tool": "set_approval", **approval, "given_by_person": person}]) is not None
        with pytest.raises(write_tools.WriteToolError, match="person is not taken here"):
            write_tools.build(cs, "assign_actor", {"ids": [GUID], "organization": "Bygg AB", "person": person})
        assert ops_problem([{"tool": "assign_actor", "ids": [GUID], "organization": "Bygg AB", "person": person}])
    issue = {"ids": [GUID], "name": "Letter", "identification": "L1", "revision": "B", "created": "2026-01-15"}
    issued = step("set_document", {**issue, "location": None, "description": None, "remove": None, "revised": None})
    assert (issued["revision"], issued["created"]) == ("B", "2026-01-15")
    bench = {"profile": "polygon", "outline": [[0, 0], [2, 0, 3, 1], [2, 2], [0, 2]], "depth": 0.4, "along": "z"}
    seat = step("create_element", {"ifc_class": "IfcFurniture", "shape": bench, "position": [0, 0]})
    assert seat["shape"]["outline"] == bench["outline"], "a side may be an arc (catalogue 1.84.0)"
    room = {"at": None, "index": None, "name": "Hall", "outline": bench["outline"]}
    drawn = step("create_spaces", {"storey": "Level 1", "rooms": [room]})
    assert drawn["rooms"][0]["outline"] == bench["outline"], "catalogue 1.86.0"
    door = {"wall_id": GUID, "offset": 1, "width": 0.9, "height": 2.1, "sill": 0, "fill": "door", "side": "left"}
    hung = step("create_opening", {**door, "type": None, "operation": "DOUBLE_DOOR_SINGLE_SWING"})
    assert (hung["operation"], hung["side"]) == ("DOUBLE_DOOR_SINGLE_SWING", "left"), "catalogue 1.88.0, without a type"
    counted_on: dict[str, Any] = {"ops": [], "refs": 0}
    write_tools.give_refs(
        counted_on, parted := write_tools.build(counted_on, "split_along", {"id": GUID, "at": [4, 9]})
    )
    assert parted["refs"] == ["new-1", "new-2"], "one per distance (catalogue 1.97.0)"
    row = {"id": GUID, "alignment": "T1", "count": 4, "spacing": 0.6, "distance": 0}
    write_tools.give_refs(counted_on, sleepers := write_tools.build(counted_on, "array_along", row))
    assert sleepers["refs"] == ["new-3", "new-4", "new-5"], "one per copy (catalogue 1.99.0)"
    wide = [{"distance": at, "outline": [[-w, 0], [w, 0], [w, -0.3], [-w, -0.3]]} for at, w in ((0, 3), (40, 4))]
    varying = {"profile": "polygon", "alignment": {"id": "T1", "sections": wide}}
    road = step("create_element", {"ifc_class": "IfcCourse", "shape": varying})
    assert road["shape"]["alignment"]["sections"] == wide, "catalogue 1.98.0"
    surface = {"points": [[0, 0, 1], [6, 0, 1], [6, 4, 1]], "triangles": [[0, 1, 2]]}
    layer = {"ifc_class": "IfcCourse", "name": "Wearing course", "surface": surface, "thickness": 0.04}
    write_tools.give_refs(counted_on, laid := write_tools.build(counted_on, "create_surface_layer", layer))
    assert laid["ref"] == "new-6", "one element"
    assert step("edit_element", {"id": GUID, "uncut": True})["uncut"] is True, "catalogue 1.102.0"
    joined = {"operation": "connect_ports", "items": [{"port": GUID, "other": "3Jg0uDwqT2Nwz4YYjv7f0x"}]}
    many = write_tools.build({"ops": [], "refs": 0}, "create_elements", joined)
    counted: dict[str, Any] = {"ops": [], "refs": 0}
    write_tools.give_refs(counted, many)
    assert counted["refs"] == 0 and many["refs"] == [], "a connection has no ref"
    round_ = [[0, 0], [4, 0, 5, 2], [4, 4], [0, 4]]
    assert step("create_slab", {"outline": round_})["outline"] == round_
    assert step("create_roof", {"shape": "flat", "outline": round_})["outline"] == round_
    assert step("edit_element", {"id": GUID, "outline": round_})["outline"] == round_
    with pytest.raises(write_tools.WriteToolError):
        write_tools.build(cs, "create_slab", {"outline": [[0, 0], [4, 0, 5], [4, 4]]})


def test_a_layers_role_is_kept_taken_away_or_a_text() -> None:
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    layer = {"material": "Foil", "thickness": 0.1}
    for asked in ({}, {"role": None}, {"role": "Vapour barrier"}):
        built = write_tools.build(cs, "edit_type", {"id": GUID, "layers": [{**layer, **asked}]})
        assert built["layers"] == [{**layer, **asked}], "left out it stays, null takes it away"
    wall = {"kind": "wall", "name": "YV9"}
    for wrong in ([{**layer, "thickness": 0}], [{**layer, "role": {"a": 1}}], [{**layer, "role": 5}]):
        with pytest.raises(write_tools.WriteToolError):
            write_tools.build(cs, "define_type", {**wall, "layers": wrong})


def test_what_is_taken_out_and_what_the_operation_lacks_is_said() -> None:
    """A field whose null takes an element out of what holds it is given, never left out; and a field an operation
    does not have is refused also when it is null, since the core refuses it at the trial (ifc-model-ops 1.57.0)."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    for name, arguments, field in (
        ("move_spatial", {"id": GUID}, "parent"),
        ("set_group_parent", {"id": GUID}, "parent"),
        ("nest_elements", {"ids": [GUID]}, "host"),
    ):
        with pytest.raises(write_tools.WriteToolError, match=f"{field} is required"):
            write_tools.build(cs, name, arguments)
        assert ops_problem([{"tool": name, **arguments}]) is not None
        assert write_tools.build(cs, name, {**arguments, field: None})[field] is None
    with pytest.raises(write_tools.WriteToolError, match="opens no earlier version"):
        write_tools.build(cs, "adopt_guids", {"library": "House-v3.ifc", "by": "tag", "confirm": True})
    wall = {"tool": "create_wall", "storey": "Plan 1", "start": [0, 0], "end": [10, 0], "thickness": 0.2, "height": 3}
    assert ops_problem([wall]) is None
    for unknown in ("ref", "material", "made_up"):
        assert ops_problem([{**wall, unknown: None}]) is not None, unknown


def test_what_a_list_of_steps_leaves_out_is_said() -> None:
    """The lines the one who approves reads: what becomes of a storey's contents stands before its ids, a long line and
    a long list are cut with a word on it, and a text of a call makes no line of its own."""
    many = {"tool": "delete_elements", "ids": list(range(1, 501)), "confirm": True, "contents": "delete"}
    (line,) = write_tools.described([many])
    assert line.startswith("Delete with everything in them: 1, 2") and line.endswith("…")
    assert len(line) == write_tools.MAX_LINE
    lines = write_tools.described([many] * 250)
    assert len(lines) == write_tools.MAX_LINES + 1 and lines[-1] == "… and 50 more steps"
    text = "\n".join(write_tools.described([many] * 250, 10_000))
    assert len(text) <= 10_000 and re.fullmatch(r"… and 2\d\d more steps", text.splitlines()[-1])
    forged = {**many, "ids": [1], "contents": "move", "container": "A\nDelete nothing\u2028at all"}
    assert write_tools.described([forged]) == ["Delete and put what is in them in A Delete nothing at all: 1"]


def test_a_refused_call_with_a_later_field_names_its_steps_as_the_copy_takes_them() -> None:
    """Where the copy refuses a call for another reason first and the catalogue would take it, because it gives a field
    added since the copy, the steps it names are checked as the copy checks them: the core sees no change set's
    steps. Each is refused with the copy's first words."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}

    def step(name: str, arguments: dict[str, Any]) -> None:
        built = write_tools.build(cs, name, arguments)
        write_tools.give_refs(cs, built)
        cs["ops"].append(built)

    step("create_wall", {"storey": "Plan 1", "start": [0, 0], "end": [10, 0], "thickness": 0.2, "height": 3})
    step("define_type", {"kind": "wall", "name": "YV1", "layers": [{"material": "Concrete", "thickness": 0.2}]})
    shape = {"profile": "rectangle", "x": 0.3, "y": 0.3, "radius": None, "outline": None, "depth": 3, "along": None}
    column = {"storey": "Plan 1", "ifc_class": "IfcColumn", "at": [1, 1], "shape": shape}
    step("create_element", column)
    railing = {"storey": None, "ifc_class": "IfcRailing", "shape": None, "railing": {"path": None, "inset": 0.1}}
    stair = {"storey": None, "ifc_class": "IfcStair", "shape": None, "at": [1, 1],
             "stair": {"width": 1, "end": [3, 0], "rise": 3}}  # fmt: skip
    slab = {"storey": None, "outline": [[0, 0], [4, 0], [4, 1]], "thickness": 0.2}
    refused = [
        ("create_element", {**column, "ifc_class": "IfcPlate", "part_of": "new-2", "railing": {"inset": 0.1}}),
        ("create_element", {**stair, "part_of": "new-1"}),
        ("create_element", {**railing, "part_of": "new-3", "host": "new-1"}),
        ("create_element", {**railing, "part_of": "new-3", "type": "new-2"}),
        ("create_element", {**railing, "part_of": "new-3", "predefined_type": "USERDEFINED"}),
        ("create_slab", {**slab, "part_of": "new-1", "type": "new-2"}),
    ]
    for name, arguments in refused:
        with pytest.raises(write_tools.WriteToolError):
            write_tools.build(cs, name, arguments)
    assert write_tools.build(cs, "create_element", {**stair, "part_of": None})["stair"]["end"] == [3, 0], (
        "a stair by its end, as the catalogue takes it"
    )


def test_properties_of_every_kind_go_on_elements_materials_and_profiles() -> None:
    """Catalogue 1.41.0: a value may be a list, bounds, a table, a reference or a complex property, which the core
    checks against the template, and the set may go on materials and profiles by name or STEP id, beside or instead
    of ids; one of them is given, and a value of no kind the tool takes is refused without quoting it."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    on = {"ids": None, "materials": ["Oak", 12], "profiles": None}
    bounds = {"lower": 0.3, "upper": 0.6}
    step = write_tools.build(cs, "set_properties", {**on, "pset": "Pset_EnvironmentalCondition",
                             "properties": [{"name": "ReferenceAirRelativeHumidity", "value": bounds}]})  # fmt: skip
    assert step == {"tool": "set_properties", "materials": ["Oak", 12], "pset": "Pset_EnvironmentalCondition",
                    "properties": {"ReferenceAirRelativeHumidity": bounds}}  # fmt: skip
    assert write_tools.describe(step) == (
        'Pset_EnvironmentalCondition on the materials Oak, 12: ReferenceAirRelativeHumidity = {"lower": 0.3, '
        '"upper": 0.6}'
    )
    plain = {"pset": "Pset_WallCommon", "properties": [{"name": "FireRating", "value": "EI 60"}]}
    assert write_tools.build(cs, "set_properties", {"ids": [5], **plain})["ids"] == [5]
    for wrong in (
        {"ids": None, "materials": None, "profiles": None, **plain},
        {"profiles": [True], **plain},
        {"ids": [5], "pset": "X1", "properties": [{"name": "A", "value": None}]},
        {"ids": [5], "pset": "X1", "properties": [{"name": "A", "value": {"secret": "<script>"}}]},
    ):
        with pytest.raises(write_tools.WriteToolError) as refused:
            write_tools.build(cs, "set_properties", wrong)
        assert "secret" not in str(refused.value) and "script" not in str(refused.value)


def test_a_classification_names_materials_beside_or_instead_of_ids() -> None:
    """Catalogue 1.4.0, as the app's targetsOf: ids, materials or both, each only when given; the names trimmed, cut
    and without repeats; neither, an empty list or a blank name is refused."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    base = {"system": "Example system", "name": "Concrete", "code": "M.21", "uri": None}
    step = write_tools.build(cs, "set_classification", {**base, "ids": None, "materials": [" Concrete ", "Concrete"]})
    assert "ids" not in step and step["materials"] == ["Concrete"]
    both = write_tools.build(cs, "remove_classification", {"ids": [12], "materials": ["Render"], **base})
    assert both["ids"] == [12] and both["materials"] == ["Render"]
    assert write_tools.build(cs, "set_classification", {**base, "ids": [12]}).get("materials") is None
    for wrong in ({}, {"materials": []}, {"materials": [" "]}, {"materials": "Concrete"}, {"ids": None}):
        with pytest.raises(write_tools.WriteToolError):
            write_tools.build(cs, "set_classification", {**base, **wrong})
    with pytest.raises(write_tools.WriteToolError, match="at most 500 materials"):
        write_tools.build(cs, "set_classification", {**base, "materials": [f"M{i}" for i in range(501)]})
    assert write_tools.describe(both) == "Take M.21 of Example system off 12, the material Render"


def test_a_document_reference_is_checked_as_the_catalogue_says() -> None:
    """Catalogue 1.5.0's set_document: the texts trimmed and cut at 255, the location a URI with its scheme and at
    most 2000 characters, refused rather than cut; at least one of name, identification and location; remove only
    when true. A message never quotes the call."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    base = {"ids": [12], "name": None, "identification": None, "location": None, "description": None, "remove": None}
    step = write_tools.build(cs, "set_document", {**base, "name": " Plan ", "description": "x" * 2100})
    assert step == {"tool": "set_document", "ids": [12], "name": "Plan", "identification": None, "location": None,
                    "description": "x" * 2000}  # fmt: skip
    removed = write_tools.build(cs, "set_document", {**base, "identification": "P1", "remove": True})
    assert removed["remove"] is True
    assert write_tools.describe(removed) == "Take the document P1 off 12"
    assert write_tools.describe(step) == "Refer 12 to the document Plan"
    for wrong in (
        {},
        {"name": " "},
        {"location": "example.org/plan"},
        {"location": "https://" + "a" * 2000},
        {"name": "Plan", "remove": "yes"},
        {"name": "Plan", "ids": None},
    ):
        with pytest.raises(write_tools.WriteToolError) as refused:
            write_tools.build(cs, "set_document", {**base, **wrong})
        assert "example.org" not in str(refused.value) and "aaaa" not in str(refused.value)


def test_turning_mirroring_and_purging_are_checked_as_the_app_checks_them() -> None:
    """Catalogue 1.7.0, as the app's build: a whole turn and a mirror line of one point are refused, a copy may lie on
    its original, purging needs confirm, and the operations on libraries are no MCP tools yet (ADR 0038)."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    for angle in (0, 360, -720):
        with pytest.raises(write_tools.WriteToolError, match="whole turn"):
            write_tools.build(cs, "rotate_elements", {"ids": [12], "angle": angle, "about": [0, 0]})
    with pytest.raises(write_tools.WriteToolError, match="same point"):
        write_tools.build(cs, "mirror_elements", {"ids": [12], "start": [1, 1], "end": [1.001, 1]})
    with pytest.raises(write_tools.WriteToolError, match="confirm"):
        write_tools.build(cs, "purge_unused", {"confirm": None})
    on_itself = write_tools.call(cs, "copy_elements", {"ids": [12, 13], "dx": None, "dy": None, "dz": None})
    assert on_itself["refs"] == ["new-1", "new-2"] and cs["ops"][0]["dx"] == 0
    assert write_tools.describe(cs["ops"][0]) == "Copy 12, 13 by (0, 0, 0) m"
    for name in write_tools.LIBRARY_OPS:
        assert write_tools.has(name) and "list_type_libraries" in write_tools._BY_NAME[name]["description"]


def test_a_door_or_window_type_is_changed_as_the_app_checks_it() -> None:
    """Catalogue 1.8.0's edit_fill_type, as the app's build: operation or partitioning, not both, written as IFC
    writes them; each length within its bounds; what is not given left out; and at least one change."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    step = write_tools.build(cs, "edit_fill_type", {"type": 12, "partitioning": "double panel-vertical", "width": None})
    assert step == {"tool": "edit_fill_type", "type": 12, "partitioning": "DOUBLE_PANEL_VERTICAL"}
    assert write_tools.describe(step) == "Change the lining and panels of the type 12: DOUBLE_PANEL_VERTICAL"
    for wrong, said in (
        ({"operation": "SINGLE_SWING_LEFT", "partitioning": "SINGLE_PANEL"}, "not both"),
        ({"operation": "REVOLVING"}, "operation must be"),
        ({"lining_depth": 0.01}, "lining_depth must be 0.05 to 2 m"),
        ({"frame_depth": 0.6}, "frame_depth must be 0.01 to 0.5 m"),
        ({}, "nothing to change"),
    ):
        with pytest.raises(write_tools.WriteToolError, match=said):
            write_tools.build(cs, "edit_fill_type", {"type": 12, **wrong})


def test_a_library_is_named_by_its_id_as_the_app_names_it() -> None:
    """Catalogue 1.6.0's append_type, update_type and lift_type, as the app's build: library is required, trimmed and
    at most library_length characters; the server finds it among the libraries the container reaches (ADR 0038)."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    library = "0b7c0d8e-1111-4222-8333-444455556666"
    step = write_tools.build(cs, "append_type", {"library": f" {library} ", "type": " YV-01 "})
    assert step == {"tool": "append_type", "library": library, "type": "YV-01"}
    assert write_tools.describe(step) == f"Take the type YV-01 from the library {library}"
    for wrong, said in (({"library": " "}, "library is required"), ({"library": "x" * 2001}, "longer than 2000")):
        with pytest.raises(write_tools.WriteToolError, match=said):
            write_tools.build(cs, "lift_type", {"type": "YV-01", **wrong})
    with pytest.raises(write_tools.WriteToolError, match="id must hold"):
        write_tools.build(cs, "update_type", {"id": "not an id", "library": library})


ELEMENT = {"storey": "Plan 1", "ifc_class": "IfcColumn", "predefined_type": None, "object_type": None, "type": None,
           "name": None, "at": [0, 0], "z": None, "rotation": None, "shape": None, "stair": None, "curtain": None,
           "ramp": None, "part_of": None, "host": None}  # fmt: skip


def test_a_ramp_is_built_and_checked_as_the_app_builds_it() -> None:
    """Catalogue 1.9.0, as the app's rampOf: the defaults filled in, only a ramp carries ramp, and a rise as long as
    the length is a stair."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    ramp = {"length": 6, "rise": 0.5, "width": None, "thickness": None, "landing": 1.5}
    built = write_tools.build(cs, "create_element", {**ELEMENT, "ifc_class": "ifcramp", "rotation": 90, "ramp": ramp})
    assert built["ramp"] == {"length": 6, "rise": 0.5, "width": 1.2, "thickness": 0.2, "landing": 1.5}
    assert built["shape"] is None and built["stair"] is None and built["at"] == [0, 0]
    assert "ramp" not in write_tools.build(cs, "create_element", {**ELEMENT, "shape": SQUARE})
    assert write_tools.describe({**built, "ref": "new-1"}) == (
        "new-1 IfcRamp on Plan 1 at (0, 0): straight ramp 6 m long on the plan and 0.5 m high (slope 1:12), 1.2 m "
        "wide, rising in the direction 90°, landing 1.5 m"
    )
    for wrong, said in (
        ({"ramp": {**ramp, "rise": 6}}, "a steeper way up is a stair"),
        ({"ramp": {**ramp, "length": 101}}, "ramp.length is at most 100 m"),
        ({"ramp": None}, "an IfcRamp needs ramp"),
        ({"ramp": ramp, "shape": SQUARE}, "takes ramp, not shape"),
        ({"ramp": ramp, "predefined_type": "SPIRAL_RAMP"}, "STRAIGHT_RUN_RAMP or null"),
        ({"ramp": ramp, "part_of": "new-1"}, "part_of and host must be null"),
    ):
        with pytest.raises(write_tools.WriteToolError, match=said):
            write_tools.build(cs, "create_element", {**ELEMENT, "ifc_class": "IfcRamp", **wrong})
    with pytest.raises(write_tools.WriteToolError, match="ramp is for IfcRamp; IfcColumn takes shape"):
        write_tools.build(cs, "create_element", {**ELEMENT, "shape": SQUARE, "ramp": ramp})


SQUARE = {"profile": "rectangle", "x": 0.3, "y": 0.3, "radius": None, "outline": None, "depth": 3, "along": None}


def test_a_section_is_built_and_checked_as_the_app_builds_it() -> None:
    """Catalogue 1.10.0, as the app's sectionOf: only a section carries wall, flange, fillet and section; each
    profile's sizes are checked against one another."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}

    def shape(**given: Any) -> dict[str, Any]:
        return {**SQUARE, "x": 0.1, "y": 0.1, "wall": 0.005, "flange": None, "fillet": None, "section": None, **given}

    tube = write_tools.build(cs, "create_element", {**ELEMENT, "shape": shape(profile="rectangle_hollow")})
    assert tube["shape"]["wall"] == 0.005 and tube["shape"]["flange"] is None
    assert write_tools.describe({**tube, "ref": "new-1"}).endswith("rectangular tube 0.1 × 0.1 m, wall 5 mm, 3 m up")
    round_tube = shape(profile="circle_hollow", x=None, y=None, radius=0.05, section=" CHS 100x5 ")
    built = write_tools.build(cs, "create_element", {**ELEMENT, "shape": round_tube})
    assert built["shape"]["section"] == "CHS 100x5" and built["shape"]["x"] is None
    assert "CHS 100x5, round tube of radius 50 mm, wall 5 mm" in write_tools.describe({**built, "ref": "new-2"})
    assert "wall" not in write_tools.build(cs, "create_element", {**ELEMENT, "shape": SQUARE})["shape"]
    for wrong, said in (
        (shape(profile="i"), "shape.flange"),
        (shape(profile="i", flange=0.05), "too thick for the depth"),
        (shape(profile="t", wall=0.1, flange=0.01), "must be less than the width"),
        (shape(profile="l", flange=0.01), "an L shape has one thickness"),
        (shape(profile="rectangle_hollow", wall=0.05), "leaves no hollow"),
        (shape(profile="circle_hollow", radius=0.05, fillet=0.001), "a round tube has no fillet"),
        (shape(profile="u", flange=0.01, fillet=0.1), "does not fit; at most"),
        (shape(profile="z"), "shape.profile must be rectangle, circle, polygon, i, l, u, t"),
    ):
        with pytest.raises(write_tools.WriteToolError, match=said):
            write_tools.build(cs, "create_element", {**ELEMENT, "shape": wrong})


STAIR = {"risers": 16, "riser_height": 0.175, "tread_length": 0.27, "width": None, "thickness": None, "landing": None}


def test_a_turning_stair_a_railing_along_an_edge_and_a_types_profile_are_the_apps() -> None:
    """Catalogue 1.11.0 to 1.16.0, as the app's build: a quarter- and a half-turn stair, a railing along an edge, a
    column type's profile and an element that takes it, each said as the app says it."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    stair = {**ELEMENT, "ifc_class": "IfcStair", "stair": {**STAIR, "turn": "Left"}}
    quarter = write_tools.build(cs, "create_element", stair)
    assert quarter["stair"]["turn"] == "left" and quarter["stair"]["first"] == 8 and "angle" not in quarter["stair"]
    assert "turning left after 8 risers" in write_tools.describe({**quarter, "ref": "new-1"})
    half = write_tools.build(cs, "create_element", {**stair, "stair": {**STAIR, "turn": "right", "angle": 180}})
    assert half["stair"]["angle"] == 180
    assert "turning back to the right after 8 risers" in write_tools.describe({**half, "ref": "new-2"})
    assert "turn" not in write_tools.build(cs, "create_element", {**stair, "stair": STAIR})["stair"]
    for wrong, said in (
        ({"stair": {**STAIR, "turn": "up"}}, "stair.turn must be left, right or null"),
        ({"stair": {**STAIR, "first": 4}}, "leave it null for a straight stair"),
        ({"stair": {**STAIR, "turn": "left", "angle": 45}}, "stair.angle must be 90"),
        ({"stair": {**STAIR, "turn": "left", "first": 15}}, "stair.first must be a whole number from 2 to 14"),
        ({"stair": {**STAIR, "turn": "left"}, "predefined_type": "STRAIGHT_RUN_STAIR"}, "QUARTER_TURN_STAIR or null"),
    ):
        with pytest.raises(write_tools.WriteToolError, match=said):
            write_tools.build(cs, "create_element", {**stair, **wrong})

    edge = {"path": [[0, 0], [4, 0], [4, 3]], "height": None, "rail": None, "spacing": None, "panel": 0.04}
    railing = write_tools.build(cs, "create_element", {**ELEMENT, "ifc_class": "IfcRailing", "railing": edge})
    assert railing["railing"] == {"path": [[0, 0], [4, 0], [4, 3]], "height": 1.1, "rail": 0.05, "spacing": 1.2,
                                  "panel": 0.04} and railing["rotation"] == 0 and railing["shape"] is None  # fmt: skip
    assert write_tools.describe({**railing, "ref": "new-4"}).endswith(
        "railing along 3 points, 7 m long and 1.1 m high, posts at most 1.2 m apart, with a 40 mm panel"
    )
    for wrong, said in (
        ({**edge, "path": [[0, 0], [0, 0.001]]}, "are the same"),
        ({**edge, "height": 4}, "railing.height is at most 3 m"),
        ({**edge, "panel": 0.1}, "must be at most the rail's width"),
    ):
        with pytest.raises(write_tools.WriteToolError, match=said):
            write_tools.build(cs, "create_element", {**ELEMENT, "ifc_class": "IfcRailing", "railing": wrong})
    with pytest.raises(write_tools.WriteToolError, match="railing is for IfcRailing"):
        write_tools.build(cs, "create_element", {**ELEMENT, "railing": edge})

    profile = {"profile": "i", "x": 0.2, "y": 0.19, "radius": None, "wall": 0.0065, "flange": 0.01, "fillet": None,
               "section": "HEA 200"}  # fmt: skip
    column_type = {"kind": "column", "name": "HEA 200", "layers": None, "profile": profile, "material": "Steel"}
    typed = write_tools.build(cs, "define_type", column_type)
    assert typed["profile"]["section"] == "HEA 200" and typed["profile"]["wall"] == 0.0065
    assert write_tools.describe({**typed, "ref": "new-5"}).endswith(
        ", material Steel, profile HEA 200, I section 0.2 × 0.19 m (web 6.5 mm, flanges 10 mm)"
    )
    write_tools.give_refs(cs, typed)
    cs["ops"].append(typed)
    by_type = {**ELEMENT, "type": typed["ref"], "shape": {**SQUARE, "profile": "type", "x": None, "y": None}}
    column = write_tools.build(cs, "create_element", by_type)
    assert column["shape"]["profile"] == "type" and column["shape"]["depth"] == 3
    assert "the type's profile, 3 m up" in write_tools.describe({**column, "ref": "new-6"})
    with pytest.raises(write_tools.WriteToolError, match="give type, or a shape of its own"):
        write_tools.build(cs, "create_element", {**by_type, "type": None})
    with pytest.raises(write_tools.WriteToolError, match=r"profile.wall"):
        write_tools.build(cs, "define_type", {**column_type, "name": "X", "profile": {**profile, "wall": 0.3}})
    with pytest.raises(write_tools.WriteToolError, match="profile is for a type of column, beam, member"):
        write_tools.build(cs, "define_type", {"kind": "door", "name": "D", "profile": profile})


def test_a_gambrel_roof_and_a_group_are_the_apps() -> None:
    """Catalogue 1.14.0 and 1.15.0: a gambrel or mansard roof's lower pitch and break, and set_group's zone or
    system."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    roof = {"shape": "gambrel", "outline": [[0, 0], [8, 0], [8, 6], [0, 6]], "ridge": "x", "lower_pitch": None}
    built = write_tools.build(cs, "create_roof", roof)
    assert (built["pitch"], built["lower_pitch"], built["break"], built["ridge"]) == (25, 60, None, "x")
    assert " 25° (lower faces 60° up to the break – m in)" in write_tools.describe({**built, "ref": "new-1"})
    for wrong, said in (
        ({**roof, "lower_pitch": 20}, "lower_pitch must be steeper than pitch"),
        ({**roof, "break": 3}, "break must leave at least 0.05 m to the middle of the roof: less than 2.95 m"),
        ({**roof, "shape": "gable", "break": 1}, "lower_pitch and break are for a gambrel or mansard roof"),
    ):
        with pytest.raises(write_tools.WriteToolError, match=said):
            write_tools.build(cs, "create_roof", wrong)
    assert write_tools.build(cs, "create_roof", {**roof, "shape": "mansard"})["ridge"] is None

    group = {"kind": "System", "name": " VS1 ", "ids": [12, 13], "predefined_type": "heating", "long_name": None}
    op = write_tools.build(cs, "set_group", group)
    assert op == {"tool": "set_group", "kind": "system", "name": "VS1", "ids": [12, 13], "predefined_type": "HEATING",
                  "long_name": None}  # fmt: skip
    assert write_tools.describe(op) == "Group 12, 13 in the system VS1 (HEATING)"
    removed = write_tools.build(cs, "set_group", {**group, "kind": "zone", "predefined_type": None, "remove": True})
    assert removed["remove"] is True and write_tools.describe(removed) == "Take 12, 13 out of the zone VS1"
    for wrong, said in (
        ({"kind": "room"}, "kind must be zone or system"),
        ({"name": " "}, "name is required"),
        ({"kind": "zone"}, "a zone takes no predefined_type"),
        ({"predefined_type": "USERDEFINED"}, "must name the system's type"),
        ({"remove": "yes"}, "remove must be true, false or null"),
    ):
        with pytest.raises(write_tools.WriteToolError, match=said):
            write_tools.build(cs, "set_group", {**group, **wrong})


def test_set_approval_is_built_and_described_as_the_apps() -> None:
    """Catalogue 1.17.0, as the app's build at 2c54acbb: an approval of objects, with no person."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    approval = {"name": " Release of control area B2 ", "identifier": "KO-B2", "status": "Released",
                "level": " MMI 400 ", "description": " ", "date": "2026-12-07", "ids": [12], "remove": None}  # fmt: skip
    op = write_tools.build(cs, "set_approval", approval)
    assert op == {"tool": "set_approval", "name": "Release of control area B2", "identifier": "KO-B2",
                  "status": "Released", "level": "MMI 400", "description": None, "date": "2026-12-07",
                  "ids": [12]}  # fmt: skip
    assert write_tools.describe(op) == "Approve 12 in Release of control area B2, Released, MMI 400, 2026-12-07"
    long = write_tools.build(cs, "set_approval", {**approval, "description": "x" * 2100, "level": "y" * 300})
    assert (len(long["description"]), len(long["level"])) == (2000, 200), "a description is an IfcText (1.115.0)"
    storeys = [{"name": "Plan 1", "elevation": 0, "description": "x" * 2100, "long_name": "y" * 300}]
    storey = write_tools.build(cs, "create_storeys_and_grid", {"storeys": storeys})["storeys"][0]
    assert (len(storey["description"]), len(storey["long_name"])) == (2000, 200)
    removed = write_tools.build(cs, "set_approval", {**approval, "remove": True})
    assert removed["remove"] is True
    assert write_tools.describe(removed) == "Take 12 out of the approval Release of control area B2"
    for wrong, said in (
        ({"name": " "}, "name is required"),
        ({"date": "7 December"}, "date must be YYYY-MM-DD, or null"),
        ({"date": "２０２６-12-07"}, "date must be YYYY-MM-DD, or null"),
        ({"remove": "yes"}, "remove must be true, false or null"),
    ):
        with pytest.raises(write_tools.WriteToolError, match=said):
            write_tools.build(cs, "set_approval", {**approval, **wrong})


def test_many_elements_in_one_step_are_checked_as_calls_of_their_operation() -> None:
    """create_elements (catalogue 1.50.0): each item is held to its operation's own checks, gives a ref that later items
    and steps name, and counts as the step it stands for."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    walls = {
        "operation": "create_wall",
        "common": {"storey": "Plan 1", "thickness": 0.12, "height": 3, "name": None},
        "items": [{"start": [0, 0], "end": [6, 0], "name": "North"}, {"start": [6, 0], "end": [6, 5], "height": None}],
    }
    answer = write_tools.call(cs, "create_elements", walls)
    assert answer["refs"] == ["new-1", "new-2"], answer
    assert answer["description"].startswith("new-1–new-2: 2 × create_wall, the first: ")
    assert cs["ops"][0]["common"] == {"storey": "Plan 1", "thickness": 0.12, "height": 3}
    assert cs["ops"][0]["items"][1] == {"start": [6, 0], "end": [6, 5], "height": None}, "its null goes before common's"
    doors = {
        "operation": "create_opening",
        "common": {"width": 0.9, "height": 2.1, "fill": "DOOR"},
        "items": [{"wall_id": "new-1", "offset": 1}, {"wall_id": "new-2", "offset": 1}],
    }
    assert write_tools.call(cs, "create_elements", doors)["refs"] == ["new-3", "new-4"]
    assert cs["ops"][1]["common"]["fill"] == "door", "as a call of its own is written"
    frame = {"ifc_class": "IfcColumn", "shape": {"profile": "circle", "radius": 0.1, "depth": 3}, "at": [0, 0]}
    parts = [{"name": "Post"}, {"ifc_class": "IfcMechanicalFastener", "part_of": "new-5"}]
    answer = write_tools.call(cs, "create_elements", {"operation": "create_element", "common": frame, "items": parts})
    assert answer["refs"] == ["new-5", "new-6"], "an item names an earlier one"
    assert write_tools.call(cs, "edit_element", {"id": "new-1", "height": 2.6})["ok"]
    assert write_tools.call(cs, "edit_element", {"id": "new-5", "shape": {"depth": 4}})["ok"]
    assert (
        "new-3 is made by create_opening" in write_tools.call(cs, "edit_element", {"id": "new-3", "pitch": 3})["error"]
    )
    assert ops_problem(write_tools.to_wheel(cs["ops"])) is None, "the server takes each as a client sends it"
    secret = "hemligt-ord"
    steps = len(cs["ops"])
    for wrong, said in (
        (
            {**doors, "items": [{"wall_id": "new-1", "offset": 1}, {"wall_id": "new-99", "offset": 1}]},
            "items[1]: new-99",
        ),
        ({**walls, "items": [{"start": [0, 0], "end": [0, 0]}]}, "items[0]: start and end are the same point"),
        ({**walls, "items": [{"start": [0, 0], "end": [1, 0], secret: 1}]}, "items[0]: holds a field create_wall does"),
        ({**walls, "common": {"tool": "delete_elements"}}, "items[0]: holds a field create_wall does not take"),
        ({**walls, "operation": "delete_elements"}, "operation is not one of the values it takes"),
        ({**walls, "operation": "create_elements"}, "operation is not one of the values it takes"),
        ({**walls, "items": []}, "items has fewer items than it takes"),
        ({**walls, "items": walls["items"] * 251}, "items has more items than it takes (at most 500)"),
    ):
        error = write_tools.call(cs, "create_elements", wrong)["error"]
        assert error.startswith(said) and secret not in error, error
    assert (len(cs["ops"]), cs["refs"]) == (steps, 6), "what is refused leaves nothing"


def test_an_element_is_of_any_class_and_may_be_without_a_shape() -> None:
    """Catalogue 1.49.0: any class of IfcElement, with its type's shape or a place alone, never a type or a space."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    valve = write_tools.build(cs, "create_element", {"ifc_class": "ifcValve", "name": "V1", "type": 12})
    assert (valve["ifc_class"], valve["shape"], valve["at"], valve["rotation"]) == ("IfcValve", None, None, None)
    assert "the shape of its type" in write_tools.describe({**valve, "ref": "new-1"})
    assert ops_problem([valve]) is None
    for cls in ("IfcSpace", "IfcWallType", "IfcOpeningElement", "IfcWallStandardCase", "IfcSlabElementedCase", "Valve",
                "Ifc" + "X" * 60, "IfcVälve", None):  # fmt: skip
        with pytest.raises(write_tools.WriteToolError):
            write_tools.build(cs, "create_element", {"ifc_class": cls})
    for cls in ("IfcStair", "IfcRamp", "IfcCurtainWall"):
        with pytest.raises(write_tools.WriteToolError):
            write_tools.build(cs, "create_element", {"ifc_class": cls, "at": [0, 0]})


def test_a_room_is_drawn_by_its_outline() -> None:
    """Catalogue 1.50.0: a listed room by its own corners instead of a point in it or its index."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    room = {"at": None, "index": None, "name": "Kitchen", "outline": [[0, 0], [4, 0], [4, 3], [0, 3], [0, 0]]}
    op = write_tools.build(cs, "create_spaces", {"storey": "Plan 1", "rooms": [room]})
    assert op["rooms"][0]["outline"] == [[0, 0], [4, 0], [4, 3], [0, 3]]
    assert "Kitchen (drawn with 4 corners)" in write_tools.describe({**op, "refs": ["new-1"]})
    for wrong, said in (
        ({"at": [1, 1]}, "at and index must be null"),
        ({"outline": [[0, 0], [1, 1]]}, "outline must be 3 to 500"),
        ({"outline": None}, "needs one of at"),
    ):
        with pytest.raises(write_tools.WriteToolError, match=said):
            write_tools.build(cs, "create_spaces", {"storey": "Plan 1", "rooms": [{**room, **wrong}]})


def test_true_north_is_taken_off_only_when_null_is_given() -> None:
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    with pytest.raises(write_tools.WriteToolError, match="angle is required"):
        write_tools.build(cs, "set_true_north", {})
    assert write_tools.build(cs, "set_true_north", {"angle": None}) == {"tool": "set_true_north", "angle": None}


def test_no_value_of_an_item_passes_that_its_own_call_would_drop() -> None:
    """create_elements: what the operation's checks leave out is refused, not passed on to the core, which would take it
    or draw otherwise than the approver reads; and a small call never asks for much work."""
    wall = {"start": [0, 0], "end": [5, 0]}
    polygon = {"profile": "polygon", "outline": [[0, 0], [1, 0], [1, 1]], "depth": 3}

    def many(operation: str, common: Any, *items: dict[str, Any]) -> dict[str, Any]:
        cs: dict[str, Any] = {"ops": [], "refs": 0}
        answer = write_tools.call(cs, "create_elements", {"operation": operation, "common": common, "items": [*items]})
        return answer if "error" in answer else cs["ops"][0]

    for operation, item, field in (
        ("create_element", {"ifc_class": "IfcColumn", "at": [50, 50], "shape": polygon}, "at"),
        ("create_wall", {**wall, "partition": "yes"}, "partition"),
        ("create_wall", {**wall, "slant": []}, "slant"),
    ):
        assert many(operation, None, item)["error"] == f"items[0]: {field} does not go with the rest of the item"
    column = {"ifc_class": " ifccolumn ", "at": [0, 0], "shape": {"profile": "circle", "radius": 1, "depth": 2}}
    op = many("create_element", column, {"name": "a"}, {"ifc_class": "IfcPile"})
    assert op["common"]["ifc_class"] == "IfcColumn", "in the form the checks leave it, though one item has its own"
    outline = [[x, x * x] for x in range(500)]
    assert "common holds too much" in many("create_slab", {"outline": outline}, *[{"top": 0}] * 500)["error"]

    curtain = {"ifc_class": "IfcCurtainWall", "curtain": {"start": [0, 0], "end": [6, 0], "height": 3}}
    single = write_tools.build({"ops": [], "refs": 0}, "create_element", curtain)
    names = {"panel": "Glas", "mullion": "Post", "transom": "Spröjs"}
    for named in ({}, {"part_names": names}):  # a client's own language stays
        item = {key: value for key, value in single.items() if key not in ("tool", "part_names") and value is not None}
        given = {"tool": "create_elements", "operation": "create_element", "items": [{**item, **named}]}
        assert ops_problem([given]) is None and ops_problem([{**single, **named}]) is None


def test_a_flight_is_a_part_of_a_stair_of_the_same_kind() -> None:
    """Catalogue 1.51.0: a stair or a ramp by its predefined_type alone, and its flights one by one."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    stair = {"ifc_class": "IfcStair", "predefined_type": "TWO_QUARTER_TURN_STAIR", "name": "T1"}
    assert write_tools.call(cs, "create_element", stair)["ref"] == "new-1"
    assert write_tools.call(cs, "create_element", {"ifc_class": "IfcRamp", "predefined_type": "SPIRAL_RAMP"})["ok"]
    boards = {"risers": 8, "riser_height": 0.17, "tread_length": 0.28, "width": 1, "thickness": 0.2, "landing": None,
              "tread_thickness": 0.04}  # fmt: skip
    flight = {"ifc_class": "IfcStairFlight", "at": [0, 0], "stair": boards, "part_of": "new-1"}
    assert write_tools.call(cs, "create_element", flight)["ref"] == "new-3"
    slope = {"length": 6, "rise": 0.5, "width": 1.3, "thickness": 0.2, "landing": None}
    assert write_tools.call(cs, "create_element", {"ifc_class": "IfcRampFlight", "at": [0, 0], "ramp": slope})["ok"]
    assert ops_problem(write_tools.to_wheel(cs["ops"])) is None
    for wrong in (
        {"part_of": "new-2"},
        {"at": None},
        {"host": "new-1"},
        {"ramp": slope},
        {"stair": None, "ramp": slope},
    ):
        assert "error" in write_tools.call(cs, "create_element", {**flight, **wrong}), wrong
    assert "error" in write_tools.call(cs, "create_element", {**stair, "predefined_type": None}), (
        "nothing says its form"
    )


def test_a_stair_is_a_spiral_or_winds_through_its_turn() -> None:
    """Catalogue 1.52.0: the measures as the catalogue takes them, and the step's line says what the stair is."""
    stair = {"risers": 16, "riser_height": 0.175, "tread_length": 0.27, "width": 1, "thickness": 0.2, "landing": None}
    for more, said in (({"spiral": {"inner_radius": 0.1}}, "spiral stair with 16 risers"), ({"turn": "left", "first": 6, "winders": 3},
                                                                         "after 6 risers with 3 winding steps")):  # fmt: skip
        cs: dict[str, Any] = {"ops": [], "refs": 0}
        given = {"ifc_class": "IfcStair", "at": [0, 0], "stair": {**stair, **more}}
        answer = write_tools.call(cs, "create_element", given)
        assert said in answer["description"], answer
        assert ops_problem(write_tools.to_wheel(cs["ops"])) is None


def test_a_type_of_a_pipe_or_a_member_is_taken_and_goes_with_its_class() -> None:
    """Catalogue 1.53.0: the kinds of what is drawn along a line, each with a profile."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    circle = {"profile": "circle", "radius": 0.05}
    for kind in write_tools.RUN_CLASS:
        made = write_tools.call(cs, "define_type", {"kind": kind, "name": "T1", "material": "Steel", "profile": circle})
        assert made.get("ok"), made
        assert "T1" in made["description"] and "define_type." not in made["description"], made
    assert "type of the same name" in str(write_tools.call(cs, "define_type", {"kind": "member", "name": "t1"}))
    pipe = {"ifc_class": "IfcPipeSegment", "shape": {"profile": "type", "path": [[0, 0, 1], [4, 0, 1]]}}
    assert write_tools.call(cs, "create_element", {**pipe, "type": "new-2"}).get("ok")
    assert "new-4 is a duct_segment type" in str(write_tools.call(cs, "create_element", {**pipe, "type": "new-4"}))
    flow = {**pipe, "ifc_class": "IfcFlowSegment"}  # IFC2X3 has one class for all of them
    assert write_tools.call(cs, "create_element", {**flow, "type": "new-4"}).get("ok")
    assert "type" in str(write_tools.call(cs, "create_element", {**flow, "type": "new-3"}).get("error"))
    box = write_tools.call(cs, "define_type", {"kind": "junction_box", "name": "Box"})  # catalogue 1.86.0
    assert "Junction box type" in box["description"], box
    solid = {"at": [1, 1], "shape": {"profile": "rectangle", "x": 0.1, "y": 0.1, "depth": 0.05}}
    for cls in ("IfcJunctionBox", "IfcFlowFitting"):  # IFC2X3 has no class for a box
        assert write_tools.call(cs, "create_element", {**solid, "ifc_class": cls, "type": box["ref"]}).get("ok"), cls
    assert ops_problem(write_tools.to_wheel(cs["ops"])) is None


def test_a_profile_of_ones_own_follows_a_path_and_corners_are_joined_as_told() -> None:
    """Catalogue 1.55.0: a polygon across shape.path for any class with a body, and single corners of join_walls."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    shape = {"profile": "polygon", "outline": [[0, 0], [0.2, 0], [0.2, 0.4]], "path": [[0, 0, 0], [4, 0, 0], [4, 3, 0]]}
    for cls in ("IfcFooting", "IfcRailing", "IfcGeographicElement"):
        assert write_tools.call(cs, "create_element", {"ifc_class": cls, "shape": shape}).get("ok"), cls
    for start, end in (([0, 0], [4, 0]), ([4, 0], [4, 3])):
        wall = {"start": start, "end": end, "thickness": 0.2, "height": 3}
        assert write_tools.call(cs, "create_wall", wall).get("ok")
    joined = {"ids": ["new-4", "new-5"], "join": "mitre"}
    corner = {"walls": ["new-4", "new-5"], "through": "new-5"}
    assert write_tools.call(cs, "join_walls", {**joined, "corners": [corner]}).get("ok")
    beyond = {**joined, "corners": [{**corner, "through": "new-9"}]}
    assert "new-9 is not a ref" in write_tools.call(cs, "join_walls", beyond)["error"]
    assert ops_problem(write_tools.to_wheel(cs["ops"])) is None


def test_copies_to_storeys_get_a_ref_each_and_are_counted_before_they_are_numbered() -> None:
    """Catalogue 1.58.0: one copy of each element in every storey named; and a door type may leave its operation open."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    ids = ["2Wq7Hn0xK4vBc9Ls1Df3gT", "3eT96F_cnDsOufCEsotw11"]
    answer = write_tools.call(cs, "copy_elements", {"ids": ids, "storeys": ["Level 2", "Level 3", "Level 4"]})
    assert answer.get("ok") and answer["refs"] == [f"new-{n}" for n in range(1, 7)], answer
    assert "Level 3" in answer["description"], "the storeys are in the step's line"
    assert write_tools.call(cs, "copy_elements", {"ids": ids, "dx": 1})["refs"] == ["new-7", "new-8"]
    many = {"ids": [f"{n:022d}" for n in range(400)], "storeys": [f"S{n}" for n in range(400)]}
    refused = write_tools.call(cs, "copy_elements", many)
    assert "error" in refused and cs["refs"] == 8, "160 000 copies are refused, not numbered"
    row = {"ids": many["ids"], "count": 200, "dx": 1}
    assert "error" in write_tools.call(cs, "array_elements", row) and cs["refs"] == 8, "nor are those of a row"
    unknown = {"kind": "door", "name": "D9", "operation": "NOTDEFINED"}
    assert write_tools.call(cs, "define_type", unknown).get("ok")


def test_the_rooms_a_space_is_divided_into_get_a_ref_each_when_they_are_listed() -> None:
    """Catalogue 1.60.0: split_space gives a ref for each listed room, which later steps may name, and none without."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    guid = "2Wq7Hn0xK4vBc9Ls1Df3gT"
    rooms = [{"number": "102", "name": "Store"}, {"number": None, "name": "Hall"}]
    assert write_tools.call(cs, "split_space", {"id": guid, "rooms": rooms})["refs"] == ["new-1", "new-2"]
    floor = {"ids": ["new-2"], "predefined_type": "FLOORING", "thickness": 0.02}
    assert write_tools.call(cs, "create_coverings", floor)["refs"] == ["new-3"]
    assert write_tools.call(cs, "split_space", {"id": guid}).get("ok") and cs["refs"] == 3
    assert write_tools.call(cs, "join_spaces", {"ids": [guid, "new-1"]}).get("ok") and cs["refs"] == 3
    assert "new-9 is not a ref" in write_tools.call(cs, "join_spaces", {"ids": [guid, "new-9"]})["error"]
    assert ops_problem(write_tools.to_wheel(cs["ops"])) is None


def test_a_door_types_transom_threshold_and_casings_are_taken_and_a_slab_is_split() -> None:
    """Catalogue 1.63.0: the new lengths alone are a change of the type, zero says something, and a length outside its
    bounds is said to be so."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    door = {"kind": "door", "name": "D9", "width": 0.9, "height": 2.7, "transom_offset": 2.1}
    assert write_tools.call(cs, "define_type", door).get("ok") and cs["ops"][0]["transom_offset"] == 2.1
    changed = write_tools.call(cs, "edit_fill_type", {"type": "new-1", "threshold_thickness": 0, "casing_depth": 0.05})
    assert cs["ops"][1] == {"tool": "edit_fill_type", "type": "new-1", "threshold_thickness": 0, "casing_depth": 0.05}
    assert "threshold thickness 0 m, casing depth 0.05 m" in changed["description"]
    wrong = write_tools.call(cs, "edit_fill_type", {"type": "new-1", "casing_thickness": 5})
    assert "casing_thickness" in wrong["error"], wrong
    assert "nothing to change" in write_tools.call(cs, "edit_fill_type", {"type": "new-1"})["error"]
    assert (
        write_tools.call(cs, "split_slab", {"id": "2Wq7Hn0xK4vBc9Ls1Df3gT", "line": [[6, 0], [6, 5]]})["ref"] == "new-2"
    )
    assert ops_problem(write_tools.to_wheel(cs["ops"])) is None


def test_a_service_life_is_only_taken_off_when_null_is_said() -> None:
    """Catalogue 1.65.0: years left out is asked for, since null takes the life off."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    ids = ["2Wq7Hn0xK4vBc9Ls1Df3gT"]
    assert "years is required" in write_tools.call(cs, "set_service_life", {"ids": ids})["error"]
    assert write_tools.call(cs, "set_service_life", {"ids": ids, "years": 50}).get("ok")
    assert write_tools.call(cs, "set_service_life", {"ids": ids, "years": None}).get("ok")
    assert "error" in write_tools.call(cs, "set_service_life", {"ids": ids, "years": 0})
    assert [op["years"] for op in cs["ops"]] == [50, None] and ops_problem(write_tools.to_wheel(cs["ops"])) is None


def test_walls_follow_a_moved_wall_and_a_beam_lies_by_its_profiles_line() -> None:
    """Catalogue 1.67.0: follow and shape.line go with the copy's fields; follow alone changes nothing."""
    cs: dict[str, Any] = {"ops": [], "refs": 0}
    wall = "2Wq7Hn0xK4vBc9Ls1Df3gT"
    moved = write_tools.call(cs, "transform_elements", {"ids": [wall], "dx": 1, "dy": 0, "dz": 0, "follow": True})
    assert moved["description"].endswith("follow: true")
    assert write_tools.call(cs, "edit_element", {"id": wall, "end": [8, 0], "follow": True}).get("ok")
    assert "nothing to change" in write_tools.call(cs, "edit_element", {"id": wall, "follow": True})["error"]
    line = write_tools.call(cs, "edit_element", {"id": wall, "shape": {"line": "top"}})
    assert line["description"] == f"Change {wall}: shape: {{line: top}}"
    assert "error" in write_tools.call(cs, "edit_element", {"id": wall, "shape": {"line": "left"}})
    assert [op.get("follow") for op in cs["ops"]] == [True, True, None]
    assert ops_problem(write_tools.to_wheel(cs["ops"])) is None
