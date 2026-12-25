# This file was generated with the assistance of an AI coding tool.
"""Information requirements on PostgreSQL (ADR 0035, F241, F242 c, F244; step 10 d2; K15): a manager sets the
project's PIR and a team's EIR; a container's revision has those of its scope with their results, the team adds one
or takes one out with a reason while in wip, sharing freezes the set, and the next revision inherits the choices."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.bootstrap import make_postgres
from dataregium.main import create_app
from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
from tests.integration.test_containers import _document, _uploaded
from tests.integration.test_web_signin import web_sign_in

pytestmark = pytest.mark.integration

WHEN = "2026-12-03T10:00:00.000Z"
CHECKED = """
INSERT INTO validations (id, project_id, version_id, storage_key, file_name, state, created_at, fields)
SELECT 'check-' || v.id, d.project_id, v.id, v.storage_key, v.file_name, 'done', $2, $3::jsonb
FROM document_versions v JOIN documents d ON d.document_id = v.document_id
WHERE v.document_id = $1 AND v.version_index = 1
"""


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World, Settings]]:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world, settings


def _checked(settings: Settings, document_id: str, ids_document_id: str) -> None:
    """The check of the container's first version, as the IFC module keeps it: two schema issues, and the
    specification "Walls" of the IDS container failed."""
    checks = [
        {"name": "schema", "state": "done", "ruleset": "IFC4", "issue_count": 2},
        {
            "name": "ids",
            "state": "done",
            "ruleset": "IDS",
            "issue_count": 1,
            "documents": [{"document_id": ids_document_id, "version_index": 1}],
            "specifications": [{"document_id": ids_document_id, "name": "Walls", "status": "failed"}],
        },
    ]
    fields = {"checked_at": WHEN, "issue_count": 3, "error_count": 3, "checks": json.dumps(checks)}

    async def write() -> None:
        postgres = make_postgres(settings)
        assert postgres is not None
        try:
            await postgres.execute(CHECKED, document_id, WHEN, fields)
        finally:
            await postgres.close()

    asyncio.run(write())


def _by_code(answer: dict[str, Any]) -> dict[str, tuple[str, bool, str, str | None]]:
    return {e["code"]: (e["source"], e["applies"], e["status"], e["detail"]) for e in answer["requirements"]}


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_requirements_reach_a_revision_and_freeze_with_it(made: tuple[TestClient, World, Settings]) -> None:
    client, world, settings = made
    manager = login_as(client, world, "manager").headers
    editor = login_as(client, world, "editor")
    viewer = login_as(client, world, "viewer").headers
    web_sign_in(client, world, "editor")
    ids = _document(client, world, editor, "walls.ids")
    administrator = login_with_scope(client, world, "manager", "profile bcf project")
    teams = f"/manage/1.0/projects/{world.project_id}/teams"
    walls = {"name": "Walls", "responsible": "editor", "members": [], "ids_document_id": ids}
    team = client.post(teams, json=walls, headers=administrator.headers)
    assert team.status_code == 201, team.text
    team_id = team.json()["id"] if "id" in team.json() else team.json()["team_id"]
    base = f"/documents/1.0/projects/{world.project_id}"
    listed = f"{base}/information-requirements"

    def made_requirement(body: dict[str, Any], headers: dict[str, str] = manager) -> Any:
        return client.post(listed, json=body, headers=headers)

    step = made_requirement({"level": "PIR", "code": "PIR-1", "title": "STEP", "check": {"kind": "step"}})
    assert step.status_code == 201, step.text
    assert step.json()["file_types"] == ["ifc"] and step.json()["actions"] == ["update", "retire"]
    schema = made_requirement({"level": "PIR", "code": "PIR-2", "title": "Schema", "check": {"kind": "ifc_schema"}})
    eir = {"level": "EIR", "team_id": team_id, "code": "EIR-1", "title": "Walls", "check": {"kind": "ids"}}
    unnamed = made_requirement(eir)
    assert (unnamed.status_code, unnamed.json()["field"]) == (400, "check"), "an ids check names its IDS container"
    eir["check"] = {"kind": "ids", "ids_document_id": ids}
    assert made_requirement(eir).status_code == 201
    rules = {"level": "PIR", "code": "PIR-3", "title": "Rules", "check": {"kind": "gherkin"}}
    gherkin = made_requirement({**rules, "container_types": ["drawing"]})
    assert gherkin.status_code == 201
    taken = made_requirement({**rules, "title": "Again"})
    assert taken.status_code == 409 and taken.json()["field"] == "code", taken.text
    assert made_requirement({**rules, "code": "X"}, editor.headers).status_code == 403
    teamed = made_requirement({**eir, "level": "PIR", "code": "Y"})
    assert (teamed.status_code, teamed.json()["field"]) == (400, "team_id"), "a PIR names no team"
    everyone = client.get(listed, headers=viewer)
    assert [r["code"] for r in everyone.json()] == ["PIR-1", "PIR-2", "PIR-3", "EIR-1"] and everyone.json()[0][
        "actions"
    ] == []

    body = {"title": "House", "file": {"file_name": "house.ifc", "size_in_bytes": 3}}
    container = client.post(f"{base}/containers", json=body, headers=editor.headers)
    assert container.status_code == 201, container.text
    document = container.json()["container"]["document_id"]
    _uploaded(client, editor, container.json()["upload"], b"one")
    url = f"{base}/containers/{document}"
    own = client.get(f"{url}/requirements", headers=editor.headers)
    assert own.status_code == 200 and own.json()["revision"]["state"] == "wip" and not own.json()["frozen"]
    assert _by_code(own.json()) == {
        "PIR-1": ("scope", True, "not_checked", None),
        "PIR-2": ("scope", True, "not_checked", None),
        "EIR-1": ("scope", True, "not_checked", None),
    }, "PIR-3 is for drawings"
    assert client.get(f"{url}/requirements", headers=viewer).status_code == 404, "wip is the team's"

    _checked(settings, document, ids)
    read = client.get(url, headers=editor.headers)
    assert read.json()["requirements_summary"] == {
        "passed": 1,
        "failed": 2,
        "not_checked": 0,
        "not_applicable": 0,
        "removed": 0,
    }
    assert "requirements" in read.json()["actions"]
    judged = client.get(f"{url}/requirements", headers=editor.headers)
    assert judged.headers["ETag"] == read.headers["ETag"], "the container's ETag, for PUT"
    assert _by_code(judged.json()) == {
        "PIR-1": ("scope", True, "passed", None),
        "PIR-2": ("scope", True, "failed", "2 issue(s) against the schema"),
        "EIR-1": ("scope", True, "failed", "Walls"),
    }
    assert judged.json()["requirements"][0]["checked_at"] == WHEN

    choose = f"{url}/requirements/{schema.json()['requirement_id']}"
    assert client.put(choose, json={"applies": False}, headers=editor.headers).status_code == 428
    no_reason = client.put(
        choose, json={"applies": False}, headers={**editor.headers, "If-Match": read.headers["ETag"]}
    )
    assert (no_reason.status_code, no_reason.json()["field"]) == (400, "reason")
    removed = client.put(
        choose,
        json={"applies": False, "reason": "Checked by the client"},
        headers={**editor.headers, "If-Match": read.headers["ETag"]},
    )
    assert removed.status_code == 200 and removed.headers["ETag"] != read.headers["ETag"], removed.text
    assert _by_code(removed.json())["PIR-2"] == ("scope", False, "failed", "2 issue(s) against the schema")
    stale = client.put(choose, json={"applies": True}, headers={**editor.headers, "If-Match": read.headers["ETag"]})
    assert stale.status_code == 412
    added = client.put(
        f"{url}/requirements/{gherkin.json()['requirement_id']}",
        json={"applies": True},
        headers={**editor.headers, "If-Match": removed.headers["ETag"]},
    )
    assert added.status_code == 200 and _by_code(added.json())["PIR-3"][:2] == ("added", True), added.text
    assert _by_code(added.json())["PIR-3"][2] == "not_checked", "the server runs no gherkin rules"
    same = client.put(
        f"{url}/requirements/{gherkin.json()['requirement_id']}",
        json={"applies": True},
        headers={**editor.headers, "If-Match": added.headers["ETag"]},
    )
    assert same.headers["ETag"] == added.headers["ETag"], "a choice that changes nothing"
    journal = client.get(f"{url}/journal", headers=editor.headers).json()
    assert [(j["action"], j["requirement_id"], j["reason"]) for j in journal[-2:]] == [
        ("requirement_removed", schema.json()["requirement_id"], "Checked by the client"),
        ("requirement_added", gherkin.json()["requirement_id"], None),
    ]

    shared = client.post(
        f"{url}/transitions", json={"to": "shared"}, headers={**editor.headers, "If-Match": added.headers["ETag"]}
    )
    assert shared.status_code == 200, shared.text
    assert "requirements" not in shared.json()["actions"]
    frozen = client.get(f"{url}/requirements", headers=viewer)
    assert frozen.status_code == 200 and frozen.json()["frozen"] and frozen.json()["frozen_at"], frozen.text
    late = client.put(choose, json={"applies": True}, headers={**editor.headers, "If-Match": shared.headers["ETag"]})
    assert late.status_code == 409 and late.json()["state"] == "shared", late.text

    # A change of a requirement or its retirement reaches revisions in wip; a frozen one keeps what it had.
    one = f"{listed}/{step.json()['requirement_id']}"
    held = client.get(one, headers=manager)
    assert (
        client.patch(one, json={"title": "x"}, headers={**editor.headers, "If-Match": held.headers["ETag"]}).status_code
        == 403
    )
    renamed = client.patch(one, json={"title": "Readable STEP"}, headers={**manager, "If-Match": held.headers["ETag"]})
    assert renamed.status_code == 200 and renamed.json()["title"] == "Readable STEP", renamed.text
    assert client.delete(one, headers={**manager, "If-Match": held.headers["ETag"]}).status_code == 412
    assert client.delete(one, headers={**manager, "If-Match": renamed.headers["ETag"]}).status_code == 204
    assert [r["code"] for r in client.get(listed, headers=viewer).json()] == ["PIR-2", "PIR-3", "EIR-1"]
    retired = client.get(f"{listed}?retired=true", headers=viewer).json()
    assert (retired[0]["code"], retired[0]["retired"]) == ("PIR-1", True)
    kept = client.get(f"{url}/requirements?revision=1", headers=viewer).json()
    assert {e["code"]: e["title"] for e in kept["requirements"]}["PIR-1"] == "STEP", "frozen as it was shared"
    assert _by_code(kept)["PIR-1"][2] == "passed"

    reopened = client.post(
        f"{url}/transitions", json={"to": "wip"}, headers={**editor.headers, "If-Match": shared.headers["ETag"]}
    )
    assert reopened.status_code == 200 and reopened.json()["revision"]["number"] == 2
    following = client.get(f"{url}/requirements", headers=editor.headers).json()
    assert not following["frozen"] and following["revision"]["number"] == 2
    assert {code: entry[:2] for code, entry in _by_code(following).items()} == {
        "PIR-2": ("scope", False),
        "PIR-3": ("added", True),
        "EIR-1": ("scope", True),
    }, "the next revision inherits the choices; the retired one is gone"
    assert _by_code(following)["EIR-1"][2] == "not_checked", "the new revision has no version yet"
    outsider = login_as(client, world, "outsider").headers
    assert client.get(listed, headers=outsider).status_code == 404
    assert client.get(f"{url}/requirements?revision=2", headers=viewer).status_code == 404
