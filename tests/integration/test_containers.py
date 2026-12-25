# This file was generated with the assistance of an AI coding tool.
"""Information containers on PostgreSQL (ADR 0035, step 10 a): the template a manager sets under If-Match, the list a
member reads with its filters, pages and ETag, a container's metadata changed under If-Match with the identifier built
from the template's code lists (K1, K2), the path as metadata (B-108), and the Documents API as it was."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.postgres.database import Postgres
from dataregium.postgres.schema import migrate
from dataregium.repos.git import Git
from dataregium.settings import Settings
from tests.integration.conftest import PostgresTarget
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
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
    assert read.json()["actions"] == ["update", "upload", "share", "requirements", "lock"]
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
    for wrong, status, field in (
        ({"fields": {"project": "PRJ", "type": "X", "number": "002"}}, 400, "fields"),
        ({"fields": {"project": "PRJ", "type": "M", "number": "002", "colour": "red"}}, 400, "fields"),
        ({"fields": {"project": "PRJ", "type": "M", "number": "001"}}, 409, None),
        ({"container_type": "spreadsheet"}, 400, "container_type"),
        ({"path": "/a/../b"}, 400, "path"),
        ({"title": None}, 400, "title"),
        ({"team_id": "0" * 32}, 403, None),
    ):
        refused = client.patch(other, json=wrong, headers={**editor.headers, "If-Match": etag})
        assert (refused.status_code, refused.json().get("field")) == (status, field), (wrong, refused.text)
    own = client.get(other, headers=manager).headers["ETag"]
    assert client.patch(other, json={"team_id": "x"}, headers={**manager, "If-Match": own}).status_code == 400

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


@pytest.fixture
def with_git(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World, Settings]]:
    on = settings.model_copy(update={"git_enabled": True})
    world = build_world(on)
    with TestClient(create_app(on, startup_wait_seconds=30)) as client:
        yield client, world, on


def _uploaded(client: TestClient, session: Session, upload: dict[str, Any], data: bytes) -> dict[str, Any]:
    (plan,) = upload["documents_to_upload"]
    return upload_file(client, session, plan, data)


def _tags(settings: Settings, project_id: str) -> list[str]:
    git = Git(settings.data_dir / "git", settings.git_path)
    return asyncio.run(git.run(git.repository(project_id), "tag", "--list")).decode("ascii").split()


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_container_is_created_uploaded_shared_and_published(with_git: tuple[TestClient, World, Settings]) -> None:
    client, world, settings = with_git
    manager = login_as(client, world, "manager")
    editor = login_as(client, world, "editor")
    viewer = login_as(client, world, "viewer").headers
    base = f"/documents/1.0/projects/{world.project_id}"

    assert client.post(f"{base}/containers", json={"title": "x"}, headers=viewer).status_code == 403
    body = {"title": "Notes", "path": "/Text", "file": {"file_name": "notes.txt", "size_in_bytes": 3}}
    made = client.post(f"{base}/containers", json=body, headers=editor.headers)
    assert made.status_code == 201, made.text
    container = made.json()["container"]
    url = made.headers["Location"].removeprefix("http://testserver")
    assert container["revision"]["state"] == "wip" and container["revision"]["number"] == 1
    assert container["latest_version"] is None and container["team"] is None, "a project without teams"
    version = _uploaded(client, editor, made.json()["upload"], b"one")
    assert version["version_index"] == 1

    read = client.get(url, headers=editor.headers)
    assert read.json()["actions"] == ["update", "upload", "share", "requirements", "lock"]
    move = f"{url}/transitions"
    assert client.post(move, json={"to": "shared"}, headers=editor.headers).status_code == 428
    own = client.get(url, headers=manager.headers).headers["ETag"]  # of what the caller sees, its actions too
    too_early = client.post(move, json={"to": "published"}, headers={**manager.headers, "If-Match": own})
    assert too_early.status_code == 409 and too_early.json()["state"] == "wip", too_early.text
    rejected = client.post(
        move,
        json={"to": "shared", "outcome": "rejected", "reason": "The title block is missing"},
        headers={**editor.headers, "If-Match": read.headers["ETag"]},
    )
    assert rejected.status_code == 200 and rejected.json()["revision"]["state"] == "wip"
    shared = client.post(
        move, json={"to": "shared", "status": "S1"}, headers={**editor.headers, "If-Match": rejected.headers["ETag"]}
    )
    assert shared.status_code == 200, shared.text
    assert shared.json()["revision"] == {**shared.json()["revision"], "code": "P01", "status": "S1", "state": "shared"}
    assert shared.json()["actions"] == ["update", "upload", "revise", "lock"], "an editor does not publish"
    refused = client.post(
        move, json={"to": "published"}, headers={**editor.headers, "If-Match": shared.headers["ETag"]}
    )
    assert refused.status_code == 403

    # A version of a shared revision opens a new one in wip; the shared one stays as it was (K10).
    next_upload = client.post(
        f"{url}/versions", json={"file": {"file_name": "notes.txt", "size_in_bytes": 3}}, headers=editor.headers
    )
    assert next_upload.status_code == 428
    next_upload = client.post(
        f"{url}/versions",
        json={"file": {"file_name": "notes.txt", "size_in_bytes": 3}, "base_version_index": 1},
        headers={**editor.headers, "If-Match": shared.headers["ETag"]},
    )
    assert next_upload.status_code == 200 and next_upload.headers["ETag"] == shared.headers["ETag"], next_upload.text
    assert _uploaded(client, editor, next_upload.json()["upload"], b"two")["version_index"] == 2
    revised = client.get(url, headers=editor.headers)
    assert revised.json()["revision"]["number"] == 2 and revised.json()["revision"]["state"] == "wip"
    shared = client.post(move, json={"to": "shared"}, headers={**editor.headers, "If-Match": revised.headers["ETag"]})
    assert shared.json()["revision"]["code"] == "P02"
    etag = client.get(url, headers=manager.headers).headers["ETag"]
    published = client.post(
        move,
        json={"to": "published", "reason": "Approved by the client"},
        headers={**manager.headers, "If-Match": etag},
    )
    assert published.status_code == 200, published.text
    assert published.json()["revision"]["code"] == "C01" and published.json()["revision"]["state"] == "published"

    revisions = client.get(f"{url}/revisions", headers=viewer)
    assert [(r["number"], r["code"], r["state"], r["version_indexes"]) for r in revisions.json()] == [
        (1, "P01", "shared", [1]),
        (2, "C01", "published", [2]),
    ]
    journal = client.get(f"{url}/journal", headers=viewer).json()
    assert [(j["action"], j["from_state"], j["to_state"], j["code"]) for j in journal] == [
        ("created", None, "wip", None),
        ("rejected", "wip", "shared", None),
        ("transition", "wip", "shared", "P01"),
        ("opened", "shared", "wip", None),
        ("transition", "wip", "shared", "P02"),
        ("transition", "shared", "published", "C01"),
    ]
    assert journal[1]["reason"] == "The title block is missing" and journal[0]["username"] == "editor"
    assert journal[-1]["tag"] == f"containers/{container['document_id']}/C01-published" and journal[-1]["commit"]
    assert sorted(_tags(settings, world.project_id)) == sorted(
        f"containers/{container['document_id']}/{name}" for name in ("P01-shared", "P02-shared", "C01-published")
    ), "an annotated tag on each shared and published version's commit (F238 a)"

    etag = client.get(url, headers=editor.headers).headers["ETag"]
    reopened = client.post(move, json={"to": "wip"}, headers={**editor.headers, "If-Match": etag})
    assert reopened.json()["revision"]["number"] == 3 and reopened.json()["actions"] == [
        "update",
        "upload",
        "requirements",
        "lock",
    ]
    empty = client.post(move, json={"to": "shared"}, headers={**editor.headers, "If-Match": reopened.headers["ETag"]})
    assert empty.status_code == 409, "a revision without a version is not shared"

    outsider = login_as(client, world, "outsider").headers
    for address in (f"{url}/revisions", f"{url}/journal"):
        assert client.get(address, headers=outsider).status_code == 404


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_publication_publishes_the_containers_revision(made: tuple[TestClient, World]) -> None:
    client, world = made
    manager = login_as(client, world, "manager")
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    document = _document(client, world, editor, "plan.pdf")
    url = f"/documents/1.0/projects/{world.project_id}/containers/{document}"
    assert client.get(url, headers=editor.headers).json()["revision"]["state"] == "wip", "a new document is in wip"
    published = client.post(f"/documents/1.0/documents/{document}/versions/1/publication", headers=manager.headers)
    assert published.status_code == 201, published.text
    container = client.get(url, headers=editor.headers).json()
    assert (container["revision"]["code"], container["revision"]["state"]) == ("C01", "published")
    journal = client.get(f"{url}/journal", headers=editor.headers).json()
    assert [(j["to_state"], j["reason"], j["tag"]) for j in journal[1:]] == [
        ("shared", "publication", None),
        ("published", "publication", None),
    ], "through shared; no tag without the repositories"


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_new_containers_team_is_the_uploaders_one(made: tuple[TestClient, World]) -> None:
    client, world = made
    manager = login_as(client, world, "manager")
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    ids = _document(client, world, editor, "walls.ids")
    administrator = login_with_scope(client, world, "manager", "profile bcf project")
    teams = f"/manage/1.0/projects/{world.project_id}/teams"
    walls = {"name": "Walls", "responsible": "editor", "members": [], "ids_document_id": ids}
    first = client.post(teams, json=walls, headers=administrator.headers).json()["team_id"]
    base = f"/documents/1.0/projects/{world.project_id}/containers"
    mine = client.post(base, json={"title": "A"}, headers=editor.headers)
    assert mine.status_code == 201 and mine.json()["container"]["team"]["team_id"] == first, mine.text
    nobody = client.post(base, json={"title": "B"}, headers=manager.headers)
    assert nobody.status_code == 400 and "team_id" in nobody.json()["message"], "a manager in no team names one"
    assert nobody.json()["field"] == "team_id", "the field beside the words (F290 a)"
    unknown = client.post(base, json={"title": "B", "team_id": "0" * 32}, headers=manager.headers)
    assert (unknown.status_code, unknown.json()["field"]) == (400, "team_id")
    too_long = client.post(base, json={"title": "B" * 1000}, headers=manager.headers)
    assert (too_long.status_code, too_long.json()["field"]) == (400, "title"), "a body the model refuses too"
    named = client.post(base, json={"title": "B", "team_id": first}, headers=manager.headers)
    assert named.status_code == 201
    roofs = {**walls, "name": "Roofs"}
    second = client.post(teams, json=roofs, headers=administrator.headers).json()["team_id"]
    assert client.post(base, json={"title": "C"}, headers=editor.headers).status_code == 400, "in two teams"
    assert client.post(base, json={"title": "C", "team_id": second}, headers=editor.headers).status_code == 201
    # Every member reads the teams by id and name, and whether it is in each, but not who is (F289 a).
    listed = f"/documents/1.0/projects/{world.project_id}/teams"
    walls_and_roofs = [{"team_id": second, "name": "Roofs"}, {"team_id": first, "name": "Walls"}]
    seen = client.get(listed, headers=editor.headers)
    assert seen.status_code == 200, seen.text
    assert seen.json() == {"items": [{**team, "mine": True} for team in walls_and_roofs], "total": 2}
    viewer = login_as(client, world, "viewer")
    assert client.get(listed, headers=viewer.headers).json()["items"] == [
        {**team, "mine": False} for team in walls_and_roofs
    ]
    outsider = login_as(client, world, "outsider")
    assert client.get(listed, headers=outsider.headers).status_code == 404, "no member, no project"


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_teams_work_in_progress_is_the_teams(made: tuple[TestClient, World]) -> None:
    """K9, K14 (step 10 c): the team and the managers see a revision in wip and write to the container; the rest of
    the project sees it once shared, and then only what was shared, wherever a version is read."""
    client, world = made
    manager = login_as(client, world, "manager").headers
    editor = login_as(client, world, "editor")
    contributor = login_as(client, world, "contributor").headers
    viewer = login_as(client, world, "viewer").headers
    web_sign_in(client, world, "editor")
    ids = _document(client, world, editor, "walls.ids")
    administrator = login_with_scope(client, world, "manager", "profile bcf project")
    teams = f"/manage/1.0/projects/{world.project_id}/teams"
    walls = {"name": "Walls", "responsible": "editor", "members": [], "ids_document_id": ids}
    assert client.post(teams, json=walls, headers=administrator.headers).status_code == 201
    base = f"/documents/1.0/projects/{world.project_id}"
    body = {"title": "Notes", "file": {"file_name": "notes.txt", "size_in_bytes": 3}}
    made_ = client.post(f"{base}/containers", json=body, headers=editor.headers)
    assert made_.status_code == 201 and made_.json()["container"]["team"]["name"] == "Walls", made_.text
    document = made_.json()["container"]["document_id"]
    _uploaded(client, editor, made_.json()["upload"], b"one")
    url = f"{base}/containers/{document}"
    api = f"/documents/1.0/documents/{document}"

    def listed(headers: dict[str, str]) -> set[str]:
        return {item["document_id"] for item in client.get(f"{base}/containers", headers=headers).json()}

    def informed(headers: dict[str, str]) -> dict[str, str]:
        """The version index files_information gives each Documents API document."""
        found = client.get(f"/bcf/3.0/projects/{world.project_id}/files_information", headers=headers)
        assert found.status_code == 200, found.text
        fields = [{f["field_display_name"]: f["field_value"] for f in e["display_information"]} for e in found.json()]
        return {entry["Document id"]: entry["Version index"] for entry in fields}

    assert document in listed(manager) and client.get(url, headers=manager).status_code == 200, "a manager sees it"
    for outside in (viewer, contributor):
        assert document not in listed(outside), "wip is the team's"
        assert document not in informed(outside), "nor in the BCF API's files"
        for path in ("", "/revisions", "/journal"):
            assert client.get(f"{url}{path}", headers=outside).status_code == 404, path
        for path in ("/versions", "/versions/1", "/versions/1/download"):
            assert client.get(f"{api}{path}", headers=outside).status_code == 404, path
    refused = client.post(
        "/documents/1.0/upload-documents",
        json={
            "callback": {"url": "http://127.0.0.1/cb", "expires_in": 600},
            "files": [{"file_name": "notes.txt", "session_file_id": "f", "document_id": document}],
        },
        headers=contributor,
    )
    assert refused.status_code == 400, "a document in another team's wip is not one the contributor sees"

    read = client.get(url, headers=editor.headers)
    shared = client.post(
        f"{url}/transitions", json={"to": "shared"}, headers={**editor.headers, "If-Match": read.headers["ETag"]}
    )
    assert shared.status_code == 200, shared.text
    assert document in listed(viewer)
    seen = client.get(url, headers=contributor)
    assert seen.status_code == 200 and seen.json()["actions"] == [], "the others read, and do not write"
    journal = client.get(f"{url}/journal", headers=viewer).json()
    assert [(j["action"], j["to_state"]) for j in journal] == [("transition", "shared")], "only the moves out of wip"
    for writing in (
        client.post(
            f"{url}/versions",
            json={"file": {"file_name": "notes.txt", "size_in_bytes": 3}, "base_version_index": 1},
            headers={**contributor, "If-Match": seen.headers["ETag"]},
        ),
        client.post(
            "/documents/1.0/upload-documents",
            json={
                "callback": {"url": "http://127.0.0.1/cb", "expires_in": 600},
                "files": [{"file_name": "notes.txt", "session_file_id": "f", "document_id": document}],
            },
            headers=contributor,
        ),
    ):
        assert writing.status_code == 403, writing.text

    # The team's next version opens a revision in wip: the others still see version 1 only.
    held = client.get(url, headers=editor.headers).headers["ETag"]
    upload = client.post(
        f"{url}/versions",
        json={"file": {"file_name": "notes.txt", "size_in_bytes": 3}, "base_version_index": 1},
        headers={**editor.headers, "If-Match": held},
    )
    assert upload.status_code == 200, upload.text
    assert _uploaded(client, editor, upload.json()["upload"], b"two")["version_index"] == 2
    assert [v["version_index"] for v in client.get(f"{api}/versions", headers=viewer).json()["documents"]] == [1]
    assert client.get(f"{api}/versions/2", headers=viewer).status_code == 404
    assert client.get(url, headers=viewer).json()["latest_version"]["version_index"] == 1
    assert [r["number"] for r in client.get(f"{url}/revisions", headers=viewer).json()] == [1]
    assert [r["number"] for r in client.get(f"{url}/revisions", headers=manager).json()] == [1, 2]
    assert client.get(url, headers=manager).json()["latest_version"]["version_index"] == 2
    assert (informed(viewer)[document], informed(manager)[document]) == ("1", "2")


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_information_models_hold_containers(made: tuple[TestClient, World]) -> None:
    """K16 (F240 a, F242 c; step 10 d1): a model is a set of containers, changed under If-Match without a new
    revision and journalled; a member sees in it only the containers it may see."""
    client, world = made
    manager = login_as(client, world, "manager").headers
    editor = login_as(client, world, "editor")
    viewer = login_as(client, world, "viewer").headers
    base = f"/documents/1.0/projects/{world.project_id}"
    models = f"{base}/information-models"

    made_ = client.post(models, json={"name": "House A", "description": "Coordination"}, headers=editor.headers)
    assert made_.status_code == 201, made_.text
    model = made_.json()
    url = made_.headers["Location"].removeprefix("http://testserver")
    assert model["team"] is None and model["members"] == [] and model["actions"] == ["update", "add", "remove"]
    taken = client.post(models, json={"name": "House A"}, headers=manager)
    assert taken.status_code == 409 and taken.json()["field"] == "name", taken.text
    assert client.post(models, json={"name": "B"}, headers=viewer).status_code == 403

    container = client.post(f"{base}/containers", json={"title": "Walls"}, headers=editor.headers).json()["container"]
    member = f"{url}/members/{container['document_id']}"
    assert client.put(member, headers=editor.headers).status_code == 428
    assert client.put(member, headers={**editor.headers, "If-Match": '"stale"'}).status_code == 412
    put = client.put(member, headers={**editor.headers, "If-Match": made_.headers["ETag"]})
    assert put.status_code == 200 and put.json()["member_count"] == 1, put.text
    assert [m["document_id"] for m in put.json()["members"]] == [container["document_id"]]
    again = client.put(member, headers={**editor.headers, "If-Match": put.headers["ETag"]})
    assert again.status_code == 200 and again.headers["ETag"] == put.headers["ETag"], "already there: no change"
    assert client.put(member, headers={**viewer, "If-Match": put.headers["ETag"]}).status_code == 403
    seen = client.get(f"{base}/containers/{container['document_id']}", headers=viewer).json()
    assert seen["information_models"] == [{"model_id": model["model_id"], "name": "House A"}]
    listed = client.get(models, headers=viewer)
    assert [(m["name"], m["member_count"], m["actions"]) for m in listed.json()] == [("House A", 1, [])]

    renamed = client.patch(url, json={"name": "House A1"}, headers={**editor.headers, "If-Match": put.headers["ETag"]})
    assert renamed.status_code == 200 and renamed.json()["name"] == "House A1", renamed.text
    teamed = client.patch(url, json={"team_id": "x"}, headers={**editor.headers, "If-Match": renamed.headers["ETag"]})
    assert teamed.status_code == 403, "only a manager names the team"
    out = client.delete(member, headers={**editor.headers, "If-Match": renamed.headers["ETag"]})
    assert out.status_code == 200 and out.json()["member_count"] == 0
    journal = client.get(f"{url}/journal", headers=viewer).json()
    assert [(j["action"], j["document_id"]) for j in journal] == [
        ("created", None),
        ("added", container["document_id"]),
        ("changed", None),
        ("removed", container["document_id"]),
    ]
    outsider = login_as(client, world, "outsider").headers
    assert client.get(url, headers=outsider).status_code == 404
    assert client.delete(url, headers={**editor.headers, "If-Match": out.headers["ETag"]}).status_code == 403
    mine = client.get(url, headers=manager)
    assert mine.json()["actions"] == ["update", "add", "remove", "delete"], "the ETag is of what the caller sees"
    assert client.delete(url, headers={**manager, "If-Match": mine.headers["ETag"]}).status_code == 204
    assert client.get(url, headers=manager).status_code == 404
    assert client.get(f"{base}/containers/{container['document_id']}", headers=viewer).status_code == 200

    # With teams, a member outside the team does not see the team's work in progress in a model (step c).
    web_sign_in(client, world, "editor")
    ids = _document(client, world, editor, "walls.ids")
    administrator = login_with_scope(client, world, "manager", "profile bcf project")
    teams = f"/manage/1.0/projects/{world.project_id}/teams"
    walls = {"name": "Walls", "responsible": "editor", "members": [], "ids_document_id": ids}
    assert client.post(teams, json=walls, headers=administrator.headers).status_code == 201
    second = client.post(models, json={"name": "House B"}, headers=editor.headers)
    assert second.json()["team"]["name"] == "Walls", "the maker's one team"
    wip = client.post(f"{base}/containers", json={"title": "Draft"}, headers=editor.headers).json()["container"]
    second_url = second.headers["Location"].removeprefix("http://testserver")
    added = client.put(
        f"{second_url}/members/{wip['document_id']}", headers={**editor.headers, "If-Match": second.headers["ETag"]}
    )
    assert added.status_code == 200 and added.json()["member_count"] == 1
    hidden = client.get(second_url, headers=viewer).json()
    assert (hidden["member_count"], hidden["members"], hidden["actions"]) == (0, [], [])
    assert [j["action"] for j in client.get(f"{second_url}/journal", headers=viewer).json()] == ["created"]
    assert client.get(second_url, headers=manager).json()["member_count"] == 1


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_models_containers_are_published_together_or_not_at_all(with_git: tuple[TestClient, World, Settings]) -> None:
    """SA-297: a manager publishes the containers it names with the ETags it read; one that has changed, is locked, is
    not shared or is not in the model stops them all, and a dry run answers the same and writes nothing."""
    client, world, settings = with_git
    manager = login_as(client, world, "manager").headers
    editor = login_as(client, world, "editor")
    base = f"/documents/1.0/projects/{world.project_id}"

    def container(title: str, share: bool = True) -> str:
        body = {"title": title, "file": {"file_name": f"{title}.txt", "size_in_bytes": 3}}
        made = client.post(f"{base}/containers", json=body, headers=editor.headers).json()
        _uploaded(client, editor, made["upload"], b"one")
        did = made["container"]["document_id"]
        if share:
            held = {**editor.headers, "If-Match": etag(did, editor.headers)}
            moved = client.post(f"{base}/containers/{did}/transitions", json={"to": "shared"}, headers=held)
            assert moved.status_code == 200, moved.text
        return str(did)

    def etag(did: str, headers: dict[str, str] = manager) -> str:
        return client.get(f"{base}/containers/{did}", headers=headers).headers["ETag"]

    def state(did: str) -> str:
        return client.get(f"{base}/containers/{did}", headers=manager).json()["revision"]["state"]

    walls, roofs, draft, outside = container("Walls"), container("Roofs"), container("Draft", False), container("Else")
    made_ = client.post(f"{base}/information-models", json={"name": "House"}, headers=editor.headers)
    url = made_.headers["Location"].removeprefix("http://testserver")
    for did in (walls, roofs, draft):
        held = client.get(url, headers=editor.headers).headers["ETag"]
        assert client.put(f"{url}/members/{did}", headers={**editor.headers, "If-Match": held}).status_code == 200

    def publish(*named: dict[str, Any], headers: dict[str, str] = manager, **more: Any) -> Any:
        return client.post(f"{url}/publication", json={"containers": list(named), **more}, headers=headers)

    both = [{"document_id": did, "etag": etag(did)} for did in (walls, roofs)]
    assert publish(*both, headers=editor.headers).status_code == 403, "an editor does not publish"
    outsider = login_as(client, world, "outsider").headers
    assert publish(*both, headers=outsider).status_code == 404
    for wrong in ([both[0], both[0]], [{"document_id": "x", "etag": "y"}], [{**both[0], "status": "NOPE"}]):
        refused = publish(*wrong)
        assert (refused.status_code, refused.json()["field"]) == (400, "containers"), refused.text

    stale = {"document_id": roofs, "etag": '"stale"'}
    stopped = publish(both[0], stale, *({"document_id": did, "etag": etag(did)} for did in (draft, outside)))
    assert stopped.status_code == 409 and stopped.json()["code"] == "conflict", stopped.text
    assert [(one["document_id"], one["code"]) for one in stopped.json()["containers"]] == [
        (roofs, "changed"),
        (draft, "not_shared"),
        (outside, "not_in_model"),
    ]
    assert state(walls) == "shared", "none is published when one cannot be"
    locked = client.put(f"{base}/containers/{roofs}/lock", json={}, headers=editor.headers)
    assert locked.status_code == 200, locked.text
    held_by_another = publish(both[0], {"document_id": roofs, "etag": etag(roofs)})
    assert [one["code"] for one in held_by_another.json()["containers"]] == ["locked"]
    assert client.delete(f"{base}/containers/{roofs}/lock", headers=editor.headers).is_success

    both = [{"document_id": did, "etag": etag(did)} for did in (walls, roofs)]
    tried = publish(*both, dry_run=True)
    assert tried.status_code == 200 and tried.json()["dry_run"], tried.text
    assert [(one["revision"]["code"], one["etag"]) for one in tried.json()["published"]] == [("C01", None)] * 2
    assert (state(walls), state(roofs)) == ("shared", "shared"), "a dry run writes nothing"
    assert [one["etag"] for one in both] == [etag(walls), etag(roofs)]
    assert not [tag for tag in _tags(settings, world.project_id) if tag.endswith("-published")]
    before = client.get(f"{base}/containers/{walls}/journal", headers=manager).json()
    assert before[-1]["to_state"] == "shared", "nor in the journal"

    third = container("Doors")
    held = client.get(url, headers=editor.headers).headers["ETag"]
    assert client.put(f"{url}/members/{third}", headers={**editor.headers, "If-Match": held}).status_code == 200
    done = publish({**both[0], "etag": etag(walls), "status": "S1"}, {"document_id": third, "etag": etag(third)},
                   reason="Handed over")  # fmt: skip
    assert done.status_code == 200, done.text
    published = done.json()["published"]
    assert [(one["document_id"], one["revision"]["state"], one["revision"]["code"]) for one in published] == [
        (walls, "published", "C01"),
        (third, "published", "C01"),
    ]
    assert [one["etag"] for one in published] == [etag(walls), etag(third)], "the new ETags, to go on with"
    assert published[0]["revision"]["status"] == "S1"
    assert {one["document_id"]: one["code"] for one in done.json()["left_out"]} == {
        roofs: "not_named",
        draft: "not_shared",
    }
    journal = client.get(f"{base}/containers/{walls}/journal", headers=manager).json()
    assert (journal[-1]["to_state"], journal[-1]["reason"]) == ("published", "Handed over")
    tags = _tags(settings, world.project_id)
    assert {f"containers/{did}/C01-published" for did in (walls, third)} <= set(tags)
    again = publish(*({"document_id": did, "etag": etag(did)} for did in (roofs, walls)))
    assert [(one["document_id"], one["code"]) for one in again.json()["containers"]] == [(walls, "not_shared")]
    assert state(roofs) == "shared"
    last = publish({"document_id": roofs, "etag": etag(roofs)})
    assert last.status_code == 200, last.text
    assert {one["document_id"]: one["code"] for one in last.json()["left_out"]} == {
        walls: "already_published",
        third: "already_published",
        draft: "not_shared",
    }


@pytest.fixture
async def at_fifteen(pg: Postgres, postgres_target: PostgresTarget) -> AsyncIterator[Postgres]:
    """A new database beside the session's, migrated up to 0015: a server from before the revisions."""
    await pg.execute("CREATE DATABASE before_revisions")
    parts = urlsplit(postgres_target.url)
    url = urlunsplit(parts._replace(path="/before_revisions"))
    older = Postgres(url, postgres_target.password, connect_timeout_seconds=10)
    try:
        await migrate(older, until=15)
        yield older
    finally:
        await older.close()
        await pg.execute("DROP DATABASE before_revisions")


