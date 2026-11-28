# This file was generated with the assistance of an AI coding tool.
"""The ``opencde`` command line: run, inspect and administer the server.

opencde init [--dev]            write .env with fresh secrets
opencde serve                   start the HTTP server
opencde doctor                  check configuration and the database
opencde seed                    load demonstration data into an empty database
opencde user ...                create, list, disable users; set passwords; grant project roles
opencde project ...             create and list projects, manage members and extensions
opencde client ...              register OAuth2 clients, rotate secrets
opencde cleanup                 delete expired codes, tokens and sessions now
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import sys
from collections.abc import Awaitable, Callable, Coroutine
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, TypeVar
from urllib.parse import urlsplit

import typer

from opencde import __version__
from opencde.settings import LOOPBACK_HOSTS, Settings, Tier, in_a_container

if TYPE_CHECKING:
    from opencde.repos.git import Git

app = typer.Typer(no_args_is_help=True, help="Dataregium OpenCDE server.", rich_markup_mode="markdown")
user_app = typer.Typer(no_args_is_help=True, help="Manage users and their project roles.")
project_app = typer.Typer(no_args_is_help=True, help="Manage projects, members and BCF extensions.")
client_app = typer.Typer(no_args_is_help=True, help="Manage OAuth2 clients.")
ifcgraph_app = typer.Typer(no_args_is_help=True, help="Inspect and prune the imported IFC models.")
app.add_typer(user_app, name="user")
app.add_typer(project_app, name="project")
app.add_typer(client_app, name="client")
app.add_typer(ifcgraph_app, name="ifc-db")
git_app = typer.Typer(no_args_is_help=True, help="The projects' git repositories (ADR 0030).")
app.add_typer(git_app, name="git")
# Its old names, so that scripts keep working.
app.add_typer(ifcgraph_app, name="ifc-lpg", hidden=True)
app.add_typer(ifcgraph_app, name="ifcgraph", hidden=True)

T = TypeVar("T")


def _settings():
    from pydantic import ValidationError

    from opencde.settings import Settings

    try:
        return Settings()
    except ValidationError as exc:
        for error in exc.errors():
            typer.secho(f"CONFIG  {error['msg']}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from None


def _run(work: Callable[..., Awaitable[T]]) -> T:
    """Run ``work(store, settings)`` against the server's own data (``bootstrap.Store``): in PostgreSQL when
    ``OPENCDE_STORE_URL`` names it (ADR 0029), else in the store's graph, or the IFC graph's connection when no store
    of its own is configured (ADR 0027)."""
    from opencde.bootstrap import store_session

    settings = _settings()

    async def main() -> T:
        async with store_session(settings) as store:
            return await work(store, settings)

    return _until_done(main())


def _run_both(work: Callable[..., Awaitable[T]], **session: Any) -> T:
    """Run ``work(graphs, settings)`` with the IFC graph and the server's own data (``bootstrap.Graphs``), for what
    touches the models too; ``session`` goes to ``bootstrap.graph_session``."""
    from opencde.bootstrap import graph_session

    settings = _settings()

    async def main() -> T:
        async with graph_session(settings, **session) as graphs:
            return await work(graphs, settings)

    return _until_done(main())


def _until_done(main: Coroutine[Any, Any, T]) -> T:
    from opencde.bootstrap import GraphUnavailable
    from opencde.postgres.database import PostgresUnavailable
    from opencde.postgres.schema import MigrationError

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
        raise _fail("this server uses no graph (OPENCDE_STORE_URL, and IFC-DB off), so it keeps no models there")


# --------------------------------------------------------------------------- server


@app.command()
def version() -> None:
    """Print the server version."""
    print(__version__)


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Interface to bind. Use 0.0.0.0 inside a container.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="TCP port.")] = 8000,
    reload: Annotated[bool, typer.Option(help="Restart on code changes (development only).")] = False,
    role: Annotated[
        str | None,
        typer.Option(
            help="What this process serves, as core,cde (ADR 0033): the core and the installed modules named; "
            "all of them unless given or OPENCDE_ROLES names some."
        ),
    ] = None,
) -> None:
    """Start the HTTP server with uvicorn."""
    import uvicorn

    if role is not None:  # the application reads it from the environment, as uvicorn imports it
        os.environ["OPENCDE_ROLES"] = json.dumps([part.strip() for part in role.split(",") if part.strip()])
    settings = _settings()  # fail fast on bad configuration, before the socket opens
    if settings.is_local and settings.local_in_container and not in_a_container():
        raise _fail(  # a .env written for the container, on any interface
            "OPENCDE_LOCAL_IN_CONTAINER is set, but this process runs in no container: the local engine "
            "listens on the loopback only (ADR 0023, F77 a)"
        )
    if settings.is_local and host not in LOOPBACK_HOSTS:
        if not settings.local_in_container:
            raise _fail(
                f"the local engine listens on the loopback only, not on {host} (ADR 0023); in a container, "
                "compose.local.yaml sets OPENCDE_LOCAL_IN_CONTAINER=true"
            )
        typer.secho(
            f"NOTE    the local engine listens on {host} inside its container; Compose publishes it on the "
            "host's loopback alone (F77 a)",
            err=True,
        )
    uvicorn.run(
        "opencde.asgi:app",
        host=host,
        port=port,
        reload=reload,
        proxy_headers=True,
        forwarded_allow_ips=",".join(settings.trusted_proxies),
        server_header=False,
        log_config=None,
    )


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
                "OPENCDE_DYNAMIC_CLIENT_REGISTRATION=true",
                "OPENCDE_REQUEST_LOG_ENABLED=true",
                "OPENCDE_IFC_DB_ENABLED=true",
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
        extra.append(f"OPENCDE_ACME_EMAIL={email.strip()}")
    if typer.confirm(
        "Let applications register themselves? Most servers register them in the administration", default=False
    ):
        extra.append("OPENCDE_DYNAMIC_CLIENT_REGISTRATION=true")
    if typer.confirm("Turn uploaded IFC models into a graph?", default=False):
        extra.append("OPENCDE_IFC_DB_ENABLED=true")
    return url, extra


def _say_what_comes_next(url: str, *, dev: bool) -> None:
    if dev:
        compose = "docker compose"
        steps = [
            f"{compose} up -d --build --wait",
            f"{compose} exec api opencde seed",
            f"Then open {url}/ and follow docs/en/quickstart.md.",
        ]
    else:
        compose = "docker compose"
        steps = [
            f"Check that {url.removeprefix('https://')} points at this machine and that ports 80 and 443 are open.",
            f"{compose} pull",
            f"{compose} up -d",
            f"{compose} exec api opencde doctor",
            f"{compose} exec api opencde user create admin --admin",
            f'{compose} exec api opencde client create "Your application" --public --redirect-uri https://app.example.org/callback',
            f"Then sign in at {url}/signin and see docs/en/deploy/vps-caddy.md.",
        ]
    typer.echo("        next:")
    for step in steps:
        typer.echo(f"          {step}")


def _graph_lines(*, dev: bool) -> list[str]:
    """Tier 3's graph for IFC-DB's models beside PostgreSQL (F58 a): Neo4j in the stack, which its profile starts."""
    return [
        "OPENCDE_IFC_DB_ENABLED=true",
        "OPENCDE_GRAPH_DIALECT=neo4j",
        # 127.0.0.1 rather than localhost: Windows resolves localhost to ::1 first, where Docker does not listen.
        "OPENCDE_GRAPH_URI=bolt://127.0.0.1:7697" if dev else "OPENCDE_GRAPH_URI=bolt://graph:7687",
        "OPENCDE_GRAPH_USER=neo4j",
        f"OPENCDE_GRAPH_PASSWORD={secrets.token_urlsafe(24)}",
        "NEO4J_HEAP=512m",
        "NEO4J_PAGECACHE=256m",
        *(("OPENCDE_DEV_NEO4J_HTTP_PORT=7484", "OPENCDE_DEV_NEO4J_BOLT_PORT=7697") if dev else ()),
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
            "PostgreSQL). bim-gis, unless the guide's answers ask for the graph; --local is experimental."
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
        if tier not in (None, Tier.EXPERIMENTAL):
            raise _fail("--local is tier 3 (experimental): the local engine keeps the models in its graph")
        _write_local_env(path, container=not no_container)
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
    graph = "OPENCDE_IFC_DB_ENABLED=true" in extra  # the guide's answers ask for the graph
    chosen = tier or (Tier.EXPERIMENTAL if graph else Tier.BIM_GIS)
    if graph and chosen is not Tier.EXPERIMENTAL:
        raise _fail("IFC-DB's graph is tier 3: give --tier experimental, or answer no to the graph")
    lines = [
        "# Written by `opencde init`. Keep this file private; it is git-ignored.",
        f"OPENCDE_ENVIRONMENT={'development' if dev else 'production'}",
        f"OPENCDE_PUBLIC_URL={url}",
        f"OPENCDE_TIER={chosen.value}",
        f"OPENCDE_SECRET_KEY={secrets.token_urlsafe(48)}",
        # The server's own data in PostgreSQL (F58 a); inside docker compose the stack's own address replaces this.
        # 127.0.0.1 rather than localhost: Windows resolves localhost to ::1 first, where Docker does not listen.
        "OPENCDE_STORE_URL=postgresql://opencde@127.0.0.1:5442/opencde"
        if dev
        else "OPENCDE_STORE_URL=postgresql://opencde@store:5432/opencde",
        f"OPENCDE_STORE_PASSWORD={secrets.token_urlsafe(24)}",
        "OPENCDE_LOG_LEVEL=DEBUG" if dev else "OPENCDE_LOG_LEVEL=INFO",
        "OPENCDE_LOG_JSON=false" if dev else "OPENCDE_LOG_JSON=true",
        'OPENCDE_CORS_ORIGINS=["*"]',
        'OPENCDE_TRUSTED_PROXIES=["127.0.0.1"]' if dev else 'OPENCDE_TRUSTED_PROXIES=["127.0.0.1", "172.16.0.0/12"]',
        "OPENCDE_ALLOW_LOCALHOST_REDIRECTS=true" if dev else "OPENCDE_ALLOW_LOCALHOST_REDIRECTS=false",
        "OPENCDE_DYNAMIC_CLIENT_REGISTRATION=true" if dev else "OPENCDE_DYNAMIC_CLIENT_REGISTRATION=false",
        *(("OPENCDE_DEV_PORT=8000", "OPENCDE_DEV_POSTGRES_PORT=5442") if dev else ()),
        # Which Compose files `docker compose` combines; the files live in docker/.
        "COMPOSE_PATH_SEPARATOR=:",
        "COMPOSE_FILE=docker/compose.yaml:docker/compose.dev.yaml"
        if dev
        else "COMPOSE_FILE=docker/compose.yaml:docker/compose.prod.yaml",
    ]
    if not dev:
        lines.append(f"OPENCDE_DOMAIN={url.removeprefix('https://')}")
    if chosen is Tier.EXPERIMENTAL:
        lines += _graph_lines(dev=dev)
    elif chosen is Tier.BIM_GIS:  # the BIM functions on the files, which IFC-DB brings in tier 3 (F59)
        lines.append("OPENCDE_BIM_ENABLED=true")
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
    overwrites one that others could read."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(text)
    path.chmod(0o600)


def _write_local_env(path: Path, *, container: bool = True) -> None:
    """The local engine's .env (ADR 0023): loopback only, random passwords, the origins Dataspatium comes from. The
    databases' addresses are the computer's loopback, for the engine run on the computer itself (F78 a); inside
    Compose the stack's own addresses replace them, so that the same file serves the engine in its container."""
    lines = [
        "# Written by `opencde init --local`: the local engine on this computer. Keep this file private.",
        "OPENCDE_ENVIRONMENT=local",
        "OPENCDE_PUBLIC_URL=http://127.0.0.1:8000",
        "OPENCDE_TIER=experimental",  # the models in the graph, beside PostgreSQL (F58 a)
        f"OPENCDE_SECRET_KEY={secrets.token_urlsafe(48)}",
        "OPENCDE_STORE_URL=postgresql://opencde@127.0.0.1:5442/opencde",
        f"OPENCDE_STORE_PASSWORD={secrets.token_urlsafe(24)}",
        "OPENCDE_GRAPH_DIALECT=neo4j",
        "OPENCDE_GRAPH_URI=bolt://127.0.0.1:7697",
        "OPENCDE_GRAPH_USER=neo4j",
        f"OPENCDE_GRAPH_PASSWORD={secrets.token_urlsafe(24)}",
        "OPENCDE_LOG_LEVEL=INFO",
        "OPENCDE_LOG_JSON=false",
        # Where Dataspatium runs: from a file (origin null), from a local http server, or from GitHub Pages.
        'OPENCDE_CORS_ORIGINS=["null", "http://127.0.0.1:8080", "https://marwiss.github.io"]',
        'OPENCDE_TRUSTED_PROXIES=["127.0.0.1"]',
        "OPENCDE_ALLOW_LOCALHOST_REDIRECTS=true",
        "OPENCDE_DYNAMIC_CLIENT_REGISTRATION=true",
        "OPENCDE_IFC_DB_ENABLED=true",
        # AI programs on this computer reach the projects' models through MCP (ADR 0028); every project is served here.
        "OPENCDE_MCP_ENABLED=true",
        "NEO4J_HEAP=1g",
        "NEO4J_PAGECACHE=512m",
        "OPENCDE_LOCAL_PORT=8000",
        "COMPOSE_PATH_SEPARATOR=:",
        "COMPOSE_FILE=docker/compose.yaml:docker/compose.local.yaml"
        if container
        else "COMPOSE_FILE=docker/compose.yaml:docker/compose.local-databases.yaml",
        *(() if container else ("OPENCDE_LOCAL_POSTGRES_PORT=5442", "OPENCDE_LOCAL_BOLT_PORT=7697")),
        "COMPOSE_PROFILES=graph",
    ]
    _write_private(path, "\n".join(lines) + "\n")
    typer.secho(f"OK      wrote {path}", fg=typer.colors.GREEN)
    if container:
        typer.echo(
            "        next: docker compose up -d --build, then add http://127.0.0.1:8000 as a source in Dataspatium"
        )
        return
    typer.echo(
        "        next: uv sync --extra postgres --extra ifc-db, docker compose up -d (the databases), then "
        "uv run opencde serve, and add http://127.0.0.1:8000 as a source in Dataspatium"
    )


