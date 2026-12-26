# This file was generated with the assistance of an AI coding tool.
"""The two scopes of the relay to the app (ADR 0048) at the authorization endpoint: each alone, the AI program's with
the relay's own resource, and never for a program that registered itself."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataregium.auth import resources
from dataregium.auth.scopes import ScopeError, offered_scopes, parse_scope
from dataregium.deps import get_clients
from dataregium.store.oauth2.clients import Client
from tests.conftest import test_settings as make_settings
from tests.unit.test_mcp_binding import MCP, Clients, _authorize, _client, _refusal, _signed

APP = "http://testserver/app/mcp"


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    for made, _tokens in _client(tmp_path, app_relay_enabled=True, mcp_enabled=True):
        yield made


def test_the_scopes_are_offered_only_with_the_relay_and_never_by_default() -> None:
    assert not [scope for scope in parse_scope(None) if scope.startswith("app:")]
    assert "app:serve" not in offered_scopes(make_settings(mcp_enabled=True))
    assert offered_scopes(make_settings(app_relay_enabled=True))[-2:] == ["app:control", "app:serve"]


def test_the_binding_rules() -> None:
    on = make_settings(app_relay_enabled=True, mcp_enabled=True)
    assert resources.binding(["app:control"], [APP], on) == APP
    assert resources.binding(["app:serve"], None, on) is None
    assert resources.binding(["mcp"], [MCP], on) == MCP
    for scopes, named in (
        (["app:control"], []),
        (["app:control"], [MCP]),
        (["app:serve"], [APP]),
        (["app:serve"], [MCP]),
        (["mcp"], ["http://testserver/app"]),
    ):
        with pytest.raises(resources.TargetError):
            resources.binding(scopes, named, on)
    for scopes, named in (
        (["app:control", "app:serve"], [APP]),
        (["app:control", "bcf"], [APP]),
        (["app:serve", "profile"], []),
        (["app:control", "mcp"], [MCP]),
        (["mcp"], [APP]),
        (["profile"], [APP]),
    ):
        with pytest.raises(ScopeError):
            resources.binding(scopes, named, on)
    off = make_settings(mcp_enabled=True)
    for scope, named in (("app:control", [APP]), ("app:serve", [])):
        with pytest.raises((ScopeError, resources.TargetError), match="unknown"):
            resources.binding([scope], named, off)
    alone = make_settings(app_relay_enabled=True)
    with pytest.raises(resources.TargetError, match="unknown resource"):
        resources.binding(["mcp"], [MCP], alone)


def test_the_consent_page_says_what_each_side_gives(client: TestClient) -> None:
    page = _authorize(client, ("resource", APP), ("lang", "sv"), scope="app:control")
    assert _signed(client, page)["resource"] == APP
    assert "varje ändring godkänner du i appen" in page.text
    page = _authorize(client, ("lang", "en"), scope="app:serve")
    signed = _signed(client, page)
    assert (signed["resource"], signed["scope"]) == (None, "app:serve")
    assert "fetching what your AI program asks for" in page.text


def test_a_program_that_registered_itself_never_controls_the_app(client: TestClient) -> None:
    class Dynamic(Clients):
        async def get(self, client_id: str) -> Client | None:
            found = await super().get(client_id)
            return None if found is None else replace(found, dynamic=True)

    client.app.dependency_overrides[get_clients] = Dynamic  # type: ignore[attr-defined]
    refused = _refusal(_authorize(client, ("resource", APP), scope="app:control"))
    assert refused[0] == "unauthorized_client"
    assert _authorize(client, scope="app:serve").status_code == 200  # the app itself may have