VERSION_ROW = """
INSERT INTO document_versions (id, document_id, version_index, version_number, creation_date, title, file_name,
                               size_in_bytes, sha256, storage_key, author)
VALUES ($1, $2, $3::integer, $5, $4, 't', 'a.txt', 1, 'x', 'k', 'a')
"""


async def test_the_documents_there_become_shared_or_published(at_fifteen: Postgres) -> None:
    """F234 a: every document with versions gets one revision holding them, published where one was published."""
    when = "2026-12-01T00:00:00.000Z"
    await at_fifteen.execute("INSERT INTO projects (project_id, name, created_at) VALUES ('p', 'P', $1)", when)
    for document_id in ("shared", "published", "empty"):
        await at_fifteen.execute(
            "INSERT INTO documents (document_id, project_id, title, created_at, latest_index) VALUES ($1, 'p', 't', $2, 2)",
            document_id,
            when,
        )
    for document_id in ("shared", "published"):
        for index in (1, 2):
            await at_fifteen.execute(VERSION_ROW, f"{document_id}-{index}", document_id, index, when, str(index))
    await at_fifteen.execute(
        "INSERT INTO publications (id, version_id, storage_key, file_name, size_in_bytes, sha256, published_at,"
        " published_by) VALUES ('pub', 'published-1', 'k', 'a.zip', 1, 'x', $1, 'm')",
        when,
    )
    await migrate(at_fifteen)
    revisions = await at_fifteen.run(
        "SELECT document_id, number, code, state FROM document_revisions ORDER BY document_id"
    )
    assert [(r["document_id"], r["number"], r["code"], r["state"]) for r in revisions] == [
        ("published", 1, "C01", "published"),
        ("shared", 1, "P01", "shared"),
    ], "an empty document gets its first revision with its first version"
    held = await at_fifteen.run(
        "SELECT v.id FROM document_versions v JOIN document_revisions r ON r.id = v.revision_id ORDER BY v.id"
    )
    assert [row["id"] for row in held] == ["published-1", "published-2", "shared-1", "shared-2"]
    journal = await at_fifteen.run("SELECT document_id, seq, action, to_state FROM container_journal ORDER BY 1")
    assert [(j["document_id"], j["seq"], j["action"], j["to_state"]) for j in journal] == [
        ("published", 1, "migrated", "published"),
        ("shared", 1, "migrated", "shared"),
    ]
