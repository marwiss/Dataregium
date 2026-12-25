# This file was generated with the assistance of an AI coding tool.
"""A document in the trash removed for good by an administrator (F312 a, ADR 0045), on PostgreSQL with the projects'
repositories: its rows, its files and its part of the history go, the others go on, and the log keeps that it was."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings
from tests.integration.conftest_accounts import PASSWORD, World, build_world, login_as, login_with_scope
from tests.integration.test_git_repos import _git, _metadata, _upload
from tests.integration.test_trash import _put
from tests.integration.test_web_signin import form_token, web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)]


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World, Settings]]:
    settings = settings.model_copy(update={"git_enabled": True})
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world, settings


def _stored(settings: Settings) -> list[bytes]:
    return [p.read_bytes() for p in settings.data_dir.rglob("*") if p.is_file() and "git" not in p.parts]


def test_an_administrator_removes_a_document_for_good(made: tuple[TestClient, World, Settings]) -> None:
    client, world, settings = made
    editor, manager = login_as(client, world, "editor"), login_as(client, world, "manager").headers
    admin = login_with_scope(client, world, "admin", "profile admin").headers
    web_sign_in(client, world, "editor")
    kept = _upload(client, world, editor, {"file_name": "kept.txt"}, b"kept one\n", "1")
    wrong = _upload(client, world, editor, {"file_name": "wrong.txt"}, b"SECRET\n", "1")["document_id"]
    more = {"file_name": "kept.txt", "document_id": kept["document_id"], "base_version_index": 1}
    second = _upload(client, world, editor, more, b"kept two\n", "2")
    old = _metadata(client, editor, second)["git_commit"][0]
    base = f"/admin/api/projects/{world.project_id}/trash"
    one = f"{base}/{wrong}"

    assert client.delete(one, headers=admin).status_code == 404, "only what a manager has put there"
    assert _put(client, f"/documents/1.0/projects/{world.project_id}/containers/{wrong}", manager).status_code == 204
    assert (
        client.delete(one, headers=manager).status_code == 403 and client.get(base, headers=manager).status_code == 403
    )
    assert [item["document_id"] for item in client.get(base, headers=admin).json()["items"]] == [wrong]
    assert any(b"SECRET" in content for content in _stored(settings))

    done = client.delete(one, headers=admin)
    assert done.status_code == 204, done.text
    assert client.get(base, headers=admin).json() == {"items": [], "total": 0}
    assert client.delete(one, headers=admin).status_code == 404
    assert not any(b"SECRET" in content for content in _stored(settings)), "its files are gone"
    assert wrong not in _git(settings, world.project_id, "rev-list", "--objects", "--all")
    new = _metadata(client, editor, second)["git_commit"][0]
    assert new != old and _git(settings, world.project_id, "rev-parse", "main").strip() == new
    path = f"documents/{kept['document_id']}/notes.txt"
    assert _git(settings, world.project_id, "cat-file", "blob", f"{new}:{path}") == "kept two\n"
    third = _upload(client, world, editor, {**more, "base_version_index": 2}, b"kept three\n", "3")
    assert _metadata(client, editor, third)["git_commit"][0] != new, "the history goes on"

    logged = client.get("/admin/api/audit?limit=100", headers=admin).json()["items"]
    (event,) = [e for e in logged if "admin.document.purge" in e.values()]
    assert "wrong.txt" in str(event) and wrong in str(event), "that it was there"


def test_the_administrators_page_removes_it_with_the_password(made: tuple[TestClient, World, Settings]) -> None:
    client, world, _ = made
    editor, manager = login_as(client, world, "editor"), login_as(client, world, "manager").headers
    web_sign_in(client, world, "editor")
    wrong = _upload(client, world, editor, {"file_name": "wrong.txt"}, b"SECRET\n", "1")["document_id"]
    assert _put(client, f"/documents/1.0/projects/{world.project_id}/containers/{wrong}", manager).status_code == 204
    client.cookies.clear()
    web_sign_in(client, world, "admin")
    page = f"/admin/projects/{world.project_id}"

    def send(password: str) -> str:
        data = {"form_token": form_token(client.get(page).text), "action": "purge", "document_id": wrong}
        return client.post(page, data={**data, "confirm_password": password}, follow_redirects=False).headers[
            "location"
        ]

    assert wrong in client.get(page).text
    assert send("not it") == f"{page}?notice=wrong_password"
    assert send(PASSWORD) == f"{page}?notice=purged"
    assert wrong not in client.get(page).text
