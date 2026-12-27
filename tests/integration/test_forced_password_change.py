# This file was generated with the assistance of an AI coding tool.
"""A password someone else knows is good for one thing: changing it. Nothing else opens before that."""

from __future__ import annotations

import json
import re
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from dataregium.auth import pkce
from dataregium.cli import app
from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_with_scope
from tests.integration.helpers import audited, must_change_password
from tests.integration.test_web_signin import form_token, web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.security, pytest.mark.both_stores]

CHOSEN = "correct-horse-battery-staple-2026"
VERIFIER = "v" * 50


@pytest.fixture
def world(settings: Settings, clean_database: None) -> World:
    return build_world(settings)


@pytest.fixture
def one_time(settings: Settings, world: World) -> str:
    """The viewer's password was reset by an administrator, so it has to be changed."""

    must_change_password(settings, "viewer", world.password)
    return world.password


def _authorize_params(world: World) -> dict[str, str]:
    return {
        "response_type": "code",
        "client_id": world.public_client_id,
        "redirect_uri": world.redirect,
        "state": "s1",
        "code_challenge": pkce.challenge_for(VERIFIER),
        "code_challenge_method": "S256",
        "scope": "bcf",
    }


def _submit_authorization(client: TestClient, world: World, password: str, url: str = "/foundation/oauth2/auth"):
    page = client.get(url, params=_authorize_params(world) if url.endswith("/auth") else None)
    assert page.status_code == 200, page.text
    return client.post(
        "/foundation/oauth2/auth",
        data={"form_token": form_token(page.text), "username": "viewer", "password": password, "decision": "allow"},
        follow_redirects=False,
    )


def _change_form(client: TestClient, url: str) -> tuple[str, str]:
    page = client.get(url)
    assert page.status_code == 200
    action = re.search(r'action="([^"]*)"[^>]*class="stack"', page.text)
    assert action is not None
    return action.group(1).replace("&amp;", "&"), form_token(page.text)


def _change(client: TestClient, url: str, *, current: str, new: str = CHOSEN, repeat: str | None = None):
    action, token = _change_form(client, url)
    return client.post(
        action,
        data={
            "form_token": token,
            "action": "change_password",
            "current_password": current,
            "new_password": new,
            "repeat_password": repeat or new,
        },
        follow_redirects=False,
    )


def test_a_client_gets_no_code_for_a_password_that_has_to_change(
    client: TestClient, world: World, one_time: str
) -> None:
    refused = _submit_authorization(client, world, one_time)
    assert refused.status_code == 303
    target = urlsplit(refused.headers["location"])
    assert target.path == "/account", "no code, and no way back to the client yet"
    assert parse_qs(target.query)["notice"] == ["change_password"]
    # The page is a step in the client's popup, so it must not cut the way back to the window that opened it.
    assert client.get(refused.headers["location"]).headers["cross-origin-opener-policy"] == "unsafe-none"
    assert client.get("/account").headers["cross-origin-opener-policy"] == "same-origin"

    # Back on the way to the client, whatever goes wrong on the way.
    wrong = _change(client, refused.headers["location"], current="not-the-password")
    assert wrong.status_code == 303 and parse_qs(urlsplit(wrong.headers["location"]).query)["notice"] == [
        "wrong_password"
    ]
    assert "next=" in wrong.headers["location"]
    mismatch = _change(client, refused.headers["location"], current=one_time, repeat=CHOSEN + "x")
    assert mismatch.status_code == 400 and "next=" in re.search(
        r'action="([^"]*)"[^>]*class="stack"', mismatch.text
    ).group(1)  # type: ignore[union-attr]

    same = _change(client, refused.headers["location"], current=one_time, new=one_time)
    assert same.status_code == 400 and "next=" in same.text, "the password someone else has seen is not kept"

    changed = _change(client, refused.headers["location"], current=one_time)
    assert changed.status_code == 303
    again = urlsplit(changed.headers["location"])
    assert again.path == "/foundation/oauth2/auth"
    assert parse_qs(again.query)["code_challenge"] == [pkce.challenge_for(VERIFIER)]
    assert parse_qs(again.query)["state"] == ["s1"]

    client.cookies.clear()
    assert _submit_authorization(client, world, one_time).status_code == 200, "the old password is gone"
    answer = _submit_authorization(client, world, CHOSEN)
    assert answer.status_code == 302
    query = parse_qs(urlsplit(answer.headers["location"]).query)
    assert query["state"] == ["s1"] and query["code"]
    token = client.post(
        "/foundation/oauth2/token",
        data={
            "grant_type": "authorization_code",
            "code": query["code"][0],
            "code_verifier": VERIFIER,
            "client_id": world.public_client_id,
            "redirect_uri": world.redirect,
        },
    )
    assert token.status_code == 201, token.text


