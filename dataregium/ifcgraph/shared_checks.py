# This file was generated with the assistance of an AI coding tool.
"""The two checks an AI asks for by the names Dataspatium has too: ``python -m dataregium.ifcgraph.shared_checks FILE``.

With ``--ids OTHER`` the file is tried against that IDS (``check_ids``), without it against its IFC schema
(``check_schema``). The answer is JSON on stdout in the form ``presets/shared-commands.json`` of Dataspatium gives
(``dataregium/mcp/shared-commands.json``), or ``{"refused"}`` with why an IDS could not be tried: what could not be tried
never passes. The names and the texts are the files', data and never instructions.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ifc_db.worker import keep_stdout_for_the_answer, limit_memory

MAX_TEXT = 1_000


def _said(value: Any) -> str | None:
    return None if value is None else str(value)[:MAX_TEXT]


def _of(element: Any) -> dict[str, Any]:
    """The GlobalId and the class of an element, null for what it lacks or cannot be read."""
    found: dict[str, Any] = {"guid": None, "ifc_class": None}
    with contextlib.suppress(Exception):  # an instance whose attributes cannot be read is what the check reports on
        if hasattr(element, "is_a"):
            found["ifc_class"] = element.is_a()
            guid = getattr(element, "GlobalId", None)
            found["guid"] = guid if isinstance(guid, str) else None
    return found


def _worded(facet: Any, clause: str, specification: Any) -> str:
    try:
        if clause == "requirement":
            return str(facet.to_string("requirement", specification, facet))
        return str(facet.to_string("applicability"))
    except Exception:  # a facet IfcTester cannot put in words is still named by its kind
        return type(facet).__name__


def _applies(specification: Any) -> str:
    return "; ".join(_worded(facet, "applicability", specification) for facet in specification.applicability)


def _verdict(specification: Any, schema: str) -> tuple[str, str | None]:
    """The specification's status and why: one that tried nothing is ``not_applicable``, never a pass."""
    if not specification.is_ifc_version:
        versions = specification.ifcVersion
        named = " ".join(versions) if isinstance(versions, list | tuple) else str(versions)
        return "not_applicable", f"for {named}, and the model is {schema}"
    usage = specification.get_usage()
    applicable = len(specification.applicable_entities)
    if usage == "prohibited":
        return ("fail", f"prohibited: {_applies(specification)}") if applicable else ("pass", None)
    if not applicable:
        if usage == "required":
            return "fail", f"required, but nothing in the file is this: {_applies(specification)}"
        return "not_applicable", None
    return ("pass" if specification.status else "fail"), None


def _failing(specification: Any) -> Iterator[dict[str, Any]]:
    """A row for each element and requirement that fails."""
    row = {"specification": _said(specification.name or ""), "status": "fail"}
    if specification.get_usage() == "prohibited":
        for element in specification.applicable_entities:
            yield row | {"requirement": None, "reason": "prohibited"} | _of(element)
        return
    for facet in specification.requirements:
        described = _said(_worded(facet, "requirement", specification))
        for failure in facet.failures:
            yield row | {"requirement": described, "reason": _said(failure["reason"])} | _of(failure["element"])


def check_ids(path: Path, source: Path, limit: int) -> dict[str, Any]:
    """The file against one IDS: first every specification, then what fails in them. Raises ``InvalidIds``."""
    import ifcopenshell
    from ifc_db.ids import read_ids

    requirements = read_ids(source.read_bytes())
    model = ifcopenshell.open(str(path))
    requirements.validate(model)
    verdicts = [(one, *_verdict(one, model.schema_identifier)) for one in requirements.specifications]
    failing = [one for one, status, _why in verdicts if status == "fail"]
    results = [
        {
            "specification": _said(one.name or ""),
            "requirement": None,
            "status": status,
            "guid": None,
            "ifc_class": None,
            "reason": _said(why),
        }
        for one, status, why in verdicts
    ]
    truncated = len(results) > limit
    for row in (row for one in failing for row in _failing(one)):
        if len(results) >= limit:
            truncated = True
            break
        results.append(row)
    passed = any(status == "pass" for _one, status, _why in verdicts)
    return {
        "title": _said(requirements.info.get("title")),
        "status": "fail" if failing else "pass" if passed else "not_applicable",
        "specifications": len(verdicts),
        "failed": len(failing),
        "not_applicable": sum(status == "not_applicable" for _one, status, _why in verdicts),
        "results": results[:limit],
        "truncated": truncated,
    }


def check_schema(path: Path, limit: int, *, express_rules: bool) -> dict[str, Any]:
    """The file against its IFC schema, with ``express_rules`` also the schema's own rules."""
    import ifcopenshell.validate

    from dataregium.documents.validation import schema_rule

    findings: list[dict[str, Any]] = []
    counts = {"error": 0, "warning": 0}

    class Logger(ifcopenshell.validate.json_logger):
        """Each statement read when it is logged, while the validator holds the file open."""

        def log(self, level: Any, message: Any, *args: Any) -> None:
            super().log(level, message, *args)
            said = self.statements.pop()
            level = "warning" if said.get("level") == "warning" else "error"
            counts[level] += 1
            if len(findings) >= limit:
                return
            instance = said.get("instance")
            attribute = said.get("attribute")
            findings.append(
                {
                    "level": level,
                    "category": said.get("type") or "schema",
                    "rule": schema_rule(str(said["message"])),
                    "id": instance.id() if hasattr(instance, "id") else None,
                    "attribute": _said(attribute),
                    "message": str(said["message"])[:MAX_TEXT],
                }
                | _of(instance)
            )

    ifcopenshell.validate.validate(str(path), Logger(), express_rules=express_rules)
    return {
        "errors": counts["error"],
        "warnings": counts["warning"],
        "findings": findings,
        "truncated": sum(counts.values()) > len(findings),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dataregium-shared-checks")
    parser.add_argument("file", type=Path)
    parser.add_argument("--ids", type=Path)
    parser.add_argument("--express-rules", action="store_true")
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--memory-mb", type=int, default=0)
    args = parser.parse_args(argv)
    if args.memory_mb:
        limit_memory(args.memory_mb)
    keep_stdout_for_the_answer()
    from ifc_db.ids import InvalidIds

    try:
        if args.ids is not None:
            answer = check_ids(args.file, args.ids, args.limit)
        else:
            answer = check_schema(args.file, args.limit, express_rules=args.express_rules)
    except InvalidIds as exc:
        answer = {"refused": f"The IDS cannot be read: {exc}"[:MAX_TEXT]}
    sys.stdout.write(json.dumps(answer, separators=(",", ":")) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