@app.command()
def doctor() -> None:
    """Check the configuration, the database and its schema, the storage, the clock and the server's headers."""
    from opencde.admin.doctor import run_checks
    from opencde.bootstrap import make_graph, make_postgres, make_storage, make_store

    settings = _settings()

    async def work():
        graph = make_graph(settings)
        store = make_store(settings) or graph
        postgres = make_postgres(settings)
        try:
            return await run_checks(settings, graph, make_storage(settings), store=store, postgres=postgres)
        finally:
            if postgres is not None:
                await postgres.close()
            if store is not graph:
                await store.close()
            await graph.close()

    checks = asyncio.run(work())
    for check in checks:
        print(f"{'OK' if check.ok else 'FAIL':7} {check.name}: {check.detail}")
    if not all(check.ok for check in checks):
        raise typer.Exit(code=1)


@app.command()
def cleanup() -> None:
    """Delete expired codes, tokens and sessions now (the server also does this on a timer)."""
    from opencde.bootstrap import make_storage
    from opencde.graph.cleanup import delete_expired
    from opencde.postgres.cleanup import delete_expired as delete_expired_rows

    async def work(store, settings):
        if store.postgres is not None:  # and the files of the rows that own one, as the server's round does
            return await delete_expired_rows(store.postgres, storage=make_storage(settings)), "rows"
        return await delete_expired(store.graph), "nodes"

    deleted, what = _run(work)
    print(f"OK      deleted {deleted} expired {what}")


