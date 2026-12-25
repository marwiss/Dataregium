# This file was generated with the assistance of an AI coding tool.
"""The modelling operations over REST, ``/model-ops/1.0`` (ADR 0036 step 2), against a real store and the BIM
functions: an editor opens a change set on an uploaded model, adds a wall and a door, tries them with the GlobalIds
derived from the change set's id, proposes the change set and finds the same GlobalIds in the trial a person
approves. The steps' count is the ETag; a viewer and an outsider reach nothing; the eleventh open change set is 409.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings
from dataregium.store.jobs.drafts import MAX_OPEN
from tests.integration.conftest import bim_settings
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.helpers import Session
from tests.integration.test_ifc_proposal import tried
from tests.integration.test_ifc_validation import MODEL, WALLS, checked, upload
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.security, pytest.mark.both_stores]
pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
ifc_model_ops = pytest.importorskip("ifc_model_ops", reason="the ifc-db extra is not installed")

SETS = "/model-ops/1.0/change-sets"
WALL = {"tool": "create_wall", "start": [0, 0], "end": [4, 0], "thickness": 0.2, "height": 3, "name": "New wall"}
DOOR = {"tool": "create_opening", "wall_id": "new-1", "offset": 1, "width": 0.9, "height": 2.1, "sill": 0,
        "fill": "door"}  # fmt: skip
DOCUMENT = {"tool": "set_document", "ids": [WALLS[0]], "name": "Specification", "location": "https://example.org/s.pdf"}


@pytest.fixture
def ifc_client(settings: Settings, clean_database: None, tmp_path: Any) -> Iterator[tuple[TestClient, World]]:
    settings = bim_settings(settings)
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


def _model(client: TestClient, world: World, editor: Session) -> str:
    web_sign_in(client, world, "editor")  # the upload page asks for a browser session
    version = upload(client, world, editor, "three_walls_gtin.ifc", MODEL.read_bytes())
    assert checked(client, editor, version)["ifc_validation_status"] == ["passed"]
    return version["document_id"]


def _trial(client: TestClient, session: Session, changeset_id: str) -> dict[str, Any]:
    deadline = time.monotonic() + 300
    while True:
        response = client.get(f"{SETS}/{changeset_id}/try", headers=session.headers)
        assert response.status_code == 200, response.text
        if response.json()["state"] != "running":
            return response.json()
        assert time.monotonic() < deadline, "the trial did not finish in time"
        time.sleep(0.5)


def test_a_change_set_is_opened_tried_and_proposed_with_derived_global_ids(
    ifc_client: tuple[TestClient, World],
) -> None:
    client, world = ifc_client
    editor = login_as(client, world, "editor")
    viewer = login_as(client, world, "viewer")
    outsider = login_as(client, world, "outsider")
    document_id = _model(client, world, editor)
    assert client.get("/.well-known/dataregium").json()["extensions"]["model_ops"]["enabled"] is True

    opening = {"document_id": document_id, "version_index": None}
    assert client.post(SETS, json=opening).status_code == 401
    assert client.post(SETS, json=opening, headers=viewer.headers).status_code == 403, "a viewer adds no documents"
    assert client.post(SETS, json=opening, headers=outsider.headers).status_code == 404
    opened = client.post(SETS, json=opening, headers=editor.headers)
    assert opened.status_code == 201, opened.text
    assert opened.headers["etag"] == '"0"'
    body = opened.json()
    handle = body["changeset_id"]
    assert opened.headers["location"] == f"{SETS}/{handle}"
    assert body["base"] == {"document_id": document_id, "version_index": 1} and body["count"] == 0
    assert body["max_steps"] == 200 and body["trial_url"] == f"{SETS}/{handle}/try"
    one = f"{SETS}/{handle}"

    added = client.post(f"{one}/steps", json={"ops": [WALL, DOOR]}, headers={**editor.headers, "If-Match": '"0"'})
    assert added.status_code == 200, added.text
    assert added.headers["etag"] == '"2"'
    assert [(step["index"], step["tool"], step["refs"]) for step in added.json()["steps"]] == [
        (1, "create_wall", ["new-1"]),
        (2, "create_opening", ["new-2"]),
    ]
    stale = client.post(f"{one}/steps", json={"ops": [DOCUMENT]}, headers={**editor.headers, "If-Match": '"0"'})
    assert stale.status_code == 412 and stale.json()["code"] == "version_conflict" and stale.json()["steps"] == 2
    bad = client.post(f"{one}/steps", json={"ops": [DOCUMENT, {"tool": "drop_database"}]}, headers=editor.headers)
    assert bad.status_code == 400 and bad.json()["field"] == "ops[1]", bad.text
    assert "drop_database" not in bad.text
    assert client.get(one, headers=editor.headers).json()["count"] == 2, "none of a refused call's steps is added"
    for other in (viewer, outsider):
        assert client.get(one, headers=other.headers).status_code == 404, "a change set is its user's alone"
        assert client.post(f"{one}/try", headers=other.headers).status_code == 404

    started = client.post(f"{one}/try", headers={**editor.headers, "If-Match": '"2"'})
    assert started.status_code == 202, started.text
    assert started.json()["status_url"] == f"{one}/try" and started.json()["steps"] == 2
    trial = _trial(client, editor, handle)
    assert trial["state"] == "done", trial
    result = trial["result"]
    assert result["failed"] is None and result["applied"] == 2
    assert result["created"]["new-1"] == ifc_model_ops.derived_global_id(handle, 1, 1), "derived from the id"
    assert set(result["created"]) == {"new-1", "new-2"}

    assert (
        client.post(f"{one}/proposals", json={"mode": "commit", "title": "A wall"}, headers=editor.headers).status_code
        == 403
    ), "a person approves (F246 a)"
    proposed = client.post(f"{one}/proposals", json={"title": "A wall with a door"}, headers=editor.headers)
    assert proposed.status_code == 201, proposed.text
    proposal = proposed.json()
    assert proposal["state"] == "queued" and proposal["ops"] == 2
    report = tried(client, editor, proposal["proposal_url"])
    assert report["state"] == "clean", report
    assert report["created"] == result["created"], "the trial a person approves made the same GlobalIds"
    assert client.get(one, headers=editor.headers).json()["topic_guid"] == proposal["topic_guid"]

    removed = client.delete(f"{one}/steps/last", headers={**editor.headers, "If-Match": '"2"'})
    assert removed.status_code == 200 and removed.headers["etag"] == '"1"'
    assert removed.json()["removed"]["tool"] == "create_opening"
    assert client.get(f"{one}/try", headers=editor.headers).json()["state"] == "none", "the steps changed"
    assert client.delete(one, headers=viewer.headers).status_code == 404
    assert client.delete(one, headers=editor.headers).status_code == 204
    assert client.get(one, headers=editor.headers).status_code == 404


def test_the_most_open_change_sets_are_listed_when_one_more_is_opened(ifc_client: tuple[TestClient, World]) -> None:
    client, world = ifc_client
    editor = login_as(client, world, "editor")
    document_id = _model(client, world, editor)
    opening = {"document_id": document_id, "version_index": 1}
    handles = []
    for _ in range(MAX_OPEN):
        opened = client.post(SETS, json=opening, headers=editor.headers)
        assert opened.status_code == 201, opened.text
        handles.append(opened.json()["changeset_id"])
    refused = client.post(SETS, json=opening, headers=editor.headers)
    assert refused.status_code == 409 and refused.json()["code"] == "conflict", refused.text
    listed = refused.json()["open"]
    assert sorted(row["changeset_id"] for row in listed) == sorted(handles)
    assert all(row["document_id"] == document_id and row["count"] == 0 for row in listed)
    assert client.delete(f"{SETS}/{handles[0]}", headers=editor.headers).status_code == 204
    assert client.post(SETS, json=opening, headers=editor.headers).status_code == 201, "closing one makes room"
    missing = client.post(SETS, json={"document_id": document_id, "version_index": 9}, headers=editor.headers)
    assert missing.status_code == 404
    extra = client.post(SETS, json={**opening, "mode": "commit"}, headers=editor.headers)
    assert extra.status_code in (400, 422), "a field the form does not have is refused"
