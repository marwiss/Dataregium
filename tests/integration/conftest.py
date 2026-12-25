# This file was generated with the assistance of an AI coding tool.
"""Integration fixtures: a real graph database in a container, and PostgreSQL in one when a test asks for it.

Neo4j always; Memgraph too when ``DATAREGIUM_TEST_MEMGRAPH=1`` (in CI when the graph's code changes),
which is how the dialect-neutral Cypher of ADR 0003 is proven. One container
per test session; every test starts from an empty graph. PostgreSQL (ADR 0029)
starts with the first test that asks for ``postgres_target`` or ``pg``, once
for the session; every such test starts from empty tables with the migrations
applied.

Two ways to reach the database from a test:

* ``graph``: an async :class:`Graph` for repository tests (``async def test_...``).
  All awaits run in the test's own event loop, which the async driver needs.
* ``client``: the application in a ``TestClient`` for API tests (sync). The
  app owns its own driver; the database is wiped with the sync driver first.

A module or test marked ``both_stores`` runs twice: with the server's own data
in the graph, and in PostgreSQL with IFC-DB off and no graph at all at the
graph's address (F69 b), which shows that the APIs of tiers 1 and 2 need none.
"""

from __future__ import annotations

import asyncio
import os
import re
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from neo4j import GraphDatabase
from pydantic import SecretStr
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from dataregium.bootstrap import make_graph
from dataregium.graph.cleanup import wipe
from dataregium.graph.graph import Graph
from dataregium.graph.schema import apply_schema
from dataregium.main import create_app
from dataregium.postgres.database import Postgres
from dataregium.postgres.schema import migrate
from dataregium.settings import GraphDialect, Settings
from tests.conftest import test_settings

NEO4J_IMAGE = "neo4j:5.26.32-community"
MEMGRAPH_IMAGE = "memgraph/memgraph:3.14.0"
NEO4J_PASSWORD = "integration-test-password"
POSTGRES_IMAGE = "postgres:17.6-alpine"
#: PostgreSQL with PostGIS, for the geodata module (F212 a): the same major version as the server's.
POSTGIS_IMAGE = "postgis/postgis:17-3.5-alpine"
#: Every table of the store but the ledger of the migrations, whichever areas have theirs, emptied at once.
EMPTY_POSTGRES = """
DO $$
DECLARE tables text;
BEGIN
    SELECT string_agg(format('%I', tablename), ', ') INTO tables
    FROM pg_tables t WHERE schemaname = current_schema() AND tablename <> 'schema_migrations'
      AND NOT EXISTS (  -- an extension's own table, as PostGIS's spatial_ref_sys, stays as it is
          SELECT 1 FROM pg_depend d
          WHERE d.classid = 'pg_class'::regclass AND d.deptype = 'e'
            AND d.objid = format('%I.%I', t.schemaname, t.tablename)::regclass
      );
    IF tables IS NOT NULL THEN
        EXECUTE 'TRUNCATE ' || tables || ' CASCADE';
    END IF;
END
$$
"""

pytestmark = pytest.mark.integration


def _targets() -> list[str]:
    targets = ["neo4j"]
    if os.environ.get("DATAREGIUM_TEST_MEMGRAPH") == "1":
        targets.append("memgraph")
    return targets


def _host(container: DockerContainer) -> str:
    """Where the test reaches the container, over IPv4: through Podman on Windows ``localhost`` is tried as ::1
    first, which can wait long before the client goes on to 127.0.0.1."""
    host = container.get_container_host_ip()
    return "127.0.0.1" if host == "localhost" else host


