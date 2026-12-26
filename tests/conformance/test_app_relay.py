# This file was generated with the assistance of an AI coding tool.
"""The relay to the app (ADR 0048), both sides as they were agreed with Dataspatium."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.relay import mcp as relay_mcp
from tests.relay_support import RESOURCE, bearer, connect, relay_server, reply, said, take, tool

APP = "/app/1.0"


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(relay_mcp, "WAIT_SECONDS", 0)
    monkeypatch.setattr(relay_mcp, "STOP_WAIT_SECONDS", 0)
    with relay_server(tmp_path) as (made, _):
        yield made


def _mcp(client: TestClient, method: str, params: dict[str, Any] | None = None, headers: dict | None = None) -> Any:
    message = {"jsonrpc": "2.0", "id": 7, "method": method, "params": params or {}}
    return client.post("/app/mcp", json=message, headers=bearer("anna-ai") | (headers or {}))


def test_the_server_says_where_the_relay_is(client: TestClient) -> None:
    document = client.get("/.well-known/dataregium").json()
    relay = document["extensions"]["app_relay"]
    assert relay == {"enabled": True, "url": APP, "mcp_url": "/app/mcp", "scopes": ["app:control", "app:serve"]}
    metadata = client.get("/.well-known/oauth-protected-resource/app/mcp").json()
    assert metadata["resource"] == RESOURCE and metadata["scopes_supported"] == ["app:control"]


def test_the_handshake_and_the_tools(client: TestClient) -> None:
    start = _mcp(client, "initialize", {"protocolVersion": "2025-06-18", "clientInfo": {"name": "Claude"}}).json()
    assert start["result"]["protocolVersion"] == "2025-06-18"
    assert "open in a browser" in start["result"]["instructions"]
    tools = {one["name"]: one for one in _mcp(client, "tools/list").json()["result"]["tools"]}
    assert list(tools) == ["list_commands", "run_reading_command", "run_changing_command", "read_run", "stop_run"]
    assert tools["run_reading_command"]["annotations"]["readOnlyHint"] is True
    assert tools["run_changing_command"]["annotations"]["destructiveHint"] is True
    assert _mcp(client, "tools/call", {"name": "delete_rows"}).json()["error"]["code"] == -32602
    assert _mcp(client, "resources/list").json()["error"]["code"] == -32601


def test_the_newest_revision_is_answered_too(client: TestClient) -> None:
    meta = {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {},
        "io.modelcontextprotocol/clientInfo": {"name": "Modern"},
    }
    tab = connect(client)
    headers = {"MCP-Protocol-Version": "2026-07-28", "Mcp-Method": "tools/call", "Mcp-Name": "run_reading_command"}
    params = {"_meta": meta, "name": "run_reading_command", "arguments": {"command": "list_datasets", "arguments": {}}}
    assert _mcp(client, "tools/call", params, headers).json()["result"]["resultType"] == "complete"
    assert take(client, tab)["client"]["name"] == "Modern"


def test_a_command_and_its_answer(client: TestClient) -> None:
    tab = connect(client)
    listed = said(tool(client, "list_commands"))
    assert '"name": "list_datasets"' in listed and '"only_reads": true' in listed
    assert '"parameters": {"type": "object"}' in said(tool(client, "list_commands", {"command": "delete_rows"}))
    asked = tool(client, "run_reading_command", {"command": "list_datasets", "arguments": {"a": 1}})
    assert not asked["isError"] and '"state": "queued"' in said(asked)
    taken = take(client, tab)
    assert (taken["name"], taken["args"], taken["client"]["name"]) == ("list_datasets", {"a": 1}, "Claude")
    query = {"tab": tab, "wait": 0}
    watched = client.get(f"{APP}/commands/{taken['id']}", params=query, headers=bearer("anna-app")).json()
    assert watched["state"] == "running"
    for _ in range(2):
        assert reply(client, tab, taken["id"], {"datasets": ["Å"]}).json()["state"] == "done"
    assert said(tool(client, "read_run", {"run": taken["id"]})) == '{"datasets": ["Å"]}'
    assert reply(client, tab, "unknown").status_code == 404


def test_the_same_sign_in_has_the_same_mark(client: TestClient) -> None:
    tab = connect(client)
    marks = []
    for token in ("anna-ai", "anna-ai", "anna-ai2"):
        tool(client, "run_reading_command", {"command": "list_datasets"}, token)
        taken = take(client, tab)
        reply(client, tab, taken["id"])
        marks.append(taken["client"]["id"])
    assert marks[0] == marks[1] != marks[2] and "family" not in "".join(marks)


def test_an_error_and_a_stop(client: TestClient) -> None:
    tab = connect(client)
    tool(client, "run_changing_command", {"command": "delete_rows"})
    taken = take(client, tab)
    assert '"state": "stopping"' in said(tool(client, "stop_run", {"run": taken["id"]}))
    query = {"tab": tab, "wait": 20}
    watched = client.get(f"{APP}/commands/{taken['id']}", params=query, headers=bearer("anna-app")).json()
    assert watched["state"] == "cancelling"
    reply(client, tab, taken["id"], ok=False, error="The person said no")
    answer = tool(client, "read_run", {"run": taken["id"]})
    assert answer["isError"] and said(answer) == "The person said no"


def test_the_tabs(client: TestClient) -> None:
    first = connect(client)
    body = {"commands": [{"name": "one"}]}
    path, headers = f"{APP}/commands/catalog", bearer("anna-app")
    assert client.post(path, json=body, headers=headers).status_code == 409
    assert client.post(path, json=body | {"tab": first}, headers=headers).json() == {"tab": first, "registered": 1}
    second = client.post(path, json=body | {"take_over": True}, headers=headers).json()["tab"]
    ask = {"params": {"tab": first}, "headers": headers}
    assert client.get(f"{APP}/commands/next", **ask).status_code == 409
    assert client.delete(path, params={"tab": second}, headers=headers).status_code == 204
    assert client.get(f"{APP}/commands/next", **ask).status_code == 404
    assert "No app is connected" in said(tool(client, "list_commands"))


@pytest.mark.parametrize("name", ["", "a b", "x" * 101, "../x", "<b>"])
def test_a_commands_name_is_a_plain_name(client: TestClient, name: str) -> None:
    body = {"commands": [{"name": name}]}
    assert client.post(f"{APP}/commands/catalog", json=body, headers=bearer("anna-app")).status_code in (400, 422)
