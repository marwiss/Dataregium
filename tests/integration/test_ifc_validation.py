# This file was generated with the assistance of an AI coding tool.
"""Checking uploads against the IFC schema and buildingSMART's rules: the result in a version's metadata, its report,
and who may read it."""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from neo4j import GraphDatabase

from dataregium.bootstrap import make_storage
from dataregium.documents.assembly import store_stream
from dataregium.ids import new_id
from dataregium.main import create_app
from dataregium.settings import Settings
from dataregium.storage import make_key
from dataregium.timeutil import later_iso, now_iso
from tests.conformance.schemas import validate_documents
from tests.conftest import FIXTURES_DIR
from tests.conftest import test_settings as make_settings  # aliased so pytest does not collect it as a test
from tests.integration.conftest import GraphTarget, bim_settings
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.helpers import Session
from tests.integration.test_documents_api import save_metadata, start_upload, upload_file
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.both_stores]
pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")

MODEL = FIXTURES_DIR / "three_walls_gtin.ifc"
WALLS = ("1Xezbq735AdBO_4DerG66G", "3eT96F_cnDsOufCEsotwtp")
# An environment made with `python -m ifc_db.gherkin_install`, for the test with buildingSMART's rules.
GHERKIN_ENV = os.environ.get("DATAREGIUM_TEST_GHERKIN_ENV", "")


def settings_for(graph_target: GraphTarget, tmp_path: Any, **extra: Any) -> Any:
    return make_settings(
        tmp_path,
        graph_dialect=graph_target.dialect,
        graph_uri=graph_target.uri,
        graph_user=graph_target.user,
        graph_password=graph_target.password,
        graph_connect_timeout_seconds=10.0,
        cleanup_interval_seconds=3600,
        upload_part_bytes=4096,
        ifcgraph_enabled=True,
        ifcgraph_timeout_seconds=300,
        **extra,
    )


@pytest.fixture
def ifc_client(settings: Settings, clean_database: None, tmp_path: Any) -> Iterator[tuple[TestClient, World]]:
    settings = bim_settings(settings)
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


def upload(client: TestClient, world: World, session: Session, name: str, data: bytes) -> dict[str, Any]:
    started = start_upload(client, session, [{"file_name": name, "session_file_id": "m"}])
    instructions_url = save_metadata(
        client, started["upload_ui_url"], world.project_id, {"title_0": name, "version_0": "1"}
    )
    plan = client.post(
        instructions_url,
        json={"files": [{"session_file_id": "m", "size_in_bytes": len(data)}]},
        headers=session.headers,
    ).json()
    return upload_file(client, session, plan["documents_to_upload"][0], data)


def checked(client: TestClient, session: Session, version: dict[str, Any]) -> dict[str, list[str]]:
    """The version's metadata once the check is over, each answer held to the Documents API's schema on the way."""
    deadline = time.monotonic() + 240
    while True:
        response = client.get(version["links"]["document_version_metadata"]["url"], headers=session.headers)
        assert response.status_code == 200, response.text
        validate_documents(response.json(), "DocumentMetadata")
        entries = {entry["name"]: entry["value"] for entry in response.json()["metadata"]}
        if entries["ifc_validation_status"] != ["pending"]:
            return entries
        assert time.monotonic() < deadline, "the check did not finish in time"
        time.sleep(0.5)


def delivered(client: TestClient, manager: Session, version: dict[str, Any]) -> httpx.Response:
    """The answer to a manager's publication once the version is tried against the project's IDS (F301 a)."""
    url = version["links"]["document_version"]["url"] + "/publication"
    deadline = time.monotonic() + 240
    while True:
        answer = client.post(url, headers=manager.headers)
        if answer.status_code != 409 or answer.json()["reason"] != "checking":
            return answer
        assert answer.headers["Retry-After"] and time.monotonic() < deadline, answer.text
        time.sleep(0.5)


