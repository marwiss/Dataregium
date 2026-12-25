# This file was generated with the assistance of an AI coding tool.
"""The authority's decision on a container revision (F277 a, SA-285): a manager records it once under If-Match, the
server signs it, every member who sees the revision reads it, and the journal says it was decided."""

from __future__ import annotations

import json
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from dataregium.kpl import signing
from dataregium.main import create_app
from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.test_containers import _uploaded

pytestmark = pytest.mark.integration

DECISION = {
    "case_number": "BN 2026-123",
    "outcome": "supplement_requested",
    "decided_on": "2026-12-18",
    "authority": "Building committee",
    "note": "A fire safety description is missing.",
}


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World]]:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_manager_records_the_authoritys_decision_once(made: tuple[TestClient, World]) -> None:
    client, world = made
    manager = login_as(client, world, "manager").headers
    editor = login_as(client, world, "editor")
    viewer = login_as(client, world, "viewer").headers
    base = f"/documents/1.0/projects/{world.project_id}"
    body = {"title": "Permit drawings", "file": {"file_name": "plan.pdf", "size_in_bytes": 4}}
    created = client.post(f"{base}/containers", json=body, headers=editor.headers)
    assert created.status_code == 201, created.text
    url = created.headers["Location"].removeprefix("http://testserver")
    did = created.json()["container"]["document_id"]
    _uploaded(client, editor, created.json()["upload"], b"plan")
    etag = client.get(url, headers=editor.headers).headers["ETag"]
    shared = client.post(f"{url}/transitions", json={"to": "shared"}, headers={**editor.headers, "If-Match": etag})
    assert shared.status_code == 200, shared.text
    (revision,) = client.get(f"{url}/revisions", headers=editor.headers).json()
    decision = f"{url}/revisions/{revision['revision_id']}/decision"
    assert client.get(decision, headers=viewer).status_code == 404, "none yet"

    etag = client.get(url, headers=manager).headers["ETag"]
    assert client.post(decision, json=DECISION, headers=manager).status_code == 428
    assert client.post(decision, json=DECISION, headers={**manager, "If-Match": '"stale"'}).status_code == 412
    refused = client.post(decision, json=DECISION, headers={**editor.headers, "If-Match": etag})
    assert refused.status_code == 403, "only a manager records it"
    for wrong in ({**DECISION, "decided_on": "2026-02-30"}, {**DECISION, "outcome": "maybe"}, {**DECISION, "x": 1}):
        assert client.post(decision, json=wrong, headers={**manager, "If-Match": etag}).status_code == 400
    made_ = client.post(decision, json=DECISION, headers={**manager, "If-Match": etag})
    assert made_.status_code == 201, made_.text
    answer = made_.json()
    assert {key: answer[key] for key in DECISION} == DECISION and answer["decided_by"] == "manager"
    text = json.loads(answer["signature"]["signed"])
    assert text["kind"] == "container_revision_decision" and text["v"] == 1
    assert (text["document_id"], text["revision_id"], text["code"], text["outcome"]) == (
        did,
        revision["revision_id"],
        "P01",
        "supplement_requested",
    )
    keys = client.get("/documents/1.0/signing-key").json()["keys"]
    (key,) = [k for k in keys if k["key_id"] == answer["signature"]["key_id"]]
    assert signing.verify(key["public_key"], answer["signature"]["signed"], answer["signature"]["signature"])

    etag = client.get(url, headers=manager).headers["ETag"]  # it can no longer be put in the trash, so it is another
    again = client.post(decision, json={**DECISION, "outcome": "granted"}, headers={**manager, "If-Match": etag})
    assert again.status_code == 409 and again.json()["code"] == "conflict", "once"
    assert client.get(decision, headers=viewer).json() == answer, "every member who sees the revision"
    journal = client.get(f"{url}/journal", headers=viewer).json()
    assert [(j["action"], j["outcome"]) for j in journal if j["action"] == "decided"] == [
        ("decided", "supplement_requested")
    ]
    outsider = login_as(client, world, "outsider").headers
    assert client.get(decision, headers=outsider).status_code == 404
    assert client.post(decision, json=DECISION, headers={**outsider, "If-Match": etag}).status_code == 404
    other = f"{url}/revisions/{'0' * 32}/decision"
    assert client.post(other, json=DECISION, headers={**manager, "If-Match": etag}).status_code == 404
