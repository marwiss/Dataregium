# This file was generated with the assistance of an AI coding tool.
"""Heavy work on a model as runs (ADR 0043) on PostgreSQL and the BIM functions: a change set is tried without anybody
else seeing it, the same one is proposed on a topic, a version is checked again, a run is cancelled in the queue, and
an administrator turns the runs off in a project."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings
from dataregium.store.jobs.runs import MAX_UNFINISHED
from tests.integration.conftest import bim_settings
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
from tests.integration.helpers import Session
from tests.integration.test_ifc_proposal import change_set, tried
from tests.integration.test_ifc_validation import MODEL, WALLS, checked, upload
from tests.integration.test_web_signin import web_sign_in

pytestmark = [
    pytest.mark.integration,
    pytest.mark.security,
    pytest.mark.parametrize("store_kind", ["postgres"], indirect=True),
]
pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World]]:
    settings = bim_settings(settings, ifc_runs_enabled=True)
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


def _renamed(document_id: str, name: str) -> dict[str, Any]:
    change = {"guid": WALLS[0], "attribute": "Name", "op": "set", "old": "YVT-A", "new": name}
    return json.loads(change_set(document_id, change))


def _over(client: TestClient, session: Session, url: str) -> dict[str, Any]:
    deadline = time.monotonic() + 300
    while True:
        response = client.get(url, headers=session.headers)
        assert response.status_code == 200, response.text
        if response.json()["state"] not in ("queued", "running"):
            assert "retry-after" not in response.headers
            return response.json()
        assert response.headers["retry-after"] == "5"
        assert time.monotonic() < deadline, "the run did not finish in time"
        time.sleep(0.5)


def test_a_change_is_tried_in_private_and_then_proposed(made: tuple[TestClient, World]) -> None:
    client, world = made
    editor, manager = login_as(client, world, "editor"), login_as(client, world, "manager")
    viewer, outsider = login_as(client, world, "viewer"), login_as(client, world, "outsider")
    web_sign_in(client, world, "editor")
    version = upload(client, world, editor, "three_walls_gtin.ifc", MODEL.read_bytes())
    assert checked(client, editor, version)["ifc_validation_status"] == ["passed"]
    document_id = version["document_id"]
    base = f"/documents/1.0/projects/{world.project_id}/ifc-runs"
    offered = client.get("/.well-known/dataregium").json()["extensions"]["ifc_runs"]
    assert offered["enabled"] is True and offered["url"] == "/documents/1.0/projects/{project_id}/ifc-runs"

    may = client.get(base, headers=editor.headers).json()
    assert may["allowed"] is True and "reason" not in may and may["runs"] == []
    assert may["limits"]["change"]["max_file_bytes"] > 100_000_000 and may["limits"]["check"]["max_seconds"] == 300
    order = {"kind": "change", "propose": False, "change_set": _renamed(document_id, "Tried")}
    assert client.post(base, json=order).status_code == 401
    assert client.get(base, headers=outsider.headers).status_code == 404
    assert client.post(base, json=order, headers=outsider.headers).status_code == 404
    no = client.get(base, headers=viewer.headers).json()
    assert no["allowed"] is False and no["reason"] == "role"
    refused = client.post(base, json=order, headers=viewer.headers)
    assert refused.status_code == 403 and refused.json()["reason"] == "role"
    for wrong, field in (
        ({**order, "change_set": {"base": 1}}, "change_set"),
        ({**order, "propose": True}, "title"),
        ({**order, "change_set": _renamed(world.project_id, "x")}, "change_set"),
        ({"kind": "check", "document_id": document_id, "version_index": 9}, "document_id"),
    ):
        answer = client.post(base, json=wrong, headers=editor.headers)
        assert answer.status_code == 400 and answer.json()["field"] == field, answer.text
    assert client.post(base, json={"kind": "compare"}, headers=editor.headers).status_code == 400

    ordered = client.post(base, json=order, headers=editor.headers)
    assert ordered.status_code == 202, ordered.text
    run = ordered.json()
    assert ordered.headers["location"] == run["url"] and run["version_index"] == 1
    again = client.post(base, json=order, headers=editor.headers).json()
    assert again["run_id"] == run["run_id"], "the same order twice is one run"
    url = f"{base}/{run['run_id']}"
    for other in (viewer, outsider):
        assert client.get(url, headers=other.headers).status_code == 404
        assert client.delete(url, headers=other.headers).status_code == 404
    done = _over(client, editor, url)
    assert done["state"] == "done", done
    assert done["trial"]["state"] == "clean" and done["trial"]["applied"] == 1 and "commit" not in done["trial"]
    assert "result" not in done and "error" not in done
    assert client.get(url, headers=manager.headers).json()["trial"]["applied"] == 1, "a manager sees it"
    assert client.get(base, headers=viewer.headers).json()["runs"] == []
    assert [one["run_id"] for one in client.get(base, headers=manager.headers).json()["runs"]] == [run["run_id"]]
    assert client.get(f"{base}?mine=true", headers=manager.headers).json()["runs"] == []
    topics = f"/bcf/3.0/projects/{world.project_id}/topics"
    assert client.get(topics, headers=viewer.headers).json() == [], "a trial makes no topic"
    folder = Path(client.app.state.storage.root) / "runs"  # type: ignore[attr-defined]
    assert not folder.exists() or not list(folder.iterdir()), "its file is gone"

    proposed = client.post(
        base,
        json={**order, "propose": True, "title": "Rename a wall", "description": "As tried"},
        headers=editor.headers,
    )
    assert proposed.status_code == 202, proposed.text
    body = proposed.json()
    assert body["run_id"] != run["run_id"]
    topic = body["result"]["topic_guid"]
    ended = _over(client, editor, f"{base}/{body['run_id']}")
    assert ended["state"] == "done" and "trial" not in ended
    trial = tried(client, viewer, f"{topics}/{topic}/ifc-proposal")
    assert trial["state"] == "clean" and body["result"]["proposal_url"].endswith(f"/topics/{topic}/ifc-proposal")
    assert client.get(f"{topics}/{topic}", headers=viewer.headers).json()["title"] == "Rename a wall"
    assert client.delete(f"{base}/{body['run_id']}", headers=editor.headers).status_code == 204
    assert _over(client, editor, f"{base}/{body['run_id']}")["state"] == "done", "what is over stays as it is"


def test_a_check_is_made_again_a_run_is_cancelled_and_a_project_says_no(made: tuple[TestClient, World]) -> None:
    client, world = made
    editor = login_as(client, world, "editor")
    admin = login_with_scope(client, world, "admin", "profile admin")
    web_sign_in(client, world, "editor")
    version = upload(client, world, editor, "three_walls_gtin.ifc", MODEL.read_bytes())
    checked(client, editor, version)
    document_id = version["document_id"]
    base = f"/documents/1.0/projects/{world.project_id}/ifc-runs"

    check = {"kind": "check", "document_id": document_id, "version_index": 1}
    ordered = client.post(base, json=check, headers=editor.headers)
    assert ordered.status_code == 202, ordered.text
    assert _over(client, editor, f"{base}/{ordered.json()['run_id']}")["state"] == "done"
    report = client.get(ordered.json()["result"]["validation_url"], headers=editor.headers)
    assert report.status_code == 200 and report.json()["status"] == "passed"

    orders = [
        {"kind": "change", "propose": False, "change_set": _renamed(document_id, f"Name {n}")}
        for n in range(MAX_UNFINISHED + 1)
    ]
    queued = [client.post(base, json=order, headers=editor.headers) for order in orders]
    assert [answer.status_code for answer in queued] == [202] * MAX_UNFINISHED + [409]
    assert queued[-1].json()["max_unfinished"] == MAX_UNFINISHED
    last = f"{base}/{queued[-2].json()['run_id']}"
    waiting = client.get(last, headers=editor.headers).json()
    assert waiting["state"] == "queued" and waiting["position"] >= 1, waiting
    assert client.delete(last, headers=editor.headers).status_code == 204
    cancelled = client.get(last, headers=editor.headers).json()
    assert cancelled["state"] == "cancelled" and "trial" not in cancelled and "position" not in cancelled
    for answer in queued[: MAX_UNFINISHED - 1]:
        assert _over(client, editor, f"{base}/{answer.json()['run_id']}")["state"] == "done"

    settings_url = f"/admin/api/projects/{world.project_id}"
    assert client.get(settings_url, headers=admin.headers).json()["ifc_runs"] is True
    off = client.patch(settings_url, json={"ifc_runs": False}, headers=admin.headers)
    assert off.status_code == 200 and off.json()["ifc_runs"] is False, off.text
    assert client.get(base, headers=editor.headers).json()["reason"] == "off"
    refused = client.post(base, json=check, headers=editor.headers)
    assert refused.status_code == 403 and refused.json()["reason"] == "off"