def settled(client: TestClient, session: Session, url: str) -> dict[str, Any]:
    """The validation report once the graph check has joined it, which happens when the conversion is done, or as it
    is after a minute: the report does not change after that, so two reads of it compare equal. Without a graph
    (tier 2) there is no graph check to wait for."""
    service = getattr(client.app.state, "ifcgraph", None)
    deadline = time.monotonic() + (60 if service is not None and service.graph is not None else 0)
    while True:
        body = client.get(url, headers=session.headers).json()
        if any(check["name"] == "graph" for check in body["checks"]) or time.monotonic() > deadline:
            return body
        time.sleep(0.5)


def test_an_upload_is_checked_and_the_report_names_its_elements(ifc_client: tuple[TestClient, World]) -> None:
    client, world = ifc_client
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    good = upload(client, world, editor, "three_walls_gtin.ifc", MODEL.read_bytes())
    twice = upload(client, world, editor, "twice.ifc", MODEL.read_bytes().replace(WALLS[1].encode(), WALLS[0].encode()))
    assert twice["version_index"] == 1, "the upload is kept, whatever the check finds"

    entries = checked(client, editor, good)
    assert entries["ifc_validation_status"] == ["passed"] and entries["ifc_validation_issues"] == ["0"]
    assert entries["ifc_validation_ruleset"][0].startswith("IfcOpenShell ")
    assert entries["file_name"] == ["three_walls_gtin.ifc"], "the metadata given at upload is still there"
    good_report = entries["ifc_validation_report"][0]
    assert good_report == f"http://testserver/documents/1.0/documents/{good['document_id']}/versions/1/ifc-validation"
    assert client.get(good_report, headers=editor.headers).json()["status"] == "passed"

    entries = checked(client, editor, twice)
    assert entries["ifc_validation_status"] == ["issues"] and int(entries["ifc_validation_issues"][0]) >= 1
    report_url = entries["ifc_validation_report"][0]
    body = settled(client, editor, report_url)
    assert body["status"] == "issues" and body["issue_count"] == len(body["issues"]) and body["truncated"] is False
    assert body["checked_at"] == entries["ifc_validation_checked_at"][0]
    assert any(issue["global_id"] == WALLS[0] and "IfcRoot.UR1" in issue["message"] for issue in body["issues"])

    viewer = login_as(client, world, "viewer")
    assert client.get(report_url, headers=viewer.headers).json() == body, "every member may read it"
    outsider = login_as(client, world, "outsider")
    assert client.get(report_url, headers=outsider.headers).status_code == 404
    assert client.get(report_url).status_code == 401
    missing = report_url.replace(twice["document_id"], new_id())
    assert client.get(missing, headers=editor.headers).status_code == 404

    page = client.get(twice["links"]["document_details"]["url"], headers={"Accept-Language": "en"})
    assert f'<time datetime="{body["checked_at"]}">' in page.text, (
        "in UTC and said so, for the reader's own time in the browser"
    )
    assert page.status_code == 200
    assert "Findings: " in page.text and WALLS[0] in page.text and "IfcRoot.UR1" in page.text
    assert "No findings" in client.get(good["links"]["document_details"]["url"]).text
    download = client.get(twice["links"]["document_details"]["url"] + "/ifc-validation")
    assert download.headers["content-disposition"].startswith("attachment")
    assert download.json() == body