def _graph_container(dialect: GraphDialect) -> tuple[DockerContainer, str, str]:
    """The graph database's container, not started, with its user and password."""
    if dialect is GraphDialect.NEO4J:
        container = (
            DockerContainer(NEO4J_IMAGE)
            .with_env("NEO4J_AUTH", f"neo4j/{NEO4J_PASSWORD}")
            .with_env("NEO4J_server_memory_heap_max__size", "512m")
            .with_env("NEO4J_server_memory_pagecache_size", "128m")
            .with_exposed_ports(7687)
            .waiting_for(LogMessageWaitStrategy(re.compile(r"Started\.")).with_startup_timeout(120))
        )
        return container, "neo4j", NEO4J_PASSWORD
    container = (
        DockerContainer(MEMGRAPH_IMAGE)
        .with_command("--telemetry-enabled=false")
        .with_exposed_ports(7687)
        .waiting_for(LogMessageWaitStrategy(re.compile(r"You are running Memgraph")).with_startup_timeout(120))
    )
    return container, "", ""


class GraphTarget:
    """The session's graph database, started when a test first asks for its address: a test whose server keeps its
    data in PostgreSQL never does. With ``DATAREGIUM_TEST_GRAPH=0`` a test that does is skipped, so that a round for
    tiers 1 and 2 starts no graph at all (F69 b)."""

    def __init__(self, dialect: GraphDialect) -> None:
        self.dialect = dialect
        self._container, self.user, self.password = _graph_container(dialect)
        self._uri: str | None = None
        self._tried = False

    @property
    def uri(self) -> str:
        if os.environ.get("DATAREGIUM_TEST_GRAPH") == "0":  # a round without tier 3 (F69 b); CI runs it at each push
            pytest.skip("DATAREGIUM_TEST_GRAPH=0: no graph in this round")
        if self._uri is None:
            if self._tried:  # one wait for a database that does not start, not one for each test
                raise RuntimeError(
                    f"the {self.dialect.value} container did not start, as the first test that asked says"
                )
            self._tried = True
            self._container.start()
            self._uri = f"bolt://{_host(self._container)}:{self._container.get_exposed_port(7687)}"
        return self._uri

    def stop(self) -> None:
        self._container.stop()


@pytest.fixture(scope="session", params=_targets())
def graph_target(request: pytest.FixtureRequest) -> Iterator[GraphTarget]:
    target = GraphTarget(GraphDialect.NEO4J if request.param == "neo4j" else GraphDialect.MEMGRAPH)
    try:
        yield target
    finally:
        target.stop()


#: Where the graph would be for a test whose server keeps nothing in one: a port nothing listens on, so that any
#: statement sent there fails instead of finding the session's Neo4j.
NO_GRAPH = "bolt://127.0.0.1:9"


def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    if "store_kind" in metafunc.fixturenames and metafunc.definition.get_closest_marker("both_stores"):
        metafunc.parametrize("store_kind", ["graph", "postgres"], indirect=True)


@pytest.fixture
def store_kind(request: pytest.FixtureRequest) -> str:
    """Where the server's own data is: ``graph`` unless a ``both_stores`` test asks for ``postgres`` as well."""
    return getattr(request, "param", "graph")


@pytest.fixture
def settings(graph_target: GraphTarget, tmp_path: Path, store_kind: str, request: pytest.FixtureRequest) -> Settings:
    common = {
        "graph_connect_timeout_seconds": 10.0,
        "cleanup_interval_seconds": 3600,
        "upload_part_bytes": 1024,  # small parts so multi-part uploads are exercised with small files
    }
    if store_kind == "postgres":
        if graph_target.dialect is not GraphDialect.NEO4J:  # the server asks no graph: once is enough
            pytest.skip("the PostgreSQL variant runs once, beside Neo4j")
        target: PostgresTarget = request.getfixturevalue("postgres_target")
        return test_settings(
            tmp_path,
            graph_dialect=GraphDialect.NEO4J,
            graph_uri=NO_GRAPH,
            store_url=target.url,
            store_password=SecretStr(target.password),
            ifcgraph_enabled=False,
            **common,
        )
    return test_settings(
        tmp_path,
        graph_dialect=graph_target.dialect,
        graph_uri=graph_target.uri,
        graph_user=graph_target.user,
        graph_password=graph_target.password,
        **common,
    )


