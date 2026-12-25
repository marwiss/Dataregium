# This file was generated with the assistance of an AI coding tool.
"""The findings of a check gathered for a page (documents/findings.py)."""

from typing import Any

from dataregium.documents.findings import EXAMPLES, grouped


def _issue(**fields: Any) -> dict[str, Any]:
    return {"kind": "schema", "severity": "error", "message": "Attribute not optional", **fields}


def test_faults_of_one_kind_are_one_line_errors_and_the_most_common_first() -> None:
    issues = [
        _issue(kind="gherkin", rule="GRP001", severity="warning", message="a"),
        *[_issue(attribute="IfcWall.GlobalId", step_id=number) for number in range(EXAMPLES + 5)],
        _issue(attribute="IfcWall.OwnerHistory"),
        _issue(kind="global_rule", rule="IfcSingleProjectInstance", message="b"),
        _issue(kind="global_rule", message="from before the rules were named"),
        _issue(kind="something_new", message="c"),
    ]
    found = grouped(issues)
    first = found[0]
    assert (first["text"], first["attribute"], first["count"]) == ("missing", "IfcWall.GlobalId", EXAMPLES + 5)
    assert len(first["examples"]) == EXAMPLES and first["examples"][0]["step_id"] == 0
    assert found[-1]["severity"] == "warning" and found[-1]["rule"] == "GRP001"
    assert sorted(entry["text"] for entry in found) == ["gherkin", "global_rule", "missing", "missing", "schema"]
    assert sum(entry["count"] for entry in found) == len(issues), "every issue is counted"
    assert grouped([]) == []