def test_the_report_warns_of_what_no_global_id_reaches(
    ifc_client: tuple[TestClient, World], settings: Settings
) -> None:
    """IFC-DB F13 a and OB-10.1: an instance that nothing with a GlobalId reaches is a warning of the converted model;
    the upload is kept, and the rest of the report is as the checks of the file made it."""
    if settings.store_url is not None:
        pytest.skip("what no GlobalId reaches is asked of IFC-DB's graph, which tier 2 does without")
    client, world = ifc_client
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    # A loose actor role is a node of its own; a loose point would be kept among the geometry in a block, which IFC-DB
    # does not list.
    head, tail = MODEL.read_bytes().rsplit(b"ENDSEC;", 1)  # the end of the data section
    data = head + b"#9001=IFCACTORROLE(.ARCHITECT.,$,$);\r\n" + b"ENDSEC;" + tail
    version = upload(client, world, editor, "loose_role.ifc", data)
    checked(client, editor, version)
    report_url = f"http://testserver/documents/1.0/documents/{version['document_id']}/versions/1/ifc-validation"
    deadline = time.monotonic() + 240
    while True:
        body = client.get(report_url, headers=editor.headers).json()
        if any(check["name"] == "graph" for check in body["checks"]):
            break
        assert time.monotonic() < deadline, "the model was not converted in time"
        time.sleep(0.5)
    graph = next(check for check in body["checks"] if check["name"] == "graph")
    loose = [issue for issue in body["issues"] if issue["kind"] == "reachability"]
    assert graph["state"] == "done" and graph["issue_count"] == len(loose) >= 1
    assert [issue["step_id"] for issue in loose] == [9001] and loose[0]["severity"] == "warning"
    assert "IfcActorRole" in loose[0]["message"] and loose[0].get("global_id") is None, "only its STEP id names it"
    assert body["status"] == "warnings" and body["error_count"] == 0, "a warning refuses nothing"
    assert body["issue_count"] == len(body["issues"])


def test_a_version_is_tried_against_the_projects_ids_documents_when_it_is_published(
    ifc_client: tuple[TestClient, World],
) -> None:
    client, world = ifc_client
    editor, manager = login_as(client, world, "editor"), login_as(client, world, "manager")
    web_sign_in(client, world, "editor")
    ids = upload(client, world, editor, "walls.ids", (FIXTURES_DIR / "walls.ids").read_bytes())
    broken = upload(client, world, editor, "broken.ids", b'<?xml version="1.0"?><!DOCTYPE ids [<!ENTITY x "y">]><ids/>')
    model = upload(client, world, editor, "three_walls_gtin.ifc", MODEL.read_bytes())

    entries = checked(client, editor, model)
    assert entries["ifc_validation_status"] == ["passed"], "the IFC file by itself is valid"
    body = client.get(entries["ifc_validation_report"][0], headers=editor.headers).json()
    (check,) = [check for check in body["checks"] if check["name"] == "ids"]
    assert check["state"] == "not_run" and len(check["documents"]) == 2, "and says what it was not tried against"
    page = client.get(model["links"]["document_details"]["url"], headers={"Accept-Language": "en"})
    assert "This version has not been tried against the project" in page.text

    first = client.post(model["links"]["document_version"]["url"] + "/publication", headers=manager.headers)
    assert (first.status_code, first.json()["reason"], first.json()["checks"]) == (409, "checking", ["ids"])
    refused = delivered(client, manager, model)
    assert (refused.status_code, refused.json()["reason"], refused.json()["checks"]) == (409, "issues", ["ids"])
    entries = checked(client, editor, model)
    assert entries["ifc_validation_status"] == ["issues"], "a specification the walls fail is an error"
    assert any(ruleset.startswith("IfcTester ") for ruleset in entries["ifc_validation_ruleset"])
    body = client.get(entries["ifc_validation_report"][0], headers=editor.headers).json()
    (check,) = [check for check in body["checks"] if check["name"] == "ids"]
    assert {document["document_id"] for document in check["documents"]} == {ids["document_id"], broken["document_id"]}
    assert [entry["document_id"] for entry in check["rules_not_run"]] == [broken["document_id"]]
    assert "DTD" in check["rules_not_run"][0]["error"]
    verdicts = {spec["name"]: spec["status"] for spec in check["specifications"]}
    assert verdicts["Walls carry a GTIN"] == "passed" and verdicts["Walls have a fire rating"] == "failed"
    assert verdicts["The model has a door"] == "failed"
    found = [issue for issue in body["issues"] if issue["kind"] == "ids"]
    assert found and {issue["document_id"] for issue in found} == {ids["document_id"]}
    assert {issue.get("global_id") for issue in found} >= set(WALLS), "every wall lacks a fire rating"
    assert any("global_id" not in issue for issue in found), "the missing door is a finding of no element"

    page = client.get(model["links"]["document_details"]["url"], headers={"Accept-Language": "en"})
    assert page.status_code == 200 and "IDS check" in page.text and "Walls have a fire rating" in page.text
    assert "The IDS document broken.ids could not be read" in page.text


