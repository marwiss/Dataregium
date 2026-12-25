# This file was generated with the assistance of an AI coding tool.
"""Signing in on the local engine without a password (F310 b): the start file's secret is good once and for a while,
only there and only for its administrator; a browser that is signed in approves an application with one press, and only
its own; with ``none`` whoever opens a page is the administrator; with ``password`` nothing of it is there."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from dataregium.auth import pkce
from dataregium.main import create_app
from dataregium.settings import Settings
from dataregium.store.accounts.sign_in_links import PostgresSignInLinks
from tests.integration.conftest_accounts import World, build_world
from tests.integration.helpers import exchange
from tests.integration.test_web_signin import form_token, web_sign_in

pytestmark = [
    pytest.mark.integration,
    pytest.mark.security,
    pytest.mark.parametrize("store_kind", ["postgres"], indirect=True),
]
AUTH = "/foundation/oauth2/auth"
LINK = "/signin/link"
VERIFIER = "v" * 64
FROM_FILE = {"Origin": "null", "Sec-Fetch-Site": "cross-site"}
FROM_APP = {"Sec-Fetch-Site": "cross-site"}
Engine = Callable[..., "contextmanager[tuple[TestClient, World]]"]


@pytest.fixture
def engine(settings: Settings, clean_database: None) -> Engine:
    world = build_world(settings)

    @contextmanager
    def start(way: str = "link", **more: object) -> Iterator[tuple[TestClient, World]]:
        values = {"environment": "local", "public_url": "http://127.0.0.1:8000", "local_sign_in": way, **more}
        changed = settings.model_copy(update=values)
        with TestClient(create_app(changed, startup_wait_seconds=30), base_url="http://127.0.0.1:8000") as client:
            yield client, world

    return start


def _secret(client: TestClient, world: World, username: str = "admin") -> str:
    links = PostgresSignInLinks(client.app.state.postgres)  # type: ignore[attr-defined]
    user_id = client.portal.call(_user_id, client, username)  # type: ignore[union-attr]
    return client.portal.call(links.create, user_id)  # type: ignore[union-attr]


async def _user_id(client: TestClient, username: str) -> str:
    row = await client.app.state.postgres.one("SELECT id FROM users WHERE username = $1", username)  # type: ignore[attr-defined]
    return str(row["id"])


def _asks(world: World) -> dict[str, str]:
    return {
        "response_type": "code",
        "client_id": world.public_client_id,
        "redirect_uri": world.redirect,
        "state": "state-1",
        "code_challenge": pkce.challenge_for(VERIFIER),
        "code_challenge_method": "S256",
    }


def test_the_start_files_secret_signs_in_once(engine: Engine) -> None:
    with engine() as (client, world):
        secret = _secret(client, world)
        first = client.post(LINK, data={"token": secret}, headers=FROM_FILE)
        assert first.status_code == 200 and "url=/" in first.text, first.text[:400]
        assert first.headers["cache-control"] == "no-store" and secret not in first.text
        assert "HttpOnly" in first.headers["set-cookie"] and "samesite=strict" in first.headers["set-cookie"].lower()
        assert client.get("/account", follow_redirects=False).status_code == 200, "signed in"
        client.cookies.clear()
        again = client.post(LINK, data={"token": secret}, headers=FROM_FILE)
        assert again.status_code == 400 and "set-cookie" not in again.headers, "good once"
        for wrong in ("", "x" * 43):
            refused = client.post(LINK, data={"token": wrong}, headers=FROM_FILE)
            assert refused.status_code == 400 and "set-cookie" not in refused.headers
        assert client.get(LINK, params={"token": "x"}, follow_redirects=False).status_code == 405, "never in an address"


def test_the_secret_leads_on_to_the_app_the_settings_name(engine: Engine) -> None:
    app = "https://app.example.org"
    link = f"url={app}/#/inhamta/opencde?server=http%3A%2F%2F127.0.0.1%3A8000"
    safari = "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
    chrome = "Mozilla/5.0 (Macintosh) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
    for opens, agent, to_app in (("app", chrome, True), ("app", safari, False), ("server", chrome, False)):
        with engine(dataspatium_url=app, local_opens=opens) as (client, world):
            form = {"token": _secret(client, world), "next": "https://evil.example", "server": "https://evil.example"}
            page = client.post(LINK, data=form, headers={**FROM_FILE, "User-Agent": agent})
            assert page.status_code == 200 and "evil.example" not in page.text
            assert (link in page.text) is to_app and ('content="0;url=/"' in page.text) is not to_app
            refused = client.post(LINK, data={"token": "x" * 43}, headers={**FROM_FILE, "User-Agent": agent})
            assert refused.status_code == 400 and app not in refused.text, "only a sign-in leads on"


def test_an_expired_secret_and_a_disabled_user_are_refused(engine: Engine) -> None:
    with engine() as (client, world):
        database = client.app.state.postgres  # type: ignore[attr-defined]
        call = client.portal.call  # type: ignore[union-attr]
        secret = _secret(client, world)
        call(database.execute, "UPDATE sign_in_links SET expires_at = '2000-01-01T00:00:00.000Z'")
        assert client.post(LINK, data={"token": secret}).status_code == 400
        secret = _secret(client, world, "editor")
        call(database.execute, "UPDATE users SET disabled = true WHERE username = 'editor'")
        assert client.post(LINK, data={"token": secret}).status_code == 400
        rows = call(database.run, "SELECT token_hash FROM sign_in_links")
        assert rows == [], "a secret is gone once tried"


def test_whoever_turned_the_second_step_on_is_still_asked(engine: Engine) -> None:
    with engine() as (client, world):
        call = client.portal.call  # type: ignore[union-attr]
        secret = _secret(client, world)
        call(
            client.app.state.postgres.execute,  # type: ignore[attr-defined]
            "INSERT INTO user_two_step (user_id, secret, created_at, enabled_at) "
            "SELECT id, 'sealed', created_at, created_at FROM users WHERE is_admin",
        )
        assert client.post(LINK, data={"token": secret}).status_code == 400
    with engine("none") as (client, _):
        assert client.get("/signin", follow_redirects=False).status_code == 200, "the form, not a session"


@pytest.mark.parametrize("way", ["password", "none"])
def test_the_secret_opens_nothing_where_it_is_not_the_way(engine: Engine, way: str) -> None:
    with engine(way) as (client, world):
        assert client.post(LINK, data={"token": _secret(client, world)}).status_code == 404


def test_another_server_has_no_such_way(settings: Settings, clean_database: None) -> None:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        assert client.post(LINK, data={"token": _secret(client, world)}).status_code == 404
        web_sign_in(client, world, "editor")
        page = client.get(AUTH, params=_asks(world))
        assert 'name="password"' in page.text, "a browser that is signed in still gives the password"


def test_a_signed_in_browser_approves_an_application_with_one_press(engine: Engine) -> None:
    with engine() as (client, world):
        client.post(LINK, data={"token": _secret(client, world)}, headers=FROM_FILE)
        held = dict(client.cookies)
        client.cookies.clear()  # as a browser does when the application's site opens the window
        first = client.get(AUTH, params=_asks(world), headers=FROM_APP)
        assert "own=true" in first.text and 'name="form_token"' not in first.text
        client.cookies.update(held)
        page = client.get(AUTH, params={**_asks(world), "own": "true"}, headers={"Sec-Fetch-Site": "same-origin"})
        assert 'name="password"' not in page.text and 'name="form_token"' in page.text, page.text[:600]
        form = {"form_token": form_token(page.text), "decision": "allow"}

        elsewhere = client.post(AUTH, data=form, headers={"Origin": "https://evil.example"}, follow_redirects=False)
        assert elsewhere.status_code == 403, "another site's page cannot press it"
        cross = client.post(AUTH, data=form, headers=FROM_APP, follow_redirects=False)
        assert cross.status_code == 403
        client.cookies.clear()
        without = client.post(AUTH, data=form, follow_redirects=False)
        assert without.status_code == 303 and without.headers["location"].startswith(AUTH), "asked again"
        web_sign_in(client, world, "editor")
        other = client.post(AUTH, data=form, follow_redirects=False)
        assert other.status_code == 303 and "code=" not in other.headers["location"], "another session's page"

        client.cookies.clear()
        client.cookies.update(held)
        pressed = client.post(AUTH, data=form, headers={"Origin": "http://127.0.0.1:8000"}, follow_redirects=False)
        assert pressed.status_code == 302, pressed.text[:400]
        answer = parse_qs(urlsplit(pressed.headers["location"]).query)
        assert answer["state"] == ["state-1"]
        session = exchange(
            client,
            client_id=world.public_client_id,
            code=answer["code"][0],
            verifier=VERIFIER,
            redirect_uri=world.redirect,
        )
        assert client.get("/foundation/1.0/current-user", headers=session.headers).json()["id"], "a token for the user"


def test_without_a_session_the_application_gets_the_password_form(engine: Engine) -> None:
    with engine() as (client, world):
        page = client.get(AUTH, params=_asks(world))
        assert 'name="password"' in page.text
        denied = client.post(AUTH, data={"form_token": form_token(page.text)}, follow_redirects=False)
        assert denied.status_code == 200 and 'name="password"' in denied.text, "no name and no password: asked again"


def test_with_none_whoever_opens_a_page_is_the_administrator(engine: Engine) -> None:
    with engine("none") as (client, world):
        crossed = client.get("/signin", headers=FROM_APP)
        assert "set-cookie" not in crossed.headers and "own=true" in crossed.text
        page = client.get("/admin")
        assert page.status_code == 200 and "/admin" in str(page.url), "signed in on the way"
        client.cookies.clear()
        asked = client.get(AUTH, params=_asks(world))
        assert asked.status_code == 200 and 'name="password"' not in asked.text and "form_token" in asked.text
