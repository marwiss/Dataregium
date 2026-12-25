# This file was generated with the assistance of an AI coding tool.
"""A type's shape as binary glTF, in a process of its own (ADR 0038, Dataspatium's F521 a).

``python -m dataregium.ifcgraph.type_preview library.ifc --guid <GlobalId> --out preview.glb`` reads the file with
IfcOpenShell, draws the type's RepresentationMaps (the Body ones, or all when none is named so) and writes glTF 2.0 in
its binary form: Y up, metres, a primitive per material with the colour of its surface style. No text of the file goes
into it. It answers with one JSON line on stdout, ``{"shape": true, "triangles": n}``, or ``{"shape": false}`` for a
type without a shape. Exit code 0 is an answer, 2 an error with a JSON line on stderr. The caller sets the time limit
and confines the process.
"""

from __future__ import annotations

import argparse
import json
import logging
import struct
import sys
from pathlib import Path
from typing import Any

MAX_TRIANGLES = 500_000
#: The colour of a surface without a style: a light grey.
GREY = (0.8, 0.8, 0.8, 1.0)
FLOAT, UINT = 5126, 5125
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963


class TooLarge(ValueError):
    """More triangles than :data:`MAX_TRIANGLES`."""


def glb(primitives: list[tuple[list[float], list[int], tuple[float, float, float, float]]]) -> bytes:
    """Binary glTF of ``(positions, indices, rgba)`` primitives, the positions in IFC's axes (Z up), turned to glTF's
    (Y up)."""
    body = bytearray()
    views: list[dict[str, Any]] = []
    accessors: list[dict[str, Any]] = []
    materials: list[dict[str, Any]] = []
    parts: list[dict[str, Any]] = []
    for positions, indices, rgba in primitives:
        turned = [
            c for x, y, z in zip(positions[0::3], positions[1::3], positions[2::3], strict=True) for c in (x, z, -y)
        ]
        count = len(turned) // 3
        lows = [min(turned[axis::3]) for axis in range(3)]
        highs = [max(turned[axis::3]) for axis in range(3)]
        views.append({"buffer": 0, "byteOffset": len(body), "byteLength": 12 * count, "target": ARRAY_BUFFER})
        body += struct.pack(f"<{len(turned)}f", *turned)
        accessors.append(
            {
                "bufferView": len(views) - 1,
                "componentType": FLOAT,
                "count": count,
                "type": "VEC3",
                "min": lows,
                "max": highs,
            }
        )
        normals = _normals(turned, indices)
        views.append({"buffer": 0, "byteOffset": len(body), "byteLength": 12 * count, "target": ARRAY_BUFFER})
        body += struct.pack(f"<{len(normals)}f", *normals)
        accessors.append({"bufferView": len(views) - 1, "componentType": FLOAT, "count": count, "type": "VEC3"})
        views.append(
            {"buffer": 0, "byteOffset": len(body), "byteLength": 4 * len(indices), "target": ELEMENT_ARRAY_BUFFER}
        )
        body += struct.pack(f"<{len(indices)}I", *indices)
        accessors.append({"bufferView": len(views) - 1, "componentType": UINT, "count": len(indices), "type": "SCALAR"})
        material: dict[str, Any] = {
            "pbrMetallicRoughness": {"baseColorFactor": list(rgba), "metallicFactor": 0.0, "roughnessFactor": 0.9},
            "doubleSided": True,
        }
        if rgba[3] < 1.0:
            material["alphaMode"] = "BLEND"
        materials.append(material)
        parts.append(
            {
                "attributes": {"POSITION": len(accessors) - 3, "NORMAL": len(accessors) - 2},
                "indices": len(accessors) - 1,
                "material": len(materials) - 1,
            }
        )
    document = {
        "asset": {"version": "2.0", "generator": "Dataregium"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": parts}],
        "materials": materials,
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(body)}],
    }
    text = json.dumps(document, separators=(",", ":")).encode("utf-8")
    text += b" " * (-len(text) % 4)
    body += b"\x00" * (-len(body) % 4)
    total = 12 + 8 + len(text) + 8 + len(body)
    return (
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(text), b"JSON")
        + text
        + struct.pack("<I4s", len(body), b"BIN\x00")
        + bytes(body)
    )