def _git(settings: Settings) -> Git | None:
    """The projects' repositories (ADR 0030), when the server keeps them."""
    from opencde.repos.git import Git

    return Git(settings.data_dir / "git", settings.git_path, settings.git_timeout_seconds) if settings.git_on else None


@git_app.command("migrate")
def git_migrate(
    project: Annotated[
        str | None, typer.Option("--project", help="The project's id; every project without one.")
    ] = None,
) -> None:
    """Build the history of the versions from before the repositories: each project without a repository gets its
    main from its versions of text files, in the order of their creation. Can be run again."""
    from opencde.bootstrap import make_storage
    from opencde.repos.migrate import migrate

    async def work(store, settings):
        git = _git(settings)
        if git is None or store.postgres is None:
            raise _fail("the repositories need OPENCDE_GIT_ENABLED and the server's own data in PostgreSQL")
        return await migrate(git, store.postgres, make_storage(settings), project)

    for done in _run(work):
        if done.skipped:
            print(f"SKIP    {done.project_id}: {done.skipped}")
        else:
            passed = f", {done.passed_over} versions passed over" if done.passed_over else ""
            print(f"OK      {done.project_id}: {done.commits} commits, main {done.head}{passed}")


@app.command()
def backup(
    target: Annotated[Path, typer.Argument(help="Directory that receives a new, timestamped backup folder.")],
) -> None:
    """Export the IFC graph, the server's own data (its own graph, or its tables in PostgreSQL) and all stored files
    to a folder (restorable into Neo4j or Memgraph, or into PostgreSQL)."""
    from opencde import backup as backups
    from opencde.bootstrap import make_storage
    from opencde.timeutil import now

    folder = target / ("opencde-backup-" + now().strftime("%Y%m%dT%H%M%SZ"))

    async def work(graphs, settings):
        return await backups.export(
            graphs.graph if graphs.models else None,
            make_storage(settings),
            folder,
            store=graphs.store,
            postgres=graphs.postgres,
            git=_git(settings),
        )

    try:
        manifest = _run_both(work)
    except backups.BackupError as exc:
        raise _fail(str(exc)) from None
    print(f"OK      {folder}")
    print(f"        {manifest.nodes} nodes, {manifest.relationships} relationships, {manifest.files} files")
    if manifest.rows is not None:
        print(f"        {manifest.rows} rows of PostgreSQL, migration {manifest.store_migration:04d}")
    if manifest.repos is not None:
        print(f"        {manifest.repos} repositories of projects")
    if manifest.skipped_nodes:
        print(f"WARN    {manifest.skipped_nodes} nodes without a key were not exported")


