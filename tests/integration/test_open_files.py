# This file was generated with the assistance of an AI coding tool.
"""Versions made openly available, on PostgreSQL (B-142, ADR 0046): only by a manager's decision, only that version, and
nothing else of the project is told; whoever has the address fetches the file until it is withdrawn."""

from __future__ import annotations

import re
from collections.abc import Iterator
from email.utils import parsedate_to_datetime

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings
from dataregium.timeutil import parse_iso
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.test_containers import _document
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)]
BODY = {"licence": "CC-BY-4.0", "confirm": True}


@pytest.fixture
def world(settings: Settings, clean_database: None) -> World:
    return build_world(settings)


@pytest.fixture
def client(settings: Settings, world: World) -> Iterator[TestClient]:
    given = settings.model_copy(update={"open_files_enabled": True})
    with TestClient(create_app(given, startup_wait_seconds=30)) as client:
        yield client


def _version(client: TestClient, world: World, name: str = "house.txt") -> tuple[str, str]:
    editor = login_as(client, world, "editor")
    document = _document(client, world, editor, name)
    return document, f"/documents/1.0/documents/{document}/versions/1"


def test_a_version_is_open_from_the_decision_to_the_withdrawal(client: TestClient, world: World) -> None:
    web_sign_in(client, world, "editor")
    document, url = _version(client, world)
    editor, manager = login_as(client, world, "editor").headers, login_as(client, world, "manager").headers
    outsider = login_as(client, world, "outsider").headers
    listing = f"/documents/1.0/projects/{world.project_id}/open-files"
    for headers, status in ((editor, 403), (outsider, 404)):
        assert client.put(f"{url}/open", json=BODY, headers=headers).status_code == status
        assert client.get(f"{url}/open", headers=headers).status_code == status
        assert client.delete(f"{url}/open", headers=headers).status_code == status
        assert client.get(listing, headers=headers).status_code == status
    for body in ({"licence": "CC-BY-4.0"}, {**BODY, "confirm": False}, {**BODY, "licence": "mine"}):
        assert client.put(f"{url}/open", json=body, headers=manager).status_code in (400, 422), body
    assert client.get(f"{url}/open", headers=manager).json()["open"] is None

    made = client.put(f"{url}/open", json={**BODY, "title": "The house"}, headers=manager)
    assert made.status_code == 201, made.text
    again = client.put(f"{url}/open", json=BODY, headers=manager)
    assert again.status_code == 409 and again.json()["reason"] == "open"
    open_id = made.json()["id"]
    assert made.json()["url"].endswith(f"/open/{open_id}")
    assert [row["document_id"] for row in client.get(listing, headers=manager).json()] == [document]

    client.cookies.clear()
    about = client.get(f"/open/{open_id}/about")
    assert about.headers["access-control-allow-origin"] == "*"
    assert set(about.json()) == {
        "id", "title", "file_name", "size_in_bytes", "sha256", "licence", "licence_url", "opened_at", "url", "file_url",
    }  # fmt: skip
    page = client.get(f"/open/{open_id}")
    assert page.status_code == 200 and "The house" in page.text
    for told in (page.text, about.text):
        assert document not in told and world.project_id not in told and "manager" not in told
    file = client.get(f"/open/{open_id}/file", headers={"Origin": "null"})
    assert file.status_code == 200 and len(file.content) == about.json()["size_in_bytes"]
    changed = parsedate_to_datetime(file.headers["last-modified"])
    assert changed == parse_iso(about.json()["opened_at"]).replace(microsecond=0), "not when it was uploaded"
    assert file.headers["access-control-allow-origin"] == "*"
    assert file.headers["etag"] == f'"{about.json()["sha256"]}"'
    assert file.headers["content-disposition"].startswith("attachment")
    part = client.get(f"/open/{open_id}/file", headers={"Range": "bytes=1-1"})
    assert part.status_code == 206 and part.content == file.content[1:2]

    kept = client.get(f"/documents/1.0/projects/{world.project_id}/containers/{document}", headers=manager)
    assert "trash" not in kept.json()["actions"], "withdrawn first"
    assert client.delete(f"{url}/open", headers=manager).status_code == 204
    assert client.delete(f"{url}/open", headers=manager).status_code == 404
    for path in ("", "/about", "/file"):
        gone = client.get(f"/open/{open_id}{path}")
        assert gone.status_code == 404 and gone.headers["access-control-allow-origin"] == "*"
    journal = client.get(f"/documents/1.0/projects/{world.project_id}/containers/{document}/journal", headers=manager)
    assert {"made_open", "withdrawn"} <= {row["action"] for row in journal.json()}


def test_the_manager_decides_on_the_versions_page(client: TestClient, world: World) -> None:
    web_sign_in(client, world, "editor")
    _, url = _version(client, world)
    assert f"{url}/details/open" not in client.get(f"{url}/details").text, "a manager's"
    assert client.get(f"{url}/details/open").status_code == 403
    client.cookies.clear()
    web_sign_in(client, world, "manager")
    assert f"{url}/details/open" in client.get(f"{url}/details").text
    page = client.get(f"{url}/details/open").text
    token = re.findall(r'name="form_token" value="([^"]+)"', page)[-1]
    form = {"form_token": token, "action": "open", "licence": "CC0-1.0", "title": "Open house"}
    page = client.post(f"{url}/details/open", data=form).text
    assert "/open/" not in re.sub(r"details/open", "", page), "not without the confirmation"
    page = client.post(f"{url}/details/open", data={**form, "confirm": "yes"}).text
    found = re.search(r"/open/[0-9a-f-]{32,36}", page)
    assert found is not None
    assert client.get(found.group(0)).status_code == 200
    token = re.findall(r'name="form_token" value="([^"]+)"', page)[-1]
    client.post(f"{url}/details/open", data={"form_token": token, "action": "withdraw"})
    assert client.get(found.group(0)).status_code == 404


def test_nothing_is_open_until_the_operator_allows_it(settings: Settings, world: World) -> None:
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        web_sign_in(client, world, "editor")
        _, url = _version(client, world)
        manager = login_as(client, world, "manager").headers
        assert client.put(f"{url}/open", json=BODY, headers=manager).status_code == 404
        for path in ("", "/about", "/file"):
            nothing = client.get(f"/open/{'0' * 32}{path}")
            assert nothing.status_code == 404 and "access-control-allow-origin" not in nothing.headers
        assert client.get("/.well-known/dataregium").json()["extensions"]["open_files"] == {"enabled": False}
