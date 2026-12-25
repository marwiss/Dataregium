# This file was generated with the assistance of an AI coding tool.
"""Control plans' roles (F228 a, Dataspatium's B-102): a performer, who is no member, reaches the topics assigned to it
in the BCF API and nothing else, and sets their status alone; a commenter reads the whole project and comments.

A performer must never see another topic of the project, its comments or viewpoints, nor any document, model or
geodata: those areas read through memberships, which a performer has none of. PostgreSQL alone holds performers."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.accounts.roles import Role
from dataregium.main import create_app
from dataregium.postgres.database import Postgres
from dataregium.settings import Settings
from dataregium.store.accounts.postgres import PostgresProjectRepository
from tests.integration.conftest_accounts import World, build_world, login_as

pytestmark = pytest.mark.integration


def _role(settings: Settings, project_id: str, user_id: str, role: Role) -> None:
    async def run() -> None:
        postgres = Postgres(
            settings.store_url or "", settings.store_password.get_secret_value(), connect_timeout_seconds=10
        )
        try:
            await PostgresProjectRepository(postgres).set_member(project_id, user_id, role)
        finally:
            await postgres.close()

    asyncio.run(run())


@pytest.fixture
def plan(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World]]:
    world = build_world(settings)
    _role(settings, world.project_id, world.users["contributor"], Role.PERFORMER)
    _role(settings, world.project_id, world.users["viewer"], Role.COMMENTER)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


def _topic(client: TestClient, world: World, headers: dict[str, str], title: str, assigned: str | None) -> str:
    body: dict[str, Any] = {"title": title, **({"assigned_to": assigned} if assigned else {})}
    made = client.post(f"/bcf/3.0/projects/{world.project_id}/topics", json=body, headers=headers)
    assert made.status_code == 201, made.text
    return made.json()["guid"]


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_performer_reaches_its_assigned_topics_and_nothing_else(plan: tuple[TestClient, World]) -> None:
    client, world = plan
    manager = login_as(client, world, "manager").headers
    mine = _topic(client, world, manager, "Fuktmätning i bjälklag", "contributor")
    other = _topic(client, world, manager, "Brandcellsgräns", "editor")
    _topic(client, world, manager, "Ingen tilldelad", None)
    assert (
        client.post(
            f"/bcf/3.0/projects/{world.project_id}/topics/{other}/comments", json={"comment": "secret"}, headers=manager
        ).status_code
        == 201
    )

    performer = login_as(client, world, "contributor").headers
    base = f"/bcf/3.0/projects/{world.project_id}"
    listed = client.get("/bcf/3.0/projects", params={"includeAuthorization": "true"}, headers=performer).json()
    (project,) = [p for p in listed if p["project_id"] == world.project_id]
    assert project["authorization"]["project_actions"] == [], "it creates no topic"
    topics = client.get(f"{base}/topics", headers=performer).json()
    assert [topic["guid"] for topic in topics] == [mine], "its own topic alone"
    assert client.get(f"{base}/topics/{other}", headers=performer).status_code == 404
    assert client.get(f"{base}/topics/{other}/comments", headers=performer).status_code == 404
    assert client.post(f"{base}/topics/{other}/comments", json={"comment": "x"}, headers=performer).status_code == 404
    assert client.post(f"{base}/topics", json={"title": "Mine"}, headers=performer).status_code == 403

    said = client.post(f"{base}/topics/{mine}/comments", json={"comment": "Uppmätt 2,1 %"}, headers=performer)
    assert said.status_code == 201, said.text
    current = client.get(f"{base}/topics/{mine}", headers=performer).json()
    put = {k: current[k] for k in ("title", "assigned_to") if current.get(k) is not None}
    assert client.put(f"{base}/topics/{mine}", json={**put, "title": "Annat"}, headers=performer).status_code == 403
    done = client.put(f"{base}/topics/{mine}", json={**put, "topic_status": "Closed"}, headers=performer)
    assert done.status_code == 200 and done.json()["topic_status"] == "Closed", done.text

    # every area outside the BCF API reads through memberships, which a performer has none of
    policy = f"/documents/1.0/projects/{world.project_id}/ai-policy"
    assert client.get(policy, headers=performer).status_code == 404, "no member of the Documents API"
    assert client.get(policy, headers=login_as(client, world, "viewer").headers).status_code == 200


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_commenter_reads_everything_and_only_comments(plan: tuple[TestClient, World]) -> None:
    client, world = plan
    manager = login_as(client, world, "manager").headers
    topic = _topic(client, world, manager, "Fuktmätning", "contributor")
    nämnd = login_as(client, world, "viewer").headers
    base = f"/bcf/3.0/projects/{world.project_id}"
    assert [t["guid"] for t in client.get(f"{base}/topics", headers=nämnd).json()] == [topic]
    assert client.post(f"{base}/topics/{topic}/comments", json={"comment": "Noterat"}, headers=nämnd).status_code == 201
    assert client.post(f"{base}/topics", json={"title": "Nytt"}, headers=nämnd).status_code == 403
    current = client.get(f"{base}/topics/{topic}", headers=nämnd).json()
    closed = {"title": current["title"], "topic_status": "Closed"}
    assert client.put(f"{base}/topics/{topic}", json=closed, headers=nämnd).status_code == 403


@pytest.mark.security
@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_performer_reaches_the_documents_its_topics_reference(plan: tuple[TestClient, World]) -> None:
    """F266 d: a performer reads the documents a reference of a topic assigned to it names (a verifikat's attachments,
    the server's signatures), and no other document of the project."""
    client, world = plan
    manager = login_as(client, world, "manager").headers
    base = f"/bcf/3.0/projects/{world.project_id}"
    mine = _topic(client, world, manager, "Fuktmätning i bjälklag", "contributor")
    other = _topic(client, world, manager, "Brandcellsgräns", "editor")

    def document(name: str, topic: str | None) -> str:
        disposition = {"Content-Disposition": f'attachment; filename="{name}"'}
        made = client.post(f"{base}/documents", content=name.encode(), headers={**manager, **disposition})
        assert made.status_code == 201, made.text
        guid = made.json()["guid"]
        if topic:
            reference = {"document_guid": guid, "description": "Bilaga"}
            linked = client.post(f"{base}/topics/{topic}/document_references", json=reference, headers=manager)
            assert linked.status_code == 201, linked.text
        return guid

    reached, elsewhere, loose = document("matning.pdf", mine), document("brand.pdf", other), document("los.pdf", None)
    performer = login_as(client, world, "contributor").headers
    assert [d["guid"] for d in client.get(f"{base}/documents", headers=performer).json()] == [reached]
    got = client.get(f"{base}/documents/{reached}", headers=performer)
    assert (got.status_code, got.content) == (200, b"matning.pdf")
    for guid in (elsewhere, loose):
        assert client.get(f"{base}/documents/{guid}", headers=performer).status_code == 404
    assert len(client.get(f"{base}/documents", headers=manager).json()) == 3, "a member reaches them all"

    # Moved to another performer, the topic takes its documents with it.
    current = client.get(f"{base}/topics/{mine}", headers=manager).json()
    moved = client.put(
        f"{base}/topics/{mine}", json={"title": current["title"], "assigned_to": "editor"}, headers=manager
    )
    assert moved.status_code == 200, moved.text
    assert client.get(f"{base}/documents/{reached}", headers=performer).status_code == 404