@app.command()
def restore(
    source: Annotated[Path, typer.Argument(help="A backup folder written by `opencde backup`.")],
    force: Annotated[bool, typer.Option("--force", help="Wipe the database and storage first.")] = False,
) -> None:
    """Load a backup. Refuses to touch a database that is not empty unless --force is given. With the server's own
    data in PostgreSQL, a backup of PostgreSQL or of a graph restores into it; a backup of PostgreSQL does not
    restore into a graph."""
    from opencde import backup as backups
    from opencde.bootstrap import make_storage
    from opencde.postgres import tables
    from opencde.postgres.schema import migrate
    from opencde.seed import is_empty, wipe

    try:
        manifest = backups.read_manifest(source)
    except backups.BackupError as exc:
        raise _fail(str(exc)) from None
    occupied = backups.BackupError("the database is not empty; use --force to replace its contents")

    async def work(graphs, settings):
        for graph in graphs.distinct():
            if not await is_empty(graph):
                if not force:
                    raise occupied
                await wipe(graph)
        if graphs.postgres is not None and not await tables.is_empty(graphs.postgres):
            if not force:
                raise occupied
            await migrate(graphs.postgres)  # so that it has every table to empty
            await tables.wipe(graphs.postgres)
        return await backups.restore(
            graphs.graph if graphs.models else None,
            make_storage(settings),
            source,
            store=graphs.store,
            postgres=graphs.postgres,
            git=_git(settings),
        )

    try:
        _run_both(work, migrations=False)  # the restore migrates PostgreSQL as it puts the rows back
    except backups.BackupError as exc:
        raise _fail(str(exc)) from None
    print(f"OK      restored backup from {manifest.created_at} ({manifest.dialect}, server {manifest.server_version})")
    print(f"        {manifest.nodes} nodes, {manifest.relationships} relationships, {manifest.files} files")
    if manifest.rows is not None:
        print(f"        {manifest.rows} rows of PostgreSQL")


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