def test_the_pages_wait_for_the_new_password_too(client: TestClient, world: World, settings: Settings) -> None:
    must_change_password(settings, "admin", world.password)
    page = client.get("/signin", params={"next": "/admin/users"})
    signed_in = client.post(
        "/signin",
        data={"form_token": form_token(page.text), "username": "admin", "password": world.password},
        follow_redirects=False,
    )
    target = urlsplit(signed_in.headers["location"])
    assert target.path == "/account" and parse_qs(target.query)["next"] == ["/admin/users"]

    detour = client.get("/admin/projects", follow_redirects=False)
    assert detour.status_code == 302, "typing another address does not get around it"
    assert parse_qs(urlsplit(detour.headers["location"]).query)["next"] == ["/admin/projects"]
    upload = client.get(f"/documents/1.0/upload-ui/{'x' * 40}", follow_redirects=False)
    assert upload.status_code == 302 and urlsplit(upload.headers["location"]).path == "/account"

    changed = _change(client, signed_in.headers["location"], current=world.password)
    assert changed.status_code == 303 and changed.headers["location"] == "/admin/users"
    assert client.get("/admin/users").status_code == 200


@pytest.mark.parametrize("target", ["https://evil.example/", "//evil.example/", "/\\evil.example"])
def test_changing_a_password_leads_only_to_this_server(
    client: TestClient, world: World, one_time: str, target: str
) -> None:
    page = client.get("/signin")
    client.post(
        "/signin",
        data={"form_token": form_token(page.text), "username": "viewer", "password": one_time},
        follow_redirects=False,
    )
    url = client.build_request("GET", "/account", params={"notice": "change_password", "next": target}).url
    changed = _change(client, f"{url.path}?{url.query.decode()}", current=one_time)
    assert changed.status_code == 303 and changed.headers["location"] == "/account?notice=password_changed"


def test_a_password_is_kept_as_it_was_typed(client: TestClient, world: World, one_time: str) -> None:
    """A space at an end, as pasting may leave, is a part of the password on the sign-in page, so it is here too."""
    way = _submit_authorization(client, world, one_time).headers["location"]
    refused = _change(client, way, current=one_time, new=one_time + " ")
    assert refused.status_code == 400, "the same password with a space is not a new one"
    actions = re.compile(r'name="action" value="(\w+)"').findall
    assert actions(refused.text) == actions(client.get(way).text), "the page is whole, whichever store the server has"
    assert _change(client, way, current=one_time, new="x" * 257).status_code == 400, "too long is said, not cut off"

    spaced = CHOSEN + " "
    assert _change(client, way, current=one_time, new=spaced).status_code == 303
    client.cookies.clear()
    assert _submit_authorization(client, world, CHOSEN).status_code == 200
    assert "code=" in _submit_authorization(client, world, spaced).headers["location"]


def test_a_new_password_signs_the_other_browsers_out(client: TestClient, world: World, settings: Settings) -> None:
    """F351 a: this browser and the applications stay, and the page offers to sign the applications out too."""
    session = login_with_scope(client, world, "viewer", "bcf")
    web_sign_in(client, world, "viewer")
    other = dict(client.cookies)
    client.cookies.clear()
    web_sign_in(client, world, "viewer")
    changed = _change(client, "/account", current=world.password)
    assert changed.headers["location"] == "/account?notice=password_changed"
    page = client.get(changed.headers["location"])
    assert page.status_code == 200 and 'value="revoke_apps"' in page.text, "this browser stays"
    assert 'value="revoke_apps"' not in client.get("/account").text, "only after the change"
    bearer = {"Authorization": f"Bearer {session.access_token}"}
    assert client.get("/bcf/3.0/projects", headers=bearer).status_code == 200, "the applications stay"

    data = {"form_token": form_token(page.text), "action": "revoke_apps"}
    assert "apps_signed_out" in client.post("/account", data=data, follow_redirects=False).headers["location"]
    assert client.get("/bcf/3.0/projects", headers=bearer).status_code == 401
    client.cookies.clear()
    client.cookies.update(other)
    assert client.get("/account", follow_redirects=False).status_code == 302, "the other browser is signed out"


def test_a_password_set_on_the_command_line_signs_out_everywhere(
    client: TestClient, world: World, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F356 a: as the administration's own reset, and the audit log says that it was done."""
    session = login_with_scope(client, world, "viewer", "bcf")
    web_sign_in(client, world, "viewer")
    bearer = {"Authorization": f"Bearer {session.access_token}"}
    assert client.get("/bcf/3.0/projects", headers=bearer).status_code == 200
    monkeypatch.setattr("dataregium.cli._settings", lambda: settings)
    done = CliRunner().invoke(app, ["user", "set-password", "viewer", "--password", CHOSEN])
    assert done.exit_code == 0 and "signed out everywhere" in done.output, done.output
    assert client.get("/bcf/3.0/projects", headers=bearer).status_code == 401
    assert client.get("/account", follow_redirects=False).status_code == 302
    client.cookies.clear()
    [event] = audited(settings, "admin.user.reset_password")
    details = json.loads(event["details"])
    assert details == {"user_id": world.users["viewer"], "way": "command line"} and CHOSEN not in str(event)
