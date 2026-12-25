# This file was generated with the assistance of an AI coding tool.
"""A project's repository mirrored to a forge (ADR 0032, F206 c-F209 c): off by default, connected by a manager who
acknowledges that the files leave the server, the token never shown again, pushed in the cleaner's round and gone
when it expires. The forge here is a folder; PostgreSQL alone, as the repositories are (F99 a)."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.accounts.roles import Role
from dataregium.main import create_app
from dataregium.postgres.cleanup import delete_expired
from dataregium.repos import remote
from dataregium.repos import routes as routes_remote
from dataregium.repos.doctor import git_remotes_check
from dataregium.settings import Settings
from dataregium.store.accounts.postgres import PostgresProjectRepository
from dataregium.store.accounts.remotes import PostgresRemotes
from dataregium.store.logbook.postgres import audit_log_store
from tests.conftest import FIXTURES_DIR
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
from tests.integration.test_ai_policy import audited
from tests.integration.test_git_repos import _upload
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)]
GIT = shutil.which("git")
if GIT is None:
    pytest.skip("git is not installed", allow_module_level=True)
DATA = (FIXTURES_DIR / "three_walls_gtin.ifc").read_bytes()
TOKEN = "github_pat_0123456789abcdefghij"  # nosec B105: a test's own
URL = "https://github.com/owner/plans.git"


@pytest.fixture
def mirroring(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World, Settings]]:
    settings = settings.model_copy(
        update={
            "git_enabled": True,
            "git_remotes_enabled": True,
            "git_remote_hosts": ["github.com"],
            "cleanup_interval_seconds": 3600,
        }
    )
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world, settings


def _round(client: TestClient, settings: Settings) -> int:
    state: Any = client.app.state  # type: ignore[attr-defined]
    remotes = PostgresRemotes(state.postgres)
    secret = settings.secret_key.get_secret_value()
    audit_log = audit_log_store(state.store, state.postgres)
    hosts = settings.git_remote_hosts
    return client.portal.call(remote.push_round, state.git, remotes, secret, audit_log, hosts)  # type: ignore[union-attr]


def test_a_manager_mirrors_the_projects_repository_to_a_forge(
    mirroring: tuple[TestClient, World, Settings], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, world, settings = mirroring
    address = f"/manage/1.0/projects/{world.project_id}/remote"
    manager = login_with_scope(client, world, "manager", "profile bcf documents project")
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")  # the upload page is the web's
    capabilities = client.get("/.well-known/dataregium").json()["extensions"]["git"]["remote"]
    assert capabilities == {
        "enabled": True,
        "url": "/manage/1.0/projects/{project_id}/remote",
        "hosts": ["github.com"],
        "github_app": False,
    }
    assert client.get(address, headers=manager.headers).status_code == 404, "not connected yet"

    body = {"url": URL, "token": TOKEN, "acknowledged": True}
    for wrong, field in (({"acknowledged": False}, None), ({"url": "http://github.com/o/r.git"}, "https")):
        refused = client.put(address, json={**body, **wrong}, headers=manager.headers)
        assert refused.status_code in (400, 422) and TOKEN not in refused.text, refused.text
        if field:
            assert field in refused.json()["message"]
    assert client.put(address, json={**body, "token": "short"}, headers=manager.headers).status_code in (400, 422)
    assert (
        client.put(address, json={**body, "expires_at": "2999-01-01T00:00:00Z"}, headers=manager.headers).status_code
        == 400
    )
    assert client.put(address, json=body, headers=editor.headers).status_code == 403, "a manager's alone"

    forge = tmp_path / "forge.git"
    subprocess.run([str(GIT), "init", "--bare", "--quiet", str(forge)], check=True)  # noqa: S603
    monkeypatch.setattr(routes_remote, "check_url", lambda url, hosts: forge.as_posix())
    monkeypatch.setattr(remote, "check_url", lambda url, hosts: url)
    monkeypatch.setattr(remote, "PROTOCOLS", ("file",))
    connected = client.put(address, json=body, headers=manager.headers)
    assert connected.status_code == 200, connected.text
    shown = connected.json()
    assert shown["status"] == "waiting" and shown["max_file_bytes"] == 100 * 1024 * 1024
    assert TOKEN not in connected.text and "token" not in shown, "never shown again"
    row = client.portal.call(  # type: ignore[union-attr]
        client.app.state.postgres.one,  # type: ignore[attr-defined]
        "SELECT token FROM project_remotes WHERE project_id = $1",
        world.project_id,
    )
    assert row is not None and TOKEN not in row["token"], "kept sealed"

    version = _upload(client, world, editor, {"file_name": "model.ifc"}, DATA, "1")
    assert _round(client, settings) == 1
    status = client.get(address, headers=manager.headers).json()
    assert status["status"] == "pushed" and status["pushed"] == ["refs/heads/main"] and status["left_out"] == []
    head = (
        subprocess.run(  # noqa: S603
            [str(GIT), "--git-dir", str(forge), "rev-parse", "refs/heads/main"], capture_output=True, check=True
        )
        .stdout.decode("ascii")
        .strip()
    )
    assert len(head) == 40 and version["version_index"] == 1
    assert _round(client, settings) == 0, "nothing new, nothing pushed"
    doctor = client.portal.call(git_remotes_check, client.app.state.postgres)  # type: ignore[union-attr,attr-defined]
    assert doctor.ok and doctor.params == {"projects": 1, "failing": 0, "left_out": 0, "files": "-"}
    events = [details for _, details in audited(client, world, "git.remote")]
    assert events and events[0]["project_id"] == world.project_id
    assert not any(TOKEN in str(details) for details in events)
    assert [details["url"] for _, details in audited(client, world, "manage.remote.set")] == [forge.as_posix()]

    # The connection goes with the token's time, and a manager can end it before.
    assert client.delete(address, headers=manager.headers).status_code == 204
    assert client.get(address, headers=manager.headers).status_code == 404
    assert client.put(address, json=body, headers=manager.headers).status_code == 200
    postgres = client.app.state.postgres  # type: ignore[attr-defined]
    gone = client.portal.call(delete_expired, postgres, "2999-01-01T00:00:00Z")  # type: ignore[union-attr]
    # The sign-ins expire too, so the row is read as it is left.
    assert gone >= 1 and client.portal.call(PostgresRemotes(postgres).get, world.project_id) is None  # type: ignore[union-attr]


def test_the_mirror_is_off_by_default(settings: Settings, clean_database: None) -> None:
    settings = settings.model_copy(update={"git_enabled": True})
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        manager = login_with_scope(client, world, "manager", "profile project")
        address = f"/manage/1.0/projects/{world.project_id}/remote"
        assert client.get("/.well-known/dataregium").json()["extensions"]["git"]["remote"] == {"enabled": False}
        assert client.get(address, headers=manager.headers).status_code == 404
        put = client.put(address, json={"url": URL, "token": TOKEN, "acknowledged": True}, headers=manager.headers)
        assert put.status_code == 404


def test_an_administrator_mirrors_a_project_through_the_github_app(
    mirroring: tuple[TestClient, World, Settings], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F206 c: only an administrator connects a project through the server's GitHub App, without a token; each push
    asks for the installation's token of that repository and keeps none of it."""
    client, world, settings = mirroring
    key = tmp_path / "app.pem"
    key.write_bytes(b"the token below is the test's own, so this key is never read")
    app = settings.model_copy(update={"git_github_app_id": 5970423, "git_github_app_key_file": key})
    monkeypatch.setattr(client.app.state, "settings", app)  # type: ignore[attr-defined]
    address = f"/manage/1.0/projects/{world.project_id}/remote"
    body = {"url": URL, "acknowledged": True}
    assert client.get("/.well-known/dataregium").json()["extensions"]["git"]["remote"]["github_app"]

    manager = login_with_scope(client, world, "manager", "profile bcf documents project")
    assert client.put(f"{address}/github-app", json=body, headers=manager.headers).status_code == 403, "never a manager"
    admin = login_with_scope(client, world, "admin", "profile admin")
    refused = client.put(f"{address}/github-app", json=body, headers=admin.headers)
    assert refused.status_code == 404, "an administrator who is no member does not see the project (B-85)"
    state0: Any = client.app.state  # type: ignore[attr-defined]
    client.portal.call(  # type: ignore[union-attr]
        PostgresProjectRepository(state0.postgres).set_member, world.project_id, world.users["admin"], Role.MANAGER
    )
    admin = login_with_scope(client, world, "admin", "profile admin")
    assert (
        client.put(
            f"{address}/github-app", json={**body, "url": "https://gitlab.com/o/r"}, headers=admin.headers
        ).status_code
        == 400
    )

    forge = tmp_path / "forge.git"
    subprocess.run([str(GIT), "init", "--bare", "--quiet", str(forge)], check=True)  # noqa: S603
    monkeypatch.setattr(routes_remote, "check_url", lambda url, hosts: url)
    monkeypatch.setattr(remote, "check_url", lambda url, hosts: url)
    monkeypatch.setattr(remote, "PROTOCOLS", ("file",))
    connected = client.put(f"{address}/github-app", json=body, headers=admin.headers)
    assert connected.status_code == 200 and connected.json()["auth"] == "github-app", connected.text
    assert client.get(address, headers=manager.headers).json()["auth"] == "github-app", "the manager sees it"

    asked: list[tuple[int, Path, str]] = []

    async def token(app_id: int, key_file: Path, url: str) -> str:
        asked.append((app_id, key_file, url))
        return "ghs_the-installations-token"

    monkeypatch.setattr(remote, "installation_token", token)
    given_back: list[str] = []

    async def revoke(token: str) -> None:
        given_back.append(token)

    monkeypatch.setattr(remote, "revoke", revoke)
    # the test's forge is a folder: the row's address is turned into it for the push alone
    real_push = remote.push

    async def push(git, repository, url, *rest):  # type: ignore[no-untyped-def]
        return await real_push(git, repository, forge.as_posix(), *rest)

    monkeypatch.setattr(remote, "push", push)
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    _upload(client, world, editor, {"file_name": "model.ifc"}, DATA, "1")
    state: Any = client.app.state  # type: ignore[attr-defined]
    pushed = client.portal.call(  # type: ignore[union-attr]
        remote.push_round,
        state.git,
        PostgresRemotes(state.postgres),
        settings.secret_key.get_secret_value(),
        audit_log_store(state.store, state.postgres),
        settings.git_remote_hosts,
        (5970423, key),
    )
    assert pushed == 1 and asked == [(5970423, key, URL)]
    assert given_back == ["ghs_the-installations-token"], "the token went back after the push"
    assert client.get(address, headers=manager.headers).json()["status"] == "pushed"
    row = client.portal.call(  # type: ignore[union-attr]
        state.postgres.one, "SELECT token, auth FROM project_remotes WHERE project_id = $1", world.project_id
    )
    assert row == {"token": "", "auth": "github-app"}, "no token kept"


