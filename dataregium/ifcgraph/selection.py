# This file was generated with the assistance of an AI coding tool.
"""The objects an approved change set touched, in a process of its own, for the viewpoint that selects them (OB-32).

``python -m dataregium.ifcgraph.selection applied.ifc changes.json`` answers with one JSON document on stdout:
``{"guids": [...], "centre": [x, y, z], "extent": metres or null}``. Exit code 0 is an answer, 2 an error with a JSON
line on stderr. The caller sets the time limit and confines the process.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from ifc_db.worker import keep_stdout_for_the_answer, limit_memory

from dataregium.ifcgraph.parts import owning_objects

MAX_SELECTED = 1_000


def read(applied: Path, changes: list[dict[str, Any]]) -> tuple[list[str], list[float], float | None]:
    """The objects the changes touched, for the viewpoint: their GlobalIds, where they are (the middle of their
    placements, in metres) and how far they spread. A change named by GlobalId gives its object; one named by
    STEP id gives the nearest object that refers to the instance, a few steps back."""
    import ifcopenshell
    import ifcopenshell.util.placement
    import ifcopenshell.util.unit

    model = ifcopenshell.open(str(applied))
    guids: set[str] = set()
    for change in changes:
        if change.get("guid"):
            guids.add(str(change["guid"]))
        elif change.get("step_id") is not None:
            try:
                guids.update(owning_objects(model, model.by_id(int(change["step_id"]))))
            except RuntimeError:
                continue
        if len(guids) >= MAX_SELECTED:
            break
    selected = sorted(guids)[:MAX_SELECTED]
    scale = float(ifcopenshell.util.unit.calculate_unit_scale(model))
    points: list[list[float]] = []
    for guid in selected:
        try:
            placement = getattr(model.by_guid(guid), "ObjectPlacement", None)
        except RuntimeError:
            continue
        if placement is not None and placement.is_a("IfcLocalPlacement"):
            matrix = ifcopenshell.util.placement.get_local_placement(placement)
            points.append([float(matrix[i][3]) * scale for i in range(3)])
    if not points:
        return selected, [0.0, 0.0, 0.0], None
    centre = [sum(point[i] for point in points) / len(points) for i in range(3)]
    extent = max((max(abs(point[i] - centre[i]) for point in points) for i in range(3)), default=0.0) * 2
    return selected, centre, extent or None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dataregium-selection")
    parser.add_argument("applied", type=Path)
    parser.add_argument("changes", type=Path)
    parser.add_argument("--memory-mb", type=int, default=0)
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    keep_stdout_for_the_answer()
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    try:
        guids, centre, extent = read(args.applied, json.loads(args.changes.read_text(encoding="utf-8")))
    except Exception as exc:  # the caller reads the last line of stderr
        sys.stderr.write(json.dumps({"error": f"{type(exc).__name__}: {exc}"[:300]}) + "\n")
        return 2
    sys.stdout.write(json.dumps({"guids": guids, "centre": centre, "extent": extent}) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
