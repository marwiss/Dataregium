# This file was generated with the assistance of an AI coding tool.
"""The fixed address of an IDS or a type library, on PostgreSQL (F331, ADR 0050): it gives the version opened last, each
opened by itself unless the publisher chose every version, and nothing when none is open."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
from tests.integration.test_git_repos import _metadata, _upload
from tests.integration.test_type_libraries import _ifc, _send
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)]
BASE = "/documents/1.0"
OPEN = {"licence": "CC-BY-4.0", "confirm": True}
EVERY = {"every_version": True, "confirm": True}


@pytest.fixture
def world(settings: Settings, clean_database: None) -> World:
    return build_world(settings)


@pytest.fixture
def client(settings: Settings, world: World) -> Iterator[TestClient]:
    given = settings.model_copy(update={"open_files_enabled": True})
    with TestClient(create_app(given, startup_wait_seconds=30)) as client:
        yield client


def test_the_address_of_an_ids_gives_what_was_opened_last(client: TestClient, world: World) -> None:
    editor, manager = login_as(client, world, "editor"), login_as(client, world, "manager").headers
    outsider = login_as(client, world, "outsider").headers
    web_sign_in(client, world, "editor")
    first = _upload(client, world, editor, {"file_name": "krav.ids"}, b"<ids>1</ids>", "1")
    document = first["document_id"]
    address = f"{BASE}/documents/{document}/open-address"
    assert client.get(address, headers=manager).status_code == 404, "none until it is made"
    for headers, status in ((editor.headers, 403), (outsider, 404)):
        assert client.put(address, json={}, headers=headers).status_code == status
        assert client.delete(address, headers=headers).status_code == status
    assert client.get(address, headers=outsider).status_code == 404
    assert client.put(address, json={"every_version": True}, headers=manager).status_code == 400, "said with confirm"

    made = client.put(address, json={}, headers=manager)
    assert made.status_code == 200, made.text
    assert (made.json()["every_version"], made.json()["open"]) == (False, None)
    latest = "/open/latest/" + made.json()["url"].rsplit("/", 1)[1]
    nothing = client.get(latest)
    assert nothing.status_code == 404 and nothing.headers["access-control-allow-origin"] == "*"

    def opened(index: int) -> None:
        body = {**OPEN, "title": "Krav"}
        answer = client.put(f"{BASE}/documents/{document}/versions/{index}/open", json=body, headers=manager)
        assert answer.status_code == 201, answer.text

    opened(1)
    client.cookies.clear()
    file = client.get(latest, headers={"Origin": "null"}, follow_redirects=False)
    assert (file.status_code, file.content) == (200, b"<ids>1</ids>")
    about = client.get(f"{latest}/about").json()
    assert file.headers["etag"] == f'"{about["sha256"]}"' and document not in str(about)
    assert "creativecommons.org" in file.headers["link"]
    head, same = client.head(latest), client.get(latest, headers={"If-None-Match": file.headers["etag"]})
    assert (head.status_code, head.content, same.status_code, same.content) == (200, b"", 304, b"")
    for answer in (file, head, same):
        assert answer.headers["etag"] == file.headers["etag"]
        exposed = answer.headers["access-control-expose-headers"]
        assert "ETag" in exposed and "Link" in exposed and answer.headers["access-control-allow-origin"] == "*"

    web_sign_in(client, world, "editor")
    on_first = {"file_name": "krav.ids", "document_id": document, "base_version_index": 1}
    second = _upload(client, world, editor, on_first, b"<ids>2</ids>", "2")
    assert client.get(latest).content == b"<ids>1</ids>", "a new version is opened by itself"
    assert "open_url" not in _metadata(client, editor, second)
    opened(2)
    assert client.get(latest).content == b"<ids>2</ids>"

    every = client.put(address, json=EVERY, headers=manager).json()
    assert every["url"] == made.json()["url"], "it stands in files"
    assert client.get(address, headers=editor.headers).json()["every_version"], "whoever uploads knows beforehand"
    third = _upload(client, world, editor, {**on_first, "base_version_index": 2}, b"<ids>3</ids>", "3")
    named = _metadata(client, editor, third)
    assert named["open_licence"] == ["CC-BY-4.0"] and "/open/" in named["open_url"][0]
    assert client.get(latest).content == b"<ids>3</ids>" and client.get(f"{latest}/about").json()["title"] == "Krav"

    withdrawn = client.delete(f"{BASE}/documents/{document}/versions/3/open", headers=manager)
    assert withdrawn.status_code == 204 and client.get(latest).content == b"<ids>2</ids>", "the one before is open"
    assert client.delete(address, headers=manager).status_code == 204
    assert client.get(latest).status_code == 404 and client.delete(address, headers=manager).status_code == 404


def test_only_an_ids_or_a_library_has_an_address_and_only_a_person_makes_it(client: TestClient, world: World) -> None:
    from dataregium.mcp.routes import TOOLS

    editor, manager = login_as(client, world, "editor"), login_as(client, world, "manager").headers
    model = _ifc(client, world, editor, "Hus")
    address = f"{BASE}/documents/{model}/open-address"
    assert client.put(address, json={}, headers=manager).status_code == 409, "a model is opened version by version"
    libraries = f"{BASE}/projects/{world.project_id}/type-libraries"
    added = client.post(libraries, json={"level": "project", "document_id": model}, headers=manager)
    assert added.status_code == 201, added.text
    assert client.put(address, json={}, headers=manager).status_code == 200
    assert not [tool.name for tool in TOOLS if "open_address" in tool.name or "open_file" in tool.name]


def test_every_version_ends_with_what_the_address_is_for_and_can_always_be_stopped(
    client: TestClient, world: World
) -> None:
    editor, manager = login_as(client, world, "editor"), login_as(client, world, "manager").headers
    model = _ifc(client, world, editor, "Typer")
    here = f"{BASE}/documents/{model}"
    libraries = f"{BASE}/projects/{world.project_id}/type-libraries"
    added = client.post(libraries, json={"level": "project", "document_id": model}, headers=manager).json()
    assert client.put(f"{here}/open-address", json=EVERY, headers=manager).status_code == 200
    body = {**OPEN, "title": "Typer", "people": True}
    assert client.put(f"{here}/versions/1/open", json=body, headers=manager).status_code == 201
    gone = client.delete(f"{libraries}/{added['id']}", headers=manager)
    assert gone.status_code == 204, gone.text

    web_sign_in(client, world, "editor")
    named = {"file_name": "typer.ifc", "document_id": model, "base_version_index": 1}
    second = _upload(client, world, editor, named, b"ISO-10303-21;2", "2")
    assert "open_url" not in _metadata(client, editor, second), "a document that is a library no more is not published"
    assert client.put(f"{here}/open-address", json=EVERY, headers=manager).status_code == 409
    client.cookies.clear()
    web_sign_in(client, world, "manager")
    page = client.get(f"{here}/versions/2/details/open").text
    assert 'value="no_address"' in page and 'name="confirm_every"' not in page
    stopped = client.put(f"{here}/open-address", json={}, headers=manager)
    assert stopped.status_code == 200 and not stopped.json()["every_version"], stopped.text
    assert 'name="confirm_every"' not in client.get(f"{here}/versions/2/details/open").text, "and is not begun again"
    assert "/open/latest/" not in _posted(client, f"{here}/versions/2/details/open", action="no_address")


def test_the_page_withdraws_an_earlier_version_of_the_servers_library(client: TestClient, world: World) -> None:
    admin = login_with_scope(client, world, "admin", "profile admin").headers
    kept = "/admin/api/type-libraries"
    library = _send(client, kept, admin, b"ISO-10303-21;1", "Server").json()["id"]
    page = f"/admin/cde/type-libraries/{library}/open"
    web_sign_in(client, world, "admin")
    _posted(client, page, action="open", licence="CC0-1.0", title="Server", confirm="yes", version="1")
    opened = re.search(r"/open/[0-9a-f-]{32,36}", client.get(page).text)
    assert opened is not None
    _send(client, f"{kept}/{library}/versions", admin, b"ISO-10303-21;2")
    assert opened.group(0) in client.get(page).text, "the page tells what is still open"
    assert opened.group(0) not in _posted(client, page, action="withdraw", version="1")
    assert client.get(f"{opened.group(0)}/file").status_code == 404


def test_an_organisations_library_is_opened_by_its_managers(client: TestClient, world: World) -> None:
    admin = login_with_scope(client, world, "admin", "profile admin").headers
    owner, viewer = login_as(client, world, "outsider").headers, login_as(client, world, "viewer").headers
    stranger = login_as(client, world, "editor").headers
    oid = client.post("/admin/api/organisations", json={"name": "City"}, headers=admin).json()["organisation_id"]
    for user, role in (("outsider", "manager"), ("viewer", "member")):
        client.put(f"/admin/api/organisations/{oid}/members/{world.users[user]}", json={"role": role}, headers=admin)
    kept = f"{BASE}/organisations/{oid}/type-libraries"
    library = _send(client, kept, owner, b"ISO-10303-21;1", "Typer").json()["id"]
    here = f"{BASE}/type-libraries/{library}"
    for headers, status in ((viewer, 403), (stranger, 404)):
        for call, path, body in (
            (client.put, "/open-address", {}),
            (client.put, "/versions/1/open", OPEN),
        ):
            assert call(f"{here}{path}", json=body, headers=headers).status_code == status
        assert client.get(f"{here}/versions/1/open", headers=headers).status_code == status
    made = client.put(f"{here}/open-address", json=EVERY, headers=owner).json()
    latest = "/open/latest/" + made["url"].rsplit("/", 1)[1]
    second = _send(client, f"{kept}/{library}/versions", owner, b"ISO-10303-21;2").json()
    assert not any(version["open"] for version in second["versions"]), "not before the first is opened by hand"
    assert client.get(latest).status_code == 404

    opened = client.put(f"{here}/versions/2/open", json=OPEN, headers=owner)
    assert opened.status_code == 201 and opened.json()["title"] == "Typer", opened.text
    assert client.put(f"{here}/versions/2/open", json=OPEN, headers=owner).status_code == 409
    assert client.get(f"/open/{opened.json()['id']}/file").content == b"ISO-10303-21;2"
    third = _send(client, f"{kept}/{library}/versions", owner, b"ISO-10303-21;3").json()
    assert [version["open"] for version in third["versions"]] == [True, True, False]
    assert client.get(latest).content == b"ISO-10303-21;3"
    assert client.get(f"{here}/open-address", headers=owner).json()["open"]["version_index"] == 3
    assert client.delete(f"{here}/versions/3/open", headers=owner).status_code == 204
    assert client.delete(f"{kept}/{library}", headers=owner).status_code == 204
    assert client.get(latest).status_code == 404 and client.get(f"/open/{opened.json()['id']}").status_code == 404

    own = _send(client, f"{BASE}/users/me/type-libraries", owner, b"ISO-10303-21;", "Mina").json()["id"]
    assert client.put(f"{BASE}/type-libraries/{own}/open-address", json={}, headers=owner).status_code == 404


def _posted(client: TestClient, page: str, **form: str) -> str:
    token = re.findall(r'name="form_token" value="([^"]+)"', client.get(page).text)[-1]
    answer = client.post(page, data={"form_token": token, **form})
    assert answer.status_code == 200
    return answer.text


def test_the_pages_make_the_address_and_say_what_it_gives(client: TestClient, world: World) -> None:
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    version = _upload(client, world, editor, {"file_name": "krav.ids"}, b"<ids/>", "1")
    pages: list[tuple[str, str, dict[str, Any]]] = [
        ("manager", f"{BASE}/documents/{version['document_id']}/versions/1/details/open", {})
    ]
    admin = login_with_scope(client, world, "admin", "profile admin").headers
    library = _send(client, "/admin/api/type-libraries", admin, b"ISO-10303-21;", "Server").json()["id"]
    pages.append(("admin", f"/admin/cde/type-libraries/{library}/open", {"version": "1"}))
    for user, page, more in pages:
        client.cookies.clear()
        web_sign_in(client, world, user)
        assert "/open/latest/" not in client.get(page).text
        shown = _posted(client, page, action="address")
        found = re.search(r"/open/latest/[0-9a-f-]{32,36}", shown)
        assert found is not None and client.get(found.group(0)).status_code == 404
        _posted(client, page, action="address", every_version="yes")
        assert 'name="confirm_every"' in client.get(page).text, "not without the confirmation"
        shown = _posted(client, page, action="address", every_version="yes", confirm_every="yes")
        assert 'name="confirm_every"' not in shown
        _posted(client, page, action="open", licence="CC0-1.0", title="Krav", confirm="yes", **more)
        assert client.get(found.group(0)).status_code == 200, page
        _posted(client, page, action="withdraw")
        assert client.get(found.group(0)).status_code == 404
        assert "/open/latest/" not in _posted(client, page, action="no_address")
    assert f"/admin/cde/type-libraries/{library}/open" in client.get("/admin/cde/type-libraries").text


def test_there_is_none_until_the_operator_allows_it(settings: Settings, world: World) -> None:
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        web_sign_in(client, world, "editor")
        editor, manager = login_as(client, world, "editor"), login_as(client, world, "manager").headers
        document = _upload(client, world, editor, {"file_name": "krav.ids"}, b"<ids/>", "1")["document_id"]
        assert client.put(f"{BASE}/documents/{document}/open-address", json={}, headers=manager).status_code == 404
        nothing = client.get(f"/open/latest/{'0' * 32}")
        assert nothing.status_code == 404 and "access-control-allow-origin" not in nothing.headers
