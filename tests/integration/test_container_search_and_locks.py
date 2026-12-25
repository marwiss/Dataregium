# This file was generated with the assistance of an AI coding tool.
"""Searching a project's containers and the lock while one person edits one, on PostgreSQL (ADR 0035, F256 a-F258 a;
step 10 f): the search narrows what the member sees and nothing more, and a lock keeps every other writer out until
the holder releases it, a manager overrides it or it expires."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.postgres.cleanup import delete_expired
from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.test_containers import _template, _uploaded
from tests.integration.test_documents_api import completion_status
from tests.integration.test_version_patch import BASE as PATCHED
from tests.integration.test_version_patch import RESULT, first_version, new_version_session, patch_body, send
from tests.integration.test_web_signin import web_sign_in

pytestmark = pytest.mark.integration

BASE = "/documents/1.0"


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World]]:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


def _container(client: TestClient, world: World, editor: Any, body: dict[str, Any], data: bytes) -> str:
    body = {**body, "file": {"file_name": "f.txt", "size_in_bytes": len(data)}}
    made = client.post(f"{BASE}/projects/{world.project_id}/containers", json=body, headers=editor.headers)
    assert made.status_code == 201, made.text
    _uploaded(client, editor, made.json()["upload"], data)
    return made.json()["container"]["document_id"]


def _etag(client: TestClient, url: str, headers: dict[str, str]) -> str:
    return client.get(url, headers=headers).headers["ETag"]


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_the_search_narrows_what_the_member_sees(made: tuple[TestClient, World]) -> None:
    client, world = made
    manager, editor = login_as(client, world, "manager"), login_as(client, world, "editor")
    base = f"{BASE}/projects/{world.project_id}"
    template = client.get(f"{base}/container-template", headers=manager.headers)
    chosen = client.put(
        f"{base}/container-template",
        json={"template": _template("PRJ")},
        headers={**manager.headers, "If-Match": template.headers["ETag"]},
    )
    assert chosen.status_code == 200, chosen.text
    model = _container(
        client,
        world,
        editor,
        {
            "title": "Arkitektmodell",
            "description": "Plan 1",
            "fields": {"project": "PRJ", "type": "M", "number": "001"},
        },
        b"m",
    )
    drawing = _container(
        client, world, editor, {"title": "Fasad", "fields": {"project": "PRJ", "type": "D", "number": "002"}}, b"d"
    )
    url = f"{base}/containers/{drawing}"
    moved = client.post(
        f"{url}/transitions",
        json={"to": "shared"},
        headers={**editor.headers, "If-Match": _etag(client, url, editor.headers)},
    )
    assert moved.status_code == 200, moved.text

    def found(**query: Any) -> list[str]:
        answer = client.get(f"{base}/containers", params=query, headers=editor.headers)
        assert answer.status_code == 200, answer.text
        assert answer.headers["X-Total-Count"] == str(len(answer.json()))
        return [c["document_id"] for c in answer.json()]

    assert found(q="ARKITEKT") == [model], "any case, in the title"
    assert found(q="plan 1") == [model], "in the description"
    assert found(q="PRJ-D-002") == [drawing], "in the information identifier"
    assert found(q="100%") == [] and found(q="_") == [], "the text is text, not a pattern"
    assert found(state="shared") == [drawing] and found(state="wip") == [model]
    assert found(revision="P01") == [drawing]
    assert found(field="type:M") == [model]
    assert found(field=["type:D", "number:002"]) == [drawing]
    assert found(field="type:X") == []
    digest = hashlib.sha256(b"m").hexdigest()
    assert found(sha256=digest) == found(sha256=digest.upper()) == [model], "a file that is in the project already"
    assert found(sha256=digest, state="shared") == [] and found(sha256="0" * 64) == []
    assert client.get(f"{base}/containers", params={"sha256": "m"}, headers=editor.headers).status_code == 400
    assert sorted(found()) == sorted([model, drawing])
    for wrong in ({"field": "type"}, {"field": "Type:M"}, {"field": ["type:M", "type:D"]}, {"field": "type:M'--"}):
        refused = client.get(f"{base}/containers", params=wrong, headers=editor.headers)
        assert refused.status_code == 400 and refused.json()["field"] == "field", (wrong, refused.text)
    assert client.get(f"{base}/containers", params={"state": "draft"}, headers=editor.headers).status_code == 400
    for name in ("container_type", "q"):  # no text in the database holds a NUL: not a 500
        nul = client.get(f"{base}/containers", params={name: "a\x00b"}, headers=editor.headers)
        assert nul.status_code == 400 and "NUL" in nul.json()["message"], nul.text
    body = {"title": "a\x00b", "fields": {"project": "PRJ", "type": "D", "number": "003"}}
    refused = client.post(f"{base}/containers", json=body, headers=editor.headers)
    assert refused.status_code == 400, refused.text


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_lock_keeps_the_others_out_until_released_overridden_or_expired(made: tuple[TestClient, World]) -> None:
    client, world = made
    manager, editor = login_as(client, world, "manager"), login_as(client, world, "editor")
    viewer = login_as(client, world, "viewer").headers
    did = _container(client, world, editor, {"title": "Plan"}, b"plan")
    url = f"{BASE}/projects/{world.project_id}/containers/{did}"
    lock = f"{url}/lock"

    assert client.put(lock, json={}, headers=viewer).status_code == 403
    assert client.put(lock, json={"minutes": 0}, headers=editor.headers).status_code == 400
    assert client.put(lock, json={"minutes": 1441}, headers=editor.headers).status_code == 400
    taken = client.put(lock, json={"minutes": 30, "note": "Ritar om"}, headers=editor.headers)
    assert taken.status_code == 200, taken.text
    held = taken.json()["lock"]
    assert (held["held_by"], held["note"], held["mine"]) == ("editor", "Ritar om", True)
    assert held["since"] < held["until"]
    assert "unlock" in taken.json()["actions"] and "update" in taken.json()["actions"]

    # The others see who holds it and are kept out, the manager too, with 423 before If-Match.
    seen = client.get(url, headers=manager.headers).json()
    assert seen["lock"]["held_by"] == "editor" and not seen["lock"]["mine"] and seen["actions"] == ["unlock"]
    assert client.get(url, headers=viewer).json()["actions"] == []
    for method, path, body in (
        ("PATCH", url, {"title": "Late"}),
        ("POST", f"{url}/transitions", {"to": "shared"}),
        ("POST", f"{url}/versions", {"file": {"file_name": "f.txt", "size_in_bytes": 1}}),
        ("PUT", lock, {}),
    ):
        refused = client.request(method, path, json=body, headers={**manager.headers, "If-Match": '"x"'})
        assert refused.status_code == 423, (method, path, refused.text)
        assert (refused.json()["code"], refused.json()["field"], refused.json()["held_by"]) == (
            "locked",
            "lock",
            "editor",
        )
    back = f"{BASE}/documents/{did}/revert"
    earlier = {"version_index": 1, "base_version_index": 1}
    refused = client.post(back, json=earlier, headers=manager.headers)
    assert refused.status_code == 423 and refused.json()["held_by"] == "editor", refused.text
    assert client.post(back, json=earlier, headers=editor.headers).status_code == 422, "the holder is not kept out"
    assert client.delete(lock, headers=viewer).status_code == 403

    # The holder writes, renews it and releases it.
    patched = client.patch(url, json={"title": "Plan A"}, headers={**editor.headers, "If-Match": taken.headers["ETag"]})
    assert patched.status_code == 200, patched.text
    renewed = client.put(lock, json={"minutes": 60}, headers=editor.headers)
    assert renewed.json()["lock"]["until"] > held["until"]
    released = client.delete(lock, headers=editor.headers)
    assert released.status_code == 200 and released.json()["lock"] is None
    assert client.delete(lock, headers=editor.headers).status_code == 200, "nothing to release"

    # A manager overrides one; the journal tells it, to those who see the work in progress.
    client.put(lock, json={}, headers=editor.headers)
    overridden = client.delete(lock, headers=manager.headers)
    assert overridden.status_code == 200 and overridden.json()["lock"] is None
    journal = client.get(f"{url}/journal", headers=editor.headers).json()
    assert [(j["action"], j["outcome"], j["reason"]) for j in journal if j["action"] in ("locked", "unlocked")] == [
        ("locked", None, "Ritar om"),
        ("unlocked", "released", None),
        ("locked", None, None),
        ("unlocked", "overridden", None),
    ]

    # An expired lock binds nobody, and the cleaner deletes it.
    client.put(lock, json={"minutes": 5}, headers=editor.headers)
    postgres = client.app.state.postgres  # type: ignore[attr-defined]
    client.portal.call(  # type: ignore[union-attr]
        postgres.execute,
        "UPDATE container_locks SET expires_at = '2000-01-01T00:00:00.000Z' WHERE document_id = $1",
        did,
    )
    assert client.get(url, headers=manager.headers).json()["lock"] is None
    etag = _etag(client, url, manager.headers)
    assert client.patch(url, json={"title": "Plan B"}, headers={**manager.headers, "If-Match": etag}).status_code == 200
    assert client.portal.call(delete_expired, postgres) >= 1  # type: ignore[union-attr]
    assert client.portal.call(postgres.run, "SELECT 1 FROM container_locks") == []  # type: ignore[union-attr]


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_lock_keeps_a_step_patch_out(made: tuple[TestClient, World]) -> None:
    client, world = made
    manager, editor = login_as(client, world, "manager"), login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    did = first_version(client, editor, world)["document_id"]
    lock = f"{BASE}/projects/{world.project_id}/containers/{did}/lock"
    file = {"file_name": "a.ifc", "session_file_id": "f", "document_id": did}
    url = new_version_session(client, editor, world, file)
    assert client.put(lock, json={}, headers=manager.headers).status_code == 200, "a document uploaded as usual"
    refused = send(client, editor, url, patch_body(did, PATCHED, RESULT))
    assert refused.status_code == 423 and refused.json()["held_by"] == "manager", refused.text
    assert client.delete(lock, headers=manager.headers).status_code == 200
    taken = send(client, editor, url, patch_body(did, PATCHED, RESULT))
    assert completion_status(taken) == 200, taken.text
