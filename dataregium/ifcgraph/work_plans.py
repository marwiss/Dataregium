# This file was generated with the assistance of an AI coding tool.
"""The control plans an IFC version holds (F266 d, F268 a), in a process of its own.

``python -m dataregium.ifcgraph.work_plans model.ifc`` reads the file with IfcOpenShell and answers with one JSON line on
stdout, ``{"work_plans": [<GlobalId>, ...]}``: the GlobalIds of its IfcWorkPlan entities, at most :data:`MAX_PLANS`,
in the file's order. No other text of the file goes into the answer. Exit code 0 is an answer, 2 an error with a JSON
line on stderr. The caller sets the time limit and confines the process.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from pathlib import Path
from typing import Any

MAX_PLANS = 20
GLOBAL_ID = re.compile(r"^[0-9A-Za-z_$]{22}$")


def work_plans(model: Any) -> list[str]:
    """The GlobalIds of the model's work plans that have the form of one; none in IFC2X3 files without the class."""
    try:
        found = model.by_type("IfcWorkPlan")
    except RuntimeError:  # a schema without the class
        return []
    guids = [str(plan.GlobalId) for plan in found if GLOBAL_ID.match(str(plan.GlobalId or ""))]
    return list(dict.fromkeys(guids))[:MAX_PLANS]


def main(argv: list[str] | None = None) -> int:
    from ifc_db.worker import keep_stdout_for_the_answer, limit_memory

    parser = argparse.ArgumentParser(prog="dataregium-work-plans")
    parser.add_argument("model", type=Path)
    parser.add_argument("--memory-mb", type=int, default=0)
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    keep_stdout_for_the_answer()
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)
    try:
        import ifcopenshell

        answer = {"work_plans": work_plans(ifcopenshell.open(str(args.model)))}
    except Exception as exc:  # the caller reads the last line of stderr
        sys.stderr.write(json.dumps({"error": type(exc).__name__}) + "\n")
        return 2
    sys.stdout.write(json.dumps(answer, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
