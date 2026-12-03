# This file was generated with the assistance of an AI coding tool.
"""The information requirements' results and scope (step 10 d2), without a database."""

from __future__ import annotations

import json
from typing import Any

import pytest

from opencde.documents import requirements
from opencde.documents.requirements import Assessed, Judged, judge

AT = "2026-12-03T10:00:00.000Z"
IDS = "11111111-1111-4111-8111-111111111111"


def facts(*checks: dict[str, Any], state: str = "done", file_name: str = "a.ifc") -> dict[str, Any]:
    return {
        "version_index": 2,
        "file_name": file_name,
        "check_state": state,
        "checked_at": AT,
        "checks": json.dumps(checks),
    }


SCHEMA_CLEAN = {"name": "schema", "state": "done", "issue_count": 0}
SCHEMA_ISSUES = {"name": "schema", "state": "done", "issue_count": 3}


@pytest.mark.parametrize(
    ("kind", "given", "expected"),
    [
        ("step", facts(SCHEMA_ISSUES), Judged("passed", None, AT)),
        ("ifc_schema", facts(SCHEMA_CLEAN), Judged("passed", None, AT)),
        ("ifc_schema", facts(SCHEMA_ISSUES), Judged("failed", "3 issue(s) against the schema", AT)),
        ("ifc_schema", facts(SCHEMA_CLEAN, file_name="plan.gpkg"), Judged("not_applicable")),
        ("ifc_schema", facts(SCHEMA_CLEAN, file_name="A.IFCZIP"), Judged("passed", None, AT)),
        ("ifc_schema", facts(state="running"), Judged("not_checked")),
        ("step", facts(state="failed"), Judged("not_checked", "the file could not be checked", AT)),
        ("gherkin", facts(SCHEMA_CLEAN), Judged("not_checked", "the server runs no gherkin rules", AT)),
        (
            "gherkin",
            facts(SCHEMA_CLEAN, {"name": "gherkin", "state": "done", "issue_count": 4, "error_count": 0}),
            Judged("passed", None, AT),
        ),
        (
            "gherkin",
            facts(SCHEMA_CLEAN, {"name": "gherkin", "state": "done", "issue_count": 4, "error_count": 1}),
            Judged("failed", "1 error(s) against the rules", AT),
        ),
        (
            "gherkin",
            facts(SCHEMA_CLEAN, {"name": "gherkin", "state": "done", "issue_count": 2}),
            Judged("failed", "2 error(s) against the rules", AT),
        ),
        (
            "gherkin",
            facts(SCHEMA_CLEAN, {"name": "gherkin", "state": "done", "issue_count": 0, "rules_not_run": [{}]}),
            Judged("not_checked", "1 rule(s) could not run", AT),
        ),
    ],
)
def test_a_check_is_judged_from_the_latest_check_of_the_revisions_latest_version(
    kind: str, given: dict[str, Any], expected: Judged
) -> None:
    assert judge(kind, None, given, {}) == expected


def test_a_revision_without_a_version_is_not_checked() -> None:
    assert judge("step", None, None, {}).status == "not_checked"
    assert judge("step", None, {"version_index": None}, {}).status == "not_checked"


def ids_check(version_index: int, *specs: tuple[str, str]) -> dict[str, Any]:
    return {
        "name": "ids",
        "state": "done",
        "issue_count": 0,
        "documents": [{"document_id": IDS, "version_index": version_index}],
        "specifications": [{"document_id": IDS, "name": name, "status": status} for name, status in specs],
    }


def test_an_ids_requirement_is_judged_on_the_specifications_of_its_ids_alone() -> None:
    other = {"document_id": "other", "name": "Elsewhere", "status": "failed"}
    check = ids_check(3, ("Walls", "passed"), ("Doors", "not applicable"))
    check["specifications"].append(other)
    assert judge("ids", IDS, facts(SCHEMA_CLEAN, check), {IDS: 3}) == Judged("passed", None, AT)
    failing = ids_check(3, ("Walls", "failed"), ("Slabs", "failed"))
    assert judge("ids", IDS, facts(SCHEMA_CLEAN, failing), {IDS: 3}) == Judged("failed", "Walls; Slabs", AT)
    stale = judge("ids", IDS, facts(SCHEMA_CLEAN, check), {IDS: 4})
    assert stale.status == "not_checked" and "older version" in (stale.detail or "")
    assert judge("ids", "elsewhere", facts(SCHEMA_CLEAN, check), {}).status == "not_checked"
    assert judge("ids", None, facts(SCHEMA_CLEAN, check), {}).status == "not_checked"


def requirement(**given: Any) -> dict[str, Any]:
    return {
        "retired_at": None,
        "level": "PIR",
        "team_id": None,
        "container_types": [],
        "classifications": [],
        **given,
    }


def test_a_requirement_reaches_the_containers_of_its_scope() -> None:
    container = {"team_id": "t1", "container_type": "M3", "classification": "21"}
    assert requirements.in_scope(requirement(), container)
    assert requirements.in_scope(requirement(level="EIR", team_id="t1"), container)
    assert not requirements.in_scope(requirement(level="EIR", team_id="t2"), container)
    assert requirements.in_scope(requirement(container_types=["M3", "DR"]), container)
    assert not requirements.in_scope(requirement(container_types=["DR"]), container)
    assert not requirements.in_scope(requirement(classifications=["22"]), container)
    assert not requirements.in_scope(requirement(retired_at=AT), container)


def test_a_caller_outside_an_ids_containers_team_is_not_told_of_it() -> None:
    entry = {"check": {"kind": "ids", "ids_document_id": IDS}, "status": "failed", "detail": "Walls", "checked_at": AT}
    plain = {"check": {"kind": "step"}, "status": "passed", "detail": None, "checked_at": AT}
    assessed = Assessed([entry, plain], None)
    hid, kept = requirements.hidden(assessed, set())
    assert hid["check"] == {"kind": "ids"} and hid["status"] == "not_checked" and hid["detail"] is None
    assert kept == plain
    assert requirements.hidden(assessed, {IDS})[0] == entry


def test_the_summary_counts_what_applies_and_what_was_taken_out() -> None:
    entries = [
        {"applies": True, "status": "passed"},
        {"applies": True, "status": "not_checked"},
        {"applies": False, "status": "failed"},
    ]
    assert requirements.counted(entries) == {
        "passed": 1,
        "failed": 0,
        "not_checked": 1,
        "not_applicable": 0,
        "removed": 1,
    }
