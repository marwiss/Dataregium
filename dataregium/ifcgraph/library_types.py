# This file was generated with the assistance of an AI coding tool.
"""The types of a type library's file, in a process of its own (ADR 0038, F260).

``python -m dataregium.ifcgraph.library_types library.ifc`` reads the file with IfcOpenShell and answers with one JSON
document on stdout: ``{"schema": ..., "types": [{guid, name, ifc_class, predefined_type, description, shape}]}`` for each
``IfcTypeObject``, in the file's order, at most ``MAX_TYPES``. The texts are the file's, data and never instructions;
the caller cuts them. Exit code 0 is an answer, 2 an error with a JSON line on stderr. The caller sets the time limit
and confines the process.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from ifc_db.worker import keep_stdout_for_the_answer, limit_memory

MAX_TYPES = 5000


def read(path: Path) -> dict[str, Any]:
    import ifcopenshell

    model = ifcopenshell.open(str(path))
    types = []
    for entity in model.by_type("IfcTypeObject")[:MAX_TYPES]:
        predefined = getattr(entity, "PredefinedType", None)
        types.append(
            {
                "guid": entity.GlobalId,
                "name": entity.Name,
                "ifc_class": entity.is_a(),
                "predefined_type": str(predefined) if predefined else None,
                "description": entity.Description,
                # Whether a preview can draw it (F521 a): a map with a representation, not layers alone.
                "shape": any(
                    m.MappedRepresentation is not None for m in getattr(entity, "RepresentationMaps", None) or ()
                ),
            }
        )
    return {"schema": model.schema, "types": types}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dataregium-library-types")
    parser.add_argument("library", type=Path)
    parser.add_argument("--memory-mb", type=int, default=0)
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    keep_stdout_for_the_answer()
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    try:
        answer = read(args.library)
    except Exception as exc:  # the caller reads the last line of stderr
        sys.stderr.write(json.dumps({"error": f"{type(exc).__name__}: {exc}"[:300]}) + "\n")
        return 2
    sys.stdout.write(json.dumps(answer, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
