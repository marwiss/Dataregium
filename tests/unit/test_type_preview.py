# This file was generated with the assistance of an AI coding tool.
"""A type's shape as binary glTF (Dataspatium's F521 a): the container's form, the turn to Y up, the colours of the
surface styles, and what has no shape."""

from __future__ import annotations

import json
import struct
from typing import Any

import pytest

from dataregium.ifcgraph.type_preview import GREY, glb, primitives


def _read(data: bytes) -> tuple[dict[str, Any], bytes]:
    magic, version, total = struct.unpack_from("<4sII", data)
    assert (magic, version, total) == (b"glTF", 2, len(data))
    text_length, kind = struct.unpack_from("<I4s", data, 12)
    assert kind == b"JSON" and text_length % 4 == 0
    document = json.loads(data[20 : 20 + text_length])
    body_length, body_kind = struct.unpack_from("<I4s", data, 20 + text_length)
    assert body_kind == b"BIN\x00" and body_length % 4 == 0
    body = data[28 + text_length : 28 + text_length + body_length]
    assert document["buffers"] == [{"byteLength": len(body)}]
    return document, body


def test_a_triangle_is_turned_to_y_up_with_its_normal_and_colour() -> None:
    document, body = _read(glb([([0, 0, 0, 1, 0, 0, 0, 1, 0], [0, 1, 2], (1.0, 0.0, 0.0, 0.5))]))
    (primitive,) = document["meshes"][0]["primitives"]
    positions = document["accessors"][primitive["attributes"]["POSITION"]]
    view = document["bufferViews"][positions["bufferView"]]
    assert struct.unpack_from("<9f", body, view["byteOffset"]) == (0, 0, 0, 1, 0, 0, 0, 0, -1), "IFC's y is glTF's -z"
    assert (positions["min"], positions["max"]) == ([0, 0, -1], [1, 0, 0])
    normals = document["bufferViews"][document["accessors"][primitive["attributes"]["NORMAL"]]["bufferView"]]
    assert struct.unpack_from("<3f", body, normals["byteOffset"]) == (0, 1, 0), "a floor faces up"
    indices = document["accessors"][primitive["indices"]]
    assert (indices["count"], indices["componentType"]) == (3, 5125)
    material = document["materials"][primitive["material"]]
    assert material["pbrMetallicRoughness"]["baseColorFactor"] == [1.0, 0.0, 0.0, 0.5]
    assert material["alphaMode"] == "BLEND" and document["asset"]["version"] == "2.0"


def test_a_types_maps_are_drawn_by_colour_and_a_type_without_one_has_no_shape() -> None:
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    import ifcopenshell.api.context
    import ifcopenshell.api.geometry
    import ifcopenshell.api.root
    import ifcopenshell.api.style

    from tests.unit.test_ifc_ops import new_model

    model = new_model()
    body = ifcopenshell.api.context.add_context(
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=model.by_type("IfcGeometricRepresentationContext")[0],
    )
    table = ifcopenshell.api.root.create_entity(model, ifc_class="IfcFurnitureType", name="Bord")
    shape = ifcopenshell.api.geometry.add_wall_representation(
        model, context=body, length=1.2, height=0.75, thickness=0.8
    )
    style = ifcopenshell.api.style.add_style(model, name="Röd")
    ifcopenshell.api.style.add_surface_style(
        model,
        style=style,
        ifc_class="IfcSurfaceStyleShading",
        attributes={"SurfaceColour": {"Name": None, "Red": 1.0, "Green": 0.0, "Blue": 0.0}, "Transparency": 0.25},
    )
    ifcopenshell.api.style.assign_representation_styles(model, shape_representation=shape, styles=[style])
    ifcopenshell.api.geometry.assign_representation(model, product=table, representation=shape)
    bare = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWallType", name="Skikt")

    (drawn,) = primitives(model, table.GlobalId) or []
    positions, indices, colour = drawn
    assert len(indices) == 36 and len(positions) == 3 * 36 and colour == (1.0, 0.0, 0.0, 0.75)
    assert max(positions[2::3]) == pytest.approx(0.75), "metres, Z up before the turn"
    assert primitives(model, bare.GlobalId) is None, "layers alone are drawn by the client"
    with pytest.raises(LookupError):
        primitives(model, model.by_type("IfcProject")[0].GlobalId)
    with pytest.raises(LookupError):
        primitives(model, "0" * 22)
    assert GREY[3] == 1.0
