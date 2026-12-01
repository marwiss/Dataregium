# This file was generated with the assistance of an AI coding tool.
"""``/kpl/1.0`` (F228 a to F231 a, Dataspatium's B-102): the caller's projects with its role, a control point's
properties under If-Match, the server's signature on a verifikat, which then stays as it was, and the template."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from opencde.accounts.roles import Role
from opencde.kpl import signing
from opencde.main import create_app
from opencde.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
from tests.integration.test_performers import _role, _topic

pytestmark = pytest.mark.integration


@pytest.fixture
def plan(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World, Settings]]:
    world = build_world(settings)
    _role(settings, world.project_id, world.users["contributor"], Role.PERFORMER)
    _role(settings, world.project_id, world.users["viewer"], Role.COMMENTER)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world, settings


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_projects_and_properties(plan: tuple[TestClient, World, Settings]) -> None:
    client, world, _ = plan
    manager = login_as(client, world, "manager").headers
    performer = login_as(client, world, "contributor").headers
    nämnd = login_as(client, world, "viewer").headers
    listed = client.get("/kpl/1.0/projects", headers=performer)
    assert listed.status_code == 200, listed.text
    (project,) = [p for p in listed.json()["projects"] if p["project_id"] == world.project_id]
    assert project["role"] == "performer" and project["template"] is None
    assert listed.json()["user"]["id"] == "contributor"
    assert client.get("/kpl/1.0/projects").status_code == 401

    mine = _topic(client, world, manager, "Fuktmätning", "contributor")
    other = _topic(client, world, manager, "Brandcell", "editor")
    url = f"/kpl/1.0/projects/{world.project_id}/topics/{mine}/properties"
    empty = client.get(url, headers=performer)
    assert empty.status_code == 200 and empty.json() == {"properties": {}}
    first = {"measured_value": {"value": 2.1, "unit": "%"}, "requirements": [3, 9], "plan_version": "B"}
    put = client.put(url, json={"properties": first}, headers={**performer, "If-Match": empty.headers["ETag"]})
    assert put.status_code == 200 and put.json() == {"properties": first}, put.text
    assert put.headers["ETag"] != empty.headers["ETag"]
    stale = client.put(url, json={"properties": {}}, headers={**performer, "If-Match": empty.headers["ETag"]})
    assert stale.status_code == 412, "a write on a stale read is refused"
    read = client.get(url, headers=nämnd)
    assert read.json() == {"properties": first} and read.headers["ETag"] == put.headers["ETag"]
    assert client.put(url, json={"properties": {}}, headers=nämnd).status_code == 403, "a commenter only comments"
    for wrong in ({"requirements": [12]}, {"unknown": 1}, {"basis": "x" * 3000}):
        assert client.put(url, json={"properties": wrong}, headers=performer).status_code == 400
    hidden = f"/kpl/1.0/projects/{world.project_id}/topics/{other}/properties"
    assert client.get(hidden, headers=performer).status_code == 404, "another's topic does not exist for it"
    outsider = login_as(client, world, "outsider").headers
    assert client.get(url, headers=outsider).status_code == 404


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_signed_verifikat_verifies_and_stays(plan: tuple[TestClient, World, Settings]) -> None:
    client, world, settings = plan
    manager = login_as(client, world, "manager").headers
    performer = login_as(client, world, "contributor").headers
    topic = _topic(client, world, manager, "Fuktmätning", "contributor")
    base = f"/bcf/3.0/projects/{world.project_id}/topics/{topic}"
    client.put(
        f"/kpl/1.0/projects/{world.project_id}/topics/{topic}/properties",
        json={"properties": {"plan_version": "B"}},
        headers=performer,
    )
    said = client.post(f"{base}/comments", json={"comment": "Uppmätt 2,1 %"}, headers=performer)
    assert said.status_code == 201, said.text
    comment = said.json()["guid"]
    url = f"/kpl/1.0/projects/{world.project_id}/topics/{topic}/comments/{comment}/signature"
    assert client.get(url, headers=performer).status_code == 404, "not signed yet"
    assert client.post(url, headers=manager).status_code == 403, "its author alone has it signed"

    made = client.post(url, headers=performer)
    assert made.status_code == 201, made.text
    answer: dict[str, Any] = made.json()
    assert answer["algorithm"] == "Ed25519"
    keys = client.get("/kpl/1.0/signing-key").json()["keys"]
    (key,) = [k for k in keys if k["key_id"] == answer["key_id"]]
    assert key["active"] and signing.verify(key["public_key"], answer["signed"], answer["signature"])
    signed = json.loads(answer["signed"])
    assert signed["comment_guid"] == comment and signed["user"]["id"] == "contributor"
    assert signed["plan_version"] == "B" and signed["server"] == settings.public_url.rstrip("/")
    assert client.get(url, headers=manager).json() == answer, "every member reads it"
    assert client.post(url, headers=performer).status_code == 409, "signed once"

    changed = client.put(f"{base}/comments/{comment}", json={"comment": "Uppmätt 1,9 %"}, headers=performer)
    assert changed.status_code == 409, "a signed verifikat is not changed"
    assert client.delete(f"{base}/comments/{comment}", headers=manager).status_code == 409, "nor deleted"
    legacy = f"/bcf/2.1/projects/{world.project_id}/topics/{topic}/comments/{comment}"
    assert client.put(legacy, json={"comment": "x"}, headers=performer).status_code == 409, "nor through BCF 2.1"
    assert client.get(f"{base}/comments/{comment}", headers=manager).json()["comment"] == "Uppmätt 2,1 %"
    assert client.delete(base, headers=manager).status_code == 409, "nor its topic"
    legacy_topic = f"/bcf/2.1/projects/{world.project_id}/topics/{topic}"
    assert client.delete(legacy_topic, headers=manager).status_code == 409, "in BCF 2.1 either"
    assert client.get(base, headers=manager).status_code == 200
    unsigned = _topic(client, world, manager, "Ingen signatur", None)
    assert client.delete(f"/bcf/3.0/projects/{world.project_id}/topics/{unsigned}", headers=manager).status_code == 200


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_project_made_from_the_template(plan: tuple[TestClient, World, Settings]) -> None:
    client, world, settings = plan
    admin = login_with_scope(client, world, "admin", "profile admin").headers
    made = client.post("/admin/api/projects", json={"name": "Villa Ek", "template": "kontrollplan-pbl"}, headers=admin)
    assert made.status_code == 201, made.text
    project_id = made.json()["project_id"]
    assert client.post("/admin/api/projects", json={"name": "X", "template": "other"}, headers=admin).status_code == 400
    _role(settings, project_id, world.users["manager"], Role.MANAGER)
    manager = login_as(client, world, "manager").headers
    extensions = client.get(f"/bcf/3.0/projects/{project_id}/extensions", headers=manager).json()
    assert "Kontrollpunkt" in extensions["topic_type"] and "Egenskapskrav 11" in extensions["topic_label"]
    listed = client.get("/kpl/1.0/projects", headers=manager).json()["projects"]
    assert [p["template"] for p in listed if p["project_id"] == project_id] == ["kontrollplan-pbl"]
    well_known = client.get("/.well-known/dataregium").json()["extensions"]["kpl"]
    assert well_known["enabled"] and well_known["templates"] == ["kontrollplan-pbl"]
