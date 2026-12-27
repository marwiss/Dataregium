# This file was generated with the assistance of an AI coding tool.
"""What the Compose files add up to, as Docker reads them; nothing is started."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCKER = shutil.which("docker")

pytestmark = pytest.mark.skipif(DOCKER is None, reason="needs Docker's command line")

ENV = """\
DATAREGIUM_STORE_PASSWORD=a-password-for-this-test
DATAREGIUM_GRAPH_PASSWORD=another-password-for-this-test
DATAREGIUM_DOMAIN=cde.example.org
"""
GRAPH = "COMPOSE_PROFILES=graph\n"  # tier 3: IFC-DB's models in a graph beside PostgreSQL
STORE = "postgresql://dataregium@store:5432/dataregium"


def _config(tmp_path: Path, *overlays: str, extra_env: str = "") -> dict:
    # A copy of docker/ with a .env of its own beside it, as in a checkout: .env names the files.
    shutil.copytree(ROOT / "docker", tmp_path / "docker")
    names = ":".join(f"docker/{name}" for name in ("compose.yaml", *overlays))
    env = f"COMPOSE_PATH_SEPARATOR=:\nCOMPOSE_FILE={names}\n" + ENV + extra_env
    (tmp_path / ".env").write_text(env, encoding="utf-8")
    done = subprocess.run(  # noqa: S603  # the arguments are this test's own
        [str(DOCKER), "compose", "config", "--format", "json"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)["services"]


def test_the_stack_has_postgresql_and_the_graph_comes_with_its_profile(tmp_path: Path) -> None:
    """F73 a: PostgreSQL holds the server's own data in every stack, unpublished; the graph of tier 3 starts only with
    COMPOSE_PROFILES=graph, which a stack of tiers 1 and 2 never names."""
    services = _config(tmp_path / "postgres", "compose.prod.yaml")
    assert {"store", "api", "proxy", "backup"} <= set(services) and "graph" not in services
    assert services["store"]["image"].startswith("docker.io/library/postgres:") and "ports" not in services["store"]
    for name in ("api", "backup"):
        assert services[name]["environment"]["DATAREGIUM_STORE_URL"] == STORE
        assert services[name]["depends_on"]["store"]["condition"] == "service_healthy"
    (backups,) = [volume for volume in services["api"]["volumes"] if volume["target"] == "/backups"]
    assert backups["read_only"] and services["api"]["environment"]["DATAREGIUM_BACKUP_DIR"] == "/backups"
    services = _config(tmp_path / "graph", "compose.prod.yaml", extra_env=GRAPH)
    assert services["api"]["environment"]["DATAREGIUM_GRAPH_URI"] == "bolt://graph:7687"
    assert services["backup"]["environment"]["DATAREGIUM_GRAPH_URI"] == "bolt://graph:7687"
    assert services["api"]["depends_on"]["graph"]["condition"] == "service_healthy"
    assert "ports" not in services["graph"] and services["api"]["environment"]["DATAREGIUM_STORE_URL"] == STORE


def test_development_publishes_the_databases_on_the_loopback_only(tmp_path: Path) -> None:
    services = _config(tmp_path / "postgres", "compose.dev.yaml")
    (published,) = services["store"]["ports"]
    assert published["host_ip"] == "127.0.0.1" and published["published"] == "5442" and "graph" not in services
    services = _config(tmp_path / "graph", "compose.dev.yaml", extra_env=GRAPH)
    assert {port["host_ip"] for port in services["graph"]["ports"]} == {"127.0.0.1"}


def test_the_local_engine_publishes_the_api_on_the_loopback_only(tmp_path: Path) -> None:
    services = _config(tmp_path, "compose.local.yaml", extra_env=GRAPH)  # dataregium init --local names the graph
    assert services["api"]["environment"]["DATAREGIUM_ENVIRONMENT"] == "local"
    assert services["api"]["environment"]["DATAREGIUM_PUBLIC_URL"] == "http://127.0.0.1:8000"
    assert services["api"]["environment"]["DATAREGIUM_LOCAL_IN_CONTAINER"] == "true", "serve listens in it (F77 a)"
    (published,) = services["api"]["ports"]
    assert published["host_ip"] == "127.0.0.1" and published["published"] == "8000"
    assert "ports" not in services["graph"] and "ports" not in services["store"], "the databases are never published"


def test_the_engine_in_its_container_gets_the_stacks_own_database_addresses(tmp_path: Path) -> None:
    """F78 a: .env names the databases on the loopback, for the engine on the computer; inside Compose the stack's
    own addresses replace them."""
    loopback = "DATAREGIUM_STORE_URL=postgresql://dataregium@127.0.0.1:5442/dataregium\nDATAREGIUM_GRAPH_URI=bolt://127.0.0.1:7697\n"
    services = _config(tmp_path, "compose.local.yaml", extra_env=GRAPH + loopback)
    assert services["api"]["environment"]["DATAREGIUM_STORE_URL"] == STORE
    assert services["api"]["environment"]["DATAREGIUM_GRAPH_URI"] == "bolt://graph:7687"


def test_without_a_container_the_engine_finds_its_databases_on_the_loopback(tmp_path: Path) -> None:
    """F78 a: compose.local-databases.yaml runs PostgreSQL and the graph, published on the loopback only, and no
    API container, since the engine runs on the computer itself."""
    services = _config(tmp_path, "compose.local-databases.yaml", extra_env=GRAPH)
    assert "api" not in services and {"store", "graph"} <= set(services)
    (store,) = services["store"]["ports"]
    (bolt,) = services["graph"]["ports"]
    assert (store["host_ip"], store["published"], bolt["host_ip"], bolt["published"]) == (
        "127.0.0.1",
        "5442",
        "127.0.0.1",
        "7697",
    )


def test_the_working_copy_joins_the_private_network_unpublished(tmp_path: Path) -> None:
    services = _config(tmp_path, "compose.local.yaml", "compose.workcopy.yaml")
    assert "ports" not in services["workcopy"] and services["workcopy"]["image"].startswith("docker.io/memgraph/")
    assert services["api"]["environment"]["DATAREGIUM_WORKCOPY_GRAPH_URI"] == "bolt://workcopy:7687"
    assert services["api"]["depends_on"]["workcopy"]["condition"] == "service_healthy"


def test_a_small_server_caps_memgraph_and_limits_the_containers(tmp_path: Path) -> None:
    stack = ("compose.prod.yaml", "compose.memgraph.yaml")
    flags = _config(tmp_path / "memgraph", *stack, extra_env=GRAPH)["graph"]["command"]
    services = _config(tmp_path / "small", *stack, "compose.small.yaml", extra_env=GRAPH)
    assert services["graph"]["command"] == [
        "--memory-limit=1536" if flag == "--memory-limit=0" else flag for flag in flags
    ], "compose.memgraph.yaml's flags, with a cap"
    mib = 1024 * 1024
    assert int(services["graph"]["mem_limit"]) == 2048 * mib and int(services["api"]["mem_limit"]) == 1024 * mib


def test_an_external_database_leaves_the_container_out(tmp_path: Path) -> None:
    address = "neo4j+s://xxxx.databases.neo4j.io"
    services = _config(
        tmp_path,
        "compose.prod.yaml",
        "compose.external-db.yaml",
        extra_env=f"DATAREGIUM_STACK_GRAPH_URI={address}\n" + GRAPH,
    )
    assert "graph" not in services
    assert services["api"]["environment"]["DATAREGIUM_GRAPH_URI"] == address
    assert services["backup"]["environment"]["DATAREGIUM_GRAPH_URI"] == address


def test_the_roles_run_in_services_of_their_own_behind_one_proxy(tmp_path: Path) -> None:
    """ADR 0033: with compose.roles.yaml the core and the OpenCDE module are two services of the same image against
    the same PostgreSQL and files, unpublished, and Caddy sends the module's paths to the one."""
    services = _config(tmp_path / "roles", "compose.prod.yaml", "compose.roles.yaml")
    assert services["api"]["command"][-2:] == ["--role", "core"]
    assert services["cde"]["command"][-2:] == ["--role", "cde"] and "ports" not in services["cde"]
    assert services["cde"]["image"] == services["api"]["image"]
    assert (
        services["cde"]["environment"]["DATAREGIUM_STORE_URL"] == services["api"]["environment"]["DATAREGIUM_STORE_URL"]
    )
    assert [v["target"] for v in services["cde"]["volumes"]] == ["/data"]
    assert services["cde"]["volumes"][0]["source"] == services["api"]["volumes"][0]["source"]
    assert services["proxy"]["environment"]["DATAREGIUM_CDE_UPSTREAM"] == "cde:8000"
    caddyfile = (ROOT / "docker" / "Caddyfile").read_text(encoding="utf-8")
    assert "{$DATAREGIUM_CDE_UPSTREAM:api:8000}" in caddyfile, "without the overlay one process serves every path"
    assert "path /admin/api/type-libraries /admin/api/type-libraries/* /admin/cde/*" in caddyfile, (
        "the module's admin routes and pages"
    )


