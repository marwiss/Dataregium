# This file was generated with the assistance of an AI coding tool.
"""The trash for documents on PostgreSQL (F312 a, ADR 0045): nobody finds what is in it, a manager takes it back with
everything as it was, what the project has published stays, and a backup carries it."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.postgres import tables
from dataregium.postgres.database import Postgres
from dataregium.postgres.schema import migrate, migrations
from dataregium.settings import Settings
from tests.integration.conftest import PostgresTarget
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.test_containers import _document, _template
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)]


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World]]:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


def _put(client: TestClient, url: str, headers: dict[str, str], **body: Any) -> Any:
    tag = client.get(url, headers=headers).headers.get("ETag", '"x"')
    return client.post(f"{url}/trash", json=body, headers={**headers, "If-Match": tag})


def test_nobody_finds_what_is_in_the_trash_until_it_is_taken_back(made: tuple[TestClient, World]) -> None:
    client, world = made
    editor = login_as(client, world, "editor")
    manager = login_as(client, world, "manager").headers
    web_sign_in(client, world, "editor")
    document = _document(client, world, editor, "wrong.txt")
    other = _document(client, world, editor, "right.txt")
    base = f"/documents/1.0/projects/{world.project_id}"
    url = f"{base}/containers/{document}"
    before = client.get(url, headers=manager)
    version = before.json()["latest_version"]
    assert "trash" in before.json()["actions"]
    assert "trash" not in client.get(url, headers=editor.headers).json()["actions"], "a manager's"

    assert _put(client, url, editor.headers).status_code == 403, "a manager's"
    assert client.get(f"{base}/trash", headers=editor.headers).status_code == 403
    assert client.post(f"{url}/trash", json={}, headers=manager).status_code == 428
    assert client.post(f"{url}/trash", json={}, headers={**manager, "If-Match": '"old"'}).status_code == 412
    outsider = login_as(client, world, "outsider").headers
    assert client.get(f"{base}/trash", headers=outsider).status_code == 404

    lock = client.put(f"{url}/lock", json={}, headers=editor.headers)
    assert lock.status_code in (200, 201), lock.text
    assert _put(client, url, manager).status_code == 423, "someone works on it"
    offered = client.get(f"{base}/containers", headers=manager).json()
    assert {item["document_id"]: "trash" in item["actions"] for item in offered} == {document: False, other: True}
    assert client.delete(f"{url}/lock", headers=editor.headers).status_code in (200, 204)

    assert _put(client, url, manager, reason="Wrong project").status_code == 204
    versions = f"/documents/1.0/documents/{document}/versions"
    for headers in (manager, editor.headers):
        assert client.get(url, headers=headers).status_code == 404
        assert client.get(f"{versions}/1/metadata", headers=headers).status_code == 404
        assert client.get(f"{versions}/1/download", headers=headers).status_code == 404
        listed = client.get(f"{base}/containers", headers=headers)
        assert [item["document_id"] for item in listed.json()] == [other]
        assert listed.headers["X-Total-Count"] == "1"
    assert _put(client, url, manager).status_code == 404, "it is there already"
    (held,) = client.get(f"{base}/trash", headers=manager).json()
    assert held["document_id"] == document and held["trashed_by"] == "manager" and held["reason"] == "Wrong project"
    assert held["file_name"] == "wrong.txt" and held["versions"] == 1 and held["size_in_bytes"] == 3

    restore = f"{base}/trash/{document}/restore"
    assert client.post(restore, headers=editor.headers).status_code == 403
    back = client.post(restore, headers=manager)
    assert back.status_code == 200 and back.json()["latest_version"] == version and back.headers["ETag"], back.text
    assert client.post(restore, headers=manager).status_code == 404
    assert client.get(f"{base}/trash", headers=manager).json() == []
    assert client.get(f"{versions}/1/download", headers=editor.headers).content == b"one"
    journal = client.get(f"{url}/journal", headers=manager).json()
    actions = [entry["action"] for entry in (journal if isinstance(journal, list) else journal["entries"])]
    assert {"trashed", "restored"} <= set(actions)


def test_an_identifier_is_free_while_its_document_is_in_the_trash(made: tuple[TestClient, World]) -> None:
    client, world = made
    editor, manager = login_as(client, world, "editor"), login_as(client, world, "manager").headers
    web_sign_in(client, world, "editor")
    base = f"/documents/1.0/projects/{world.project_id}"
    template = client.get(f"{base}/container-template", headers=manager)
    body = {"template": _template("PRJ")}
    tag = {"If-Match": template.headers["ETag"]}
    assert client.put(f"{base}/container-template", json=body, headers={**manager, **tag}).status_code == 200
    documents = [_document(client, world, editor, name) for name in ("a.txt", "b.txt")]
    fields = {"fields": {"project": "PRJ", "type": "D", "number": "001"}}

    def name(document: str) -> int:
        url = f"{base}/containers/{document}"
        held = client.get(url, headers=manager).headers["ETag"]
        return client.patch(url, json=fields, headers={**manager, "If-Match": held}).status_code

    assert name(documents[0]) == 200 and name(documents[1]) == 409
    assert _put(client, f"{base}/containers/{documents[0]}", manager).status_code == 204
    assert name(documents[1]) == 200
    refused = client.post(f"{base}/trash/{documents[0]}/restore", headers=manager)
    assert refused.status_code == 409 and refused.json()["field"] == "information_id", refused.text


def test_what_is_published_or_checked_against_stays(made: tuple[TestClient, World]) -> None:
    client, world = made
    editor, manager = login_as(client, world, "editor"), login_as(client, world, "manager").headers
    web_sign_in(client, world, "editor")
    base = f"/documents/1.0/projects/{world.project_id}"
    published = _document(client, world, editor, "plan.txt")
    done = client.post(f"/documents/1.0/documents/{published}/versions/1/publication", headers=manager)
    assert done.status_code in (200, 201), done.text
    refused = _put(client, f"{base}/containers/{published}", manager)
    assert refused.status_code == 409 and refused.json()["reason"] == "published", refused.text
    seen = client.get(f"{base}/containers/{published}", headers=manager).json()
    assert "trash" not in seen["actions"], "published"


def test_the_managers_page_has_the_trash(made: tuple[TestClient, World]) -> None:
    client, world = made
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    document = _document(client, world, editor, "wrong.txt")
    page = f"/projects/{world.project_id}"
    assert f"{page}/trash" not in client.get(page).text
    assert client.post(f"{page}/trash", data={"action": "put", "document_id": document}).status_code == 403
    client.cookies.clear()
    web_sign_in(client, world, "manager")

    def send(action: str, document_id: str = document) -> str:
        shown = client.get(page).text.split(f'action="{page}/trash"')[1]
        token = shown.split('name="form_token" value="')[1].split('"')[0]
        data = {"form_token": token, "action": action, "document_id": document_id}
        return client.post(f"{page}/trash", data=data, follow_redirects=False).headers["location"]

    expired = client.post(f"{page}/trash", data={"action": "put", "document_id": document}, follow_redirects=False)
    assert expired.headers["location"] == f"{page}?notice=form_expired"
    assert send("put", "../x") == f"{page}?notice=invalid"
    assert send("put") == f"{page}?notice=trashed"
    shown = client.get(page, headers={"Accept-Language": "en"}).text
    assert "Take back" in shown and "Put in the trash" not in shown
    assert send("back") == f"{page}?notice=taken_back"
    assert "Put in the trash" in client.get(page, headers={"Accept-Language": "en"}).text


async def test_a_backup_carries_the_trash_and_the_migration_runs_again(
    made: tuple[TestClient, World], postgres_target: PostgresTarget
) -> None:
    client, world = made
    editor, manager = login_as(client, world, "editor"), login_as(client, world, "manager").headers
    web_sign_in(client, world, "editor")
    document = _document(client, world, editor, "wrong.txt")
    assert _put(client, f"/documents/1.0/projects/{world.project_id}/containers/{document}", manager).status_code == 204
    database = Postgres(postgres_target.url, password=postgres_target.password, connect_timeout_seconds=5)
    try:
        rows: list[tuple[str, dict[str, Any]]] = []
        await tables.dump(database, lambda name, row: rows.append((name, row)))
        (held,) = [row for name, row in rows if name == "documents"]
        assert held["document_id"] == document and held["trashed_by"] == "manager"
        assert (await tables.columns(database))["documents"]["title"], "what a row must have, not the view's word"
        await database.execute(migrations()[43].path.read_text(encoding="utf-8"))
        await tables.wipe(database)
        assert await tables.is_empty(database) and await migrate(database) == 0
        assert await tables.load(database, lambda: rows) == len(rows)
        assert [r["document_id"] for r in await database.run("SELECT document_id FROM document_rows")] == [document]
        assert await database.run("SELECT document_id FROM documents") == []
    finally:
        await database.close()
