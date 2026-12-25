# This file was generated with the assistance of an AI coding tool.
"""Organisations, assets, OIR and AIR on PostgreSQL (ADR 0035, F243, F244; step 10 d3): the administrator keeps the
organisations and links a project; an organisation's managers set its OIR and its assets' AIR, which reach the
containers of its projects as the project's own requirements do, without the managers seeing the projects."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
from tests.integration.test_admin_ui import notice_of, post
from tests.integration.test_containers import _uploaded
from tests.integration.test_web_signin import web_sign_in

pytestmark = pytest.mark.integration


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World]]:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_an_organisations_requirements_reach_its_projects(made: tuple[TestClient, World]) -> None:
    client, world = made
    admin = login_with_scope(client, world, "admin", "profile admin").headers
    owner = login_as(client, world, "outsider").headers  # the organisation's manager, outside the project
    viewer = login_as(client, world, "viewer").headers
    manager = login_as(client, world, "manager").headers
    editor = login_as(client, world, "editor")

    assert client.post("/admin/api/organisations", json={"name": "City"}, headers=manager).status_code == 403
    made_ = client.post("/admin/api/organisations", json={"name": "City", "description": "Owner"}, headers=admin)
    assert made_.status_code == 201, made_.text
    oid = made_.json()["organisation_id"]
    taken = client.post("/admin/api/organisations", json={"name": "City"}, headers=admin)
    assert taken.status_code == 409 and taken.json()["field"] == "name"
    asset = client.post(f"/admin/api/organisations/{oid}/assets", json={"name": "Town hall"}, headers=admin).json()
    other_asset = client.post(f"/admin/api/organisations/{oid}/assets", json={"name": "School"}, headers=admin).json()
    for user, role in (("outsider", "manager"), ("viewer", "member")):
        put = client.put(
            f"/admin/api/organisations/{oid}/members/{world.users[user]}", json={"role": role}, headers=admin
        )
        assert put.status_code == 200, put.text
    link = f"/admin/api/projects/{world.project_id}/organisation"
    stray = client.put(link, json={"asset_id": asset["asset_id"]}, headers=admin)
    assert stray.status_code == 400 and stray.json()["field"] == "asset_id", "an asset needs its organisation"
    linked = client.put(link, json={"organisation_id": oid, "asset_id": asset["asset_id"]}, headers=admin)
    assert linked.status_code == 200 and linked.json()["asset"]["name"] == "Town hall", linked.text
    detail = client.get(f"/admin/api/organisations/{oid}", headers=admin).json()
    assert [p["name"] for p in detail["projects"]] == ["Building permit"] and len(detail["members"]) == 2

    base = "/documents/1.0"
    mine = client.get(f"{base}/organisations", headers=owner).json()
    assert [(o["name"], o["role"], o["actions"]) for o in mine] == [("City", "manager", ["requirements"])]
    assert {a["name"] for a in mine[0]["assets"]} == {"Town hall", "School"}
    assert client.get(f"{base}/organisations/{oid}", headers=manager).status_code == 404, "not a member"
    assert client.get(f"{base}/projects/{world.project_id}/organisation", headers=viewer).json() == {
        "organisation": {"organisation_id": oid, "name": "City"},
        "asset": {"asset_id": asset["asset_id"], "name": "Town hall"},
    }

    listed = f"{base}/organisations/{oid}/information-requirements"

    def made_requirement(body: dict[str, Any], headers: dict[str, str] = owner) -> Any:
        return client.post(listed, json=body, headers=headers)

    oir = made_requirement({"level": "OIR", "code": "OIR-1", "title": "Schema", "check": {"kind": "ifc_schema"}})
    assert oir.status_code == 201, oir.text
    assert oir.json()["organisation"]["name"] == "City" and oir.json()["actions"] == ["update", "retire"]
    air = {"level": "AIR", "code": "AIR-1", "title": "STEP", "check": {"kind": "step"}}
    assert made_requirement(air).json()["field"] == "asset_id", "an AIR names its asset"
    assert made_requirement({**air, "asset_id": world.project_id}).json()["field"] == "asset_id"
    assert made_requirement({**air, "level": "OIR", "asset_id": asset["asset_id"]}).json()["field"] == "asset_id"
    ids = made_requirement({**air, "level": "OIR", "check": {"kind": "ids", "ids_document_id": world.project_id}})
    assert ids.status_code == 400 and ids.json()["field"] == "check", "an OIR holds its own IDS file"
    town = made_requirement({**air, "asset_id": asset["asset_id"]})
    assert town.status_code == 201 and town.json()["asset"]["name"] == "Town hall"
    school = made_requirement({**air, "code": "AIR-2", "asset_id": other_asset["asset_id"]})
    assert school.status_code == 201
    assert made_requirement({**air, "asset_id": asset["asset_id"]}).json()["field"] == "code"
    assert made_requirement({**air, "code": "X"}, viewer).status_code == 403
    read = client.get(listed, headers=viewer)
    assert [(r["code"], r["actions"]) for r in read.json()] == [("OIR-1", []), ("AIR-1", []), ("AIR-2", [])]

    # The project sees the OIR and its asset's AIR, not the other asset's, and does not change them.
    project = f"{base}/projects/{world.project_id}/information-requirements"
    reached = client.get(project, headers=manager).json()
    assert [(r["level"], r["code"], r["actions"]) for r in reached] == [("OIR", "OIR-1", []), ("AIR", "AIR-1", [])]
    one = f"{project}/{oir.json()['requirement_id']}"
    held = client.get(one, headers=manager)
    refused = client.patch(one, json={"title": "x"}, headers={**manager, "If-Match": held.headers["ETag"]})
    assert refused.status_code == 403, "an OIR is changed in its organisation"

    body = {"title": "House", "file": {"file_name": "house.ifc", "size_in_bytes": 3}}
    container = client.post(f"{base}/projects/{world.project_id}/containers", json=body, headers=editor.headers)
    document = container.json()["container"]["document_id"]
    _uploaded(client, editor, container.json()["upload"], b"one")
    url = f"{base}/projects/{world.project_id}/containers/{document}"
    own = client.get(f"{url}/requirements", headers=editor.headers).json()
    assert [(e["level"], e["code"], e["organisation"]["name"]) for e in own["requirements"]] == [
        ("OIR", "OIR-1", "City"),
        ("AIR", "AIR-1", "City"),
    ]
    assert own["requirements"][1]["asset"]["name"] == "Town hall"
    seen = client.get(url, headers=editor.headers)
    assert seen.json()["requirements_summary"]["not_checked"] == 2
    removed = client.put(
        f"{url}/requirements/{town.json()['requirement_id']}",
        json={"applies": False, "reason": "Not for this part"},
        headers={**editor.headers, "If-Match": seen.headers["ETag"]},
    )
    assert removed.status_code == 200 and removed.json()["requirements"][1]["applies"] is False, removed.text
    assert client.get(url, headers=owner).status_code == 404, "the organisation's manager does not see the project"

    # A change in the organisation reaches the revision in wip; deleting is refused while a project is linked.
    held = client.get(f"{listed}/{oir.json()['requirement_id']}", headers=owner)
    renamed = client.patch(
        f"{listed}/{oir.json()['requirement_id']}",
        json={"title": "The IFC schema"},
        headers={**owner, "If-Match": held.headers["ETag"]},
    )
    assert renamed.status_code == 200, renamed.text
    titles = {
        e["code"]: e["title"] for e in client.get(f"{url}/requirements", headers=editor.headers).json()["requirements"]
    }
    assert titles["OIR-1"] == "The IFC schema"
    assert client.delete(f"/admin/api/organisations/{oid}", headers=admin).status_code == 409
    assert client.delete(f"/admin/api/assets/{other_asset['asset_id']}", headers=admin).status_code == 409
    retired = client.delete(
        f"{listed}/{school.json()['requirement_id']}",
        headers={
            **owner,
            "If-Match": client.get(f"{listed}/{school.json()['requirement_id']}", headers=owner).headers["ETag"],
        },
    )
    assert retired.status_code == 204
    unlinked = client.put(link, json={"organisation_id": None, "asset_id": None}, headers=admin)
    assert unlinked.json() == {"organisation": None, "asset": None}
    assert client.get(project, headers=manager).json() == [], "the project no longer has the organisation's"


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_the_administration_keeps_organisations_on_its_pages(made: tuple[TestClient, World]) -> None:
    client, world = made
    web_sign_in(client, world, "admin")
    listing = client.get("/admin/organisations")
    assert listing.status_code == 200 and "No organisations yet." in listing.text
    created = post(client, "/admin/organisations", listing.text, name="City", description="Owner")
    assert notice_of(created) == "created"
    page_path = created.headers["location"].split("?")[0]
    page = client.get(page_path)
    assert page.status_code == 200 and "City" in page.text
    assert notice_of(post(client, page_path, page.text, action="asset", asset_name="Town hall")) == "created"
    member = post(client, page_path, page.text, action="member", user_id=world.users["viewer"], role="manager")
    assert notice_of(member) == "member_saved"
    page = client.get(page_path)
    assert "Town hall" in page.text and "viewer" in page.text
    again = post(client, "/admin/organisations", listing.text, name="City")
    assert notice_of(again) == "name_taken"

    project_path = f"/admin/projects/{world.project_id}"
    project = client.get(project_path)
    oid = page_path.rsplit("/", 1)[1]
    assert notice_of(post(client, project_path, project.text, action="organisation", organisation=oid)) == "saved"
    assert "Building permit" in client.get(page_path).text
    deleting = post(client, page_path, page.text, action="delete", confirm_password=world.password)
    assert notice_of(deleting) == "in_use", "a linked project keeps it"