@pytest.mark.skipif(not GHERKIN_ENV, reason="DATAREGIUM_TEST_GHERKIN_ENV names no environment for ifc-gherkin-rules")
def test_the_gherkin_rules_add_their_findings(settings: Settings, clean_database: None, tmp_path: Any) -> None:
    settings = bim_settings(settings, ifcgraph_gherkin_env=GHERKIN_ENV)
    world = build_world(settings)
    head, tail = MODEL.read_bytes().rsplit(b"ENDSEC;", 1)
    orphan = head + b"#99999=IFCCARTESIANPOINT((1.,2.,3.));\n" + b"ENDSEC;" + tail  # a point nothing refers to
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        version = upload(client, world, editor, "orphan.ifc", orphan)
        entries = checked(client, editor, version)
        assert entries["ifc_validation_status"] == ["warnings"], "IFC106 only warns, as buildingSMART holds it"
        assert entries["ifc_validation_issues"] == ["1"]
        schema, rules = entries["ifc_validation_ruleset"][:2]  # in tier 3 the graph's check may have joined them
        assert schema.startswith("IfcOpenShell ") and rules.startswith("ifc-gherkin-rules ")
        body = client.get(entries["ifc_validation_report"][0], headers=editor.headers).json()
        assert [check["name"] for check in body["checks"] if check["name"] != "graph"] == ["schema", "gherkin"]
        assert body["error_count"] == 0 and body["checks"][1]["state"] == "done"
        [finding] = body["issues"]
        assert (finding["kind"], finding["rule"], finding["severity"], finding["step_id"]) == (
            "gherkin",
            "IFC106",
            "warning",
            99999,
        )
        page = client.get(version["links"]["document_details"]["url"], headers={"Accept-Language": "en"}).text
        assert "Findings: 1, only warnings" in page and "IFC106" in page and "ifc-gherkin-rules " in page


@pytest.mark.skipif(not GHERKIN_ENV, reason="DATAREGIUM_TEST_GHERKIN_ENV names no environment for ifc-gherkin-rules")
def test_a_rules_finding_names_the_element_it_is_in(settings: Settings, clean_database: None, tmp_path: Any) -> None:
    from tests.unit.test_ifcgraph_elements import broken

    settings = bim_settings(settings, ifcgraph_gherkin_env=GHERKIN_ENV)
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        version = upload(client, world, editor, "gem111.ifc", broken(tmp_path).read_bytes())
        entries = checked(client, editor, version)
        body = client.get(entries["ifc_validation_report"][0], headers=editor.headers).json()
        [finding] = [issue for issue in body["issues"] if issue["kind"] == "gherkin"]
        assert (finding["rule"], finding["step_id"], finding["ifc_class"]) == ("GEM111", 202, "IfcPolyline")
        assert finding["root_global_id"] == WALLS[0], "the wall whose body's outline the polyline is"
        assert finding.get("global_id") is None, "the polyline has no GlobalId of its own"
        page = client.get(version["links"]["document_details"]["url"], headers={"Accept-Language": "en"}).text
        assert "<code>#202</code> IfcPolyline" in page and f"<code>{WALLS[0]}</code>" in page
        assert "Nearest element that reaches the instance" in page


def test_a_text_file_is_not_checked(ifc_client: tuple[TestClient, World]) -> None:
    client, world = ifc_client
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    notes = upload(client, world, editor, "notes.txt", b"not a model")
    metadata = client.get(notes["links"]["document_version_metadata"]["url"], headers=editor.headers).json()
    assert not [entry for entry in metadata["metadata"] if entry["name"].startswith("ifc_validation_")]
    report_url = notes["links"]["document_version"]["url"] + "/ifc-validation"
    assert client.get(report_url, headers=editor.headers).status_code == 404


