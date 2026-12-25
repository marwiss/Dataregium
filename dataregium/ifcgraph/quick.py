# This file was generated with the assistance of an AI coding tool.
"""A quick word on what a change did to a model, before the whole check is done (F802 a), in a worker process.

``python -m dataregium.ifcgraph.quick BASE CHANGED`` writes what ifc-model-ops's ``check_changes`` says of the instances
the change wrote and those that refer to them: ``ok``, ``errors``, ``findings`` (at most ``MAX_FINDINGS``), ``checked`` of
``instances`` and, when nothing could be said, ``why``. What was wrong before the change is not a finding: the same
instances are then tried the other way round, and what both files break is left out. It never clears a change: the
whole check does, which also tries the rules of the file as a whole.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ifc_db.worker import keep_stdout_for_the_answer, limit_memory

MAX_FINDINGS = 50
_ALL = 10**9


def _key(finding: dict[str, Any]) -> tuple[Any, ...]:
    """What makes a finding the same in both files: the rule, or the last line of what the check says. The lines
    before quote the row, which the change may have written anew."""
    rows = [row for row in str(finding["message"]).splitlines() if row.strip()] or [""]
    rule = next((row for row in rows if row.startswith("Rule ")), rows[-1])
    return finding["check"], finding["id"], finding["attribute"], rule


def quick(base: Path, changed: Path) -> dict[str, Any]:
    from ifc_model_ops import check_changes

    said = check_changes(base, changed, limit=_ALL)
    findings = said["findings"]
    if findings:
        before = {_key(one) for one in check_changes(changed, base, limit=_ALL)["findings"]}
        findings = [one for one in findings if _key(one) not in before]
    errors = sum(one["level"] == "error" for one in findings)
    ok = said["ok"]
    if ok is False and not errors:
        ok = None if said["untried"]["unread"] else True
    return {
        "ok": ok,
        "errors": errors,
        "findings": [{**one, "message": str(one["message"])[:1000]} for one in findings[:MAX_FINDINGS]],
        "checked": said["checked"],
        "instances": said["instances"],
        "why": said["why"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dataregium-quick")
    parser.add_argument("base", type=Path)
    parser.add_argument("changed", type=Path)
    parser.add_argument("--memory-mb", type=int, default=0)
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    try:
        answer = quick(args.base, args.changed)
    except Exception as exc:  # the caller reads the last line of stderr
        sys.stderr.write(json.dumps({"error": f"{type(exc).__name__}: {exc}"[:300]}) + "\n")
        return 2
    sys.stdout.write(json.dumps(answer, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    keep_stdout_for_the_answer()
    sys.exit(main())
