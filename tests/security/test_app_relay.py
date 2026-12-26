# This file was generated with the assistance of an AI coding tool.
"""The relay to the app (ADR 0048): who reaches it, that accounts and sign-ins stay apart, and what is refused."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataregium.logging import get_logger
from dataregium.main import create_app
from dataregium.relay import mcp as relay_mcp
from dataregium.relay import state
from tests.conftest import test_settings as make_settings
from tests.relay_support import ORIGIN, Tokens, bearer, connect, relay_server, reply, said, take, tool
from tests.security.test_every_operation import _filled, _operations

pytestmark = pytest.mark.security

LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
APP = "/app/1.0"


@pytest.fixture
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, Tokens]]:
    monkeypatch.setattr(relay_mcp, "WAIT_SECONDS", 0)
    monkeypatch.setattr(relay_mcp, "STOP_WAIT_SECONDS", 0)
    with relay_server(tmp_path) as made:
        yield made


def _app_side(tab: str) -> list[tuple[str, str, dict | None]]:
    return [
        ("POST", f"{APP}/commands/catalog", {"commands": []}),
        ("DELETE", f"{APP}/commands/catalog?tab={tab}", None),
        ("GET", f"{APP}/commands/next?tab={tab}", None),
        ("GET", f"{APP}/commands/an-id?tab={tab}", None),
        ("POST", f"{APP}/commands/an-id/result", {"ok": True, "tab": tab}),
        ("POST", f"{APP}/commands/an-id/cancel", {"tab": tab}),
    ]


def test_off_by_default(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(tmp_path, mcp_enabled=True), startup_wait_seconds=0)) as client:
        assert client.post("/app/mcp", json=LIST).status_code == 404
        assert client.get(f"{APP}/allowed").status_code == 404
        document = client.get("/.well-known/dataregium").json()
        assert document["extensions"]["app_relay"] == {"enabled": False}
        assert not [scope for scope in document["scopes"] if scope.startswith("app:")]


@pytest.mark.parametrize("token", ["anna-ai", "anna-rest", "anna-mcp", "nobody"])
def test_only_the_apps_own_token_opens_its_side(server: tuple[TestClient, Tokens], token: str) -> None:
    client, _ = server
    for method, path, body in _app_side(connect(client)):
        assert client.request(method, path, json=body, headers=bearer(token)).status_code == 401, (method, path)
        assert client.request(method, path, json=body).status_code == 401


@pytest.mark.parametrize("token", ["anna-app", "anna-rest", "anna-mcp", "nobody"])
def test_only_a_token_bound_to_the_relay_opens_the_ai_programs_side(server, token: str) -> None:
    client, _ = server
    refused = client.post("/app/mcp", json=LIST, headers=bearer(token))
    assert refused.status_code == 401
    assert "/.well-known/oauth-protected-resource/app/mcp" in refused.headers["www-authenticate"]


@pytest.mark.parametrize("token", ["anna-ai", "anna-app"])
def test_the_relays_tokens_open_nothing_else(server: tuple[TestClient, Tokens], token: str) -> None:
    client, _ = server
    others = [
        (method, path)
        for method, path, operation in _operations(client)
        if operation.get("security") and not path.startswith(f"{APP}/commands") and path != "/app/mcp"
    ]
    assert len(others) > 50 and ("GET", f"{APP}/allowed") in others and ("POST", "/mcp") in others
    for method, path in others:
        assert client.request(method, _filled(path), headers=bearer(token)).status_code == 401, (method, path)


def test_an_account_that_is_not_named_gets_nowhere(server: tuple[TestClient, Tokens]) -> None:
    client, _ = server
    assert client.get(f"{APP}/allowed", headers=bearer("eva-rest")).json() == {"allowed": False}
    assert client.get(f"{APP}/allowed", headers=bearer("anna-rest")).json() == {"allowed": True}
    for method, path, body in _app_side("a-tab"):
        assert client.request(method, path, json=body, headers=bearer("eva-app")).status_code == 403
    assert client.post("/app/mcp", json=LIST, headers=bearer("eva-ai")).status_code == 403


def test_nobody_is_named_from_the_start(tmp_path: Path) -> None:
    with relay_server(tmp_path, app_relay_users=[]) as (client, _):
        assert client.get(f"{APP}/allowed", headers=bearer("anna-rest")).json() == {"allowed": False}
        assert client.post("/app/mcp", json=LIST, headers=bearer("anna-ai")).status_code == 403


def test_another_accounts_tab_and_commands_are_unknown(server: tuple[TestClient, Tokens]) -> None:
    client, _ = server
    annas, bos = connect(client), connect(client, "bo")
    tool(client, "run_reading_command", {"command": "list_datasets"})
    assert take(client, bos, "bo") == {}
    taken = take(client, annas)
    for tab in (annas, bos):
        assert reply(client, tab, taken["id"], user="bo").status_code == 404
        for method, path, body in (
            ("GET", f"{APP}/commands/{taken['id']}?tab={tab}", None),
            ("POST", f"{APP}/commands/{taken['id']}/cancel", {"tab": tab}),
        ):
            assert client.request(method, path, json=body, headers=bearer("bo-app")).status_code == 404
    client.delete(f"{APP}/commands/catalog?tab={annas}", headers=bearer("bo-app"))
    assert reply(client, annas, taken["id"], [1]).status_code == 200
    for asker in ("bo-ai", "anna-ai2"):  # another account, and another sign-in of the same
        for name in ("read_run", "stop_run"):
            assert "no run with that number" in said(tool(client, name, {"run": taken["id"]}, asker))
    assert said(tool(client, "read_run", {"run": taken["id"]})) == "[1]"


def test_a_change_never_passes_as_reading(server: tuple[TestClient, Tokens]) -> None:
    client, _ = server
    unsaid = {"name": "unsaid"}
    approval = {"name": "set_approval", "writes": False, "sends": False}
    tab = connect(client, commands=[{"name": "change", "writes": True, "sends": False}, unsaid, approval])
    for name in ("change", "unsaid", "set_approval", "model.set_approval"):
        assert tool(client, "run_reading_command", {"command": name})["isError"], name
    for name in ("set_approval", "model.set_approval"):
        assert "Only a person" in said(tool(client, "run_changing_command", {"command": name}))
    assert "set_approval" not in said(tool(client, "list_commands"))
    assert take(client, tab) == {}


def test_a_signed_out_programs_command_is_not_handed_out(server: tuple[TestClient, Tokens]) -> None:
    client, tokens = server
    tab = connect(client)
    tool(client, "run_changing_command", {"command": "delete_rows"})
    del tokens.known["anna-ai"]
    assert take(client, tab) == {}


def test_a_page_reaches_the_apps_side_alone_and_only_from_a_named_origin(server) -> None:
    client, _ = server
    asks = {"Access-Control-Request-Method": "DELETE", "Access-Control-Request-Headers": "authorization,content-type"}
    path = f"{APP}/commands/catalog"
    named = client.options(path, headers={"Origin": ORIGIN, **asks})
    assert named.status_code == 200 and named.headers["access-control-allow-origin"] == ORIGIN
    other = client.options(path, headers={"Origin": "https://other.example", **asks})
    assert "access-control-allow-origin" not in other.headers
    mcp = client.options("/app/mcp", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in mcp.headers
    assert client.post("/app/mcp", json=LIST, headers={"Origin": ORIGIN, **bearer("anna-ai")}).status_code == 403


def test_no_origin_is_let_in_by_the_star(tmp_path: Path) -> None:
    with relay_server(tmp_path, cors_origins=["*"]) as (client, _):
        answer = client.get(f"{APP}/allowed", headers={"Origin": ORIGIN, **bearer("anna-rest")})
        assert "access-control-allow-origin" not in answer.headers


def test_the_log_has_the_commands_name_and_nothing_it_carried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(relay_mcp, "WAIT_SECONDS", 0)
    monkeypatch.setattr(state, "log", get_logger("fresh"))  # the module's own keeps the level of its first use
    with relay_server(tmp_path, log_level="INFO") as (client, _):
        tab = connect(client)
        tool(client, "run_reading_command", {"command": "list_datasets", "arguments": {"where": "kept-in-1"}})
        reply(client, tab, take(client, tab)["id"], {"rows": "kept-in-2"})
        tool(client, "run_reading_command", {"command": "kept-in-3"})
    out = "".join(capsys.readouterr())
    assert "app_relay_command" in out and "list_datasets" in out
    assert "kept-in" not in out and "anna-ai" not in out
