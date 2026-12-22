# This file was generated with the assistance of an AI coding tool.
"""The elements' statuses on site (F278 a, SA-285): a contributor records an element's status of the template's
codes on an information model, a retry with the same client_id adds nothing, and every member reads the journal in
pages by a cursor."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from opencde.main import create_app
from opencde.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as

pytestmark = pytest.mark.integration

WALL = "2O2Fr$t4X7Zf8NOew3FLOH"
CLIENT_ID = "6f1c2a7e-3b4d-4e5f-8a9b-0c1d2e3f4a5b"


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World]]:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_an_elements_status_is_recorded_once_and_read_by_every_member(made: tuple[TestClient, World]) -> None:
    client, world = made
    editor = login_as(client, world, "editor").headers
    contributor = login_as(client, world, "contributor").headers
    viewer = login_as(client, world, "viewer").headers
    base = f"/documents/1.0/projects/{world.project_id}"
    model = client.post(f"{base}/information-models", json={"name": "House A"}, headers=editor)
    assert model.status_code == 201, model.text
    url = f"{base}/information-models/{model.json()['model_id']}/element-status"
    assert client.get(url, headers=viewer).json() == {"items": [], "next": "0"}

    entry = {"global_id": WALL, "status": "installed", "at": "2026-12-18T09:30:00+01:00", "client_id": CLIENT_ID}
    added = client.post(url, json=entry, headers=contributor)
    assert added.status_code == 201, added.text
    assert added.json() == {
        "global_id": WALL,
        "status": "installed",
        "at": "2026-12-18T08:30:00.000Z",
        "recorded_at": added.json()["recorded_at"],
        "by": "contributor",
        "team_id": None,
        "team_name": None,
        "note": None,
    }
    retried = client.post(url, json={**entry, "status": "inspected"}, headers=contributor)
    assert retried.status_code == 200 and retried.json() == added.json(), "the same client_id adds nothing"
    again = client.post(url, json=entry, headers=editor)
    assert again.status_code == 201, "the client_id is the writer's own"
    assert client.post(url, json={**entry, "client_id": CLIENT_ID[:-1] + "c"}, headers=viewer).status_code == 403

    unknown = client.post(url, json={**entry, "status": "painted"}, headers=contributor)
    assert unknown.status_code == 400 and unknown.json()["code"] == "validation_error", unknown.text
    assert unknown.json()["field"] == "status"
    for wrong in (
        {**entry, "global_id": "not-a-guid"},
        {**entry, "client_id": "6f1c2a7e-3b4d-1e5f-8a9b-0c1d2e3f4a5b"},  # a UUID v1
        {**entry, "at": "2026-12-18T09:30:00"},  # no offset
        {**entry, "note": "x" * 4001},
        {**entry, "extra": 1},
    ):
        assert client.post(url, json=wrong, headers=contributor).status_code == 400, wrong

    page = client.get(url, headers=viewer).json()
    assert [(item["by"], item["status"]) for item in page["items"]] == [
        ("contributor", "installed"),
        ("editor", "installed"),
    ]
    first = client.get(url, params={"limit": 1}, headers=viewer).json()
    rest = client.get(url, params={"since": first["next"]}, headers=viewer).json()
    assert [item["by"] for item in first["items"] + rest["items"]] == ["contributor", "editor"]
    assert client.get(url, params={"since": page["next"]}, headers=viewer).json() == {
        "items": [],
        "next": page["next"],
    }

    outsider = login_as(client, world, "outsider").headers
    assert client.get(url, headers=outsider).status_code == 404
    assert client.post(url, json=entry, headers=outsider).status_code == 404
    other = f"{base}/information-models/{'0' * 32}/element-status"
    assert client.get(other, headers=viewer).status_code == 404