def test_a_token_sealed_before_a_rotation_of_the_secret_is_sealed_again_at_its_push(
    mirroring: tuple[TestClient, World, Settings], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DATAREGIUM_SECRET_KEY_PREVIOUS: the token sealed with the old secret still opens, and is sealed with the new."""
    client, world, settings = mirroring
    address = f"/manage/1.0/projects/{world.project_id}/remote"
    manager = login_with_scope(client, world, "manager", "profile bcf documents project")
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    forge = tmp_path / "forge.git"
    subprocess.run([str(GIT), "init", "--bare", "--quiet", str(forge)], check=True)  # noqa: S603
    monkeypatch.setattr(routes_remote, "check_url", lambda url, hosts: forge.as_posix())
    monkeypatch.setattr(remote, "check_url", lambda url, hosts: url)
    monkeypatch.setattr(remote, "PROTOCOLS", ("file",))
    body = {"url": URL, "token": TOKEN, "acknowledged": True}
    assert client.put(address, json=body, headers=manager.headers).status_code == 200
    _upload(client, world, editor, {"file_name": "model.ifc"}, DATA, "1")
    state: Any = client.app.state  # type: ignore[attr-defined]
    query = "SELECT token FROM project_remotes WHERE project_id = $1"
    before = client.portal.call(state.postgres.one, query, world.project_id)["token"]  # type: ignore[union-attr]
    old, new = settings.secret_key.get_secret_value(), "n" * 48
    pushed = client.portal.call(  # type: ignore[union-attr]
        remote.push_round,
        state.git,
        PostgresRemotes(state.postgres),
        new,
        audit_log_store(state.store, state.postgres),
        settings.git_remote_hosts,
        None,
        old,
    )
    assert pushed == 1 and client.get(address, headers=manager.headers).json()["status"] == "pushed"
    after = client.portal.call(state.postgres.one, query, world.project_id)["token"]  # type: ignore[union-attr]
    assert after != before and remote.unseal(new, after) == TOKEN, "sealed again with the new secret"
    with pytest.raises(remote.RemoteRefused):
        remote.unseal(old, after)
