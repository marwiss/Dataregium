# This file was generated with the assistance of an AI coding tool.
"""The quantities and room boundaries that do not follow the forms after a merge, in a worker process.

``python -m dataregium.ifcgraph.stale BEFORE MERGED`` writes what ifc-model-ops's ``stale_values`` says of a merged file
beside the version before it: ``count``, the GlobalIds of at most ``MAX_ELEMENTS`` ``elements``, and ``untried_count``, the
elements with something that could not be compared. ``count`` is null when nothing could be said, and ``untried`` says why
in the core's word, or ``limits`` when the memory did not suffice.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ifc_db.worker import keep_stdout_for_the_answer, limit_memory

MAX_ELEMENTS = 50
LIMITS = "limits"
_VALUES = 5000  # the values read to find that many elements, which have several each


def untold(why: str) -> dict[str, Any]:
    return {"count": None, "elements": [], "untried": why, "untried_count": 0}


def stale(before: Path, merged: Path) -> dict[str, Any]:
    from ifc_model_ops import stale_values

    said = stale_values(before, merged, limit=_VALUES)
    if said["ok"] is None:
        return untold(str(said["why"])) | {"untried_count": said["untried"]}
    elements = list(dict.fromkeys(str(one["global_id"]) for one in said["stale"]))[:MAX_ELEMENTS]
    return {"count": said["count"], "elements": elements, "untried": None, "untried_count": said["untried"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dataregium-stale")
    parser.add_argument("before", type=Path)
    parser.add_argument("merged", type=Path)
    parser.add_argument("--memory-mb", type=int, default=0)
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    try:
        answer = stale(args.before, args.merged)
    except MemoryError:
        answer = untold(LIMITS)
    except Exception as exc:  # the caller reads the last line of stderr
        sys.stderr.write(json.dumps({"error": f"{type(exc).__name__}: {exc}"[:300]}) + "\n")
        return 2
    sys.stdout.write(json.dumps(answer, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    keep_stdout_for_the_answer()
    sys.exit(main())