@app.command()
def seed(
    password: Annotated[
        str | None, typer.Option(help="Use this password for every demo user instead of random ones.")
    ] = None,
    reset: Annotated[bool, typer.Option(help="DELETE EVERYTHING in the database first. Development only.")] = False,
    yes: Annotated[bool, typer.Option("--yes", help="Confirm --reset without a prompt.")] = False,
) -> None:
    """Load demonstration users, projects, clients, the sample model and a topic into an empty database."""
    from opencde import seed as seeding
    from opencde.postgres import tables
    from opencde.storage import LocalStorage

    async def work(graphs, settings):
        if reset:
            if settings.is_production:
                raise _fail("--reset is not available in production")
            if not yes and not typer.confirm("This deletes ALL data in the database. Continue?"):
                raise typer.Exit(code=1)
            for graph in graphs.distinct():
                await seeding.wipe(graph)
            if graphs.postgres is not None:
                await tables.wipe(graphs.postgres)
        elif graphs.postgres is not None and graphs.models and not await seeding.is_empty(graphs.graph):
            raise _fail("the IFC graph is not empty; seeding only runs into empty databases")
        storage = LocalStorage(settings.data_dir)
        try:
            loaded = await seeding.seed(
                graphs.store,
                storage=storage,
                shared_password=password,
                public_redirects=["http://127.0.0.1/callback", "http://127.0.0.1:8080/callback"]
                if settings.allow_localhost_redirects
                else None,
                allow_localhost_redirects=settings.allow_localhost_redirects,
                id_prefix=settings.server_assigned_id_prefix,
                max_image_bytes=settings.max_image_bytes,
                postgres=graphs.postgres,
            )
        except seeding.SeedError as exc:
            raise _fail(str(exc)) from None
        model = (
            await seeding.build_sample_graph(
                graphs.graph, storage, settings, loaded, store=graphs.store, postgres=graphs.postgres
            )
            if settings.ifcgraph_enabled
            else None
        )
        return loaded, model

    result, model = _run_both(work)
    typer.secho("Demonstration data loaded. Passwords are shown once; store them now.", fg=typer.colors.GREEN)
    for username, pw in result.passwords.items():
        print(f"  user      {username:20} password {pw}")
    for name, project_id in result.projects.items():
        print(f"  project   {name:20} {project_id}")
    print(f"  client    public               {result.public_client_id}")
    print(
        f"  client    confidential         {result.confidential_client_id}  secret {result.confidential_client_secret}"
    )
    print(f"  document  {seeding.SAMPLE_MODEL_FILE_NAME:20} {result.document_id}  (Building permit, version 1)")
    print(f"  topic     {'ISSUE-0001':20} {result.topic_guid}  viewpoint {result.viewpoint_guid}")
    print(f"  comment   {'':20} {result.comment_guid}")
    if model is not None:
        ending = f"{model.get('entities')} entities" if model["state"] == "done" else f"not built: {model.get('error')}"
        print(f"  graph     {seeding.SAMPLE_MODEL_FILE_NAME:20} {ending}")


