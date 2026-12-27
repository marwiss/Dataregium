# This file was generated with the assistance of an AI coding tool.
"""Two-step sign-in (F270 a): a user turns it on from the account page with a code from the app and gets recovery
codes once; then the browser's sign-in and the OAuth2 authorization page ask for a code, a code is good once, a
recovery code once, a wrong code says no more than a wrong password, and turning it off needs both. An administrator
turns it off for a user who has lost the app and the codes. PostgreSQL alone, where it is kept."""

from __future__ import annotations

import html
import re
import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from dataregium.auth import totp
from dataregium.main import create_app
from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, build_world
from tests.integration.helpers import authorize, exchange
from tests.integration.test_web_signin import form_token, web_sign_in

pytestmark = [
    pytest.mark.integration,
    pytest.mark.security,
    pytest.mark.parametrize("store_kind", ["postgres"], indirect=True),
]
KEY = re.compile(r"<code>([A-Z2-7 ]{32,})</code>")
RECOVERY = re.compile(r"<code>([a-z2-9]{5}-[a-z2-9]{5})</code>")


@pytest.fixture
def server(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World]]:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


def _turn_on(client: TestClient, world: World, username: str) -> tuple[str, list[str]]:
    client.cookies.clear()
    web_sign_in(client, world, username)
    page = client.get("/account")
    assert "two_step_begin" in page.text
    begin = {"form_token": form_token(page.text), "action": "two_step_begin"}
    for given in ({}, {"on_password": "not-the-password"}):
        refused = client.post("/account", data=begin | given, follow_redirects=False)
        assert "wrong_password" in refused.headers["location"], "an open browser alone does not turn it on (F353 a)"
    begun = client.post("/account", data=begin | {"on_password": world.password})
    assert begun.status_code == 200 and begun.headers["cache-control"] == "no-store", begun.text[:300]
    secret = KEY.search(begun.text).group(1).replace(" ", "")  # type: ignore[union-attr]
    assert html.escape("otpauth://totp/") in begun.text or "otpauth://totp/" in begun.text
    wrong = client.post(
        "/account", data={"form_token": form_token(begun.text), "action": "two_step_confirm", "setup_code": "000000"}
    )
    assert wrong.status_code == 400 and secret in wrong.text.replace(" ", ""), "asked again, the key shown again"
    step = totp.step_now()
    done = client.post(
        "/account",
        data={
            "form_token": form_token(wrong.text),
            "action": "two_step_confirm",
            "setup_code": totp.code_at(secret, step),
        },
    )
    assert done.status_code == 200, done.text[:300]
    codes = RECOVERY.findall(done.text)
    assert len(codes) == totp.RECOVERY_CODES
    assert secret not in client.get("/account").text.replace(" ", ""), "the key is never shown again"
    client.cookies.clear()
    return secret, codes


def _sign_in(client: TestClient, world: World, username: str, code: str = "") -> int:
    client.cookies.clear()
    page = client.get("/signin")
    data = {"form_token": form_token(page.text), "username": username, "password": world.password}
    if code:
        data["code"] = code
    return client.post("/signin", data=data, follow_redirects=False).status_code


def _fresh_code(secret: str, used: list[int]) -> str:
    """A code of a later step than the last one used (``used[0]``), waiting for the next step when it must."""
    for _ in range(80):
        step = totp.step_now()
        if step > used[0]:
            used[0] = step
            return totp.code_at(secret, step)
        time.sleep(0.5)
    raise AssertionError("no new step came")


def test_two_step_on_asks_every_sign_in_for_a_code_good_once(server: tuple[TestClient, World]) -> None:
    client, world = server
    assert _sign_in(client, world, "editor") == 302, "off: as before"
    secret, codes = _turn_on(client, world, "editor")
    used = [totp.step_now()]  # turning it on used this step

    assert _sign_in(client, world, "editor") == 200, "no code, no sign-in"
    assert _sign_in(client, world, "editor", "123456") == 200
    code = _fresh_code(secret, used)
    assert _sign_in(client, world, "editor", code) == 302
    assert _sign_in(client, world, "editor", code) == 200, "the same code is not good twice"
    assert _sign_in(client, world, "editor", codes[0]) == 302, "a recovery code"
    assert _sign_in(client, world, "editor", codes[0]) == 200, "once"
    assert _sign_in(client, world, "viewer") == 302, "another user's sign-in is as before"

    refused, _query, _verifier = authorize(
        client,
        client_id=world.public_client_id,
        redirect_uri=world.redirect,
        username="editor",
        password=world.password,
    )
    assert refused is None, "the OAuth2 page asks for the code too"
    granted, _query, _verifier = authorize(
        client,
        client_id=world.public_client_id,
        redirect_uri=world.redirect,
        username="editor",
        password=world.password,
        code=_fresh_code(secret, used),
    )
    assert granted is not None

    web_sign_in_with = _fresh_code(secret, used)
    assert _sign_in(client, world, "editor", web_sign_in_with) == 302
    page = client.get("/account")
    assert "two_step_disable" in page.text and "9 recovery codes are left" in page.text
    token = form_token(page.text)
    kept = client.post(
        "/account",
        data={"form_token": token, "action": "two_step_disable", "off_password": world.password, "off_code": "000000"},
        follow_redirects=False,
    )
    assert kept.status_code == 303 and "wrong_password" in kept.headers["location"], "a wrong code keeps it on"
    off = client.post(
        "/account",
        data={
            "form_token": token,
            "action": "two_step_disable",
            "off_password": world.password,
            "off_code": _fresh_code(secret, used),
        },
        follow_redirects=False,
    )
    assert off.status_code == 303 and "two_step_off" in off.headers["location"]
    assert _sign_in(client, world, "editor") == 302, "off again: as before"


