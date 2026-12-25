# This file was generated with the assistance of an AI coding tool.
"""Whether two bodies that share faces go into each other, which IfcClash's intersection does not find, and whether
two that do are the same part twice (``twins``).

IfcClash looks for edges of one body that pierce faces of the other. Two walls in the same place, or two of the same
height and length that overlap by half their thickness, have none that do: every edge lies in a face of the other. For
such a pair the space between the planes of both bodies is split into cells along the directions of their faces, and
the middle of a cell that is inside both is a place where they overlap. The depth there is the shortest way through
the overlap along one of the directions.
"""

from __future__ import annotations

from typing import Any

import numpy as np

MOST_CELLS = 10  # along each direction, the widest ones
MOST_INSIDE = 128  # points whose depth is measured
AT_ONCE = 200_000  # points times triangles in one computation
SAME = 0.9  # the share two bodies have in common to be the same part twice
ALONG, FEWEST_POINTS, MOST_TRIANGLES = 12, 50, 5000  # the points it is counted in, and when it is not


def triangles(settings: Any, element: Any) -> Any:
    """An element's body as an array of triangles in metres, (n, 3, 3), or None for one without a body."""
    import ifcopenshell.geom

    try:
        shape: Any = ifcopenshell.geom.create_shape(settings, element)
    except RuntimeError:
        return None
    points = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
    faces = np.array(shape.geometry.faces, dtype=int).reshape(-1, 3)
    return points[faces] if len(faces) else None


def _frame(body: Any) -> Any:
    """Three directions at right angles: the normal of the body's largest face, one of a face across it, and theirs."""
    normals = np.cross(body[:, 1] - body[:, 0], body[:, 2] - body[:, 0])
    areas = np.linalg.norm(normals, axis=1)
    kept = areas > areas.max() * 1e-9
    normals, areas = normals[kept] / areas[kept, None], areas[kept]
    first = normals[np.argmax(areas)]
    across = np.abs(normals @ first) < 0.01
    second = normals[across][np.argmax(areas[across])] if across.any() else np.eye(3)[np.argmin(np.abs(first))]
    second = second - (second @ first) * first
    second /= np.linalg.norm(second)
    return np.array([first, second, np.cross(first, second)])


def _middles(a: Any, b: Any, tolerance: float) -> Any:
    """The middles of the widest cells between the corners of both bodies along one direction."""
    low, high = max(a.min(), b.min()), min(a.max(), b.max())
    if high - low <= tolerance:
        return None
    values = np.unique(np.concatenate([a, b, [low, high]]).round(6))
    values = values[(values >= low - 1e-6) & (values <= high + 1e-6)]
    gaps = np.diff(values)
    widest = np.sort(np.argsort(-gaps, kind="stable")[:MOST_CELLS])
    return values[widest] + gaps[widest] / 2


