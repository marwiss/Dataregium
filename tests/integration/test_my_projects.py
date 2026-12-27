# This file was generated with the assistance of an AI coding tool.
"""The page of the signed-in user's projects (F304 b): where the sign-in leads, and only what the user is in."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from dataregium.documents import listing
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


def test_a_file_is_uploaded_from_the_projects_page(client: TestClient, world: World) -> None:
    """F339 a: whoever may add documents has a button to the server's own page for it, and nobody else."""
    page = f"/projects/{world.project_id}"
    file = {"file": ("walls.ifc", WALLS, "application/octet-stream")}

    web_sign_in(client, world, "viewer")
    assert f"{page}/upload" not in client.get(page).text
    assert client.get(f"{page}/upload").status_code == 403
    assert client.post(f"{page}/upload", files=file).status_code == 403

    client.cookies.clear()
    web_sign_in(client, world, "outsider")
    assert client.get(f"{page}/upload").status_code == 404
    assert client.post(f"{page}/upload", files=file).status_code == 404

    client.cookies.clear()
    web_sign_in(client, world, "editor")
    assert f'href="{page}/upload"' in client.get(page).text
    form = client.get(f"{page}/upload", headers={"Accept-Language": "en"})
    assert "Building permit" in form.text and "At most " in form.text
    token = form_token(form.text)
    foreign = client.post(
        f"{page}/upload", data={"form_token": token}, files=file, headers={"Origin": "https://evil.example"}
    )
    assert foreign.status_code == 403
    stale = client.post(f"{page}/upload", data={"form_token": "no"}, files=file, follow_redirects=False)
    assert stale.headers["location"] == f"{page}/upload?error=form_expired"
    assert "walls.ifc" not in client.get(page).text, "nothing was added by any of them"

    done = client.post(
        f"{page}/upload", data={"form_token": token, "title": "The walls"}, files=file, follow_redirects=False
    )
    assert done.status_code == 303 and done.headers["location"] == f"{page}?notice=document_added"
    shown = client.get(done.headers["location"], headers={"Accept-Language": "en"}).text
    assert "The document is added" in shown and "The walls" in shown and "walls.ifc" in shown

    broken = client.post(f"{page}/upload", data={"form_token": token}, files={"file": ("empty.ifc", b"", "text/plain")})
    assert broken.status_code == 400 and f'href="{page}/upload"' in broken.text, "refused, with the way back"


def test_the_documents_are_shown_a_page_at_a_time(
    client: TestClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F352 a: the latest changed first, with a search in titles and file names, on both lists."""
    monkeypatch.setattr(listing, "PER_PAGE", 2)
    page = f"/projects/{world.project_id}"
    editor = login_as(client, world, "editor")
    client.cookies.clear()
    web_sign_in(client, world, "editor")
    token = form_token(client.get(f"{page}/upload").text)
    for name in ("first", "second", "third"):
        sent = client.post(
            f"{page}/upload",
            data={"form_token": token, "title": f"Title {name}"},
            files={"file": (f"{name}.txt", b"text", "text/plain")},
            follow_redirects=False,
        )
        assert sent.status_code == 303
    first = client.get(page, headers={"Accept-Language": "en"}).text
    assert first.index("Title third") < first.index("Title second") and "Title first" not in first
    assert "Page 1 of 2" in first and "page=2" in first
    second = client.get(page, params={"page": 2}).text
    assert "Title first" in second and "Title second" not in second
    assert "Title first" in client.get(page, params={"page": 99}).text, "past the end is the last page"
    found = client.get(page, params={"q": "FIRST.txt"}).text
    assert "Title first" in found and "Title third" not in found
    none = client.get(page, params={"q": "<b>none"}).text
    assert "&lt;b&gt;none" in none and "<b>none" not in none

    selection = client.post(
        "/documents/1.0/select-documents",
        json={"callback": {"url": "http://localhost:9999/callback", "expires_in": 600}},
        headers=editor.headers,
    ).json()
    url = selection["select_documents_url"]
    shown = client.get(url, headers={"Accept-Language": "en"}).text
    assert "Title third" in shown and "Title first" not in shown and "Page 1 of 2" in shown
    third = re.findall(r'name="selected" value="([^"]+)"', shown)[0]
    fields = {"form_token": form_token(shown), "selected": third}
    turned = client.post(url, data={**fields, "page": "2"}, headers={"Accept-Language": "en"}).text
    assert "Title first" in turned and f'type="hidden" name="selected" value="{third}"' in turned, "still ticked"
    assert "1 ticked documents are not shown" in turned
    chosen = client.post(url, data={**fields, "action": "select"}, follow_redirects=False)
    assert chosen.status_code == 302 and "selected_documents_url" in chosen.headers["location"]
