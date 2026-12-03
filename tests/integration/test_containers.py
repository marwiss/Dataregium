# This file was generated with the assistance of an AI coding tool.
"""Information containers on PostgreSQL (ADR 0035, step 10 a): the template a manager sets under If-Match, the list a
member reads with its filters, pages and ETag, a container's metadata changed under If-Match with the identifier built
from the template's code lists (K1, K2), the path as metadata (B-108), and the Documents API as it was."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from opencde.main import create_app
from opencde.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.helpers import Session
from tests.integration.test_document_base_version import _instructions
from tests.integration.test_documents_api import upload_file
from tests.integration.test_web_signin import web_sign_in

pytestmark = pytest.mark.integration


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World]]:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


def _document(client: TestClient, world: World, session: Session, name: str) -> str:
    """A document uploaded through the Documents API 1.0, as before the containers; the browser is signed in."""
    plan = _instructions(client, session, world, {"file_name": name, "session_file_id": "f"}, 3)
    return upload_file(client, session, plan, b"one")["document_id"]


def _template(prefix: str) -> dict[str, Any]:
    return {
        "name": "project",
        "identifier": {
            "delimiter": "-",
            "fields": [
                {"name": "project", "codes": [{"code": prefix}]},
                {"name": "type", "codes": [{"code": "M"}, {"code": "D"}]},
                {"name": "number", "digits": 3},
            ],
        },
        "status_codes": [{"code": "S0"}],
        "classification": {"system": "CoClass", "codes": []},
        "container_types": ["model", "drawing"],
    }


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_the_template_is_the_projects_and_a_managers_to_set(made: tuple[TestClient, World]) -> None:
    client, world = made
    manager = login_as(client, world, "manager").headers
    editor = login_as(client, world, "editor").headers
    url = f"/documents/1.0/projects/{world.project_id}/container-template"
    neutral = client.get(url, headers=editor)
    assert neutral.status_code == 200 and neutral.json()["name"] == "neutral", neutral.text
    assert neutral.json()["presets"] == ["neutral", "sv-exempel"]
    assert client.put(url, json={"preset": "sv-exempel"}, headers=editor).status_code == 403
    chosen = client.put(url, json={"preset": "sv-exempel"}, headers={**manager, "If-Match": neutral.headers["ETag"]})
    assert chosen.status_code == 200 and chosen.json()["classification"]["system"] == "CoClass", chosen.text
    stale = client.put(
        url, json={"template": _template("PRJ")}, headers={**manager, "If-Match": neutral.headers["ETag"]}
    )
    assert stale.status_code == 412, "a write on a stale read is refused"
    for wrong in ({"preset": "nope"}, {}, {"preset": "neutral", "template": _template("PRJ")}):
        assert client.put(url, json=wrong, headers=manager).status_code == 400, wrong
    assert client.get(url, headers=editor).json()["name"] == "sv-exempel"
    outsider = login_as(client, world, "outsider").headers
    assert client.get(url, headers=outsider).status_code == 404, "another's project does not exist for it"


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_containers_are_listed_and_changed_under_the_template(made: tuple[TestClient, World]) -> None:
    client, world = made
    manager = login_as(client, world, "manager").headers
    editor = login_as(client, world, "editor")
    viewer = login_as(client, world, "viewer").headers
    web_sign_in(client, world, "editor")
    first = _document(client, world, editor, "ark.ifc")
    second = _document(client, world, editor, "plan.pdf")
    base = f"/documents/1.0/projects/{world.project_id}"
    template = client.get(f"{base}/container-template", headers=manager)
    put = client.put(
        f"{base}/container-template",
        json={"template": _template("PRJ")},
        headers={**manager, "If-Match": template.headers["ETag"]},
    )
    assert put.status_code == 200, put.text

    listed = client.get(f"{base}/containers", headers=viewer)
    assert listed.status_code == 200, listed.text
    assert {item["document_id"] for item in listed.json()} == {first, second}
    assert listed.headers["X-Total-Count"] == "2"
    entry = next(item for item in listed.json() if item["document_id"] == first)
    assert entry["path"] == "/" and entry["information_id"] is None and entry["actions"] == []
    assert (
        entry["latest_version"]["version_index"] == 1 and entry["latest_version"]["files"][0]["file_name"] == "ark.ifc"
    )
    again = client.get(f"{base}/containers", headers={**viewer, "If-None-Match": listed.headers["ETag"]})
    assert again.status_code == 304

    url = f"{base}/containers/{first}"
    read = client.get(url, headers=editor.headers)
    assert read.json()["actions"] == ["update"]
    change = {"fields": {"project": "PRJ", "type": "M", "number": "001"}, "path": "Modeller/Arkitekt/"}
    assert client.patch(url, json=change, headers=editor.headers).status_code == 428, "If-Match is required"
    assert client.patch(url, json=change, headers={**viewer, "If-Match": read.headers["ETag"]}).status_code == 403
    changed = client.patch(
        url, json={**change, "container_type": "model"}, headers={**editor.headers, "If-Match": read.headers["ETag"]}
    )
    assert changed.status_code == 200, changed.text
    body = changed.json()
    assert (body["information_id"], body["path"], body["container_type"]) == (
        "PRJ-M-001",
        "/Modeller/Arkitekt",
        "model",
    )
    stale = client.patch(url, json={"title": "x"}, headers={**editor.headers, "If-Match": read.headers["ETag"]})
    assert stale.status_code == 412, "a change on a stale read is refused"

    other = f"{base}/containers/{second}"
    etag = client.get(other, headers=editor.headers).headers["ETag"]
    for wrong, status in (
        ({"fields": {"project": "PRJ", "type": "X", "number": "002"}}, 400),
        ({"fields": {"project": "PRJ", "type": "M", "number": "001"}}, 409),
        ({"container_type": "spreadsheet"}, 400),
        ({"path": "/a/../b"}, 400),
        ({"title": None}, 400),
        ({"team_id": "0" * 32}, 403),
    ):
        refused = client.patch(other, json=wrong, headers={**editor.headers, "If-Match": etag})
        assert refused.status_code == status, (wrong, refused.text)
    assert client.patch(other, json={"team_id": "x"}, headers={**manager, "If-Match": etag}).status_code == 400

    under = client.get(f"{base}/containers", params={"path": "/Modeller"}, headers=viewer)
    assert [item["document_id"] for item in under.json()] == [first], "a path holds itself and what is below"
    page = client.get(f"{base}/containers", params={"$top": 1}, headers=viewer)
    assert len(page.json()) == 1 and 'rel="next"' in page.headers["Link"]
    held = client.get(f"{base}/container-template", headers=manager).headers["ETag"]
    renamed = {"template": _template("NEW")}
    assert client.put(f"{base}/container-template", json=renamed, headers={**manager, "If-Match": held}).is_success
    etag = client.get(url, headers=editor.headers).headers["ETag"]
    moved = client.patch(url, json={"path": "/Arkiv"}, headers={**editor.headers, "If-Match": etag})
    assert moved.status_code == 200, "fields that are not sent are not held to a template changed since"
    assert (moved.json()["information_id"], moved.json()["path"]) == ("PRJ-M-001", "/Arkiv")

    versions = client.get(f"/documents/1.0/documents/{first}/versions", headers=viewer)
    assert versions.status_code == 200, "the Documents API 1.0 is as it was"
    outsider = login_as(client, world, "outsider").headers
    assert client.get(url, headers=outsider).status_code == 404
    assert client.get(f"{base}/containers/not-a-uuid", headers=viewer).status_code == 404
