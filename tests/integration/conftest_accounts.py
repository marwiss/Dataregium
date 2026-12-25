# This file was generated with the assistance of an AI coding tool.
"""Account fixtures shared by API tests: a project with members, and OAuth2 clients.

Created synchronously through the app's own repositories in a short-lived
event loop *before* the TestClient starts, so the app's driver is untouched.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from fastapi.testclient import TestClient

from dataregium.accounts.roles import Role
from dataregium.bootstrap import make_graph, make_store, store_session
from dataregium.graph.schema import apply_schema
from dataregium.settings import Settings
from dataregium.store.accounts.projects import ProjectRepository
from dataregium.store.accounts.users import UserRepository
from dataregium.store.oauth2.clients import ClientRepository
from dataregium.store.protocols import ClientStore, ProjectStore, UserStore
from tests.integration.helpers import Session, authorize, exchange, sign_in

PASSWORD = "a-long-and-strong-passphrase"
REDIRECT = "http://127.0.0.1/callback"


@dataclass
class World:
    project_id: str
    other_project_id: str
    public_client_id: str
    confidential_client_id: str
    confidential_secret: str
    users: dict[str, str]  # username -> user id

    @property
    def password(self) -> str:
        return PASSWORD

    @property
    def redirect(self) -> str:
        return REDIRECT


async def populate(users: UserStore, projects: ProjectStore, clients: ClientStore) -> World:
    """The users, projects and clients of the world, in whichever store the repositories are."""
    ids = {}
    for name, admin in (
        ("admin", True),
        ("manager", False),
        ("editor", False),
        ("contributor", False),
        ("viewer", False),
        ("outsider", False),
    ):
        ids[name] = (await users.create(name, PASSWORD, full_name=name.title(), is_admin=admin)).id
    project = await projects.create("Building permit")
    other = await projects.create("Demolition permit")
    await projects.set_member(project.project_id, ids["manager"], Role.MANAGER)
    await projects.set_member(project.project_id, ids["editor"], Role.EDITOR)
    await projects.set_member(project.project_id, ids["contributor"], Role.CONTRIBUTOR)
    await projects.set_member(project.project_id, ids["viewer"], Role.VIEWER)
    await projects.set_member(other.project_id, ids["outsider"], Role.MANAGER)
    public, _ = await clients.create("Native app", [REDIRECT, "http://127.0.0.1/other"], public=True)
    confidential, secret = await clients.create("Server app", [REDIRECT], public=False)
    return World(
        project_id=project.project_id,
        other_project_id=other.project_id,
        public_client_id=public.client_id,
        confidential_client_id=confidential.client_id,
        confidential_secret=secret or "",
        users=ids,
    )


async def _build(settings: Settings) -> World:
    if settings.store_url is not None:  # PostgreSQL holds the server's own data (ADR 0029), and no graph is touched
        async with store_session(settings, wait_seconds=10.0) as store:
            return await populate(store.users, store.projects, store.clients)
    graph = make_store(settings) or make_graph(settings)  # the server's own data (ADR 0027)
    try:
        await apply_schema(graph)
        return await populate(UserRepository(graph), ProjectRepository(graph), ClientRepository(graph))
    finally:
        await graph.close()


def build_world(settings: Settings) -> World:
    return asyncio.run(_build(settings))


def login_as(client: TestClient, world: World, username: str) -> Session:
    """Sign ``username`` in through the public client and return the bearer session."""
    return sign_in(
        client,
        client_id=world.public_client_id,
        redirect_uri=world.redirect,
        username=username,
        password=world.password,
    )


def login_with_scope(client: TestClient, world: World, username: str, scope: str) -> Session:
    """Like ``login_as`` but asking for an explicit scope string, e.g. ``"profile admin"``."""
    code, _query, verifier = authorize(
        client,
        client_id=world.public_client_id,
        redirect_uri=world.redirect,
        username=username,
        password=world.password,
        scope=scope,
    )
    assert code is not None
    return exchange(client, code=code, verifier=verifier, client_id=world.public_client_id, redirect_uri=world.redirect)
