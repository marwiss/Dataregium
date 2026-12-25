# This file was generated with the assistance of an AI coding tool.
"""The page of the signed-in user's projects (F304 b): where the sign-in leads, and only what the user is in."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.test_documents_api import WALLS, save_metadata, start_upload, upload_file
from tests.integration.test_web_signin import form_token, web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.both_stores]


@pytest.fixture
def world(settings: Settings, clean_database: None) -> World:
    return build_world(settings)


def test_the_projects_are_where_the_sign_in_leads(client: TestClient, world: World) -> None:
    editor = login_as(client, world, "editor")
    client.cookies.clear()
    assert client.get("/projects", follow_redirects=False).headers["location"] == "/signin?next=%2Fprojects"
    assert client.get("/").status_code == 200, "the start page, for someone who is not signed in"
    web_sign_in(client, world, "editor")
    page = client.get("/", headers={"Accept-Language": "en"})
    assert page.url.path == "/projects" and "Building permit" in page.text and "Demolition permit" not in page.text
    assert "Your role: editor" in page.text and "No documents yet" in page.text
    assert 'href="/account"' in page.text and 'href="/admin"' not in page.text

    started = start_upload(client, editor, [{"file_name": "walls.ifc", "session_file_id": "f1"}])
    fields = {"title_0": "The walls", "version_0": "A"}
    plan = client.post(
        save_metadata(client, started["upload_ui_url"], world.project_id, fields),
        json={"files": [{"session_file_id": "f1", "size_in_bytes": len(WALLS)}]},
        headers=editor.headers,
    ).json()
    version = upload_file(client, editor, plan["documents_to_upload"][0], WALLS)
    details = f"/documents/1.0/documents/{version['document_id']}/versions/1/details"
    for url in ("/projects", f"/projects/{world.project_id}"):
        shown = client.get(url, headers={"Accept-Language": "en"}).text
        assert "The walls" in shown and f'href="{details}"' in shown, url
    assert f'href="/projects/{world.project_id}"' in client.get(details).text, "and back again"


def test_a_project_one_is_not_in_is_not_found(client: TestClient, world: World) -> None:
    web_sign_in(client, world, "outsider")
    assert client.get(f"/projects/{world.project_id}").status_code == 404
    assert client.get("/projects/not-an-id").status_code == 404
    client.cookies.clear()
    web_sign_in(client, world, "admin")
    assert client.get(f"/projects/{world.project_id}").status_code == 404, "an administrator is no member by itself"
    assert 'href="/admin"' in client.get("/projects").text


def test_a_manager_keeps_the_members_on_the_projects_page(client: TestClient, world: World) -> None:
    page = f"/projects/{world.project_id}"
    members, other = f"{page}/members", f"/projects/{world.other_project_id}/members"
    manager, viewer = world.users["manager"], world.users["viewer"]

    def send(path: str = members, **data: str) -> str:
        """What the page says afterwards."""
        fields = {"form_token": form_token(client.get(page).text), **data}
        answer = client.post(path, data=fields, follow_redirects=False)
        return answer.headers["location"] if answer.status_code == 303 else str(answer.status_code)

    web_sign_in(client, world, "manager")
    shown = client.get(page, headers={"Accept-Language": "en"}).text
    assert "Members" in shown and "outsider" not in shown and "@" not in shown, "neither other users nor e-mail"
    assert send(action="add", username="outsider", role="viewer") == f"{page}?notice=member_saved"
    assert "outsider" in client.get(page).text
    assert send(action="add", username="nobody", role="viewer") == f"{page}?notice=no_such_user"
    assert send(action="role", user_id=viewer, role="owner") == f"{page}?notice=invalid"
    assert send(action="role", user_id=world.users["admin"], role="viewer") == f"{page}?notice=invalid", "not a member"
    assert send(action="remove", user_id=world.users["outsider"]) == f"{page}?notice=member_removed"
    for change in (
        {"action": "role", "role": "viewer"},
        {"action": "remove"},
        {"action": "add", "username": "manager"},
    ):
        assert send(**{"user_id": manager, "role": "editor", **change}) == f"{page}?notice=last_manager", change
    assert send(other, action="add", username="viewer", role="manager") == "404", "a manager of one project, not of all"
    stale = client.post(members, data={"action": "remove", "user_id": viewer}, follow_redirects=False)
    assert stale.headers["location"] == f"{page}?notice=form_expired"
    crossed = client.post(members, data={"action": "remove"}, headers={"Origin": "https://evil.example"})
    assert crossed.status_code == 403

    assert send(action="role", user_id=world.users["editor"], role="manager") == f"{page}?notice=member_saved"
    assert send(action="remove", user_id=manager) == "/projects?notice=member_removed", "one's own way out"
    assert client.get(page).status_code == 404

    client.cookies.clear()
    web_sign_in(client, world, "viewer")
    assert members not in client.get(page).text
    assert client.post(members, data={"action": "add", "username": "outsider"}).status_code == 403
    client.cookies.clear()
    signed_out = client.post(members, data={"action": "remove"}, follow_redirects=False)
    assert signed_out.headers["location"].startswith("/signin")
