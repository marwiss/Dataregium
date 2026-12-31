# This file was generated with the assistance of an AI coding tool.
"""A server that comes back after a hard stop takes up what was under way at once, when no other process is here."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from dataregium.ids import new_id
from dataregium.ifcgraph.service import IfcGraphService
from dataregium.postgres.database import Postgres
from dataregium.storage import LocalStorage
from dataregium.store.accounts.postgres import PostgresProjectRepository
from dataregium.store.jobs.postgres import PostgresValidationRepository
from tests.conftest import test_settings as make_settings
from tests.integration.conftest import PostgresTarget, emptied_postgres

pytestmark = pytest.mark.integration


@pytest.fixture
async def postgres(postgres_target: PostgresTarget) -> AsyncIterator[Postgres]:
    opened = await emptied_postgres(postgres_target)
    yield opened
    await opened.close()


async def test_a_process_knows_whether_it_is_alone(postgres: Postgres, postgres_target: PostgresTarget) -> None:
    assert await postgres.alone() and await postgres.alone(), "its own lock is no one else's"
    other = Postgres(postgres_target.url, postgres_target.password, connect_timeout_seconds=10.0)
    assert not await other.alone() and not await postgres.alone()
    other._alive.terminate()  # as a process that was killed leaves its connection
    for _ in range(50):
        if await postgres.alone():
            break
    else:
        pytest.fail("the lock did not go with the process")
    await other.close()


async def test_a_database_that_is_away_tells_nothing() -> None:
    away = Postgres("postgresql://nobody@127.0.0.1:1/none", "", connect_timeout_seconds=1.0)
    assert not await away.alone()
    await away.close()


@pytest.mark.parametrize("beside", [False, True])
async def test_a_check_cut_off_by_a_hard_stop_starts_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, postgres: Postgres, postgres_target: PostgresTarget, beside: bool
) -> None:
    project = await PostgresProjectRepository(postgres).create("Building permit")
    checks, check = PostgresValidationRepository(postgres), new_id()
    assert await checks.open_precheck(
        precheck_id=check, project_id=project.project_id, storage_key="prechecks/m", file_name="m.ifc", author="a"
    )
    assert await checks.claim(check), "it was under way when the server was killed"
    other = Postgres(postgres_target.url, postgres_target.password, connect_timeout_seconds=10.0)
    if beside:
        await other.alone()
    settings = make_settings(tmp_path, ifcgraph_enabled=True)
    service = IfcGraphService(object(), LocalStorage(tmp_path), settings, postgres=postgres)  # type: ignore[arg-type]
    service.graph = None
    started: list[str] = []
    monkeypatch.setattr(service, "_start_validation", lambda validation_id, *_, **__: started.append(validation_id))
    await service.resume_interrupted()
    assert started == ([] if beside else [check]), "one that another process may be making is left to it"
    await other.close()
