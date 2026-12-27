# This file was generated with the assistance of an AI coding tool.
"""The ``dataregium`` command line: run, inspect and administer the server.

dataregium init [--dev]            write .env with fresh secrets
dataregium serve                   start the HTTP server
dataregium local                   the local engine with its own PostgreSQL, no container
dataregium doctor                  check configuration and the database
dataregium migrate                 apply the migrations, then stop
dataregium upgrade-check           before a restart on a new release: is the upgrade safe?
dataregium seed                    load demonstration data into an empty database
dataregium user ...                create, list, disable users; set passwords; grant project roles
dataregium project ...             create and list projects, manage members and extensions
dataregium client ...              register OAuth2 clients, rotate secrets
dataregium cleanup                 delete expired codes, tokens and sessions now
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
from collections.abc import Awaitable, Callable, Coroutine
from pathlib import Path
from typing import Annotated, Any, TypeVar
from urllib.parse import urlsplit

import typer

from dataregium import __version__
from dataregium.settings import LOOPBACK_HOSTS, Settings, Tier, in_a_container

app = typer.Typer(no_args_is_help=True, help="Dataregium OpenCDE server.", rich_markup_mode="markdown")
user_app = typer.Typer(no_args_is_help=True, help="Manage users and their project roles.")
project_app = typer.Typer(no_args_is_help=True, help="Manage projects, members and BCF extensions.")
client_app = typer.Typer(no_args_is_help=True, help="Manage OAuth2 clients.")
app.add_typer(user_app, name="user")
app.add_typer(project_app, name="project")
app.add_typer(client_app, name="client")

T = TypeVar("T")


def _settings():
    from pydantic import ValidationError
    from pydantic_settings import SettingsError

    from dataregium.settings import Settings, env_name

    try:
        return Settings()
    except ValidationError as exc:
        told = []
        for error in exc.errors():
            field = str(error["loc"][0]) if error["loc"] else ""
            name = env_name(field) if field in Settings.model_fields else field
            told.append(f"{name}: {error['msg']}" if name else error["msg"])
    except SettingsError as exc:  # a list that is not JSON: the field's name is in the message, and never its value
        found = re.search(r'field "(\w+)"', str(exc))
        name = env_name(found.group(1)) if found else "a setting"
        told = [f'{name}: write a list as JSON, such as ["https://app.example.org"]']
    for line in told:
        typer.secho(f"CONFIG  {line}", fg=typer.colors.RED, err=True)
    raise typer.Exit(code=2)


def _run(work: Callable[..., Awaitable[T]]) -> T:
    """Run ``work(store, settings)`` against the server's own data (``bootstrap.Store``): in PostgreSQL when
    ``DATAREGIUM_STORE_URL`` names it (ADR 0029), else in the store's graph, or the IFC graph's connection when no store
    of its own is configured (ADR 0027)."""
    from dataregium.bootstrap import store_session

    settings = _settings()

    async def main() -> T:
        async with store_session(settings) as store:
            return await work(store, settings)

    return _until_done(main())


def _run_both(work: Callable[..., Awaitable[T]], **session: Any) -> T:
    """Run ``work(graphs, settings)`` with the IFC graph and the server's own data (``bootstrap.Graphs``), for what
    touches the models too; ``session`` goes to ``bootstrap.graph_session``."""
    from dataregium.bootstrap import graph_session

    settings = _settings()

    async def main() -> T:
        async with graph_session(settings, **session) as graphs:
            return await work(graphs, settings)

    return _until_done(main())


def _until_done(main: Coroutine[Any, Any, T]) -> T:
    from dataregium.bootstrap import GraphUnavailable
    from dataregium.postgres.database import PostgresUnavailable
    from dataregium.postgres.schema import MigrationError

    try:
        return asyncio.run(main)
    except (GraphUnavailable, PostgresUnavailable, MigrationError) as exc:
        typer.secho(f"FAIL    {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from None


def _fail(message: str) -> typer.Exit:
    typer.secho(f"ERROR   {message}", fg=typer.colors.RED, err=True)
    return typer.Exit(code=1)


def _needs_models() -> None:
    """Refuse at once a command on the models in the IFC graph on a server that uses no graph (tiers 1 and 2,
    F58 a), instead of waiting for a database that is not there."""
    if not _settings().uses_graph:
        raise _fail("this server uses no graph (DATAREGIUM_STORE_URL, and IFC-DB off), so it keeps no models there")


# --------------------------------------------------------------------------- server


@app.command()
def version() -> None:
    """Print the server version."""
    print(__version__)


RoleOption = Annotated[
    str | None,
    typer.Option(
        help="What this process serves, as core,cde (ADR 0033): the core and the installed modules named; "
        "all of them unless given or DATAREGIUM_ROLES names some."
    ),
]


def _set_roles(role: str | None) -> None:
    if role is not None:
        os.environ["DATAREGIUM_ROLES"] = json.dumps([part.strip() for part in role.split(",") if part.strip()])


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Interface to bind. Use 0.0.0.0 inside a container.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="TCP port.")] = 8000,
    reload: Annotated[bool, typer.Option(help="Restart on code changes (development only).")] = False,
    role: RoleOption = None,
) -> None:
    """Start the HTTP server with uvicorn."""
    import uvicorn

    _not_dumpable()
    _set_roles(role)  # the application reads them from the environment, as uvicorn imports it
    settings = _settings()  # fail fast on bad configuration, before the socket opens
    if settings.is_local and settings.local_in_container and not in_a_container():
        raise _fail(  # a .env written for the container, on any interface
            "DATAREGIUM_LOCAL_IN_CONTAINER is set, but this process runs in no container: the local engine "
            "listens on the loopback only (ADR 0023, F77 a)"
        )
    if settings.is_local and host not in LOOPBACK_HOSTS:
        if not settings.local_in_container:
            raise _fail(
                f"the local engine listens on the loopback only, not on {host} (ADR 0023); in a container, "
                "compose.local.yaml sets DATAREGIUM_LOCAL_IN_CONTAINER=true"
            )
        typer.secho(
            f"NOTE    the local engine listens on {host} inside its container; Compose publishes it on the "
            "host's loopback alone (F77 a)",
            err=True,
        )
    uvicorn.run(
        "dataregium.asgi:app",
        host=host,
        port=port,
        reload=reload,
        proxy_headers=True,
        forwarded_allow_ips=",".join(settings.trusted_proxies),
        server_header=False,
        log_config=None,
    )


@app.command()
def local(
    folder: Annotated[
        Path | None, typer.Option(help="Where the engine and its data live; the system's place for a program's data.")
    ] = None,
    browser: Annotated[bool, typer.Option(help="Open the engine in the browser when it answers.")] = True,
) -> None:
    """Run the local engine in tier 2 on this computer without any container: the first start fetches PostgreSQL and
    makes the database, the settings and an administrator (ADR 0042). Ctrl+C stops it."""
    from dataregium import local as engine

    def write_env(path: Path, port: int) -> None:
        _write_private(path, "\n".join(_local_lines(graph=False, port=port)) + "\n")

    try:
        engine.run((folder or engine.user_folder()).resolve(), write_env=write_env, say=typer.echo, browser=browser)
    except engine.LocalError as exc:
        raise _fail(str(exc)) from None


def _not_dumpable() -> None:
    """On Linux, make the server's process not dumpable, so that a worker of the same user cannot read its memory or
    its environment through /proc (its database password, its secret key), should a file made to take over a reader
    succeed (the security review's M3). Nothing elsewhere."""
    if not sys.platform.startswith("linux"):
        return
    import ctypes

    try:
        libc = ctypes.CDLL(None, use_errno=True)
        libc.prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE = 4, 0: not dumpable
    except (OSError, AttributeError):
        typer.secho("NOTE    the server's process could not be made non-dumpable", err=True)


def _interactive() -> bool:
    return sys.stdin.isatty()


def _ask_for_values() -> tuple[str | None, list[str]]:
    """The public address, or None for this machine only, and the lines for .env that the answers add."""
    if not typer.confirm("Will other people use this server, over the internet?", default=False):
        if typer.confirm(
            "Turn on what the quick start with Dataspatium uses (self-registration, request log, IFC-DB)?",
            default=True,
        ):
            return None, [
                "DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=true",
                "DATAREGIUM_REQUEST_LOG_ENABLED=true",
                "DATAREGIUM_IFC_DB_ENABLED=true",
            ]
        return None, []
    while True:
        url = typer.prompt("The server's public address, for example https://cde.example.org").strip().rstrip("/")
        parts = urlsplit(url)
        if parts.scheme == "https" and parts.hostname and not parts.path:
            break
        typer.echo("        It has to be https:// and a host name, with no path after it.")
    extra = []
    email = typer.prompt(
        "An e-mail address for messages about the certificate (optional)", default="", show_default=False
    )
    if email.strip():
        extra.append(f"DATAREGIUM_ACME_EMAIL={email.strip()}")
    if typer.confirm(
        "Let applications register themselves? Most servers register them in the administration", default=False
    ):
        extra.append("DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=true")
    if typer.confirm("Turn uploaded IFC models into a graph?", default=False):
        extra.append("DATAREGIUM_IFC_DB_ENABLED=true")
    return url, extra


def _say_what_comes_next(url: str, *, dev: bool) -> None:
    if dev:
        compose = "docker compose"
        steps = [
            f"{compose} up -d --build --wait",
            f"{compose} exec api dataregium seed",
            f"Then open {url}/ and follow docs/en/quickstart.md.",
        ]
    else:
        compose = "docker compose"
        steps = [
            f"Check that {url.removeprefix('https://')} points at this machine and that ports 80 and 443 are open.",
            f"{compose} pull",
            f"{compose} up -d",
            f"{compose} exec api dataregium doctor",
            f"{compose} exec api dataregium user create admin --admin",
            f'{compose} exec api dataregium client create "Your application" --public --redirect-uri https://app.example.org/callback',
            f"Then sign in at {url}/signin and see docs/en/deploy/vps-caddy.md.",
        ]
    typer.echo("        next:")
    for step in steps:
        typer.echo(f"          {step}")


def _graph_lines(*, dev: bool) -> list[str]:
    """Tier 3's graph for IFC-DB's models beside PostgreSQL (F58 a): Neo4j in the stack, which its profile starts."""
    return [
        "DATAREGIUM_IFC_DB_ENABLED=true",
        "DATAREGIUM_GRAPH_DIALECT=neo4j",
        # 127.0.0.1 rather than localhost: Windows resolves localhost to ::1 first, where Docker does not listen.
        "DATAREGIUM_GRAPH_URI=bolt://127.0.0.1:7697" if dev else "DATAREGIUM_GRAPH_URI=bolt://graph:7687",
        "DATAREGIUM_GRAPH_USER=neo4j",
        f"DATAREGIUM_GRAPH_PASSWORD={secrets.token_urlsafe(24)}",
        "NEO4J_HEAP=512m",
        "NEO4J_PAGECACHE=256m",
        *(("DATAREGIUM_DEV_NEO4J_HTTP_PORT=7484", "DATAREGIUM_DEV_NEO4J_BOLT_PORT=7697") if dev else ()),
        "COMPOSE_PROFILES=graph",
    ]


@app.command()
def init(
    dev: Annotated[bool, typer.Option("--dev", help="Local development on http://127.0.0.1:8000.")] = False,
    local: Annotated[
        bool, typer.Option("--local", help="The local engine on this computer, for Dataspatium (ADR 0023).")
    ] = False,
    public_url: Annotated[str | None, typer.Option(help="Public https URL of the server (production).")] = None,
    tier: Annotated[
        Tier | None,
        typer.Option(
            help="What the server offers: documents (1), bim-gis (2) or experimental (3, IFC-DB's graph beside "
            "PostgreSQL). bim-gis, unless the guide's answers ask for the graph; with --local, experimental unless bim-gis is given."
        ),
    ] = None,
    no_container: Annotated[
        bool,
        typer.Option(
            "--no-container",
            help="With --local: the engine runs on this computer, and Compose runs only its databases, published "
            "on the loopback (F78 a).",
        ),
    ] = False,
    force: Annotated[bool, typer.Option(help="Overwrite an existing .env.")] = False,
    path: Annotated[Path, typer.Option(help="Where to write the file.")] = Path(".env"),
) -> None:
    """Write a .env file with fresh secrets. Without --dev, --local or --public-url it asks, then says what comes
    next."""
    if path.exists() and not force:
        raise _fail(f"{path} exists; use --force to overwrite")
    if no_container and not local:
        raise _fail("--no-container is for the local engine: give --local too")
    if local:
        if tier is Tier.DOCUMENTS:
            raise _fail("--local is tier 2 (bim-gis) or 3 (experimental): the local engine works on the models")
        _write_local_env(path, container=not no_container, graph=tier is not Tier.BIM_GIS)
        return
    extra: list[str] = []
    guided = not dev and not public_url
    if guided:
        if not _interactive():
            raise _fail("give --public-url https://... for production, or --dev for local development")
        public_url, extra = _ask_for_values()
        dev = public_url is None
    url = "http://127.0.0.1:8000" if dev else (public_url or "").rstrip("/")
    if not dev and not url.startswith("https://"):
        raise _fail("the public URL must start with https:// in production")
    graph = "DATAREGIUM_IFC_DB_ENABLED=true" in extra  # the guide's answers ask for the graph
    chosen = tier or (Tier.EXPERIMENTAL if graph else Tier.BIM_GIS)
    if graph and chosen is not Tier.EXPERIMENTAL:
        raise _fail("IFC-DB's graph is tier 3: give --tier experimental, or answer no to the graph")
    lines = [
        "# Written by `dataregium init`. Keep this file private; it is git-ignored.",
        f"DATAREGIUM_ENVIRONMENT={'development' if dev else 'production'}",
        f"DATAREGIUM_PUBLIC_URL={url}",
        f"DATAREGIUM_TIER={chosen.value}",
        f"DATAREGIUM_SECRET_KEY={secrets.token_urlsafe(48)}",
        # The server's own data in PostgreSQL (F58 a); inside docker compose the stack's own address replaces this.
        # 127.0.0.1 rather than localhost: Windows resolves localhost to ::1 first, where Docker does not listen.
        "DATAREGIUM_STORE_URL=postgresql://dataregium@127.0.0.1:5442/dataregium"
        if dev
        else "DATAREGIUM_STORE_URL=postgresql://dataregium@store:5432/dataregium",
        f"DATAREGIUM_STORE_PASSWORD={secrets.token_urlsafe(24)}",
        "DATAREGIUM_LOG_LEVEL=DEBUG" if dev else "DATAREGIUM_LOG_LEVEL=INFO",
        "DATAREGIUM_LOG_JSON=false" if dev else "DATAREGIUM_LOG_JSON=true",
        'DATAREGIUM_CORS_ORIGINS=["*"]',
        'DATAREGIUM_TRUSTED_PROXIES=["127.0.0.1"]'
        if dev
        else 'DATAREGIUM_TRUSTED_PROXIES=["127.0.0.1", "172.16.0.0/12"]',
        "DATAREGIUM_ALLOW_LOCALHOST_REDIRECTS=true" if dev else "DATAREGIUM_ALLOW_LOCALHOST_REDIRECTS=false",
        "DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=true" if dev else "DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=false",
        # The demo accounts of a development server sign in with a password alone (F274 a asks the second step of
        # everyone elsewhere).
        *(("DATAREGIUM_TWO_STEP_FOR_ALL=false",) if dev else ()),
        *(("DATAREGIUM_DEV_PORT=8000", "DATAREGIUM_DEV_POSTGRES_PORT=5442") if dev else ()),
        # Which Compose files `docker compose` combines; the files live in docker/.
        "COMPOSE_PATH_SEPARATOR=:",
        "COMPOSE_FILE=docker/compose.yaml:docker/compose.dev.yaml"
        if dev
        else "COMPOSE_FILE=docker/compose.yaml:docker/compose.prod.yaml",
    ]
    if not dev:
        lines.append(f"DATAREGIUM_DOMAIN={url.removeprefix('https://')}")
    if chosen is Tier.EXPERIMENTAL:
        lines += _graph_lines(dev=dev)
    elif chosen is Tier.BIM_GIS:  # the BIM functions on the files, which IFC-DB brings in tier 3 (F59)
        lines += ["DATAREGIUM_BIM_ENABLED=true", "DATAREGIUM_IFC_RUNS_ENABLED=true"]
    # A value asked for replaces the line that says otherwise.
    names = {line.split("=", 1)[0] for line in extra}
    lines = [line for line in lines if line.split("=", 1)[0] not in names] + extra
    _write_private(path, "\n".join(lines) + "\n")
    typer.secho(f"OK      wrote {path}", fg=typer.colors.GREEN)
    if guided:
        _say_what_comes_next(url, dev=dev)
        return
    typer.echo("        next: docker compose up -d --build" if dev else "        next: see docs/en/deploy/vps-caddy.md")


def _write_private(path: Path, text: str) -> None:
    """Write a .env, which holds the passwords and the secret key, readable by its owner alone, also when --force
    overwrites one that others could read. The one before is kept beside it, since its keys may be the only ones."""
    if path.is_file():
        before = path.with_name(f"{path.name}.before")
        os.replace(path, before)
        before.chmod(0o600)
        typer.echo(
            f"        the one before is kept as {before}: its passwords and secret key open what they were made for"
        )
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(text)
    path.chmod(0o600)


def _local_lines(*, graph: bool, port: int = 5442) -> list[str]:
    """The local engine's settings (ADR 0023): loopback only, random passwords, the origins Dataspatium comes from.
    Without ``graph`` it is tier 2, whose only database is PostgreSQL (F294 a), on ``port``."""
    return [
        "# The local engine on this computer, written by `dataregium`. Keep this file private.",
        "DATAREGIUM_ENVIRONMENT=local",
        "DATAREGIUM_PUBLIC_URL=http://127.0.0.1:8000",
        # The models in the graph beside PostgreSQL (F58 a), or the BIM functions on the files (F59).
        f"DATAREGIUM_TIER={(Tier.EXPERIMENTAL if graph else Tier.BIM_GIS).value}",
        f"DATAREGIUM_SECRET_KEY={secrets.token_urlsafe(48)}",
        f"DATAREGIUM_STORE_URL=postgresql://dataregium@127.0.0.1:{port}/dataregium",
        f"DATAREGIUM_STORE_PASSWORD={secrets.token_urlsafe(24)}",
        *(
            (
                "DATAREGIUM_GRAPH_DIALECT=neo4j",
                "DATAREGIUM_GRAPH_URI=bolt://127.0.0.1:7697",
                "DATAREGIUM_GRAPH_USER=neo4j",
                f"DATAREGIUM_GRAPH_PASSWORD={secrets.token_urlsafe(24)}",
                "DATAREGIUM_IFC_DB_ENABLED=true",
                "NEO4J_HEAP=1g",
                "NEO4J_PAGECACHE=512m",
                "COMPOSE_PROFILES=graph",
            )
            if graph
            else ("DATAREGIUM_BIM_ENABLED=true", "DATAREGIUM_IFC_RUNS_ENABLED=true")
        ),
        "DATAREGIUM_LOG_LEVEL=INFO",
        "DATAREGIUM_LOG_JSON=false",
        # Where Dataspatium runs: from a file (origin null), from a local http server, or from its two addresses on
        # the internet (F298 a for the second).
        'DATAREGIUM_CORS_ORIGINS=["null", "http://127.0.0.1:8080", "https://marwiss.github.io", '
        '"https://client.opencdeserver.org"]',
        'DATAREGIUM_TRUSTED_PROXIES=["127.0.0.1"]',
        "DATAREGIUM_ALLOW_LOCALHOST_REDIRECTS=true",
        "DATAREGIUM_DYNAMIC_CLIENT_REGISTRATION=true",
        "DATAREGIUM_TWO_STEP_FOR_ALL=false",  # a server on this computer alone; its accounts sign in with a password
        # AI programs on this computer reach the projects' models through MCP (ADR 0028); every project is served here.
        "DATAREGIUM_MCP_ENABLED=true",
        "DATAREGIUM_DATASPATIUM_URL=https://client.opencdeserver.org",  # the app the pages open, with this server as source
    ]


def _write_local_env(path: Path, *, container: bool = True, graph: bool = True) -> None:
    """The local engine's .env with its databases in Compose. Their addresses are the computer's loopback, for the
    engine run on the computer itself (F78 a); inside Compose the stack's own addresses replace them, so that the same
    file serves the engine in its container."""
    lines = [
        *_local_lines(graph=graph),
        "DATAREGIUM_LOCAL_PORT=8000",
        "COMPOSE_PATH_SEPARATOR=:",
        "COMPOSE_FILE=docker/compose.yaml:docker/compose.local.yaml"
        if container
        else "COMPOSE_FILE=docker/compose.yaml:docker/compose.local-databases.yaml",
        *(() if container else ("DATAREGIUM_LOCAL_POSTGRES_PORT=5442",)),
        *(("DATAREGIUM_LOCAL_BOLT_PORT=7697",) if graph and not container else ()),
    ]
    _write_private(path, "\n".join(lines) + "\n")
    typer.secho(f"OK      wrote {path}", fg=typer.colors.GREEN)
    if container:
        typer.echo(
            "        next: docker compose up -d --build, then add http://127.0.0.1:8000 as a source in Dataspatium"
        )
        return
    typer.echo(
        "        next: uv sync --extra postgres --extra ifc-db, docker compose up -d ("
        f"{'the databases' if graph else 'PostgreSQL'}), then "
        "uv run dataregium serve, and add http://127.0.0.1:8000 as a source in Dataspatium"
    )


@app.command()
def doctor(role: RoleOption = None) -> None:
    """Check the configuration, the database and its schema, the storage, the clock and the server's headers, for
    what this process serves."""
    from dataregium.admin.doctor import run_checks
    from dataregium.bootstrap import make_graph, make_postgres, make_storage, make_store

    _set_roles(role)
    settings = _settings()

    async def work():
        graph = make_graph(settings)
        store = make_store(settings) or graph
        postgres = make_postgres(settings)
        try:
            return await run_checks(
                settings, graph, make_storage(settings), store=store, postgres=postgres, served_only=True
            )
        finally:
            if postgres is not None:
                await postgres.close()
            if store is not graph:
                await store.close()
            await graph.close()

    checks = asyncio.run(work())
    for check in checks:
        print(f"{check.word:7} {check.name}: {check.detail}")
    if not all(check.ok for check in checks):
        raise typer.Exit(code=1)


@app.command()
def migrate() -> None:
    """Apply PostgreSQL's migrations, those of the installed modules, and the graph's schema, then stop: before the
    new server starts, as compose.prod.yaml's service migrate does (DATAREGIUM_MIGRATE_AT_START=false)."""
    from dataregium.modules import installed
    from dataregium.postgres.schema import applied

    async def work(graphs, settings):
        if graphs.postgres is None:
            return "the graph's schema is applied; this server keeps no data in PostgreSQL"
        done = [f"PostgreSQL has its {len(await applied(graphs.postgres))} migrations"]
        for module in installed(settings):
            if module.migrate is not None:
                ran = await module.migrate(graphs.postgres)
                done.append(f"the module {module.name} ran {ran} of its own")
        return "; ".join(done)

    print(f"OK      {_run_both(work)}")


@app.command(name="upgrade-check")
def upgrade_check(role: RoleOption = None) -> None:
    """Before the server is restarted on a new release, in its image: the doctor's checks for what this process
    serves, the migrations the new release will apply, and whether the release before it can still read the database
    afterwards. Changes nothing; exits 1 when the upgrade is not safe."""
    from dataregium.admin.upgrade import upgrade_checks
    from dataregium.bootstrap import make_graph, make_postgres, make_storage, make_store

    _set_roles(role)
    settings = _settings()

    async def work():
        graph = make_graph(settings)
        store = make_store(settings) or graph
        postgres = make_postgres(settings)
        try:
            return await upgrade_checks(settings, graph, make_storage(settings), store=store, postgres=postgres)
        finally:
            if postgres is not None:
                await postgres.close()
            if store is not graph:
                await store.close()
            await graph.close()

    checks = asyncio.run(work())
    for check in checks:
        print(f"{check.word:7} {check.name}: {check.detail}")
    if not all(check.ok for check in checks):
        raise typer.Exit(code=1)


@app.command()
def cleanup() -> None:
    """Delete expired codes, tokens and sessions now (the server also does this on a timer)."""
    from dataregium.bootstrap import make_storage
    from dataregium.graph.cleanup import delete_expired
    from dataregium.postgres.cleanup import delete_expired as delete_expired_rows

    async def work(store, settings):
        if store.postgres is not None:  # and the files of the rows that own one, as the server's round does
            return await delete_expired_rows(store.postgres, storage=make_storage(settings)), "rows"
        return await delete_expired(store.graph), "nodes"

    deleted, what = _run(work)
    print(f"OK      deleted {deleted} expired {what}")


def _repositories(settings: Settings) -> Any:
    """The projects' repositories for the backup (ADR 0030), when an installed module keeps them (ADR 0033)."""
    from dataregium.modules import installed

    for module in installed(settings):
        if module.repositories is not None and (found := module.repositories(settings)) is not None:
            return found
    return None


@app.command()
def backup(
    target: Annotated[Path, typer.Argument(help="Directory that receives a new, timestamped backup folder.")],
) -> None:
    """Export the IFC graph, the server's own data (its own graph, or its tables in PostgreSQL) and all stored files
    to a folder (restorable into Neo4j or Memgraph, or into PostgreSQL). With DATAREGIUM_BACKUP_AGE_RECIPIENTS the
    folder is written as one file encrypted with age to those keys, and the folder removed (ADR 0040)."""
    from dataregium import backup as backups
    from dataregium import backup_age
    from dataregium.bootstrap import make_storage
    from dataregium.timeutil import now

    name = "dataregium-backup-" + now().strftime("%Y%m%dT%H%M%SZ")
    to = _settings().backup_recipients
    # Written under a hidden name and renamed when it is whole, so that one that failed never counts as a backup.
    folder = target / name
    plain = target / f".{name}"

    async def work(graphs, settings):
        return await backups.export(
            graphs.graph if graphs.models else None,
            make_storage(settings),
            plain,
            store=graphs.store,
            postgres=graphs.postgres,
            git=_repositories(settings),
        )

    try:
        manifest = _run_both(work)
        missing = backups.missing_files(plain)
        if not to:
            plain.rename(folder)
        else:
            sealed = target / (name + backup_age.SUFFIX)
            backup_age.seal(plain, sealed, to)
            folder = sealed
    except backups.BackupError as exc:
        raise _fail(str(exc)) from None
    finally:
        shutil.rmtree(plain, ignore_errors=True)
    print(f"OK      {folder}" + (f" (age, {len(to)} recipient{'s' if len(to) > 1 else ''})" if to else ""))
    print(f"        {manifest.nodes} nodes, {manifest.relationships} relationships, {manifest.files} files")
    if manifest.rows is not None:
        print(f"        {manifest.rows} rows of PostgreSQL, migration {manifest.store_migration:04d}")
    if manifest.repos is not None:
        print(f"        {manifest.repos} repositories of projects")
    if manifest.skipped_nodes:
        print(f"WARN    {manifest.skipped_nodes} nodes without a key were not exported")
    if missing:
        print(f"WARN    {missing} versions of documents have no file in the storage, and so none in the backup")
    print("        Keep .env apart from it: without DATAREGIUM_SECRET_KEY nobody's two-step sign-in works again")


@app.command()
def restore(
    source: Annotated[
        Path, typer.Argument(help="A backup folder written by `dataregium backup`, or its file encrypted with age.")
    ],
    force: Annotated[bool, typer.Option("--force", help="Replace what the database and the storage hold.")] = False,
    identity: Annotated[
        Path | None,
        typer.Option("--identity", "-i", help="The age private key that opens an encrypted backup (ADR 0040)."),
    ] = None,
    work_dir: Annotated[
        Path | None, typer.Option("--work-dir", help="Where an encrypted backup is unpacked for the restore.")
    ] = None,
) -> None:
    """Load a backup. Refuses to touch a database that is not empty unless --force is given. With the server's own
    data in PostgreSQL, a backup of PostgreSQL or of a graph restores into it; a backup of PostgreSQL does not
    restore into a graph. A backup encrypted with age is unpacked with --identity into a working folder, which is
    removed afterwards."""
    from dataregium import backup as backups

    if not source.is_file():
        _restore(source, force)
        return
    from dataregium import backup_age

    if identity is None:
        raise _fail("an encrypted backup needs --identity, the age private key that opens it")
    unpacked = Path(tempfile.mkdtemp(prefix="dataregium-restore-", dir=work_dir))
    try:
        folder = backup_age.unseal(source, identity, unpacked)
    except backups.BackupError as exc:
        shutil.rmtree(unpacked, ignore_errors=True)
        raise _fail(str(exc)) from None
    try:
        _restore(folder, force)
    finally:
        shutil.rmtree(unpacked, ignore_errors=True)


def _restore(source: Path, force: bool) -> None:
    from dataregium import backup as backups
    from dataregium.bootstrap import make_storage
    from dataregium.graph.cleanup import is_empty
    from dataregium.postgres import tables

    try:
        manifest = backups.read_manifest(source)
        missing = backups.missing_files(source)
    except backups.BackupError as exc:
        raise _fail(str(exc)) from None
    occupied = backups.BackupError("the database is not empty; use --force to replace its contents")

    async def work(graphs, settings):
        if not force:
            for graph in graphs.distinct():
                if not await is_empty(graph):
                    raise occupied
            if graphs.postgres is not None and not await tables.is_empty(graphs.postgres):
                raise occupied
        return await backups.restore(
            graphs.graph if graphs.models else None,
            make_storage(settings),
            source,
            store=graphs.store,
            postgres=graphs.postgres,
            git=_repositories(settings),
            replace=True,
        )

    try:
        aside = _run_both(work, migrations=False)  # the restore migrates PostgreSQL as it puts the rows back
    except backups.BackupError as exc:
        raise _fail(str(exc)) from None
    print(f"OK      restored backup from {manifest.created_at} ({manifest.dialect}, server {manifest.server_version})")
    print(f"        {manifest.nodes} nodes, {manifest.relationships} relationships, {manifest.files} files")
    if manifest.rows is not None:
        print(f"        {manifest.rows} rows of PostgreSQL")
    if aside is not None:
        print(f"        the files that were there are in {aside}: remove it when you no longer need them")
    if missing:
        print(f"WARN    {missing} versions of documents have no file in the backup")
    print("        If the server ran meanwhile, start it again")


@app.command()
def revoke(
    username: Annotated[str | None, typer.Option("--user", help="Revoke every token and session of this user.")] = None,
    client_id: Annotated[str | None, typer.Option("--client", help="Revoke every token issued to this client.")] = None,
    everything: Annotated[bool, typer.Option("--all", help="Revoke every token and session on the server.")] = False,
) -> None:
    """Revoke access: after a leaked laptop, a compromised client, or as the first step of an incident response."""
    if sum(bool(x) for x in (username, client_id, everything)) != 1:
        raise _fail("give exactly one of --user, --client or --all")

    async def work(store, _settings):
        tokens = store.tokens
        if everything:
            return await tokens.revoke_all()
        if username:
            user = await store.users.get_by_username(username)
            if user is None:
                raise typer.BadParameter(f"no user named {username}")
            return await tokens.revoke_all_for_user(user.id)
        return await tokens.revoke_all_for_client(client_id or "")

    deleted = _run(work)
    print(f"OK      revoked {deleted} tokens and sessions")


# --------------------------------------------------------------------------- users


@user_app.command("create")
def user_create(
    username: str,
    password: Annotated[str | None, typer.Option(help="Omit to generate one.")] = None,
    email: Annotated[str | None, typer.Option()] = None,
    full_name: Annotated[str | None, typer.Option()] = None,
    admin: Annotated[bool, typer.Option("--admin", help="Server administrator (admin UI, all management).")] = False,
    project: Annotated[
        str | None, typer.Option(help="Also create a project of this name, with the user as its manager.")
    ] = None,
) -> None:
    """Create a user."""
    from dataregium.accounts.roles import Role
    from dataregium.store.accounts.users import AccountError

    generated = password is None
    pw = password or secrets.token_urlsafe(12)

    async def work(store, _settings):
        try:
            made = await store.users.create(username, pw, email=email, full_name=full_name, is_admin=admin)
            if project is not None:
                # The project's only member approves their own changes; the setting is theirs when others join.
                own = await store.projects.create(project, approval_by_another=False)
                await store.projects.set_member(own.project_id, made.id, Role.MANAGER)
            return made
        except AccountError as exc:
            raise _fail(str(exc)) from None

    user = _run(work)
    print(f"OK      user {user.username} ({user.id}){' admin' if user.is_admin else ''}")
    if generated:
        print(f"        password {pw}  (shown once)")


@user_app.command("list")
def user_list() -> None:
    """List users with their project roles."""

    async def work(store, _settings):
        repo = store.users
        users = await repo.search()
        return [(u, await repo.memberships(u.id)) for u in users]

    for user, memberships in _run(work):
        flags = " admin" if user.is_admin else ""
        flags += " disabled" if user.disabled else ""
        roles = ", ".join(f"{name} ({role.value})" for _, name, role in memberships) or "-"
        print(f"{user.username:24} {user.full_name or '':30}{flags:10} {roles}")


@user_app.command("set-password")
def user_set_password(
    username: str, password: Annotated[str | None, typer.Option(help="Omit to generate one.")] = None
) -> None:
    """Set a user's password (shown once when generated), and sign the user out in every browser and application (F356)."""
    from dataregium import audit
    from dataregium.store.accounts.users import AccountError
    from dataregium.store.logbook.postgres import audit_log_store

    pw = password or secrets.token_urlsafe(12)

    async def work(store, _settings):
        repo = store.users
        user = await repo.get_by_username(username)
        if user is None:
            raise _fail("no such user")
        try:
            await repo.set_password(user.id, pw, must_change=password is None)
        except AccountError as exc:
            raise _fail(str(exc)) from None
        await store.tokens.revoke_all_for_user(user.id)
        await audit.record(
            audit_log_store(store.graph, store.postgres),
            "admin.user.reset_password",
            details={"user_id": user.id, "way": "command line"},
        )

    _run(work)
    print(
        f"OK      password set for {username}, who is signed out everywhere"
        + (f"  password {pw}  (shown once)" if password is None else "")
    )


@user_app.command("reset-two-step")
def user_reset_two_step(username: str) -> None:
    """Turn a user's two-step sign-in off, for one who has lost the app and the recovery codes. Whoever may run this
    has the server itself; the audit log says that it was done."""
    from dataregium import audit
    from dataregium.store.accounts.two_step import PostgresTwoStep
    from dataregium.store.logbook.postgres import audit_log_store

    async def work(store, _settings):
        if store.postgres is None:
            raise _fail("two-step sign-in needs the server's own data in PostgreSQL")
        user = await store.users.get_by_username(username)
        if user is None:
            raise _fail("no such user")
        if not await PostgresTwoStep(store.postgres).disable(user.id):
            return False
        await audit.record(
            audit_log_store(store.graph, store.postgres),
            "admin.user.reset_two_step",
            details={"user_id": user.id, "way": "command line"},
        )
        return True

    if _run(work):
        print(
            f"OK      two-step sign-in is off for {username}; the password alone signs in until it is turned on again"
        )
    else:
        print(f"OK      {username} has no two-step sign-in")


@user_app.command("sign-in-link")
def user_sign_in_link() -> None:
    """On the local engine: a secret that signs its first administrator in once, within two minutes (F310 b). The
    start file sends the browser with it; it is printed alone on its line and never logged."""
    from dataregium.store.accounts.sign_in_links import PostgresSignInLinks, owner
    from dataregium.store.accounts.two_step import PostgresTwoStep

    async def work(store, settings):
        if not settings.is_local or settings.local_sign_in != "link" or store.postgres is None:
            raise _fail("only the local engine, with DATAREGIUM_LOCAL_SIGN_IN=link, makes a way in without a password")
        user = await owner(store.users, PostgresTwoStep(store.postgres))
        if user is None:
            raise _fail("no administrator can be signed in without a password; two-step sign-in may be on")
        return await PostgresSignInLinks(store.postgres).create(user.id)

    print(_run(work))


@user_app.command("disable")
def user_disable(
    username: str, enable: Annotated[bool, typer.Option("--enable", help="Re-enable instead.")] = False
) -> None:
    """Disable (or re-enable) a user. Disabled users cannot sign in and their tokens stop working."""
    from dataregium.store.accounts.users import AccountError

    async def work(store, _settings):
        repo = store.users
        user = await repo.get_by_username(username)
        if user is None:
            raise _fail("no such user")
        try:
            await repo.update(user.id, disabled=not enable)
        except AccountError as exc:
            raise _fail(str(exc)) from None

    _run(work)
    print(f"OK      {username} {'enabled' if enable else 'disabled'}")


@user_app.command("grant")
def user_grant(username: str, project_id: str, role: str) -> None:
    """Give a user a role (viewer, contributor, editor, manager) in a project."""
    from dataregium.accounts.roles import Role
    from dataregium.store.accounts.users import AccountError

    try:
        wanted = Role(role)
    except ValueError:
        raise _fail("role must be one of viewer, contributor, editor, manager") from None

    async def work(store, _settings):
        user = await store.users.get_by_username(username)
        if user is None:
            raise _fail("no such user")
        try:
            await store.projects.set_member(project_id, user.id, wanted)
        except AccountError as exc:
            raise _fail(str(exc)) from None

    _run(work)
    print(f"OK      {username} is {wanted.value} in {project_id}")


# --------------------------------------------------------------------------- projects


@project_app.command("create")
def project_create(name: str) -> None:
    """Create a project with default BCF extensions."""
    from dataregium.store.accounts.projects import AccountError

    async def work(store, _settings):
        try:
            return await store.projects.create(name)
        except AccountError as exc:
            raise _fail(str(exc)) from None

    project = _run(work)
    print(f"OK      project {project.name} {project.project_id}")


@project_app.command("list")
def project_list() -> None:
    """List projects and their members."""

    async def work(store, _settings):
        repo = store.projects
        return [(p, await repo.members(p.project_id)) for p in await repo.all()]

    for project, members in _run(work):
        print(f"{project.project_id}  {project.name}")
        for user, role in members:
            print(f"    {role.value:12} {user.username}")


# --------------------------------------------------------------------------- clients


@client_app.command("create")
def client_create(
    name: str,
    redirect_uri: Annotated[list[str], typer.Option("--redirect-uri", help="Registered redirect URI (repeatable).")],
    public: Annotated[
        bool, typer.Option("--public", help="Public client (native or browser app): PKCE, no secret.")
    ] = False,
    description: Annotated[str | None, typer.Option()] = None,
    without_pkce: Annotated[
        bool,
        typer.Option("--without-pkce", help="Confidential client that cannot use PKCE, such as BCF API 2.1 clients."),
    ] = False,
) -> None:
    """Register an OAuth2 client. A confidential client's secret is shown once."""
    from dataregium.store.oauth2.clients import ClientError

    async def work(store, _settings):
        try:
            return await store.clients.create(
                name, redirect_uri, public=public, description=description, pkce_optional=without_pkce
            )
        except ClientError as exc:
            raise _fail(str(exc)) from None

    client, secret = _run(work)
    print(
        f"OK      client {client.name}  client_id {client.client_id}  {'public' if client.is_public else 'confidential'}"
    )
    if secret:
        print(f"        client_secret {secret}  (shown once)")


@client_app.command("list")
def client_list() -> None:
    """List OAuth2 clients."""

    async def work(store, _settings):
        return await store.clients.all()

    for client in _run(work):
        kind = "public" if client.is_public else "confidential"
        flags = " disabled" if client.disabled else ""
        software = f"  [{client.software_id} {client.software_version or ''}]".rstrip() if client.software_id else ""
        print(f"{client.client_id}  {kind:12}{flags:9} {client.name}  {', '.join(client.redirect_uris)}{software}")


@client_app.command("rotate-secret")
def client_rotate_secret(client_id: str) -> None:
    """Replace a confidential client's secret. The old secret stops working at once."""
    from dataregium.store.oauth2.clients import ClientError

    async def work(store, _settings):
        try:
            return await store.clients.rotate_secret(client_id)
        except ClientError as exc:
            raise _fail(str(exc)) from None

    print(f"OK      new client_secret {_run(work)}  (shown once)")


@client_app.command("approve")
def client_approve(client_id: str) -> None:
    """Approve a self-registered client that waits for an administrator."""
    from dataregium.store.oauth2.clients import ClientError

    async def work(store, _settings):
        try:
            await store.clients.update(client_id, disabled=False)
        except ClientError as exc:
            raise _fail(str(exc)) from None

    _run(work)
    print(f"OK      approved {client_id}")


@client_app.command("prune")
def client_prune(
    all_dynamic: Annotated[
        bool, typer.Option("--all-dynamic", help="Delete every self-registered client, not only the expired ones.")
    ] = False,
) -> None:
    """Delete self-registered clients unused for DATAREGIUM_DYNAMIC_CLIENT_UNUSED_DAYS, with their tokens.
    The server does this on its own timer as well; this command does it now."""

    async def work(store, _settings):
        return await store.clients.prune_dynamic(all_dynamic=all_dynamic)

    print(f"OK      deleted {_run(work)} self-registered client(s)")


def _commands_of_the_modules() -> None:
    """Each module's commands, as ``dataregium git`` and ``dataregium ifc-db`` are the OpenCDE module's (ADR 0033); last,
    so that the helpers above are there when a module's commands import them."""
    from dataregium.modules import commands

    for register in commands():
        register(app)


_commands_of_the_modules()

if __name__ == "__main__":
    app()
