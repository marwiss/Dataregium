# This file was generated with the assistance of an AI coding tool.
"""The server's signature on a container revision's status (ADR 0039, F265 a): a manager has a shared or published
revision signed once per state, every member who sees it reads it, and anyone verifies it with the published key."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from opencde.kpl import signing
from opencde.main import create_app
from opencde.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.test_containers import _uploaded

pytestmark = pytest.mark.integration


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World]]:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_manager_has_a_shared_and_then_a_published_revision_signed(made: tuple[TestClient, World]) -> None:
    client, world = made
    manager = login_as(client, world, "manager")
    editor = login_as(client, world, "editor")
    viewer = login_as(client, world, "viewer").headers
    base = f"/documents/1.0/projects/{world.project_id}"
    body = {"title": "Plan", "file": {"file_name": "plan.pdf", "size_in_bytes": 4}}
    created = client.post(f"{base}/containers", json=body, headers=editor.headers)
    assert created.status_code == 201, created.text
    url = created.headers["Location"].removeprefix("http://testserver")
    did = created.json()["container"]["document_id"]
    _uploaded(client, editor, created.json()["upload"], b"plan")
    (revision,) = client.get(f"{url}/revisions", headers=editor.headers).json()
    signature = f"{url}/revisions/{revision['revision_id']}/signature"

    in_work = client.post(signature, headers=manager.headers)
    assert in_work.status_code == 409, "a revision in work is not signed"
    assert client.get(signature, headers=viewer).status_code == 404, "a viewer does not see work in progress"

    etag = client.get(url, headers=editor.headers).headers["ETag"]
    shared = client.post(f"{url}/transitions", json={"to": "shared"}, headers={**editor.headers, "If-Match": etag})
    assert shared.status_code == 200, shared.text
    assert client.get(signature, headers=viewer).status_code == 404, "not signed yet"
    assert client.post(signature, headers=editor.headers).status_code == 403, "an editor does not have it signed"
    signed = client.post(signature, headers=manager.headers)
    assert signed.status_code == 201, signed.text
    answer = signed.json()
    assert answer["algorithm"] == "Ed25519" and set(answer) == {
        "key_id",
        "algorithm",
        "signed",
        "signature",
        "signed_at",
    }
    text = json.loads(answer["signed"])
    assert next(iter(text)) == "code" and answer["signed"] == signing.canonical(text), "RFC 8785, keys sorted"
    assert text == {
        "kind": "container_revision_status",
        "v": 1,
        "server": text["server"],
        "project_id": world.project_id,
        "document_id": did,
        "information_id": text["information_id"],
        "revision_id": revision["revision_id"],
        "revision_number": 1,
        "code": "P01",
        "status": None,
        "state": "shared",
        "version_index": 1,
        "files": [{"file_name": "plan.pdf", "sha256": hashlib.sha256(b"plan").hexdigest()}],
        "user": {"id": "manager", "name": text["user"]["name"]},
        "key_id": answer["key_id"],
        "signed_at": answer["signed_at"],
    }
    assert client.post(signature, headers=manager.headers).status_code == 409, "once per state"

    keys = client.get("/documents/1.0/signing-key").json()["keys"]
    (key,) = [k for k in keys if k["key_id"] == answer["key_id"]]
    assert signing.verify(key["public_key"], answer["signed"], answer["signature"])
    assert not signing.verify(key["public_key"], answer["signed"].replace("P01", "P02"), answer["signature"])
    assert client.get("/kpl/1.0/signing-key").json()["keys"] == keys, "one key for verifikat and revisions"
    key_set = client.get("/documents/1.0/jwks")
    assert key_set.headers["content-type"] == "application/jwk-set+json"
    assert key_set.json() == signing.jwks(keys), "the same keys as a JWK Set, without a sign-in"
    assert client.get(signature, headers=viewer).json() == answer

    etag = client.get(url, headers=manager.headers).headers["ETag"]
    published = client.post(
        f"{url}/transitions", json={"to": "published"}, headers={**manager.headers, "If-Match": etag}
    )
    assert published.status_code == 200, published.text
    again = client.post(signature, headers=manager.headers)
    assert again.status_code == 201, "a new state is signed anew"
    assert json.loads(again.json()["signed"])["state"] == "published"
    assert client.get(signature, headers=viewer).json() == again.json(), "the latest"

    journal = client.get(f"{url}/journal", headers=viewer).json()
    assert [(j["action"], j["to_state"], j["code"]) for j in journal if j["action"] == "signed"] == [
        ("signed", "shared", "P01"),
        ("signed", "published", "C01"),
    ], "every member reads that it was signed"
    outsider = login_as(client, world, "outsider").headers
    assert client.get(signature, headers=outsider).status_code == 404
    assert client.post(signature, headers=outsider).status_code == 404
    other = f"{url}/revisions/{'0' * 32}/signature"
    assert client.post(other, headers=manager.headers).status_code == 404