def test_an_administrator_turns_it_off_for_a_user_who_lost_the_app(server: tuple[TestClient, World]) -> None:
    client, world = server
    _turn_on(client, world, "editor")
    web_sign_in(client, world, "admin")
    user_id = world.users["editor"]
    page = client.get(f"/admin/users/{user_id}")
    assert "reset_two_step" in page.text
    token = form_token(page.text)
    wrong = client.post(
        f"/admin/users/{user_id}",
        data={"form_token": token, "action": "reset_two_step", "confirm_password": "not it"},
        follow_redirects=False,
    )
    assert "wrong_password" in wrong.headers["location"], "the administrator's own password first"
    reset = client.post(
        f"/admin/users/{user_id}",
        data={"form_token": token, "action": "reset_two_step", "confirm_password": world.password},
        follow_redirects=False,
    )
    assert reset.status_code == 303 and "two_step_reset" in reset.headers["location"]
    assert _sign_in(client, world, "editor") == 302


def test_the_administration_asks_an_administrator_for_the_second_step(settings: Settings, clean_database: None) -> None:
    """With ``two_step_for_admins`` (F271 a), an administrator without the second step is sent to the account page
    from the administration pages and refused by the administration API until it is on; other users are as before."""
    required = settings.model_copy(update={"two_step_for_admins": True})
    world = build_world(required)
    with TestClient(create_app(required, startup_wait_seconds=30)) as client:
        code, _query, verifier = authorize(
            client,
            client_id=world.public_client_id,
            redirect_uri=world.redirect,
            username="admin",
            password=world.password,
            scope="profile admin",
        )
        assert code is not None
        bearer = exchange(
            client, code=code, verifier=verifier, client_id=world.public_client_id, redirect_uri=world.redirect
        )
        refused = client.get("/admin/api/overview", headers=bearer.headers)
        assert refused.status_code == 403 and refused.json()["code"] == "two_step_required", refused.text

        web_sign_in(client, world, "admin")
        sent = client.get("/admin", follow_redirects=False)
        assert sent.status_code == 302
        assert sent.headers["location"] == "/account?notice=two_step_required&next=%2Fadmin", "and then back"
        assert "two_step_begin" in client.get("/account").text, "the account page lets them turn it on"

        secret, _codes = _turn_on(client, world, "admin")
        used = [totp.step_now()]
        assert client.get("/admin/api/overview", headers=bearer.headers).status_code == 200, "on: the API lets them in"
        assert _sign_in(client, world, "admin", _fresh_code(secret, used)) == 302
        assert client.get("/admin", follow_redirects=False).status_code == 200
        assert _sign_in(client, world, "editor") == 302, "a user who is no administrator signs in as before"


def test_with_two_step_for_all_everyone_turns_it_on_first(settings: Settings, clean_database: None) -> None:
    """With ``two_step_for_all`` (F274 a, ASVS 6.3.3), a user without the second step gets no code from the OAuth2
    page and is sent from the sign-in and the pages to the account page, which brings them back where they were going
    once it is on; then the sign-ins go on with the code as for anyone who turned it on."""
    required = settings.model_copy(update={"two_step_for_all": True})
    world = build_world(required)
    with TestClient(create_app(required, startup_wait_seconds=30)) as client:
        code, _query, _verifier = authorize(
            client,
            client_id=world.public_client_id,
            redirect_uri=world.redirect,
            username="editor",
            password=world.password,
        )
        assert code is None, "no code before the second step is on"
        client.cookies.clear()
        page = client.get("/signin", params={"next": "/documents/1.0/upload-ui/x"})
        signed = client.post(
            "/signin",
            data={"form_token": form_token(page.text), "username": "editor", "password": world.password},
            follow_redirects=False,
        )
        assert signed.status_code == 302
        assert signed.headers["location"].startswith("/account?notice=two_step_required&next=%2Fdocuments")
        sent = client.get("/documents/1.0/upload-ui/x", follow_redirects=False)
        assert sent.status_code == 302 and sent.headers["location"].startswith("/account?notice=two_step_required")
        account = client.get(sent.headers["location"])
        assert "two_step_begin" in account.text and "next=%2Fdocuments" in account.text, "the forms keep the way on"

        secret, _codes = _turn_on(client, world, "editor")
        used = [totp.step_now()]
        again = client.get("/documents/1.0/upload-ui/x", follow_redirects=False)
        assert "two_step_required" not in again.headers.get("location", ""), "on: the page lets them in"
        code, _query, _verifier = authorize(
            client,
            client_id=world.public_client_id,
            redirect_uri=world.redirect,
            username="editor",
            password=world.password,
            code=_fresh_code(secret, used),
        )
        assert code is not None, "on: the OAuth2 page gives the code"
