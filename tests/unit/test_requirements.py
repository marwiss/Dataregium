# This file was generated with the assistance of an AI coding tool.
"""The information requirements' results and scope (step 10 d2), without a database."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from dataregium.documents import requirements
from dataregium.documents.requirements import Assessed, Judged, judge
from tests.conftest import test_settings as make_settings  # aliased so pytest does not collect it as a test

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


READ = {
    "state": "done",
    "error": None,
    "finished_at": AT,
    "layers": [
        {"name": "plangrans", "srid": 3006, "fields": [{"name": "id", "type": "INTEGER"}]},
        {"name": "egenskapsgrans", "srid": 3010, "fields": [{"name": "beteckning", "type": "TEXT"}]},
    ],
}


@pytest.mark.parametrize(
    ("kind", "options", "found", "file_name", "expected"),
    [
        ("geodata_readable", {}, READ, "plan.gpkg", Judged("passed", None, AT)),
        (
            "geodata_readable",
            {},
            None,
            "plan.geojson",
            Judged("not_checked", "the geodata module has not read the file yet"),
        ),
        (
            "geodata_readable",
            {},
            {"state": "failed", "error": "not a GeoPackage", "finished_at": AT, "layers": []},
            "plan.gpkg",
            Judged("failed", "not a GeoPackage", AT),
        ),
        ("geodata_readable", {}, READ, "house.ifc", Judged("not_applicable")),
        ("geodata_crs", {"crs": "EPSG:3006"}, READ, "plan.gpkg", Judged("failed", "egenskapsgrans (EPSG:3010)", AT)),
        (
            "geodata_crs",
            {"crs": "EPSG:3006"},
            {**READ, "layers": READ["layers"][:1]},
            "plan.gpkg",
            Judged("passed", None, AT),
        ),
        (
            "geodata_crs",
            {"crs": "EPSG:3006"},
            {"state": "failed", "error": "x", "finished_at": AT, "layers": []},
            "plan.gpkg",
            Judged("not_checked", "the file could not be read", AT),
        ),
        (
            "geodata_layers",
            {"layers": [{"name": "plangrans", "fields": ["id"]}, {"name": "egenskapsgrans", "fields": ["beteckning"]}]},
            READ,
            "plan.gpkg",
            Judged("passed", None, AT),
        ),
        (
            "geodata_layers",
            {"layers": [{"name": "plangrans", "fields": ["id", "namn"]}, {"name": "anvandning", "fields": []}]},
            {**READ, "layers": json.dumps(READ["layers"])},
            "plan.gpkg",
            Judged("failed", "field namn in plangrans; layer anvandning", AT),
        ),
    ],
)
def test_the_geodata_modules_checks_are_judged_on_what_it_read(
    kind: str, options: dict[str, Any], found: Any, file_name: str, expected: Judged
) -> None:
    version = {"version_index": 1, "file_name": file_name}
    assert judge(kind, None, version, {}, options, found) == expected


def test_a_geodata_checks_options_are_normalised_and_bounded() -> None:
    checks = requirements.module_checks()
    crs = checks["geodata_crs"].options
    for named in ("EPSG:3006", "3006", "urn:ogc:def:crs:EPSG::3006", "http://www.opengis.net/def/crs/EPSG/0/3006"):
        assert crs({"crs": named}) == {"crs": "EPSG:3006"}
    for wrong in ({"crs": "SWEREF"}, {"crs": 3006}, {}, {"crs": "EPSG:3006", "x": 1}):
        with pytest.raises(ValueError):
            crs(wrong)
    layers = checks["geodata_layers"].options
    assert layers({"layers": [{"name": "a", "fields": ["x", "x"]}]}) == {"layers": [{"name": "a", "fields": ["x"]}]}
    for wrong in (
        {"layers": []},
        {"layers": [{"name": ""}]},
        {"layers": [{"name": "a"}, {"name": "a"}]},
        {"layers": [{"name": "a", "other": 1}]},
        {"layers": [{"name": "a", "fields": ["\n"]}]},
    ):
        with pytest.raises(ValueError):
            layers(wrong)
    with pytest.raises(ValueError):
        checks["geodata_readable"].options({"crs": "EPSG:3006"})


def test_a_server_offers_the_geodata_checks_where_the_module_is_installed(tmp_path: Path) -> None:
    plain = make_settings(tmp_path, modules=["cde"])
    with_geo = make_settings(tmp_path, modules=["cde", "geo"], store_url="postgresql://u@localhost/x")
    assert set(requirements.offered(plain)) == set(requirements.KINDS)
    assert requirements.offered(with_geo)["geodata_crs"] == ("gpkg", "geojson")
    with pytest.raises(ValueError, match="offers no check"):
        requirements.options_of(plain, "geodata_crs", {"crs": "EPSG:3006"})
    with pytest.raises(ValueError, match="takes no crs"):
        requirements.options_of(with_geo, "step", {"crs": "EPSG:3006"})
    assert requirements.options_of(with_geo, "geodata_crs", {"crs": "3006"}) == {"crs": "EPSG:3006"}
    assert requirements.check_of("geodata_crs", None, '{"crs": "EPSG:3006"}') == {
        "kind": "geodata_crs",
        "crs": "EPSG:3006",
    }
