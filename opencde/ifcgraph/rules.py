# This file was generated with the assistance of an AI coding tool.
"""buildingSMART's rules on one file, as ``python -m ifc_db.gherkin``, but a rule that never came to try the file is said
not to have run: the rules leave the same empty report of a file they could not open as of one without a fault."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from ifc_db import gherkin
from ifc_db.worker import keep_stdout_for_the_answer

NOT_TRIED = "the rule stopped before it tried the file"
_read = gherkin.outcomes_of


def outcomes_of(report: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The outcomes and what the rules raised, and among the latter each rule that failed without saying anything.
    :class:`~ifc_db.gherkin.CannotRun` when no rule tried the file."""
    outcomes, caught = _read(report)
    said = {entry["rule"] for entry in (*outcomes, *caught)}
    states: dict[str, set[str]] = {}
    for feature in json.loads(report.read_text(encoding="utf-8")):
        rule = str(feature.get("name", "")).split(" ", 1)[0]
        states.setdefault(rule, set()).add(str(feature.get("status")))
    silent = sorted(rule for rule, found in states.items() if "failed" in found and rule not in said)
    if not any("passed" in found for found in states.values()) and not said:
        raise gherkin.CannotRun("no rule could try the file")
    return outcomes, [*caught, *({"rule": rule, "error_type": NOT_TRIED} for rule in silent)]


def main(argv: list[str] | None = None) -> int:
    gherkin.outcomes_of = outcomes_of  # ty: ignore[invalid-assignment]
    return gherkin.main(argv)


if __name__ == "__main__":
    keep_stdout_for_the_answer()
    sys.exit(main())