# --------------------------------------------------------------------------- users


@user_app.command("create")
def user_create(
    username: str,
    password: Annotated[str | None, typer.Option(help="Omit to generate one.")] = None,
    email: Annotated[str | None, typer.Option()] = None,
    full_name: Annotated[str | None, typer.Option()] = None,
    admin: Annotated[bool, typer.Option("--admin", help="Server administrator (admin UI, all management).")] = False,
) -> None:
    """Create a user."""
    from opencde.store.accounts.users import AccountError

    generated = password is None
    pw = password or secrets.token_urlsafe(12)

    async def work(store, _settings):
        try:
            return await store.users.create(username, pw, email=email, full_name=full_name, is_admin=admin)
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
    """Set a user's password (shown once when generated)."""
    from opencde.store.accounts.users import AccountError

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

    _run(work)
    print(f"OK      password set for {username}" + (f"  password {pw}  (shown once)" if password is None else ""))


@user_app.command("disable")
def user_disable(
    username: str, enable: Annotated[bool, typer.Option("--enable", help="Re-enable instead.")] = False
) -> None:
    """Disable (or re-enable) a user. Disabled users cannot sign in and their tokens stop working."""
    from opencde.store.accounts.users import AccountError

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
    from opencde.accounts.roles import Role
    from opencde.store.accounts.users import AccountError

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
    from opencde.store.accounts.projects import AccountError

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
    from opencde.store.oauth2.clients import ClientError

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
    from opencde.store.oauth2.clients import ClientError

    async def work(store, _settings):
        try:
            return await store.clients.rotate_secret(client_id)
        except ClientError as exc:
            raise _fail(str(exc)) from None

    print(f"OK      new client_secret {_run(work)}  (shown once)")


@client_app.command("approve")
def client_approve(client_id: str) -> None:
    """Approve a self-registered client that waits for an administrator."""
    from opencde.store.oauth2.clients import ClientError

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
    """Delete self-registered clients unused for OPENCDE_DYNAMIC_CLIENT_UNUSED_DAYS, with their tokens.
    The server does this on its own timer as well; this command does it now."""

    async def work(store, _settings):
        return await store.clients.prune_dynamic(all_dynamic=all_dynamic)

    print(f"OK      deleted {_run(work)} self-registered client(s)")


