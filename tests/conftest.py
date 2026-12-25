# This file was generated with the assistance of an AI coding tool.
"""Shared fixtures.

Unit tests run the app without a database: the graph URI points at a closed
port and the app does not wait for it. Integration tests (``tests/integration``)
start a real Neo4j, and optionally Memgraph, with testcontainers.
"""

from __future__ import annotations

import os
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings

REPO_ROOT = Path(__file__).resolve().parents[1]
# Hypothesis (Schemathesis) keeps its examples with the other tool caches, not in a folder of its own.
os.environ.setdefault("HYPOTHESIS_STORAGE_DIRECTORY", str(REPO_ROOT / ".cache" / "hypothesis"))
SPEC_DIR = REPO_ROOT / "spec"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def shares(files: Counter[str], of: int) -> dict[str, int]:
    """Which of ``of`` parts each file of tests is run in: a file whole, the largest first, to the part with the fewest
    tests. Every part works it out from the same files, so that each file is in one of them and none is left out."""
    held = [0] * of
    given: dict[str, int] = {}
    for name, tests in sorted(files.items(), key=lambda item: (-item[1], item[0])):
        given[name] = held.index(min(held))
        held[given[name]] += tests
    return given


@pytest.hookimpl(trylast=True)  # after -m has chosen
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """``DATAREGIUM_TEST_PART=2/3`` runs the second of three parts, side by side with the others in CI."""
    if not (asked := os.environ.get("DATAREGIUM_TEST_PART")):
        return
    part, of = map(int, asked.split("/"))
    if not 1 <= part <= of:
        raise pytest.UsageError(f"DATAREGIUM_TEST_PART={asked}: a part and how many there are, as 2/3")
    given = shares(Counter(item.location[0] for item in items), of)
    config.hook.pytest_deselected(items=[item for item in items if given[item.location[0]] != part - 1])
    items[:] = [item for item in items if given[item.location[0]] == part - 1]


def test_settings(tmp_path: Path | None = None, **overrides: object) -> Settings:
    """Settings for tests: no .env file, readable logs, generous limits where tests need them."""
    values: dict[str, object] = {
        "environment": "test",
        "tier": "experimental",  # the tests' servers keep their own data in a graph unless told otherwise (F75 b)
        "public_url": "http://testserver",
        "secret_key": "test-secret-key-that-is-long-enough-for-signing",
        "graph_uri": "bolt://127.0.0.1:9",  # discard port: connection refused immediately
        "graph_password": "test-password",
        "graph_connect_timeout_seconds": 1.0,
        "log_json": False,
        "log_level": "WARNING",
        "rate_limits_enabled": False,
        "sign_in_throttle_enabled": False,
        "two_step_for_admins": False,  # the tests that need it turn it on (F271 a)
        "two_step_for_all": False,  # and F274 a
        "ntp_server": "",  # tests never touch the network
    }
    if tmp_path is not None:
        values["data_dir"] = tmp_path / "data"
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return test_settings(tmp_path)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    """App without a database (startup does not wait for one)."""
    with TestClient(create_app(settings, startup_wait_seconds=0)) as test_client:
        yield test_client