def test_the_geodata_module_gets_postgis_and_a_service_of_its_own(tmp_path: Path) -> None:
    """ADR 0033, F212 a: compose.geo.yaml gives the store PostGIS on the same major version and Alpine, and runs the
    module in `geo`, reading the files unwritten; before compose.roles.yaml the core ends alone in `api`."""
    services = _config(tmp_path / "geo", "compose.prod.yaml", "compose.geo.yaml")
    assert (
        services["store"]["image"].startswith("docker.io/postgis/postgis:17-")
        and "alpine" in services["store"]["image"]
    )
    assert services["geo"]["command"][-2:] == ["--role", "geo"] and "ports" not in services["geo"]
    assert services["api"]["command"][-2:] == ["--role", "core,cde"]
    assert (
        services["geo"]["volumes"][0]["read_only"]
        and services["proxy"]["environment"]["DATAREGIUM_GEO_UPSTREAM"] == "geo:8000"
    )
    assert list(services["geo"]["networks"]) == ["geo"], "PostgreSQL and the proxy alone, no way out"
    assert {"geo", "internal"} <= set(services["store"]["networks"]) and "geo" in services["proxy"]["networks"]
    both = _config(tmp_path / "both", "compose.prod.yaml", "compose.geo.yaml", "compose.roles.yaml")
    assert both["api"]["command"][-2:] == ["--role", "core"] and both["cde"]["command"][-2:] == ["--role", "cde"]
    assert both["proxy"]["environment"] == {
        **both["proxy"]["environment"],
        "DATAREGIUM_GEO_UPSTREAM": "geo:8000",
        "DATAREGIUM_CDE_UPSTREAM": "cde:8000",
    }
    store = (ROOT / "docker" / "compose.yaml").read_text(encoding="utf-8")
    assert "postgres:17." in store, "the store without the module keeps the same major version"
    alone = _config(tmp_path / "alone", "compose.prod.yaml", "compose.geo.yaml", "compose.geo-only.yaml")
    assert alone["api"]["command"][-2:] == ["--role", "core"], "F219 e: no OpenCDE server"
    (data,) = alone["geo"]["volumes"]
    assert data["target"] == "/data" and not data.get("read_only"), "the geodata service stores the files it is sent"
    assert list(alone["geo"]["networks"]) == ["geo"]
    assert alone["api"]["environment"]["DATAREGIUM_ROLES"] == '["core"]'


