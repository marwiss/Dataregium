# This file was generated with the assistance of an AI coding tool.
"""What the tests of the relay to the app share: the application with a token store that stands in for the database,
and both sides' requests."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from dataregium.auth.dependencies import get_tokens
from dataregium.deps import get_clients
from dataregium.main import create_app
from dataregium.store.oauth2.tokens import Principal
from tests.conftest import test_settings as make_settings

RESOURCE = "http://testserver/app/mcp"
ORIGIN = "https://app.example"
READ = {"name": "list_datasets", "writes": False, "sends": False, "group": "table", "summary": "Lists the tables."}
WRITE = {"name": "delete_rows", "writes": True, "sends": False, "group": "table", "parameters": {"type": "object"}}


def principal(token: str, user: str, scope: str, resource: str | None, family: str) -> Principal:
    return Principal(
        user_id=f"u-{user}",
        username=user,
        display_name=user.title(),
        is_admin=True,
        client_id="ai-client",
        scopes=tuple(scope.split()),
        token_hash=f"hash-of-{token}",
        auth_time="2999-01-01T00:00:00Z",
        resource=resource,
        family_id=family,
    )


class Tokens:
    """The tokens of three accounts by their own names: ``anna-ai`` is the AI program's, ``anna-app`` the app's."""

    def __init__(self) -> None:
        self.known: dict[str, Principal] = {}
        for user in ("anna", "bo", "eva"):
            for name, scope, resource in (
                ("ai", "app:control", RESOURCE),
                ("ai2", "app:control", RESOURCE),
                ("app", "app:serve", None),
                ("rest", "profile bcf documents project admin", None),
                ("mcp", "mcp mcp:propose", "http://testserver/mcp"),
            ):
                token = f"{user}-{name}"
                self.known[token] = principal(token, user, scope, resource, f"family-{token}")

    async def principal(self, access_token: str) -> Principal | None:
        return self.known.get(access_token)

    async def family_user(self, family_id: str) -> str | None:
        return next((p.user_id for p in self.known.values() if p.family_id == family_id), None)


class NamedClient:
    name = "Claude"
    dynamic = False


class Clients:
    async def get(self, _client_id: str) -> NamedClient:
        return NamedClient()


@contextmanager
def relay_server(tmp_path: Path, **overrides: Any) -> Iterator[tuple[TestClient, Tokens]]:
    """The application with the relay on for Anna and Bo, not for Eva."""
    values: dict[str, Any] = {
        "app_relay_enabled": True,
        "app_relay_users": ["anna", "bo"],
        "mcp_enabled": True,
        "cors_origins": [ORIGIN],
    }
    app = create_app(make_settings(tmp_path, **(values | overrides)), startup_wait_seconds=0)
    tokens = Tokens()
    app.dependency_overrides[get_tokens] = lambda: tokens
    app.dependency_overrides[get_clients] = Clients
    with TestClient(app) as client:
        yield client, tokens


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def connect(client: TestClient, user: str = "anna", commands: list[dict[str, Any]] | None = None, **more: Any) -> str:
    body = {"commands": commands or [READ, WRITE], **more}
    response = client.post("/app/1.0/commands/catalog", json=body, headers=bearer(f"{user}-app"))
    assert response.status_code == 200, response.text
    return response.json()["tab"]


def tool(
    client: TestClient, name: str, arguments: dict[str, Any] | None = None, asker: str = "anna-ai"
) -> dict[str, Any]:
    """One tool call as a handshake client writes it; the result."""
    message = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments or {}},
    }
    response = client.post("/app/mcp", json=message, headers=bearer(asker))
    assert response.status_code == 200, response.text
    return response.json()["result"]


def said(result: dict[str, Any]) -> str:
    return result["content"][-1]["text"]


def take(client: TestClient, tab: str, user: str = "anna", wait: float = 0) -> dict[str, Any]:
    response = client.get("/app/1.0/commands/next", params={"tab": tab, "wait": wait}, headers=bearer(f"{user}-app"))
    assert response.status_code == 200, response.text
    return response.json()


def reply(client: TestClient, tab: str, run_id: str, result: Any = None, user: str = "anna", **more: Any) -> Any:
    body = {"ok": True, "result": result, "error": None, "tab": tab} | more
    return client.post(f"/app/1.0/commands/{run_id}/result", json=body, headers=bearer(f"{user}-app"))