@pytest.fixture
def merging(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, Any, Settings]]:
    """Tier 2 with the repositories and IFC Three-Way Merge (ADR 0030, F227 b), which the ifc-db extra brings.
    PostgreSQL alone (F99 a)."""
    from tests.integration.conftest_accounts import build_world

    pytest.importorskip("ifc3way", reason="IFC Three-Way Merge comes with the ifc-db extra")
    on = bim_settings(settings).model_copy(update={"git_enabled": True})
    world = build_world(on)
    with TestClient(create_app(on, startup_wait_seconds=30)) as client:
        yield client, world, on


def bim_settings(settings: Settings, **extra: Any) -> Settings:
    """The settings of a test of the BIM functions: on the files alone, with no graph, when PostgreSQL holds the
    server's own data (tier 2, F59), and with IFC-DB's graph otherwise (tier 3); several parts for the fixture model
    and time for the workers."""
    on: dict[str, Any] = {"bim_enabled": True} if settings.store_url is not None else {"ifcgraph_enabled": True}
    return settings.model_copy(update={"upload_part_bytes": 4096, "ifcgraph_timeout_seconds": 300, **on, **extra})


@pytest.fixture
def clean_database(graph_target: GraphTarget, settings: Settings, request: pytest.FixtureRequest) -> None:
    """Empty the database with the sync driver (safe from any event loop), or PostgreSQL's tables when the server's
    own data is there."""
    if settings.store_url is not None:
        target: PostgresTarget = request.getfixturevalue("postgres_target")
        asyncio.run(_close(emptied_postgres(target)))
        return
    with GraphDatabase.driver(graph_target.uri, auth=(graph_target.user, graph_target.password)) as driver:
        while True:
            records, _, _ = driver.execute_query(
                "MATCH (n) WITH n LIMIT 2000 DETACH DELETE n RETURN count(*) AS n", database_=settings.database_name
            )
            if not records or records[0]["n"] == 0:
                break


@pytest.fixture
async def graph(settings: Settings, clean_database: None) -> AsyncIterator[Graph]:
    """A connected Graph with an empty database and the schema applied, for async tests."""
    if settings.store_url is not None:
        pytest.fail("a test of both stores asks for the graph, which the server without one never has")
    graph = make_graph(settings)
    await apply_schema(graph)
    await wipe(graph)
    try:
        yield graph
    finally:
        await graph.close()


@pytest.fixture
def client(settings: Settings, clean_database: None) -> Iterator[TestClient]:
    """The application connected to the test database, for sync API tests."""
    with TestClient(create_app(settings, startup_wait_seconds=30)) as test_client:
        yield test_client


@dataclass(frozen=True)
class PostgresTarget:
    url: str  # without the password, as DATAREGIUM_STORE_URL wants it
    password: str


@pytest.fixture(scope="session")
def postgres_target() -> Iterator[PostgresTarget]:
    with PostgresContainer(POSTGRES_IMAGE, driver=None) as container:
        host, port = _host(container), container.get_exposed_port(5432)
        yield PostgresTarget(f"postgresql://{container.username}@{host}:{port}/{container.dbname}", container.password)


@pytest.fixture(scope="session")
def postgis_target() -> Iterator[PostgresTarget]:
    """A PostgreSQL with PostGIS of its own, for the geodata module's tests (ADR 0033)."""
    with PostgresContainer(POSTGIS_IMAGE, driver=None) as container:
        host, port = _host(container), container.get_exposed_port(5432)
        yield PostgresTarget(f"postgresql://{container.username}@{host}:{port}/{container.dbname}", container.password)


async def emptied_postgres(target: PostgresTarget) -> Postgres:
    """A connection to the migrated database with every table emptied; the caller closes it."""
    postgres = Postgres(target.url, target.password, connect_timeout_seconds=10.0)
    await migrate(postgres)
    await postgres.execute(EMPTY_POSTGRES)
    return postgres


async def _close(opening: Any) -> None:
    postgres = await opening
    await postgres.close()


@pytest.fixture
async def pg(postgres_target: PostgresTarget) -> AsyncIterator[Postgres]:
    """A migrated PostgreSQL with empty tables, for async tests."""
    postgres = await emptied_postgres(postgres_target)
    try:
        yield postgres
    finally:
        await postgres.close()