def _inside(points: Any, body: Any) -> Any:
    """Which points are inside a closed body, by the solid angle its triangles are seen under."""
    found = []
    step = max(1, AT_ONCE // len(body))
    for start in range(0, len(points), step):
        seen = body[None] - points[start : start + step, None, None]
        lengths = np.linalg.norm(seen, axis=3)
        p, q, r = seen[:, :, 0], seen[:, :, 1], seen[:, :, 2]
        volume = np.einsum("ijk,ijk->ij", p, np.cross(q, r))
        across = (
            lengths.prod(axis=2)
            + np.einsum("ijk,ijk->ij", p, q) * lengths[:, :, 2]
            + np.einsum("ijk,ijk->ij", q, r) * lengths[:, :, 0]
            + np.einsum("ijk,ijk->ij", r, p) * lengths[:, :, 1]
        )
        found.append(np.abs(np.arctan2(volume, across).sum(axis=1)) > np.pi)  # half of a whole turn, 2 pi
    return np.concatenate(found)


def _through(point: Any, direction: Any, bodies: Any) -> float:
    """How long the way through both bodies is from face to face, along a direction through a point inside both."""
    origin, one, two = bodies[:, 0], bodies[:, 1] - bodies[:, 0], bodies[:, 2] - bodies[:, 0]
    side = np.cross(direction, two)
    scale = np.einsum("ij,ij->i", one, side)
    size = np.linalg.norm(one, axis=1) * np.linalg.norm(two, axis=1)
    met = np.abs(scale) > size * 1e-9
    origin, one, two, side, scale = origin[met], one[met], two[met], side[met], scale[met]
    away = point - origin
    u = np.einsum("ij,ij->i", away, side) / scale
    turned = np.cross(away, one)
    v = turned @ direction / scale
    far = np.einsum("ij,ij->i", two, turned) / scale
    far = far[(u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)]
    ahead, behind = far[far > 0], far[far < 0]
    return float(ahead.min() - behind.max()) if len(ahead) and len(behind) else 0.0


def _closed(body: Any) -> bool:
    """Whether the triangles enclose a space: their area vectors then add up to nothing."""
    areas = np.cross(body[:, 1] - body[:, 0], body[:, 2] - body[:, 0])
    return bool(np.linalg.norm(areas.sum(axis=0)) <= 1e-6 * np.linalg.norm(areas, axis=1).sum())


def _volume(body: Any) -> float:
    """The space a closed body encloses."""
    corners = body - body[0, 0]
    return abs(float(np.einsum("ij,ij->i", corners[:, 0], np.cross(corners[:, 1], corners[:, 2])).sum())) / 6


def twins(a: Any, b: Any) -> bool:
    """Whether two bodies are likely the same part twice, by Dataspatium's rule (SA-353): the box they share is at
    least ``SAME`` of the larger one's box, and so is the space they share of the larger one's space, which tells two
    diagonal braces in one box apart. The space is counted in points; for a body that is open, too fine to count or too
    thin to hold them, the boxes decide."""
    low, high = zip(*((body.min(axis=(0, 1)), body.max(axis=(0, 1))) for body in (a, b)), strict=True)
    shared = np.minimum(*high) - np.maximum(*low)
    larger = max(float(np.prod(top - bottom)) for bottom, top in zip(low, high, strict=True))
    if (shared <= 0).any() or np.prod(shared) < SAME * larger:
        return False
    if max(len(a), len(b)) > MOST_TRIANGLES or not (_closed(a) and _closed(b)):
        return True
    for one, other in ((a, b), (b, a)):  # points in the box of one, along its own faces, which it fills well
        frame = _frame(one)
        steps = (np.arange(ALONG) + 0.5) / ALONG
        along = [(one @ axis).ravel() for axis in frame]
        cells = [values.min() + steps * (values.max() - values.min()) for values in along]
        points = np.stack(np.meshgrid(*cells, indexing="ij"), axis=-1).reshape(-1, 3) @ frame
        inside = points[_inside(points, one)]
        if len(inside) >= FEWEST_POINTS:
            share = _inside(inside, other).mean() * _volume(one)
            return bool(share >= SAME * max(_volume(a), _volume(b)))
    return True


def overlap(a: Any, b: Any, tolerance: float) -> tuple[float, list[float]] | None:
    """How deep two bodies, as :func:`triangles` gives them, go into each other and where, or None when they are not
    found to do so deeper than ``tolerance``."""
    if (
        min(np.minimum(a.max(axis=(0, 1)), b.max(axis=(0, 1))) - np.maximum(a.min(axis=(0, 1)), b.min(axis=(0, 1))))
        <= 0
    ):
        return None
    both = np.concatenate([a, b])
    for body in (a, b):
        frame = _frame(body)
        cells = [_middles((a @ axis).ravel(), (b @ axis).ravel(), tolerance) for axis in frame]
        if any(cell is None for cell in cells):
            return None  # a plane between them
        points = np.stack(np.meshgrid(*cells, indexing="ij"), axis=-1).reshape(-1, 3) @ frame
        points = points[_inside(points, a)]
        points = points[_inside(points, b)] if len(points) else points
        points = points[:: max(1, -(-len(points) // MOST_INSIDE))]
        depths = [min(_through(point, axis, both) for axis in frame) for point in points]
        if depths and max(depths) > tolerance:
            deepest = int(np.argmax(depths))
            return depths[deepest], [float(value) for value in points[deepest]]
    return None
