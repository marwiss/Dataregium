# This file was generated with the assistance of an AI coding tool.
"""The difference between two IFC files, element by element, in a process of its own (ADR 0021).

``python -m dataregium.ifcgraph.diff A.ifc B.ifc`` writes what ifc-model-ops's ``compare_versions`` answers as one JSON
document to stdout: the elements only B has (``added``), only A has (``removed``) and those in both whose attributes
differ (``changed``), each named by GlobalId, class, name and storey, and for a changed one the paths that differ with
the old and the new value: a direct attribute by its name, a property as ``Pset.Property``, the placement as
``ObjectPlacement`` (the 4 by 4 matrix), the shape as ``Representation`` (a fingerprint), the storey as ``Container``
and the type as ``Type``. Nothing else reaches stdout. Exit code 0 is an answer, 2 an error with a JSON line on stderr.

When every GlobalId in both files has the same STEP id in both (``by: "step"``, never with ``--by-guid``), each
instance added, removed or changed is brought to the nearest objects that reach it, in ``step_ids`` for b's file and
``step_ids_removed`` for a's; one no object reaches is in ``unplaced``, and one that more than 100 reach in ``shared``.
Otherwise one file is a re-export (``by: "guid"``), and the answer has no STEP ids. The rows of the files are compared
first, and only the elements the changed rows can say something of are read, unless they are a large part of the model.

``unit_scale`` says how many metres each file's unit of length is, ``moved`` on a changed element how it went in metres
and degrees, ``host`` on an opening, a door or a window the element it is in, and ``replaced`` which removed parts were
added again under another GlobalId (ifc-model-ops 1.133.0).

A file that refers to an instance it lacks (``dangling``, F287 a: a version from before the server refused them) is
compared all the same: each such reference is in ``dangling`` with its ``side`` (``a`` or ``b``), at most 1000.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import sys
import tempfile
from pathlib import Path
from typing import Any

from ifc_db.worker import keep_stdout_for_the_answer, limit_memory

MAX_ENTRIES = 10_000


def _finite(value: Any) -> Any:
    """``value`` as JSON holds it: an axis of no length gives a placement of no numbers, which are null."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    return [_finite(item) for item in value] if isinstance(value, (list, tuple)) else value


def compare(a: Path, b: Path, *, max_entries: int = MAX_ENTRIES, by_guid: bool = False) -> dict[str, Any]:
    from ifc_model_ops import compare_versions

    report = compare_versions(a, b, by_guid=by_guid, entries=max_entries)
    logging.getLogger(__name__).info("read %s (%s)", report.pop("read"), report.pop("why"))
    return _finite(report)


def first(b: Path, *, max_entries: int = MAX_ENTRIES) -> dict[str, Any]:
    """A document's first version, whose every element is ``added``: compared with a file of its schema that is empty."""
    import ifcopenshell

    with tempfile.TemporaryDirectory(prefix="ifcdiff-") as folder:
        empty = Path(folder) / "empty.ifc"
        ifcopenshell.file(schema_version=ifcopenshell.open(str(b)).schema_version).write(str(empty))
        return compare(empty, b, max_entries=max_entries, by_guid=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dataregium-diff")
    parser.add_argument("a", type=Path, help="the version before, or - for a document's first version")
    parser.add_argument("b", type=Path)
    parser.add_argument("--max-entries", type=int, default=MAX_ENTRIES)
    parser.add_argument("--by-guid", action="store_true", help="compare by GlobalId alone, as two documents are")
    parser.add_argument("--memory-mb", type=int, default=0)
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    keep_stdout_for_the_answer()
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    try:
        if str(args.a) == "-":
            report = first(args.b, max_entries=args.max_entries)
        else:
            report = compare(args.a, args.b, max_entries=args.max_entries, by_guid=args.by_guid)
    except Exception as exc:  # the caller reads the last line of stderr
        sys.stderr.write(json.dumps({"error": f"{type(exc).__name__}: {exc}"[:300]}) + "\n")
        return 2
    sys.stdout.write(json.dumps(report, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
