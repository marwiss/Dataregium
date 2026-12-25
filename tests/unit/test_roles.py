# This file was generated with the assistance of an AI coding tool.
"""The core and the modules as roles of a process (ADR 0033, F215 b, F217 c)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from dataregium.main import create_app
from dataregium.modules import load, served
from tests.conftest import test_settings as make_settings  # aliased so pytest does not collect it as a test

STORE = "postgresql://cde@127.0.0.1:9/cde"


def found(tmp_path: Path, **values: object) -> set[str]:
    """Which of the probes the process answers rather than 404 (a probe that needs a token answers 401)."""
    settings = make_settings(tmp_path, **values)
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        return {path for path in PROBES if client.get(path, follow_redirects=False).status_code != 404}


SIGN_IN, CAPABILITIES, HEALTH, INDEX = "/signin", "/.well-known/dataregium", "/healthz", "/"
BCF, FOUNDATION, ADMIN = "/bcf/3.0/projects", "/foundation/versions", "/admin/api/overview"
REMOTE = "/manage/1.0/projects/00000000-0000-4000-8000-000000000000/remote"
PROBES = (SIGN_IN, CAPABILITIES, HEALTH, INDEX, BCF, FOUNDATION, ADMIN, REMOTE)


def test_the_dataregium_module_is_installed_under_its_entry_point() -> None:
    module = load("cde")
    assert module.name == "cde" and "/bcf/" in module.api_prefixes
    with pytest.raises(LookupError, match="no module named 'nothing'"):
        load("nothing")


def test_by_default_one_process_serves_the_core_and_every_module(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    assert settings.serves("core") and settings.serves("cde")
    assert [module.name for module in served(settings)] == ["cde"]
    assert found(tmp_path) == set(PROBES)


def test_the_core_alone_has_the_sign_in_and_the_administration_but_no_api(tmp_path: Path) -> None:
    assert found(tmp_path, roles=["core"], store_url=STORE) == {SIGN_IN, CAPABILITIES, HEALTH, INDEX, ADMIN}


def test_the_dataregium_module_alone_has_its_apis_but_no_sign_in(tmp_path: Path) -> None:
    # The mirror is the module's (ADR 0032): it asks for a token before it says whether it is on.
    assert found(tmp_path, roles=["cde"], store_url=STORE) == {HEALTH, BCF, FOUNDATION, REMOTE}


def test_a_role_must_be_installed_and_split_only_with_postgresql(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="at least one role"):
        make_settings(tmp_path, roles=[], store_url=STORE)
    with pytest.raises(ValidationError, match="does not install"):
        make_settings(tmp_path, roles=["core", "cde"], modules=[], store_url=STORE)
    with pytest.raises(ValidationError, match="only with the server's own data in PostgreSQL"):
        make_settings(tmp_path, roles=["core"])
    assert make_settings(tmp_path, roles=["core", "cde"]).serves("cde")  # every role in one process


def test_the_geodata_module_is_off_until_installed_and_wants_postgresql(tmp_path: Path) -> None:
    """F211 a, ADR 0033: geo is installed only when DATAREGIUM_MODULES names it, and only with PostgreSQL; its process
    has none of the core's or the OpenCDE module's routes."""
    assert not make_settings(tmp_path).serves("geo")
    with pytest.raises(ValidationError, match="DATAREGIUM_MODULES names geo"):
        make_settings(tmp_path, modules=["cde", "geo"])
    both = make_settings(tmp_path, modules=["cde", "geo"], store_url=STORE)
    assert both.serves("geo") and [module.name for module in served(both)] == ["cde", "geo"]
    assert load("geo").api_prefixes == ("/geo/",)
    assert found(tmp_path, modules=["cde", "geo"], roles=["geo"], store_url=STORE) == {HEALTH}


@pytest.mark.parametrize(("roles", "uses"), [(None, True), (["core"], True), (["cde"], True), (["geo"], False)])
def test_in_tier_3_the_geodata_process_alone_waits_for_no_graph(
    tmp_path: Path, roles: list[str] | None, uses: bool
) -> None:
    """compose.geo.yaml runs it on a network without the graph."""
    settings = make_settings(tmp_path, modules=["cde", "geo"], roles=roles, store_url=STORE, ifcgraph_enabled=True)
    assert settings.uses_graph is uses


def test_the_tiles_have_a_rate_limit_of_their_own(tmp_path: Path) -> None:
    """SA-145: a map asks for tens of tiles a view, so the geodata module's tiles count in a bucket of their own."""
    from dataregium.ratelimit import PathRateLimitMiddleware

    settings = make_settings(tmp_path, modules=["cde", "geo"], store_url=STORE)
    (pattern, limit) = load("geo").rate_limits(settings)[0]  # type: ignore[misc]
    middleware = PathRateLimitMiddleware(None, api_limit="600/minute", patterns=((pattern, limit),))  # type: ignore[arg-type]
    tile = "/geo/1.0/projects/p/collections/d.l/tiles/WebMercatorQuad/0/0/0"
    assert middleware.patterns[0][0].match(tile) and limit == "3000/minute"
    assert not middleware.patterns[0][0].match("/geo/1.0/projects/p/collections/d.l/items")


def test_a_process_that_reads_geodata_files_refuses_the_github_apps_key(tmp_path: Path) -> None:
    """The security review's M3: the process of the geodata module, which reads users' files, must not be able to
    read the key that writes to every repository the app is installed on."""
    from dataregium.main import create_app

    key = tmp_path / "app.pem"
    key.write_bytes(b"a key the test never reads")
    both = {"modules": ["cde", "geo"], "store_url": STORE, "git_github_app_key_file": key, "git_github_app_id": 1}
    with pytest.raises(RuntimeError, match="without the GitHub App's key"):
        create_app(make_settings(tmp_path, **both), startup_wait_seconds=0)
    create_app(make_settings(tmp_path, **both, roles=["core", "cde"]), startup_wait_seconds=0)  # apart, it starts
