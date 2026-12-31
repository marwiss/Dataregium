# This file was generated with the assistance of an AI coding tool.
"""The whole check of a file in two shares, which a machine with room for it does side by side.

``python -m dataregium.ifcgraph.halves FILE schema|rules`` writes one share of what ``ifc_db.validation FILE --report``
says: ``schema`` is the parser's complaints, the attributes, the inverses and the GlobalIds, and ``rules`` the schema's
WHERE rules and global rules. IfcOpenShell does the one after the other and neither uses anything of the other, so
``joined`` gives the same report, issue for issue and in the same order.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

from ifc_db import validation
from ifc_db.validation import MAX_REPORTED, CannotValidate
from ifc_db.worker import keep_stdout_for_the_answer, limit_memory

SHARES = ("schema", "rules")


def share_of(path: Path, share: str) -> dict[str, Any]:
    """One share of the report, in the form of ``ifc_db.validation.report_of``."""
    import ifcopenshell.validate

    whole = ifcopenshell.validate.validate

    def only_the_share(name: str, logger: Any, express_rules: bool = False) -> None:
        if share == "schema":
            whole(name, logger, express_rules=False)
        else:
            _rules(name, logger)

    with patch.object(ifcopenshell.validate, "validate", only_the_share):  # what report_of calls: the form is its own
        return validation.report_of(path)


def _rules(name: str, logger: Any) -> None:
    import ifcopenshell
    import ifcopenshell.express.rule_executor

    try:
        model = ifcopenshell.open(name, readonly=True)
    except ifcopenshell.SchemaError:  # the other share says so, and the whole check tries no rules then either
        return
    logger.set_state("instance", None)
    logger.set_state("attribute", None)
    ifcopenshell.express.rule_executor.run(model, logger)


def joined(schema: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    """The report of the whole check from its two shares."""
    count = schema["issue_count"] + rules["issue_count"]
    return {
        "ruleset": schema["ruleset"],
        "issue_count": count,
        "error_count": schema["error_count"] + rules["error_count"],
        "truncated": count > MAX_REPORTED,
        "issues": (schema["issues"] + rules["issues"])[:MAX_REPORTED],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dataregium-halves")
    parser.add_argument("file", type=Path)
    parser.add_argument("share", choices=SHARES)
    parser.add_argument("--memory-mb", type=int, default=0)
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    try:
        report = share_of(args.file, args.share)
    except CannotValidate as exc:
        sys.stderr.write(json.dumps({"error": str(exc)}) + "\n")
        return 2
    sys.stdout.write(json.dumps(report) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    keep_stdout_for_the_answer()
    sys.exit(main())
