# This file was generated with the assistance of an AI coding tool.
"""The relay to the app (ADR 0048) with real sign-ins on both sides, in every store: the program's mark follows its
sign-in through a refresh, and a sign-out reaches the command that waits."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.relay import mcp as relay_mcp
from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, build_world
from tests.integration.helpers import Session, authorize, exchange

pytestmark = [pytest.mark.integration, pytest.mark.security, pytest.mark.both_stores]

RESOURCE = "http://testserver/app/mcp"
CATALOG = {"commands": [{"name": "read", "writes": False, "sends": False}]}


@pytest.fixture
def settings(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setattr(relay_mcp, "WAIT_SECONDS", 0)
    return settings.model_copy(update={"app_relay_enabled": True, "app_relay_users": ["editor"]})


@pytest.fixture
def world(settings: Settings, clean_database: None) -> World:
    return build_world(settings)


def _sign_in(client: TestClient, world: World, scope: str, resource: str | None, username: str = "editor") -> Session:
    who = {"client_id": world.public_client_id, "redirect_uri": world.redirect}
    code, query, verifier = authorize(
        client, **who, username=username, password=world.password, scope=scope, resource=resource
    )
    assert code, query
    return exchange(client, code=code, verifier=verifier, **who, resource=resource)


def _ask(client: TestClient, token: str) -> dict[str, Any]:
    call = {"name": "run_reading_command", "arguments": {"command": "read"}}
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": call}
    answer = client.post("/app/mcp", json=message, headers={"Authorization": f"Bearer {token}"})
    assert answer.status_code == 200, answer.text
    return answer.json()["result"]


def test_both_sides_of_one_account_meet(client: TestClient, world: World) -> None:
    app = _sign_in(client, world, "app:serve", None)
    headers = {"Authorization": f"Bearer {app.access_token}"}
    tab = client.post("/app/1.0/commands/catalog", json=CATALOG, headers=headers).json()["tab"]

    def taken() -> dict[str, Any]:
        return client.get("/app/1.0/commands/next", params={"tab": tab}, headers=headers).json()

    program = _sign_in(client, world, "app:control", RESOURCE)
    marks = []
    for token in (program.access_token, None, _sign_in(client, world, "app:control", RESOURCE).access_token):
        if token is None:  # the same sign-in, renewed
            form = {
                "grant_type": "refresh_token",
                "refresh_token": program.refresh_token,
                "client_id": world.public_client_id,
                "resource": RESOURCE,
            }
            renewed = client.post("/foundation/oauth2/token", data=form).json()
            assert renewed["scope"] == "app:control"
            token = renewed["access_token"]
            refresh = renewed["refresh_token"]
        assert not _ask(client, token)["isError"]
        marks.append(taken()["client"]["id"])
    assert marks[0] == marks[1] != marks[2]

    _ask(client, renewed["access_token"])
    form = {"token": refresh, "client_id": world.public_client_id}
    assert client.post("/foundation/oauth2/revoke", data=form).status_code == 200
    assert taken() == {}, "signed out, so what it asked for is not handed out"


def test_another_account_is_refused(client: TestClient, world: World) -> None:
    other = _sign_in(client, world, "app:serve", None, "manager")
    headers = {"Authorization": f"Bearer {other.access_token}"}
    assert client.post("/app/1.0/commands/catalog", json=CATALOG, headers=headers).status_code == 403