def test_a_file_that_is_no_ifc_is_unknown_and_says_why(ifc_client: tuple[TestClient, World]) -> None:
    """The file goes in, as a broken file may, and the report has the kind of reason and the server's own words."""
    client, world = ifc_client
    session = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    version = upload(client, world, session, "model.ifc", b"these are not the bytes of a model")
    entries = checked(client, session, version)
    assert entries["ifc_validation_status"] == ["unknown"]
    found = client.get(entries["ifc_validation_report"][0], headers=session.headers).json()
    assert (found["status"], found["error_code"]) == ("unknown", "unreadable"), found
    assert "ISO-10303-21" in found["error"] and "Refused" not in found["error"]
    page = client.get(version["links"]["document_version"]["url"] + "/details", headers={"Accept-Language": "en"})
    assert page.status_code == 200 and "The file is not an IFC file, or it is broken." in page.text


def test_a_check_a_stopped_server_left_behind_starts_over(
    graph_target: GraphTarget, settings: Settings, clean_database: None, tmp_path: Any
) -> None:
    if settings.store_url is not None:
        pytest.skip("the checks a stopped server left are written into the graph by hand here")
    settings = settings_for(graph_target, tmp_path)
    world = build_world(settings)
    key = make_key("documents", new_id())
    with MODEL.open("rb") as source:
        store_stream(make_storage(settings), source, key, 10_000_000)
    left_behind = {
        "queued": {},
        "long-gone": {"running_at": later_iso(-3600)},
        "just-started": {"running_at": now_iso()},
    }
    with GraphDatabase.driver(graph_target.uri, auth=(graph_target.user, graph_target.password)) as driver:
        for check_id, fields in left_behind.items():
            driver.execute_query(
                """
                MATCH (p:Project {project_id: $project_id})
                CREATE (p)-[:HAS_DOCUMENT]->(:Document {document_id: $document_id, title: 'a', latest_index: 1})
                       -[:HAS_VERSION]->(:DocumentVersion {id: $version_id, version_index: 1})
                       -[:HAS_VALIDATION]->(r:Validation {
                           id: $id, file_name: 'a.ifc', storage_key: $key, created_at: $now
                       })
                SET r.state = CASE WHEN $id = 'queued' THEN 'queued' ELSE 'running' END, r += $fields
                """,
                project_id=world.project_id,
                document_id=new_id(),
                version_id=new_id(),
                id=check_id,
                key=key,
                now=now_iso(),
                fields=fields,
                database_=settings.database_name,
            )

        def states() -> dict[str, str]:
            records, _, _ = driver.execute_query(
                "MATCH (r:Validation) RETURN r.id AS id, r.state AS state", database_=settings.database_name
            )
            return {record["id"]: record["state"] for record in records}

        with TestClient(create_app(settings, startup_wait_seconds=30)):
            deadline = time.monotonic() + 240
            while {states()["queued"], states()["long-gone"]} != {"done"}:
                assert time.monotonic() < deadline, states()
                assert "failed" not in states().values(), states()
                time.sleep(0.5)
        assert states()["just-started"] == "running", "it may be running in another server process"


def test_a_new_ids_document_is_tried_at_the_next_delivery(ifc_client: tuple[TestClient, World]) -> None:
    """F301 a: a new IDS has no model checked by itself; a publication is held to the documents as they are then."""
    client, world = ifc_client
    editor, manager = login_as(client, world, "editor"), login_as(client, world, "manager")
    web_sign_in(client, world, "editor")
    model = upload(client, world, editor, "three_walls_gtin.ifc", MODEL.read_bytes())
    before = checked(client, editor, model)
    assert before["ifc_validation_status"] == ["passed"], "no IDS yet, and the model is valid"
    upload(client, world, editor, "walls.ids", (FIXTURES_DIR / "walls.ids").read_bytes())
    assert checked(client, editor, model)["ifc_validation_checked_at"] == before["ifc_validation_checked_at"]

    refused = delivered(client, manager, model)
    assert (refused.status_code, refused.json()["checks"]) == (409, ["ids"]), refused.text
    after = checked(client, editor, model)
    assert after["ifc_validation_status"] == ["issues"], "the walls lack the fire rating the new IDS asks for"
    assert after["ifc_validation_checked_at"] > before["ifc_validation_checked_at"]