# --------------------------------------------------------------------------- IFC-graph


@ifcgraph_app.command("list")
def ifcgraph_list(project_id: Annotated[str | None, typer.Option("--project")] = None) -> None:
    """List imported models with their state."""
    from opencde.ifcgraph.maintenance import list_models

    async def work(store, _settings):  # the server's records of the models
        return await list_models(store.graph, project_id=project_id, postgres=store.postgres)

    for model in _run(work):
        document = model.get("document_id") or model.get("bcf_document_guid") or "-"
        version = model.get("version_index")
        moment = model.get("done_at") or model.get("failed_at") or model.get("created_at") or ""
        print(
            f"{model['id']}  {model['state']:8} {model.get('file_name', ''):32} project {model['project_id']}  "
            f"document {document}{f' v{version}' if version is not None else ''}  {moment}"
        )


@ifcgraph_app.command("prune")
def ifcgraph_prune(
    project_id: Annotated[str | None, typer.Option("--project")] = None,
    everything: Annotated[
        bool, typer.Option("--all", help="Delete every model of the project (needs --project).")
    ] = False,
) -> None:
    """Delete failed models and finished models superseded by a newer version of the same document.
    Queued and running models and the documents themselves stay."""
    from opencde.bootstrap import make_storage
    from opencde.ifcgraph.maintenance import prune_models

    if everything and not project_id:
        raise _fail("--all needs --project")
    _needs_models()
    result = _run_both(
        lambda graphs, settings: prune_models(
            graphs.graph,
            store=graphs.store,
            project_id=project_id,
            everything=everything,
            storage=make_storage(settings),
            postgres=graphs.postgres,
        ),
        models=True,
    )
    print(f"OK      deleted {result['models']} model(s) and {result['entities']} entities")


@ifcgraph_app.command("export")
def ifcgraph_export(
    model_id: str,
    target: Annotated[Path, typer.Argument(help="The file to write.")],
    validate: Annotated[
        bool, typer.Option("--validate/--no-validate", help="Check the file against the IFC standard.")
    ] = True,
    verify: Annotated[bool, typer.Option("--verify", help="Compare the file with the one that was uploaded.")] = False,
    geometry: Annotated[
        bool, typer.Option("--geometry", help="With --verify, also build and compare the meshes.")
    ] = False,
) -> None:
    """Write a model back as an IFC file from what the graph holds, and validate it. Only a model converted with
    OPENCDE_IFC_DB_LOSSLESS can be."""
    from ifc_db.exporter import NotExportable

    from opencde.bootstrap import make_storage
    from opencde.ifcgraph.service import IfcGraphService

    _needs_models()

    async def work(graphs, settings):
        service = IfcGraphService(
            graphs.graph, make_storage(settings), settings, store=graphs.store, postgres=graphs.postgres
        )
        instances = await service.export(model_id, target)
        found = await service.validate_against_upload(model_id, target) if validate else None
        answer = await service.compare_with_upload(model_id, target, geometry=geometry) if verify else None
        return instances, found, answer

    try:
        instances, found, answer = _run_both(work, models=True)
    except typer.Exit:
        raise
    except (NotExportable, RuntimeError, ValueError, OSError) as exc:
        raise _fail(str(exc)[:500]) from exc
    print(f"OK      wrote {target}: {instances} instances")
    if answer is not None:
        for check in answer["checks"]:
            word = {True: "OK", False: "DIFFERS", None: "UNKNOWN"}[check["passed"]]
            print(f"{word:7} {check['name']}{': ' + check['detail'] if check['detail'] else ''}")
    if found is not None:
        word = "INVALID" if found["new_count"] else "OK"
        print(f"{word:7} validation: {found['new_count']} issues the upload does not have, {found['issues']} in all")
        for issue in found["new"]:
            at = f"#{issue['instance']} " if issue["instance"] is not None else ""
            print(f"        {at}{' '.join(issue['message'].split())[:400]}")  # the rule can come many lines in
    if answer is not None and not answer["same_model"]:
        raise _fail("the file does not hold the same model as the upload")
    if found is not None and found["new_count"]:
        raise _fail("the file breaks the IFC standard in ways the upload does not")


if __name__ == "__main__":
    app()
