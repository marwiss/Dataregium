# This file was generated with the assistance of an AI coding tool.
"""The registry of the installation's processes (ADR 0033): each process writes its row, the administration's
overview lists the roles that run, a stopped process removes its row, and one that stopped without it expires."""

from __future__ import annotations

import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium import __version__, processes
from dataregium.main import create_app
from dataregium.postgres import tables
from dataregium.postgres.cleanup import delete_expired
from dataregium.settings import Settings
from tests.integration.conftest_accounts import build_world
from tests.integration.test_web_signin import web_sign_in

pytestmark = pytest.mark.integration


def _this(client: TestClient) -> dict[str, Any]:
    """This process's row, once the cleaner's first round has written it."""
    postgres = client.app.state.postgres  # type: ignore[attr-defined]
    for _ in range(100):
        rows = client.portal.call(processes.running, postgres)  # type: ignore[union-attr]
        if rows:
            return rows[0]
        time.sleep(0.1)
    raise AssertionError("the process never wrote its row")


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_process_is_listed_while_it_runs_and_goes_when_it_stops(settings: Settings, clean_database: None) -> None:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        this = _this(client)
        assert this["roles"] == ["core", "cde"] and this["version"] == __version__
        postgres = client.app.state.postgres  # type: ignore[attr-defined]
        call = client.portal.call  # type: ignore[union-attr]
        call(processes.seen, postgres, "other", ["geo"], "0.0.1", "2001-01-01T00:00:00.000Z", 60)
        rows = call(processes.running, postgres)
        assert processes.running_roles(rows) == {"core", "cde", "geo"}
        assert (rows[0]["process_id"], rows[0]["roles"]) == ("other", ["geo"]), "the earliest first"

        web_sign_in(client, world, "admin")
        overview = client.get("/admin")
        assert overview.status_code == 200
        assert "Processes" in overview.text and "core, cde" in overview.text and "0.0.1" in overview.text

        # One that stopped without removing its row expires, and the cleaner takes it.
        call(
            postgres.execute,
            "UPDATE server_processes SET expires_at = '2000-01-01T00:00:00.000Z' WHERE process_id = 'other'",
        )
        assert "geo" not in processes.running_roles(call(processes.running, postgres))
        assert call(delete_expired, postgres) >= 1
        assert call(postgres.run, "SELECT 1 FROM server_processes WHERE process_id = 'other'") == []

    with TestClient(create_app(settings, startup_wait_seconds=30)) as again:
        database = again.app.state.postgres  # type: ignore[attr-defined]
        found = again.portal.call(database.run, "SELECT process_id FROM server_processes")  # type: ignore[union-attr]
        assert this["process_id"] not in {row["process_id"] for row in found}, "a process removes its row as it stops"


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_running_server_leaves_its_database_empty_for_the_seed(settings: Settings, clean_database: None) -> None:
    """``docker compose exec api dataregium seed`` runs beside the server, whose row is in the registry."""
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        _this(client)
        postgres = client.app.state.postgres  # type: ignore[attr-defined]
        assert client.portal.call(tables.is_empty, postgres) is True  # type: ignore[union-attr]
