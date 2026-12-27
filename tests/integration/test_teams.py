# This file was generated with the assistance of an AI coding tool.
"""The teams of a project and who approves a change set (F11 b, F19 a, F20 a, F21 b): a manager sets a team up with a
responsible, members and an IDS document; a change to the team's part is approved by its responsible alone."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from dataregium.documents.changes import SCHEMA_PATH, SNIPPET_TYPE
from tests.conftest import FIXTURES_DIR
from tests.integration.conftest_accounts import World, login_as, login_with_scope
from tests.integration.helpers import approve
from tests.integration.test_bcf_links_documents import make_topic
from tests.integration.test_ifc_proposal import change_set, ifc_client, tried
from tests.integration.test_ifc_validation import MODEL, WALLS, checked, upload
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.both_stores]
pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")

__all__ = ["ifc_client"]  # the fixture, shared with the trials of change sets
BUILDING = "3AMeTOOFsdVLZuNV0$27s5"
SNIPPET = {
    "snippet_type": SNIPPET_TYPE,
    "is_external": False,
    "reference": "changes.json",
    "reference_schema": f"http://testserver{SCHEMA_PATH}",
}


def test_a_change_to_a_teams_part_is_approved_by_its_responsible(ifc_client: tuple[TestClient, World]) -> None:
    client, world = ifc_client
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    manager = login_as(client, world, "manager")
    administrator = login_with_scope(client, world, "manager", "profile bcf project")
    model = upload(client, world, editor, "three_walls_gtin.ifc", MODEL.read_bytes())
    ids = upload(client, world, editor, "walls.ids", (FIXTURES_DIR / "walls.ids").read_bytes())
    checked(client, editor, model)
    teams = f"/manage/1.0/projects/{world.project_id}/teams"
    team = {"name": "Walls", "responsible": "editor", "members": ["contributor"], "ids_document_id": ids["document_id"]}

    for wrong_team in ({"responsible": "viewer"}, {"members": ["outsider"]}, {"ids_document_id": "x"}):
        refused = client.post(teams, json={**team, **wrong_team}, headers=administrator.headers)
        assert (refused.status_code, refused.json()["field"]) == (400, next(iter(wrong_team))), refused.text
    wrong = {**team, "ids_document_id": model["document_id"]}
    assert client.post(teams, json=wrong, headers=administrator.headers).status_code == 400, "an IFC file is no IDS"
    project_editor = login_with_scope(client, world, "editor", "profile bcf project")
    assert client.post(teams, json=team, headers=project_editor.headers).status_code == 403
    made = client.post(teams, json=team, headers=administrator.headers)
    assert made.status_code == 201, made.text
    assert made.json()["responsible"] == "editor" and made.json()["members"] == ["contributor"]
    listed = client.get(teams, headers=administrator.headers).json()
    assert listed["total"] == 1 and listed["items"][0]["team_id"] == made.json()["team_id"]

    topics = f"/bcf/3.0/projects/{world.project_id}/topics"

    def proposed(*changes: dict[str, object]) -> str:
        topic = make_topic(client, world, editor, bim_snippet=SNIPPET)
        snippet = f"{topics}/{topic['guid']}/snippet"
        body = change_set(model["document_id"], *changes)
        assert client.put(snippet, content=body, headers=editor.headers).status_code == 200
        return f"{topics}/{topic['guid']}/ifc-proposal"

    wall = proposed({"guid": WALLS[0], "attribute": "Name", "op": "set", "old": "YVT-A", "new": "YVT-A2"})
    report = tried(client, editor, wall)
    assert report["state"] == "clean", report
    assert report["teams"] == [{"team_id": made.json()["team_id"], "name": "Walls"}]
    who = {"role": "team_responsible", "team": "Walls", "available": True}
    # A new project has another person approve (F337 b): the responsible's own proposal goes to a manager.
    assert (report["may_approve"], report["may_approve_reason"]) == (False, "own_proposal")
    assert report["approvers"] == {"role": "manager", "available": True} and report["may_reject"] is True, (
        "one's own is taken back"
    )
    assert client.get(wall, headers=manager.headers).json()["may_approve"] is True
    own = approve(client, wall, editor.headers)
    assert (own.status_code, own.json()["code"]) == (403, "own_proposal"), own.text
    settings = f"/manage/1.0/projects/{world.project_id}"
    off = client.put(settings, json={"approval_by_another": False}, headers=administrator.headers)
    assert off.status_code == 200 and off.json()["approval_by_another"] is False, off.text

    report = client.get(wall, headers=editor.headers).json()
    assert "may_approve_reason" not in report
    assert report["may_approve"] is True and report["approvers"] == {**who, "username": "editor"}
    seen = client.get(wall, headers=manager.headers).json()
    assert seen["may_approve"] is False and seen["approvers"] == {**who, "username": "editor"}, "who reads the members"
    other = client.get(wall, headers=login_as(client, world, "viewer").headers).json()
    assert other["may_approve"] is False and other["approvers"] == who, (
        "a member never learns who is in a team (F289 a)"
    )
    refused = approve(client, wall, manager.headers)
    assert refused.status_code == 403 and "Walls" in refused.json()["message"], "a manager does not go past the team"
    approved = approve(client, wall, editor.headers)
    assert approved.status_code == 201, approved.text

    building = proposed({"guid": BUILDING, "attribute": "Description", "op": "set", "new": "No team's part"})
    outside = tried(client, editor, building)
    assert (
        outside["teams"] == []
        and outside["may_approve"] is False
        and outside["approvers"] == {"role": "manager", "available": True}
    )
    assert client.get(building, headers=manager.headers).json()["may_approve"] is True
    assert approve(client, building, editor.headers).status_code == 403, "outside every part"

    team_id = made.json()["team_id"]
    moved = client.put(f"{teams}/{team_id}", json={**team, "responsible": "manager"}, headers=administrator.headers)
    assert moved.status_code == 200 and moved.json()["responsible"] == "manager"
    assert client.delete(f"{teams}/{team_id}", headers=administrator.headers).status_code == 204
    assert client.get(teams, headers=administrator.headers).json()["total"] == 0
    assert client.delete(f"{teams}/{team_id}", headers=administrator.headers).status_code == 404
    outsider = login_with_scope(client, world, "outsider", "profile bcf project")
    assert client.get(teams, headers=outsider.headers).status_code == 404


def test_a_proposal_nobody_else_may_approve_says_so(ifc_client: tuple[TestClient, World]) -> None:
    """The project's only manager proposed it, and another person approves (F337 b): the app can say what to do."""
    client, world = ifc_client
    web_sign_in(client, world, "manager")
    manager = login_as(client, world, "manager")
    model = upload(client, world, manager, "three_walls_gtin.ifc", MODEL.read_bytes())
    checked(client, manager, model)
    topic = make_topic(client, world, manager, bim_snippet=SNIPPET)
    url = f"/bcf/3.0/projects/{world.project_id}/topics/{topic['guid']}"
    rename = {"guid": WALLS[0], "attribute": "Name", "op": "set", "old": "YVT-A", "new": "YVT-A2"}
    body = change_set(model["document_id"], rename)
    assert client.put(f"{url}/snippet", content=body, headers=manager.headers).status_code == 200
    report = tried(client, manager, f"{url}/ifc-proposal")
    assert (report["may_approve"], report["may_approve_reason"]) == (False, "own_proposal")
    assert report["approvers"] == {"role": "manager", "available": False}

    administrator = login_with_scope(client, world, "manager", "profile bcf project")
    member = f"/manage/1.0/projects/{world.project_id}/members/{world.users['editor']}"
    assert client.put(member, json={"role": "manager"}, headers=administrator.headers).status_code == 200
    assert client.get(f"{url}/ifc-proposal", headers=manager.headers).json()["approvers"]["available"] is True
    second = login_as(client, world, "editor")
    assert client.get(f"{url}/ifc-proposal", headers=second.headers).json()["may_approve"] is True
    assert approve(client, f"{url}/ifc-proposal", second.headers).status_code == 201