def test_an_update_migrates_before_the_new_server_starts(tmp_path: Path) -> None:
    """Servern's point 3: in production the service migrate applies the new release's migrations and stops, and the
    servers wait for it and start without migrating; each says its roles, so that `dataregium doctor` in its container
    checks what it serves (a geodata service reads /data mounted read-only)."""
    services = _config(tmp_path / "prod", "compose.prod.yaml")
    migrate = services["migrate"]
    assert (
        migrate["command"] == ["migrate"]
        and migrate["restart"] == "no"
        and migrate["image"] == services["api"]["image"]
    )
    assert migrate["pull_policy"] == "always" and migrate["read_only"] and "ports" not in migrate
    assert migrate["environment"]["DATAREGIUM_STORE_URL"] == STORE and "volumes" not in migrate
    assert services["api"]["depends_on"]["migrate"]["condition"] == "service_completed_successfully"
    assert services["api"]["environment"]["DATAREGIUM_MIGRATE_AT_START"] == "false"
    both = _config(tmp_path / "both", "compose.prod.yaml", "compose.geo.yaml", "compose.roles.yaml")
    assert both["api"]["environment"]["DATAREGIUM_ROLES"] == '["core"]'
    assert both["cde"]["environment"]["DATAREGIUM_ROLES"] == '["cde"]'
    assert both["cde"]["depends_on"]["migrate"]["condition"] == "service_completed_successfully"
    assert both["geo"]["environment"]["DATAREGIUM_ROLES"] == '["geo"]'
    for name in ("cde", "geo"):
        assert both[name]["environment"]["DATAREGIUM_MIGRATE_AT_START"] == "false"
    geo = _config(tmp_path / "geo", "compose.prod.yaml", "compose.geo.yaml")
    assert geo["api"]["environment"]["DATAREGIUM_ROLES"] == '["core", "cde"]'
    development = _config(tmp_path / "dev", "compose.dev.yaml")
    assert "migrate" not in development, "a development stack migrates as its server starts"
    assert "DATAREGIUM_MIGRATE_AT_START" not in development["api"]["environment"]
