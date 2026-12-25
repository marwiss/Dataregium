# This file was generated with the assistance of an AI coding tool.
"""What the checks of a file found, gathered for a page: one line per kind of fault, with how many there are and in
plain words, and the validator's own words under it (F304 c). The report itself keeps every issue as it is."""

from __future__ import annotations

from typing import Any

EXAMPLES = 20  # the instances shown under a line; the report has them all

#: The validator's messages that have a plain sentence of their own (``docs.finding.<name>``).
KNOWN = {"Attribute not optional": "missing"}
#: The kinds that have one; any other is told as ``docs.finding.schema``.
KINDS = ("entity_rule", "simpletype_rule", "global_rule", "gherkin", "ids", "bsdd", "reachability", "geometry")


def grouped(issues: list[Any]) -> list[dict[str, Any]]:
    """One entry per fault, errors first and then the most common: ``text``, the key of its sentence, ``rule`` and
    ``attribute`` for it, ``severity``, ``count`` and the first ``examples``, which are the issues themselves."""
    groups: dict[tuple[Any, ...], dict[str, Any]] = {}
    for given in issues:
        issue = given if isinstance(given, dict) else given.model_dump()
        kind, rule, attribute = issue.get("kind"), issue.get("rule"), issue.get("attribute")
        known = KNOWN.get(str(issue.get("message") or "").split("\n", 1)[0].strip()) if kind == "schema" else None
        text = known or (kind if kind in KINDS else "schema")
        if not rule and text in ("entity_rule", "global_rule", "ids"):
            text = "schema"  # a report from before the rules were named
        severity = issue.get("severity") or "error"
        entry = groups.setdefault(
            (text, rule, attribute, severity),
            {"text": text, "rule": rule, "attribute": attribute, "severity": severity, "count": 0, "examples": []},
        )
        entry["count"] += 1
        if len(entry["examples"]) < EXAMPLES:
            entry["examples"].append(issue)
    return sorted(groups.values(), key=lambda entry: (entry["severity"] == "warning", -entry["count"]))
