# This file was generated with the assistance of an AI coding tool.
"""A project's handover to operation on PostgreSQL (ADR 0035, K17, F250 a-F253 a; step 10 e): a manager closes the
project, its published containers go to the asset, every member becomes a viewer on every path that writes, the
organisation reads what its asset was handed, and the administrator opens the project again."""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from datetime import date, timedelta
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

BASE = "/documents/1.0"
WRITES = ("post", "put", "patch", "delete")


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World]]:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


def _container(client: TestClient, world: World, editor: Any, title: str, data: bytes) -> str:
    body = {"title": title, "file": {"file_name": f"{title.lower()}.txt", "size_in_bytes": len(data)}}
    made = client.post(f"{BASE}/projects/{world.project_id}/containers", json=body, headers=editor.headers)
    assert made.status_code == 201, made.text
    _uploaded(client, editor, made.json()["upload"], data)
    return made.json()["container"]["document_id"]


def _move(client: TestClient, url: str, headers: dict[str, str], to: str) -> None:
    held = client.get(url, headers=headers)
    moved = client.post(f"{url}/transitions", json={"to": to}, headers={**headers, "If-Match": held.headers["ETag"]})
    assert moved.status_code == 200, moved.text


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_closed_project_is_handed_over_and_read_only(made: tuple[TestClient, World]) -> None:
    client, world = made
    admin = login_with_scope(client, world, "admin", "profile admin").headers
    manager, editor = login_as(client, world, "manager"), login_as(client, world, "editor")
    viewer, owner = login_as(client, world, "viewer").headers, login_as(client, world, "outsider").headers

    oid = client.post("/admin/api/organisations", json={"name": "City"}, headers=admin).json()["organisation_id"]
    asset = client.post(f"/admin/api/organisations/{oid}/assets", json={"name": "Town hall"}, headers=admin).json()
    aid = asset["asset_id"]
    assert (
        client.put(
            f"/admin/api/organisations/{oid}/members/{world.users['outsider']}", json={"role": "member"}, headers=admin
        ).status_code
        == 200
    )
    linked = client.put(
        f"/admin/api/projects/{world.project_id}/organisation",
        json={"organisation_id": oid, "asset_id": aid},
        headers=admin,
    )
    assert linked.status_code == 200, linked.text

    plan = _container(client, world, editor, "Plan", b"plan")
    draft = _container(client, world, editor, "Draft", b"draft")
    plan_url = f"{BASE}/projects/{world.project_id}/containers/{plan}"
    _move(client, plan_url, editor.headers, "shared")
    _move(client, plan_url, manager.headers, "published")

    url = f"{BASE}/projects/{world.project_id}/handover"
    seen = client.get(url, headers=viewer)
    assert seen.status_code == 200 and seen.json()["state"] == "open" and seen.json()["actions"] == []
    held = client.get(url, headers=manager.headers)
    assert held.json()["actions"] == ["close"]
    later = (date.today() + timedelta(days=3650)).isoformat()
    closing = {"retain_until": later, "reason": "Built and in use"}

    def close(body: dict[str, Any], headers: dict[str, str]) -> Any:
        return client.post(url, json=body, headers=headers)

    assert close(closing, {**editor.headers, "If-Match": held.headers["ETag"]}).status_code == 403
    assert close(closing, manager.headers).status_code == 428
    stale = close(closing, {**manager.headers, "If-Match": '"stale"'})
    assert stale.status_code == 412 and stale.json()["field"] == "If-Match", stale.text
    for wrong in ("2001-01-01", "tomorrow", "2026-02-30", (date.today() + timedelta(days=365 * 101)).isoformat()):
        refused = close({**closing, "retain_until": wrong}, {**manager.headers, "If-Match": held.headers["ETag"]})
        assert refused.status_code == 400 and refused.json()["field"] == "retain_until", (wrong, refused.text)
    stray = close({**closing, "model_id": str(uuid.uuid4())}, {**manager.headers, "If-Match": held.headers["ETag"]})
    assert stray.status_code == 400 and stray.json()["field"] == "model_id"

    closed = close(closing, {**manager.headers, "If-Match": held.headers["ETag"]})
    assert closed.status_code == 200, closed.text
    record = closed.json()
    assert record["state"] == "closed" and record["retain_until"] == later and record["asset_id"] == aid
    assert record["closed_by"] == "manager" and record["actions"] == []
    assert [(c["document_id"], c["title"], c["code"]) for c in record["handed_over"]] == [(plan, "Plan", "C01")]
    assert [(c["document_id"], c["title"], c["state"]) for c in record["not_handed_over"]] == [(draft, "Draft", "wip")]
    assert "information_id" in record["not_handed_over"][0]

    # Every member is a viewer now; reading is as it was.
    again = client.get(url, headers=manager.headers)
    assert close(closing, {**manager.headers, "If-Match": again.headers["ETag"]}).status_code == 403
    container = client.get(plan_url, headers=manager.headers).json()
    assert container["handover_state"] == "closed" and container["actions"] == []
    assert (
        client.get(f"{BASE}/projects/{world.project_id}/containers/{draft}", headers=editor.headers).json()["actions"]
        == []
    )
    body = {"title": "Late", "file": {"file_name": "late.txt", "size_in_bytes": 4}}
    assert (
        client.post(f"{BASE}/projects/{world.project_id}/containers", json=body, headers=editor.headers).status_code
        == 403
    )
    topic = client.post(f"/bcf/3.0/projects/{world.project_id}/topics", json={"title": "Late"}, headers=manager.headers)
    assert topic.status_code == 403, topic.text
    mine = client.get("/kpl/1.0/projects", headers=manager.headers).json()["projects"]
    assert [(p["role"], p["handover_state"]) for p in mine] == [("viewer", "closed")]
    journal = client.get(f"{plan_url}/journal", headers=viewer).json()
    assert (journal[-1]["action"], journal[-1]["outcome"]) == ("closed", "handed_over")

    # No path under the project writes for a former manager, whatever it is.
    _no_path_writes(client, world, manager.headers, plan)

    # The organisation reads what its asset was handed, without being a member of the project.
    information = f"{BASE}/organisations/{oid}/assets/{aid}/information"
    handed = client.get(information, headers=owner)
    assert handed.status_code == 200, handed.text
    assert [(h["document_id"], h["code"], h["project"]["name"]) for h in handed.json()] == [
        (plan, "C01", "Building permit")
    ]
    download = client.get(handed.json()[0]["links"]["download"].removeprefix("http://testserver"), headers=owner)
    assert download.status_code == 200 and download.content == b"plan"
    assert client.get(f"{information}/{draft}/download", headers=owner).status_code == 404, "not handed over"
    assert client.get(information, headers=manager.headers).status_code == 404, "not the organisation's"
    assert client.get(f"{information}/{plan}/download", headers=manager.headers).status_code == 404
    assert client.get(plan_url, headers=owner).status_code == 404, "the project's own paths stay the members'"

    # The administrator opens it again; what was handed over stays handed over.
    web_sign_in(client, world, "admin")
    listing = client.get("/admin/projects")
    assert "Closed" in listing.text
    page_path = f"/admin/projects/{world.project_id}"
    page = client.get(page_path)
    assert notice_of(post(client, page_path, page.text, action="reopen", reopen_reason="  ")) == "reason_missing"
    assert notice_of(post(client, page_path, page.text, action="reopen", reopen_reason="A late fix")) == "saved"
    assert client.get(url, headers=manager.headers).json()["state"] == "open"
    assert client.get(plan_url, headers=manager.headers).json()["handover_state"] == "open"
    assert len(client.get(information, headers=owner).json()) == 1
    assert client.get(f"{plan_url}/journal", headers=viewer).json()[-1]["action"] == "reopened"
    assert (
        client.post(f"{BASE}/projects/{world.project_id}/containers", json=body, headers=editor.headers).status_code
        == 201
    )


def _no_path_writes(client: TestClient, world: World, headers: dict[str, str], document_id: str) -> None:
    """Every path of the OpenAPI under a project that changes something, called by a former manager with an empty
    body: none succeeds."""
    schema = client.get("/openapi.json").json()
    tried = 0
    for path, methods in schema["paths"].items():
        if "{project_id}" not in path:
            continue
        filled = path.replace("{project_id}", world.project_id).replace("{document_id}", document_id)
        filled = re.sub(r"\{[a-z_]+\}", str(uuid.uuid4()), filled)
        for method in WRITES:
            if method not in methods:
                continue
            answer = client.request(method.upper(), filled, json={}, headers={**headers, "If-Match": '"x"'})
            assert not 200 <= answer.status_code < 300, (method, path, answer.status_code, answer.text[:200])
            tried += 1
    assert tried > 40, tried
