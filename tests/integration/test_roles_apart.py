# This file was generated with the assistance of an AI coding tool.
"""The core and the OpenCDE module in processes of their own against one PostgreSQL (ADR 0033, F215 b, F217 c).

Two applications stand for the two processes: the core's signs a user in and issues the token, and the module's,
which has no sign-in of its own, answers the BCF and Documents APIs for it, since a token is a row that any process
against the database checks. A project deleted through the core's administration takes the module's files with it.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)]


@pytest.fixture
def apart(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, TestClient, World]]:
    world = build_world(settings)
    core = settings.model_copy(update={"roles": ["core"]})
    cde = settings.model_copy(update={"roles": ["cde"]})
    with (
        TestClient(create_app(core, startup_wait_seconds=30)) as signing,
        TestClient(create_app(cde, startup_wait_seconds=30)) as serving,
    ):
        yield signing, serving, world


def test_a_token_from_the_core_opens_the_modules_apis(apart: tuple[TestClient, TestClient, World]) -> None:
    signing, serving, world = apart
    session = login_as(signing, world, "editor")
    assert signing.get("/bcf/3.0/projects", headers=session.headers).status_code == 404, "the core has no BCF"
    projects = serving.get("/bcf/3.0/projects", headers=session.headers)
    assert projects.status_code == 200 and world.project_id in {p["project_id"] for p in projects.json()}
    assert serving.get("/foundation/1.0/current-user", headers=session.headers).status_code == 200
    assert serving.get("/bcf/3.0/projects").status_code == 401, "and nothing without it"
    assert serving.get("/signin").status_code == 404, "the module signs no one in"


def test_the_servers_type_libraries_are_the_modules_admin_routes(apart: tuple[TestClient, TestClient, World]) -> None:
    """ADR 0038: the server's type libraries live in the module's process, which Caddy sends their path to, and an
    administrator's token from the core opens them there."""
    signing, serving, world = apart
    admin = login_with_scope(signing, world, "admin", "profile admin")
    assert signing.get("/admin/api/type-libraries", headers=admin.headers).status_code == 404, "not the core's"
    listed = serving.get("/admin/api/type-libraries", headers=admin.headers)
    assert listed.status_code == 200 and listed.json() == {"items": [], "total": 0}, listed.text
    editor = login_as(signing, world, "editor")
    assert serving.get("/admin/api/type-libraries", headers=editor.headers).status_code == 403

    # ADR 0033: the module's page in the administration is the module's too, opened with the core's session cookie,
    # and the core's menu links it; the overview lists both processes.
    web_sign_in(signing, world, "admin")
    serving.cookies = signing.cookies
    overview = signing.get("/admin")
    assert 'href="/admin/cde/type-libraries"' in overview.text and "core" in overview.text
    assert signing.get("/admin/cde/type-libraries").status_code == 404, "not the core's"
    page = serving.get("/admin/cde/type-libraries")
    assert page.status_code == 200 and "Type libraries" in page.text, page.text[:300]


def test_a_token_revoked_in_the_core_is_refused_by_the_module(apart: tuple[TestClient, TestClient, World]) -> None:
    signing, serving, world = apart
    session = login_as(signing, world, "editor")
    assert serving.get("/bcf/3.0/projects", headers=session.headers).status_code == 200
    revoked = signing.post(
        "/foundation/oauth2/revoke",
        data={"token": session.access_token, "client_id": world.public_client_id},
    )
    assert revoked.status_code == 200
    assert serving.get("/bcf/3.0/projects", headers=session.headers).status_code == 401


def test_the_cores_capabilities_name_the_modules_apis(apart: tuple[TestClient, TestClient, World]) -> None:
    signing, _serving, _world = apart
    body = signing.get("/.well-known/dataregium").json()
    assert body["apis"] == {"foundation": "1.0", "bcf": "3.0", "documents": "1.0"}
    assert body["extensions"]["admin_api"]["enabled"] and "ifc_changes" in body["extensions"]


def test_the_administration_deletes_a_project_with_the_modules_part(
    apart: tuple[TestClient, TestClient, World],
) -> None:
    signing, serving, world = apart
    outsider = login_as(signing, world, "outsider")  # the other project's manager

    def seen() -> set[str]:
        return {p["project_id"] for p in serving.get("/bcf/3.0/projects", headers=outsider.headers).json()}

    assert world.other_project_id in seen()
    admin = login_with_scope(signing, world, "admin", "profile admin")
    assert signing.delete(f"/admin/api/projects/{world.other_project_id}", headers=admin.headers).status_code == 204
    assert world.other_project_id not in seen()
