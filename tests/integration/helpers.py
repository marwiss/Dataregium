# This file was generated with the assistance of an AI coding tool.
"""Helpers that drive the real OAuth2 flow through the test client."""

from __future__ import annotations

import asyncio
import base64
import re
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from dataregium.auth import pkce
from dataregium.bootstrap import Store, store_session
from dataregium.settings import Settings

FORM_TOKEN = re.compile(r'name="form_token" value="([^"]+)"')


@dataclass
class Session:
    access_token: str
    refresh_token: str
    scope: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token}"}


def basic_auth(client_id: str, secret: str) -> dict[str, str]:
    raw = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
    return {"Authorization": f"Basic {raw}"}


def authorize(
    client: TestClient,
    *,
    client_id: str,
    redirect_uri: str,
    username: str,
    password: str,
    scope: str | None = None,
    state: str = "state-123",
    decision: str = "allow",
    resource: str | None = None,
    code: str = "",
) -> tuple[str | None, dict[str, list[str]], str]:
    """Run GET + POST on the authorization endpoint. Returns (code, redirect query, verifier)."""
    verifier = secrets.token_urlsafe(48)
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "state": state,
        "code_challenge": pkce.challenge_for(verifier),
        "code_challenge_method": "S256",
    }
    if scope is not None:
        params["scope"] = scope
    if resource is not None:
        params["resource"] = resource
    page = client.get("/foundation/oauth2/auth", params=params)
    assert page.status_code == 200, page.text[:500]
    match = FORM_TOKEN.search(page.text)
    assert match, "sign-in form carries a form token"
    response = client.post(
        "/foundation/oauth2/auth",
        data={
            "form_token": match.group(1),
            "username": username,
            "password": password,
            "decision": decision,
            **({"code": code} if code else {}),
        },
        follow_redirects=False,
    )
    if response.status_code != 302:
        return None, {}, verifier
    query = parse_qs(urlsplit(response.headers["location"]).query)
    return (query.get("code") or [None])[0], query, verifier


def exchange(
    client: TestClient,
    *,
    code: str,
    verifier: str,
    client_id: str,
    client_secret: str | None = None,
    redirect_uri: str | None = None,
    resource: str | None = None,
) -> Session:
    data = {"grant_type": "authorization_code", "code": code, "code_verifier": verifier}
    if redirect_uri:
        data["redirect_uri"] = redirect_uri
    if resource:
        data["resource"] = resource
    headers = basic_auth(client_id, client_secret) if client_secret else {}
    if not client_secret:
        data["client_id"] = client_id
    response = client.post("/foundation/oauth2/token", data=data, headers=headers)
    assert response.status_code == 201, response.text
    body = response.json()
    return Session(body["access_token"], body["refresh_token"], body["scope"])


def sign_in(
    client: TestClient,
    *,
    client_id: str,
    redirect_uri: str,
    username: str,
    password: str,
    client_secret: str | None = None,
    scope: str | None = None,
) -> Session:
    code, _query, verifier = authorize(
        client, client_id=client_id, redirect_uri=redirect_uri, username=username, password=password, scope=scope
    )
    assert code, "authorization code expected"
    return exchange(client, code=code, verifier=verifier, client_id=client_id, client_secret=client_secret)


def with_store(settings: Settings, work: Callable[[Store], Awaitable[Any]]) -> Any:
    """What ``work`` answers from the server's own data, in the graph or in PostgreSQL, beside the application."""

    async def run() -> Any:
        async with store_session(settings, schema=False) as store:
            return await work(store)

    return asyncio.run(run())


def in_database(settings: Settings, cypher: str, sql: str) -> list[dict[str, Any]]:
    """The rows of a statement no repository has, written for both stores: to travel in time, or to see what is kept."""

    async def ask(store: Store) -> list[dict[str, Any]]:
        if store.postgres is not None:
            return await store.postgres.run(sql)
        return await store.graph.run(cypher)

    return with_store(settings, ask)


def must_change_password(settings: Settings, username: str, password: str) -> None:
    """As after an administrator's reset: the password has to be changed at the next sign-in."""

    async def reset(store: Store) -> None:
        user = await store.users.get_by_username(username)
        assert user is not None
        await store.users.set_password(user.id, password, must_change=True)

    with_store(settings, reset)


def set_policy(settings: Settings, project_id: str, ai_policy: str) -> None:
    """The project's AI policy: a team server serves AI tools the cloud projects alone (F29 a)."""
    with_store(settings, lambda store: store.projects.set_ai_policy(project_id, ai_policy))


def audited(settings: Settings, prefix: str) -> list[dict[str, Any]]:
    """The audit events whose type begins with ``prefix``: their type, actor and details."""
    return in_database(
        settings,
        f"MATCH (e:AuditEvent) WHERE e.type STARTS WITH '{prefix}' "
        "RETURN e.type AS type, e.actor_user_id AS actor, e.details AS details",
        f"SELECT type, actor_user_id AS actor, details FROM audit_events WHERE type LIKE '{prefix}%'",  # noqa: S608
    )


def approve(client: TestClient, trial_url: str, headers: dict[str, str], **query: str) -> Any:
    """Approve the trial at ``…/ifc-proposal`` as an app does: read it first, and name what was read (F338 a)."""
    read = client.get(trial_url, headers=headers)
    named = {"proposal_id": read.json()["proposal_id"]} if read.status_code == 200 else {}
    return client.post(trial_url + "/approve", params={**named, **query}, headers=headers)