def _normals(positions: list[float], indices: list[int]) -> list[float]:
    """A unit normal per corner, the face's: each triangle has corners of its own, so the shading is flat."""
    out = [0.0] * len(positions)
    for n in range(0, len(indices), 3):
        a, b, c = (indices[n + k] * 3 for k in range(3))
        u = [positions[b + k] - positions[a + k] for k in range(3)]
        v = [positions[c + k] - positions[a + k] for k in range(3)]
        cross = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        length = (cross[0] ** 2 + cross[1] ** 2 + cross[2] ** 2) ** 0.5 or 1.0
        for corner in (a, b, c):
            out[corner : corner + 3] = [component / length for component in cross]
    return out


def _colour(material: Any) -> tuple[float, float, float, float]:
    try:
        diffuse = material.diffuse
        alpha = 1.0 - float(material.transparency) if material.has_transparency() else 1.0
        return (float(diffuse.r()), float(diffuse.g()), float(diffuse.b()), max(0.0, min(1.0, alpha)))
    except Exception:  # a material without a colour is drawn grey
        return GREY


def primitives(model: Any, guid: str) -> list[tuple[list[float], list[int], tuple[float, float, float, float]]] | None:
    """The type's shape as primitives, or None for a type of the model without one; LookupError for no such type."""
    import ifcopenshell.geom

    try:
        entity = model.by_guid(guid)
    except RuntimeError:
        raise LookupError("no such type") from None
    if not entity.is_a("IfcTypeObject"):
        raise LookupError("no such type")
    maps = [m for m in getattr(entity, "RepresentationMaps", None) or () if m.MappedRepresentation is not None]
    body = [m for m in maps if m.MappedRepresentation.RepresentationIdentifier == "Body"] or maps
    settings = ifcopenshell.geom.settings()
    by_colour: dict[tuple[float, float, float, float], tuple[list[float], list[int]]] = {}
    triangles = 0
    for representation_map in body:
        shape: Any = ifcopenshell.geom.create_shape(settings, representation_map.MappedRepresentation)
        verts, faces = list(shape.verts), list(shape.faces)
        ids = list(shape.material_ids)
        colours = [_colour(material) for material in shape.materials] or [GREY]
        triangles += len(faces) // 3
        if triangles > MAX_TRIANGLES:
            raise TooLarge(f"more than {MAX_TRIANGLES} triangles")
        for n in range(len(faces) // 3):
            colour = colours[ids[n]] if n < len(ids) and 0 <= ids[n] < len(colours) else GREY
            positions, indices = by_colour.setdefault(colour, ([], []))
            for corner in faces[3 * n : 3 * n + 3]:
                indices.append(len(positions) // 3)
                positions.extend(verts[3 * corner : 3 * corner + 3])
    if not by_colour:
        return None
    return [(positions, indices, colour) for colour, (positions, indices) in by_colour.items()]


def main(argv: list[str] | None = None) -> int:
    from ifc_db.worker import keep_stdout_for_the_answer, limit_memory

    parser = argparse.ArgumentParser(prog="dataregium-type-preview")
    parser.add_argument("library", type=Path)
    parser.add_argument("--guid", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--memory-mb", type=int, default=0)
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    keep_stdout_for_the_answer()
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    try:
        import ifcopenshell

        found = primitives(ifcopenshell.open(str(args.library)), args.guid)
        if found is None:
            answer: dict[str, Any] = {"shape": False}
        else:
            args.out.write_bytes(glb(found))
            answer = {"shape": True, "triangles": sum(len(indices) // 3 for _, indices, _ in found)}
    except Exception as exc:  # the caller reads the last line of stderr
        sys.stderr.write(json.dumps({"error": f"{type(exc).__name__}: {exc}"[:300]}) + "\n")
        return 2
    sys.stdout.write(json.dumps(answer, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
