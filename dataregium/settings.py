# This file was generated with the assistance of an AI coding tool.
"""Server configuration.

Every setting is read from an environment variable prefixed ``DATAREGIUM_``, from a
``.env`` file in the working directory, or from a Docker secret file named
``/run/secrets/dataregium_<setting>``. Nothing is hard-coded for a particular
deployment: the same image runs on a laptop and behind a public domain.

Defaults are safe rather than convenient. The server refuses to start in
production without an ``https`` public URL, the password of each database it
uses (PostgreSQL, and the graph when it uses one) and a secret key for signed
form tokens and session cookies.
"""

from __future__ import annotations

import difflib
import os
import re
import secrets
from contextvars import ContextVar
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Self
from urllib.parse import urlsplit

from limits import parse
from pydantic import AliasChoices, Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

SECRETS_DIR = Path("/run/secrets")

IFC_PREFIX = "DATAREGIUM_IFC_DB_"
OLD_PREFIX = "OPENCDE_"  # of every setting until 0.3.0, read no more (B-149)
_IFC_FIELD = "ifcgraph_"
_OLD_NAMES_SEEN: ContextVar[tuple[str, ...]] = ContextVar("old_setting_names", default=())


def _ifc(name: str) -> AliasChoices:
    """Where an IFC-DB setting is read from."""
    return AliasChoices(IFC_PREFIX + name.upper())


def env_name(field: str) -> str:
    """The environment variable a setting is read from, as the documentation names it."""
    if field.startswith(_IFC_FIELD):
        return IFC_PREFIX + field.removeprefix(_IFC_FIELD).upper()
    return "DATAREGIUM_" + field.upper()


def _paths(value: object) -> list[Path]:
    if isinstance(value, str | os.PathLike):
        return [Path(value)]
    if isinstance(value, list | tuple):
        return [Path(item) for item in value if isinstance(item, str | os.PathLike)]
    return []


def _names_given(env_file: object, secrets_dir: object) -> set[str]:
    """The names of the variables, env-file lines and secret files a server is given. Values are never read."""
    names = {name.upper() for name in os.environ}
    for path in _paths(env_file):
        if path.is_file():
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                key, sep, _ = line.strip().removeprefix("export ").partition("=")
                if sep and key and not key.startswith("#"):
                    names.add(key.strip().upper())
    for folder in _paths(secrets_dir):
        if folder.is_dir():
            names.update(entry.name.upper() for entry in folder.iterdir())
    return names


#: Names with the settings' prefix that something else than the server reads: the Compose files, Caddy, the image's build
#: and the start files. A stack's `.env` holds them beside the server's own.
STACK_NAMES = frozenset(
    "DATAREGIUM_" + name
    for name in (
        "ACME_EMAIL API_CONTAINER_MIB BOLT_PORT BUNDLE CADDY_EMAIL CDE_UPSTREAM DEV_NEO4J_BOLT_PORT DEV_NEO4J_HTTP_PORT "
        "DEV_PORT DEV_POSTGRES_PORT DOMAIN ENV_FILE EXTRAS GEO_UPSTREAM GHERKIN GRAPH_CONTAINER_MIB HOME IMAGE_TAG "
        "LOCAL_BOLT_PORT LOCAL_PORT LOCAL_POSTGRES_PORT MEMGRAPH_MEMORY_MIB NO_BROWSER PROXIED_ADDRESS PROXIED_PORT "
        "STACK_GRAPH_URI STACK_STORE_URL VERSION"
    ).split()
)


def names_unread() -> dict[str, str]:
    """The names given with the settings' prefix that nothing reads, each with the setting it looks like, or "". The
    server leaves such a name out in silence, so that a misspelt setting keeps its default (``doctor`` names it)."""
    settings = {env_name(field) for field in Settings.model_fields}
    config = Settings.model_config
    given = _names_given(config.get("env_file"), config.get("secrets_dir"))
    unread = sorted(name for name in given if name.startswith("DATAREGIUM_") and name not in settings | STACK_NAMES)
    return {name: next(iter(difflib.get_close_matches(name, settings, 1, 0.8)), "") for name in unread}


RATE_LIMIT_STORES = ("memory://", "redis://", "rediss://")
GRAPH_URI_DEFAULT = "bolt://localhost:7687"
GRAPH_URI_SCHEMES = ("bolt://", "bolt+s://", "bolt+ssc://", "neo4j://", "neo4j+s://", "neo4j+ssc://")
# A published Bolt address must be encrypted with a certificate clients can verify ("+ssc" trusts anything).
SECURE_GRAPH_URI_SCHEMES = ("bolt+s://", "neo4j+s://")
POSTGRES_URL_SCHEMES = ("postgresql://", "postgres://")

#: What the local engine answers to as Host and public URL (ADR 0023).
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
MIN_SECRET_KEY_LENGTH = 32
HOST_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?)+")
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 256
SECRET_KEY_FILE = "secret_key"  # a file name under the data directory, not a key  # noqa: S105  # nosec B105


def _beyond_this_computer(data: dict[str, Any]) -> bool:
    """Whether other computers can reach the server; an environment that did not validate counts as reachable."""
    return data.get("environment") != "local"


def _local_sign_in(data: dict[str, Any]) -> Literal["link", "password", "none"]:
    return "password" if _beyond_this_computer(data) else "link"


def in_a_container() -> bool:
    """Whether this process runs in a container, by the file Docker or Podman puts in its root (F77 a)."""
    return Path("/.dockerenv").exists() or Path("/run/.containerenv").exists()


def _stored_secret_key(data_dir: Path) -> str:
    """A generated key kept in the data directory, so that restarts and worker processes share it.

    Production refuses to run without an explicit key. Outside production a key that changed on
    every start voided every sign-in form and session at each restart, which the first reader of
    the quick start met as "the sign-in form has expired". A directory that cannot hold the file
    leaves a key for this process only.
    """
    path = data_dir / SECRET_KEY_FILE
    try:
        stored = path.read_text(encoding="utf-8").strip()
        if len(stored) >= MIN_SECRET_KEY_LENGTH:
            return stored
    except FileNotFoundError:
        pass
    except OSError:
        return secrets.token_urlsafe(48)
    key = secrets.token_urlsafe(48)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:  # another process wrote it first
        return _stored_secret_key(data_dir)
    except OSError:
        return key
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(key)
    return key


# An age X25519 recipient: "age1" and 58 characters of Bech32 (ADR 0040).
AGE_RECIPIENT = re.compile(r"age1[02-9ac-hj-np-z]{58}")


def _recipients(value: str) -> list[str]:
    return [part for part in re.split(r"[\s,]+", value.strip()) if part]


class GraphDialect(StrEnum):
    """Graph databases the server can talk to through the Bolt protocol."""

    NEO4J = "neo4j"
    MEMGRAPH = "memgraph"


class Tier(StrEnum):
    """What a server offers (B-78, F55 c, F56 c): each tier holds the ones below it."""

    DOCUMENTS = "documents"  # 1: the Foundation and Documents APIs
    BIM_GIS = "bim-gis"  # 2: BCF 3.0 and 2.1 and the AI endpoint beside them
    EXPERIMENTAL = "experimental"  # 3: IFC-DB's graph too


class Settings(BaseSettings):
    """All runtime configuration. Instantiate once at startup."""

    model_config = SettingsConfigDict(
        env_prefix="DATAREGIUM_",
        env_file=os.environ.get("DATAREGIUM_ENV_FILE", ".env"),
        env_file_encoding="utf-8",
        secrets_dir=str(SECRETS_DIR) if SECRETS_DIR.is_dir() else None,
        extra="ignore",
        hide_input_in_errors=True,  # a refused value can be, or hold, a password
        validate_by_name=True,  # a setting with other names (the IFC-DB ones) is still given by its field's name
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """The usual sources. On the way, note the settings given by their old names."""
        given = _names_given(
            getattr(dotenv_settings, "env_file", None), getattr(file_secret_settings, "secrets_dir", None)
        )
        _OLD_NAMES_SEEN.set(tuple(sorted(name for name in given if name.startswith(OLD_PREFIX))))
        return init_settings, env_settings, dotenv_settings, file_secret_settings

    @model_validator(mode="after")
    def _refuse_old_names(self) -> Self:
        """A setting by its old name would be left out in silence, so the server does not start with one."""
        old = _OLD_NAMES_SEEN.get()
        _OLD_NAMES_SEEN.set(())
        if old:
            raise ValueError(f"OPENCDE_… is DATAREGIUM_… since 0.3.0: rename {', '.join(old)}")
        return self

    # --- deployment -------------------------------------------------------
    tier: Tier = Field(
        Tier.BIM_GIS,
        description="The tier the server offers (OB-46 b): documents (1: the Foundation and Documents APIs), "
        "bim-gis (2: BCF 3.0 and 2.1 too, and the MCP endpoint) or experimental (3: IFC-DB's graph too). A function "
        "can be off within the tier, never on above it, and tiers 1 and 2 keep the server's own data in PostgreSQL "
        "alone (F58 a). `dataregium init --tier` writes it; unset, it is bim-gis, as `init` writes by default (F75 b), "
        "so that a server with IFC-DB or with its own data in a graph names experimental.",
    )
    environment: Literal["development", "test", "production", "local"] = Field(
        "production",
        description="'development' relaxes the https requirement and prints readable logs; 'local' is the engine on "
        "a person's own computer: http on the loopback only, with a Host check, explicit CORS origins and the "
        "passwords `dataregium init --local` wrote (ADR 0023).",
    )
    local_in_container: bool = Field(
        False,
        description="The local engine runs in a container (F77 a), whose own interfaces `dataregium serve` may then "
        "listen on, since Compose publishes the port on the host's loopback alone; compose.local.yaml sets it, and "
        "`serve` refuses it in a process that runs in no container.",
    )
    public_url: str = Field(
        "http://127.0.0.1:8000",
        description="Base URL clients use to reach the server. Used in links and OAuth2 metadata. https in production.",
    )
    secret_key: SecretStr = Field(
        SecretStr(""),
        description="Signs form tokens and session cookies. At least 32 characters; required in production.",
    )
    secret_key_previous: SecretStr = Field(
        SecretStr(""),
        description="The secret key before a rotation. While it is set, the form tokens it signed still hold and the "
        "forges' tokens it sealed are sealed again with the new key at their next push; remove it once they have "
        "been. Empty when no rotation is under way.",
    )
    backup_age_recipients: str = Field(
        "",
        description="Public age keys (age1…), separated by commas or spaces, that `dataregium backup` encrypts every "
        "backup to (ADR 0040): the server can write a backup but not read it. Empty: backups are plain folders.",
    )
    backup_dir: Path | None = Field(
        None,
        description="The folder `dataregium backup` writes to, when the server may read it: the administration and "
        "`dataregium doctor` then say when the last whole backup was made and warn after two days. "
        "compose.prod.yaml sets it. Empty: not watched.",
    )
    trusted_proxies: list[str] = Field(
        ["127.0.0.1"],
        description="Proxies whose X-Forwarded-* headers are trusted (Caddy, a tunnel). Nothing else is trusted.",
    )
    cors_origins: list[str] = Field(
        ["*"],
        description="Origins allowed to call the API from browsers (Foundation API 1.4). Bearer tokens, never cookies.",
    )
    ntp_server: str = Field(
        "pool.ntp.org",
        description="NTP server for the clock check of `dataregium doctor` and the settings page. Empty disables it.",
    )

    # --- graph database ---------------------------------------------------
    graph_dialect: GraphDialect = Field(GraphDialect.NEO4J, description="Which graph database the server talks to.")
    graph_uri: str = Field(GRAPH_URI_DEFAULT, description="Bolt URI. Use neo4j+s:// or bolt+s:// for remote databases.")
    graph_user: str = "neo4j"
    graph_password: SecretStr = SecretStr("")
    graph_database: str | None = Field(None, description="Database name. Defaults to 'neo4j' or 'memgraph' by dialect.")
    graph_connect_timeout_seconds: float = Field(5.0, gt=0)
    # --- the working copy (ADR 0024) ---------------------------------------
    workcopy_graph_uri: str | None = Field(
        None,
        description="Bolt URI of a second graph, the working copy, where the head model of every document is "
        "imported too for fast queries (Memgraph, in memory); the first graph stays the archive. Empty: none.",
    )
    workcopy_graph_dialect: GraphDialect = Field(GraphDialect.MEMGRAPH, description="The working copy's dialect.")
    workcopy_graph_user: str = ""
    workcopy_graph_password: SecretStr = SecretStr("")
    workcopy_graph_database: str | None = Field(None, description="The working copy's database name; by dialect.")
    # --- the server's own storage (F24 a) ---------------------------------
    store_graph_uri: str | None = Field(
        None,
        description="Bolt URI of a graph for the server's own data (accounts, documents, topics, jobs), apart from the "
        "IFC graph: another database of the same product or another product; the two meet by values only. Empty: the "
        "IFC graph's connection holds both.",
    )
    store_graph_dialect: GraphDialect = Field(GraphDialect.NEO4J, description="The server's own graph's dialect.")
    store_graph_user: str = ""
    store_graph_password: SecretStr = SecretStr("")
    store_graph_database: str | None = Field(None, description="The server's own graph's database name; by dialect.")
    store_url: str | None = Field(
        None,
        description="PostgreSQL for the server's own data instead of a graph (ADR 0029), as "
        "postgresql://user@host:5432/database without the password (DATAREGIUM_STORE_PASSWORD). The store of tiers 1 "
        "and 2, where the server uses no graph unless IFC-DB is on (F58 a); it excludes DATAREGIUM_STORE_GRAPH_URI.",
    )
    store_password: SecretStr = SecretStr("")
    migrate_at_start: bool = Field(
        True,
        description="Apply PostgreSQL's migrations, the geodata module's too, when the server starts. With false the "
        "server only checks that the database has them all and refuses to start otherwise: `dataregium migrate` applies "
        "them first, as compose.prod.yaml's service migrate does before the new server starts (ADR 0029).",
    )
    cleanup_interval_seconds: int = Field(
        60, ge=5, description="How often expired codes, tokens and sessions are deleted."
    )

    # --- storage ----------------------------------------------------------
    data_dir: Path = Field(Path("data"), description="Where uploaded documents and images are stored.")
    max_upload_bytes: int = Field(
        1_073_741_824, gt=0, description="Largest document a client may upload (Documents API)."
    )
    upload_part_bytes: int = Field(52_428_800, gt=0, description="Size of the parts the server asks clients to upload.")
    max_image_bytes: int = Field(10_485_760, gt=0, description="Largest snapshot or bitmap accepted (decoded).")
    max_json_body_bytes: int = Field(
        16_777_216, gt=0, description="Largest accepted JSON request body (viewpoints carry images)."
    )

    # --- OAuth2 and sessions ----------------------------------------------
    authorization_code_ttl_seconds: int = Field(60, ge=10, le=600)
    access_token_ttl_seconds: int = Field(3600, ge=60)
    refresh_token_ttl_seconds: int = Field(30 * 24 * 3600, ge=3600)
    refresh_token_idle_seconds: int = Field(
        14 * 24 * 3600,
        ge=3600,
        description="A refresh token unused for this long stops working; the user signs in again.",
    )
    web_session_ttl_seconds: int = Field(8 * 3600, ge=300, description="Absolute lifetime of a browser session.")
    web_session_idle_seconds: int = Field(
        30 * 60, ge=60, description="Browser session ends after this much inactivity."
    )
    form_token_ttl_seconds: int = Field(600, ge=60, description="Validity of signed sign-in and consent forms.")
    documents_session_ttl_seconds: int = Field(
        600, ge=60, description="Validity of Documents API UI links (expires_in)."
    )
    upload_session_ttl_seconds: int = Field(
        24 * 3600, ge=600, description="How long a client has to upload the parts of a document."
    )
    dynamic_client_registration: bool = Field(
        False, description="Offer POST /foundation/oauth2/reg (Foundation API 2.2.3). Off unless you need it."
    )
    dynamic_client_registration_token: SecretStr = Field(
        SecretStr(""),
        description="When set, registering takes this value as a bearer token (RFC 7591 initial access token).",
    )
    dynamic_client_approval: bool = Field(
        False, description="A self-registered client can sign nobody in until an administrator approves it."
    )
    dynamic_client_unused_days: int = Field(
        30,
        ge=1,
        description="A self-registered client that issues no token for this many days is deleted with its tokens.",
    )
    request_log_enabled: bool = Field(
        False,
        description="Keep a log of every request (method, path, status, timing, caller; never bodies or tokens) "
        "for /admin/requests and /admin/api/requests. An extension outside the specifications.",
    )
    request_log_retention_hours: int = Field(72, ge=1, description="How long request log entries are kept.")
    admin_api_enabled: bool = Field(
        True, description="Serve the JSON administration API under /admin/api (bearer tokens with the admin scope)."
    )
    dataspatium_url: str | None = Field(
        None,
        description="Address of a Dataspatium installation to link to from the server's pages and the "
        "capabilities document (an extension outside the specifications).",
    )
    graph_public_bolt_url: str | None = Field(
        None,
        description="Bolt address of the graph database as clients may reach it, announced in the capabilities "
        "document. Leave empty unless the database is deliberately published (the development overlay does on "
        "bolt://127.0.0.1:7697).",
    )
    graph_query_enabled: bool = Field(
        False,
        description="Offer POST /admin/api/graph/query: read-only Cypher against the whole graph for administrators "
        "holding the admin scope (an extension outside the specifications). Off unless an administration client "
        "needs it.",
    )
    graph_query_max_rows: int = Field(
        1000, ge=1, le=10_000, description="Rows a graph query may return; the rest is cut and marked truncated."
    )
    graph_query_timeout_seconds: float = Field(
        10.0, gt=0, le=120, description="A graph query running longer than this is stopped."
    )
    mcp_enabled: bool = Field(
        False,
        description="Offer the MCP endpoint at /mcp, where AI programs read the projects' models and propose change "
        "sets that a person approves and never approve (ADR 0028): tokens can then be bound to <public_url>/mcp "
        "(RFC 8707), its protected resource metadata is served, and the capabilities document announces it. Off "
        "unless an AI program needs it.",
    )
    app_relay_enabled: bool = Field(
        False,
        description="Offer the relay to the app (ADR 0048): an AI program that cannot reach the user's device, as Claude "
        "on a tablet, sends its commands to <public_url>/app/mcp, and the same user's open Dataspatium fetches them at "
        "/app/1.0, runs them under its own rules and answers. Only for the accounts DATAREGIUM_APP_RELAY_USERS names.",
    )
    app_relay_users: list[str] = Field(
        default_factory=list,
        description='The usernames that may use the relay to the app, as ["anna"]; none unless named.',
    )
    ifcmcp_residents: int = Field(
        2,
        ge=0,
        le=32,
        description="Working copies of a large model whose model a worker holds between an AI's calls to IfcMCP's "
        "tools (F210 c), each up to a few GB; a copy beyond them runs a worker per call. 0 holds none.",
    )
    ifcmcp_resident_mb: int = Field(
        50, ge=0, description="The size from which a working copy's model is held between the calls (F210 c)."
    )
    geo_import_timeout_seconds: int = Field(
        900, ge=10, le=7200, description="Kill the reading of a geodata file that takes longer (F213 a)."
    )
    geo_import_memory_mb: int = Field(
        2048, ge=256, description="Address-space limit of the worker that reads a geodata file (POSIX)."
    )
    rate_limit_tiles: str = Field(
        "3000/minute",
        description="Requests per address for the geodata module's vector tiles, a bucket of their own, since a map "
        "that pans and zooms asks for tens of tiles a view (SA-145).",
    )
    geo_max_features: int = Field(
        1_000_000, ge=1, description="Refuse a geodata file with more objects than this in all its layers."
    )
    geo_max_file_bytes: int = Field(
        1 << 30,
        ge=1,
        description="The largest geodata file the module's own way in takes, on a server without the OpenCDE module "
        "(F219 e); a larger body is 413.",
    )
    geo_allow_unconfined: bool = Field(
        False,
        description="Let the geodata worker read files in production on a system without Landlock, where it cannot "
        "be shut in to the one file it reads. Off: such a server leaves the files unread and the doctor says why.",
    )
    allow_localhost_redirects: bool = Field(
        False,
        description="Accept http://localhost redirect URIs besides the loopback IPs RFC 8252 allows. Development only.",
    )
    rate_limits_enabled: bool = True
    rate_limit_api: str = Field(
        "600/minute",
        description="Requests per address. Everyone behind one address shares them, so a large office may raise it.",
    )
    rate_limit_sign_in: str = Field(
        "10/minute",
        description="Sign-in attempts per address, shared the same way; the wait per user name stops guessing anyway.",
    )
    rate_limit_storage: SecretStr = Field(
        SecretStr("memory://"),
        description="Where the counts live. Several server processes share a store such as redis://host:6379/0.",
    )
    two_step_for_admins: bool = Field(
        default_factory=_beyond_this_computer,
        description="An administrator reaches the administration pages and API only once the second step of the "
        "sign-in is on for their account (PostgreSQL); until then the pages send them to their account page. "
        "On by default, but not on the local engine, which answers on its own computer alone (F307 b).",
    )
    two_step_for_all: bool = Field(
        default_factory=_beyond_this_computer,
        description="Every user signs in on the web and on the OAuth2 page only once the second step of the sign-in "
        "is on for their account (PostgreSQL, F274 a); until then the pages send them to their account page. On by "
        "default, but not on the local engine (F307 b).",
    )
    local_sign_in: Literal["link", "password", "none"] = Field(
        default_factory=_local_sign_in,
        description="How the local engine's owner signs in (F310 b): `link`, the start file opens the browser signed "
        "in; `password`; or `none`, whoever opens a page on this computer is the administrator. Every other server "
        "takes `password` alone.",
    )
    file_return_enabled: bool = Field(
        False,
        description="Offer /return-to-file on the local engine (ADR 0049): the redirect address of Dataspatium opened as "
        "a file, which has none of its own. The page asks the person before it hands the sign-in's answer to the window "
        'that started it. The file also needs "null" in DATAREGIUM_CORS_ORIGINS.',
    )
    local_opens: Literal["app", "server"] = Field(
        "app",
        description="Where the start file's sign-in leads on the local engine: `app`, to Dataspatium at "
        "DATAREGIUM_DATASPATIUM_URL with this server as the source, or `server`, to the server's own pages.",
    )
    sign_in_throttle_enabled: bool = Field(True, description="Make a user name wait after repeated failed sign-ins.")
    sign_in_free_attempts: int = Field(5, ge=1, description="Failures in a row before the wait begins.")
    sign_in_delay_seconds: int = Field(30, ge=1, description="The first wait; each further failure doubles it.")
    sign_in_max_delay_seconds: int = Field(
        900, ge=1, description="The ceiling, so that nobody can lock an account out."
    )
    admin_ui_enabled: bool = True
    api_docs_enabled: bool | None = Field(
        None,
        description="Serve the interactive API documentation at /docs (Swagger UI, loaded from a CDN). "
        "Unset means: only outside production. The OpenAPI document at /openapi.json is always served.",
    )
    server_assigned_id_prefix: str = Field("ISSUE-", description="Prefix of human-readable topic ids (BCF 3.2.9).")
    apis: list[Literal["bcf-3.0", "bcf-2.1", "documents"]] = Field(
        ["bcf-3.0", "bcf-2.1", "documents"],
        description="The APIs the server offers. The Foundation API comes with BCF API 3.0 and the Documents API, which "
        'need it. ["bcf-2.1"] makes a server for BCF API 2.1 alone, ["documents"] a document server.',
    )
    modules: list[Literal["cde", "geo"]] = Field(
        ["cde"],
        description="The modules installed beside the core (ADR 0033, F215 b): cde is the OpenCDE server, with the "
        "official APIs and the extensions beside them, and geo the geodata server (F211 a), with PostGIS in the "
        "server's PostgreSQL. The core (users, projects, sign-in, administration) is always there.",
    )
    roles: list[Literal["core", "cde", "geo"]] | None = Field(
        None,
        description="What this process serves (ADR 0033, F217 c): the core, or one or more installed modules. Unset, "
        "it serves the core and every installed module, as one process; `dataregium serve --role` sets it.",
    )

    # --- optional modules -------------------------------------------------
    bim_enabled: bool = Field(
        False,
        description="The BIM functions of tier 2 on the versions' IFC files, without IFC-DB's graph (F59): the "
        "check of each upload and the precheck, the diff, the clash check, the rooms, and the change sets' trial "
        "and approval, each in a worker process with IfcOpenShell (needs the ifc-db extra). IFC-DB brings them too.",
    )
    ifc_runs_enabled: bool = Field(
        False,
        description="Heavy work on a model ordered by a member (ADR 0043): a change set tried or proposed, and a "
        "version checked again, one at a time in the queue of the uploads' checks. Needs the BIM functions and the "
        "server's own data in PostgreSQL; an administrator turns it off for a project. `dataregium init` turns it on.",
    )
    git_enabled: bool = Field(
        False,
        description="A git repository per project, every version of a text file a commit on its main (ADR 0030): "
        "tiers 2 and 3, with the server's own data in PostgreSQL (DATAREGIUM_STORE_URL), and git on PATH or "
        "DATAREGIUM_GIT_PATH.",
    )
    git_path: str = Field("git", min_length=1, description="The git program the repositories are written with.")
    git_timeout_seconds: int = Field(120, ge=5, le=3600, description="Kill a git call that takes longer.")
    git_files_kept_days: int | None = Field(
        None,
        ge=1,
        le=3650,
        description="Take the file of an old version out of the storage once its project's repository holds the same "
        "bytes and it has not been read for this many days (F94 c): not the latest version of a document, and not a "
        "published one; it is read back out of git when it is wanted. The archive of a published version that nobody has "
        "signed goes too, and is made again when it is downloaded. Unset keeps every file.",
    )
    git_remotes_enabled: bool = Field(
        False,
        description="Let a project's manager mirror its repository to a forge (ADR 0032, F209 c): main and the "
        "proposals' branches pushed one way, with a token for that repository. Needs DATAREGIUM_GIT_ENABLED and the "
        "forges' hosts in DATAREGIUM_GIT_REMOTE_HOSTS.",
    )
    git_remote_hosts: list[str] = Field(
        default_factory=list,
        description='The hosts of the forges a project may be mirrored to, as ["github.com"]; an address to another '
        "host, or to one on a private network, is refused.",
    )
    open_files_enabled: bool = Field(
        False,
        description="Let a project's manager make a chosen version openly available (ADR 0046): anyone with the "
        "address then fetches the file, without signing in. Turning it off again closes every such address. Needs the "
        "server's own data in PostgreSQL.",
    )
    git_github_app_id: int | None = Field(
        None,
        ge=1,
        description="A GitHub App that pushes the mirrors to github.com (F206 c): its App ID. With "
        "DATAREGIUM_GIT_GITHUB_APP_KEY_FILE an administrator can connect a project to a repository the app is installed "
        "on, and each push gets a token for that repository alone, for an hour.",
    )
    git_github_app_key_file: Path | None = Field(
        None,
        description="The GitHub App's private key (.pem), read when a push needs a token; never logged or shown.",
    )
    # IFC Three-Way Merge merges an upload on an older base (ADR 0030, F227 b); the names are ifcmerge's, which it
    # replaced, so that a server's settings keep working.
    ifcmerge_timeout_seconds: int = Field(600, ge=10, le=7200, description="Kill a merge that takes longer.")
    ifcmerge_memory_mb: int = Field(
        4096, ge=256, description="Address-space limit of a merge (POSIX); the merge holds the three files in memory."
    )
    # The IFC-DB module: read as DATAREGIUM_IFC_DB_* (see `_ifc`).
    ifcgraph_enabled: bool = Field(
        False,
        validation_alias=_ifc("enabled"),
        description="Convert uploaded IFC models to graph data (needs the ifc-db extra).",
    )
    ifcgraph_timeout_seconds: int = Field(
        900, ge=10, validation_alias=_ifc("timeout_seconds"), description="Kill a conversion that takes longer."
    )
    ifcgraph_memory_mb: int = Field(
        4096,
        ge=256,
        validation_alias=_ifc("memory_mb"),
        description="Address-space limit of the conversion worker (POSIX).",
    )
    ifcgraph_max_entities: int = Field(
        5_000_000, ge=1000, validation_alias=_ifc("max_entities"), description="Refuse models with more entities."
    )
    ifcgraph_include_geometry: bool = Field(
        False,
        validation_alias=_ifc("include_geometry"),
        description="Also import representation items, profiles and placements (much larger graphs).",
    )
    ifcgraph_lossless: bool = Field(
        True,
        validation_alias=_ifc("lossless"),
        description="Keep all of a converted model in the graph, geometry as text, so that the file can be written back.",
    )
    ifcgraph_spatial: bool = Field(
        True,
        validation_alias=_ifc("spatial"),
        description="Work out where every product is, for `GET …/ifc-geometry`, which builds glTF from it: after a "
        "conversion, with a box per product in the graph, and in tier 2 when asked for (needs the ifc-db extra).",
    )
    ifcgraph_geometry_threads: int = Field(
        2, ge=1, le=64, validation_alias=_ifc("geometry_threads"), description="Threads of the geometry worker."
    )
    ifcgraph_validate_uploads: bool = Field(
        True,
        validation_alias=_ifc("validate_uploads"),
        description="Check every IFC file uploaded as a document version against the IFC schema, and show the result "
        "in the version's metadata.",
    )
    ifcgraph_gherkin_env: str = Field(
        "",
        validation_alias=_ifc("gherkin_env"),
        description="Folder of the environment buildingSMART's ifc-gherkin-rules run in, made by "
        "`python -m ifc_db.gherkin_install`; uploads are then checked against them too. Empty leaves them out.",
    )
    ifcgraph_clash_enabled: bool = Field(
        False,
        validation_alias=_ifc("clash_enabled"),
        description="Offer the clash check between two IFC document versions, run with IfcClash in a worker process "
        "(needs the ifc-db extra and the BIM functions: DATAREGIUM_BIM_ENABLED or IFC-DB).",
    )
    ifcgraph_clash_max_clashes: int = Field(
        10_000,
        ge=100,
        le=100_000,
        validation_alias=_ifc("clash_max_clashes"),
        description="The most clashes a report keeps.",
    )
    ifcgraph_gtin_property_set: str = Field(
        "Reuse", validation_alias=_ifc("gtin_property_set"), description="Property set holding the GTIN of an element."
    )
    ifcgraph_gtin_property: str = Field(
        "GTIN", validation_alias=_ifc("gtin_property"), description="Property within that set."
    )
    # --- buildingSMART's Data Dictionary (OB-42) ----------------------------
    bsdd_enabled: bool = Field(
        False,
        description="Check the classification references of every IFC upload, and the Pset_ and Qto_ sets of an "
        "IFC 4.3 file, against buildingSMART's Data Dictionary (bSDD) over the network, as the check `bsdd` of the "
        "version's report. Off unless the server may reach bSDD.",
    )
    bsdd_api_url: str = Field(
        "https://api.bsdd.buildingsmart.org",
        description="Where bSDD's API answers: the official release, or https://test.bsdd.buildingsmart.org.",
    )
    bsdd_timeout_seconds: float = Field(10.0, gt=0, le=120, description="The time limit of each question to bSDD.")
    bsdd_cache_seconds: int = Field(
        86_400,
        ge=0,
        description="How long an answer of bSDD is kept in memory, so that a server process asks about a URI once "
        "a day; 0 asks every time.",
    )
    # --- the rooms of each storey (F36 a) -----------------------------------
    rooms_enabled: bool = Field(
        False,
        description="Find the rooms of each storey of every IFC upload, precheck and trial of a change set from its "
        "walls, as Dataspatium does, and keep them as the report's section `rooms`, which never stops an upload or an "
        "approval (needs the ifc-db extra and the BIM functions: DATAREGIUM_BIM_ENABLED or IFC-DB).",
    )

    # --- logging ----------------------------------------------------------
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = Field(True, description="JSON logs for production; set false for readable console logs.")

    @field_validator("rate_limit_api", "rate_limit_sign_in", "rate_limit_tiles")
    @classmethod
    def _check_rate_limit(cls, value: str, info: ValidationInfo) -> str:
        try:
            parse(value)
        except ValueError:
            raise ValueError(f'DATAREGIUM_{str(info.field_name).upper()} must read like "600/minute"') from None
        return value

    @field_validator("rate_limit_storage")
    @classmethod
    def _check_rate_limit_storage(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(RATE_LIMIT_STORES):
            raise ValueError(f"DATAREGIUM_RATE_LIMIT_STORAGE must use one of {', '.join(RATE_LIMIT_STORES)}")
        return value

    @field_validator("apis")
    @classmethod
    def _some_api(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError('DATAREGIUM_APIS must name at least one of "bcf-3.0", "bcf-2.1" and "documents"')
        return list(dict.fromkeys(value))

    @field_validator("backup_dir", mode="before")
    @classmethod
    def _no_folder(cls, value: Any) -> Any:
        return value or None  # an empty line in .env is no folder, not the current one

    @field_validator("backup_age_recipients")
    @classmethod
    def _age_recipients(cls, value: str) -> str:
        for part in _recipients(value):
            if not AGE_RECIPIENT.fullmatch(part):
                raise ValueError("DATAREGIUM_BACKUP_AGE_RECIPIENTS holds something that is no age public key (age1…)")
        return value

    @property
    def backup_recipients(self) -> list[str]:
        return _recipients(self.backup_age_recipients)

    @field_validator("public_url")
    @classmethod
    def _normalize_public_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if not value.startswith(("http://", "https://")):
            raise ValueError("DATAREGIUM_PUBLIC_URL must start with http:// or https://")
        return value

    @field_validator("graph_uri")
    @classmethod
    def _check_graph_uri(cls, value: str) -> str:
        value = value.strip() or GRAPH_URI_DEFAULT  # an emptied line of a copied .env, on a server without a graph
        if not value.startswith(GRAPH_URI_SCHEMES):
            raise ValueError(f"DATAREGIUM_GRAPH_URI must use one of {', '.join(GRAPH_URI_SCHEMES)}")
        return value

    @field_validator("store_graph_uri")
    @classmethod
    def _store_uri(cls, value: str | None) -> str | None:
        value = (value or "").strip() or None
        if value is not None and not value.startswith(GRAPH_URI_SCHEMES):
            raise ValueError(f"DATAREGIUM_STORE_GRAPH_URI must use one of {', '.join(GRAPH_URI_SCHEMES)}")
        return value

    @field_validator("store_url")
    @classmethod
    def _store_url(cls, value: str | None) -> str | None:
        value = (value or "").strip() or None
        if value is None:
            return None
        if not value.startswith(POSTGRES_URL_SCHEMES):
            raise ValueError(f"DATAREGIUM_STORE_URL must use one of {', '.join(POSTGRES_URL_SCHEMES)}")
        parts = urlsplit(value)
        if parts.password is not None or "password" in parts.query.lower():
            # The URL is logged and shown; the password has a setting of its own, which a secret file can give.
            raise ValueError("DATAREGIUM_STORE_URL must not hold the password: set DATAREGIUM_STORE_PASSWORD")
        return value

    @model_validator(mode="after")
    def _store_in_postgres(self) -> Self:
        """The server's own data in PostgreSQL is one store, not beside a graph of its own, since a server with its
        data in two places cannot answer (ADR 0029)."""
        if self.store_url is not None and self.store_graph_uri is not None:
            raise ValueError(
                "DATAREGIUM_STORE_URL and DATAREGIUM_STORE_GRAPH_URI exclude each other: one store holds it all"
            )
        return self

    @model_validator(mode="after")
    def _roles_of_the_installed(self) -> Self:
        """A process serves the core or an installed module, and only with PostgreSQL apart from the rest (ADR 0033):
        a server whose own data is in a graph runs every role in one process."""
        if self.roles is None:
            return self
        if not self.roles:
            raise ValueError("DATAREGIUM_ROLES names at least one role: core or an installed module")
        missing = [role for role in self.roles if role != "core" and role not in self.modules]
        if missing:
            raise ValueError(f"DATAREGIUM_ROLES names {', '.join(missing)}, which DATAREGIUM_MODULES does not install")
        if self.store_url is None and set(self.roles) != {"core", *self.modules}:
            raise ValueError("the roles run in processes of their own only with the server's own data in PostgreSQL")
        return self

    @model_validator(mode="after")
    def _geo_in_postgresql(self) -> Self:
        """The geodata module keeps its layers in the server's PostgreSQL, with PostGIS (F212 a)."""
        if "geo" in self.modules and self.store_url is None:
            raise ValueError(
                "DATAREGIUM_MODULES names geo, which keeps its layers in PostgreSQL: set DATAREGIUM_STORE_URL"
            )
        return self

    @model_validator(mode="after")
    def _within_the_tier(self) -> Self:
        """A function can be off within the tier, never on above it (OB-46 b). Tier 1 offers the Documents API
        unless DATAREGIUM_APIS says otherwise; going down a tier hides what is above it and keeps its data."""
        if self.tier is Tier.EXPERIMENTAL:
            return self
        name = f"DATAREGIUM_TIER={self.tier.value}"
        if "tier" not in self.model_fields_set:  # the default (F75 b), for a server from before the tiers
            name += ", the default when it is unset (DATAREGIUM_TIER=experimental offers it all)"
        if self.tier is Tier.DOCUMENTS:
            if "apis" not in self.model_fields_set:
                object.__setattr__(self, "apis", ["documents"])
            above = [api for api in self.apis if api != "documents"]
            if above:
                raise ValueError(
                    f"DATAREGIUM_APIS names {', '.join(above)}, which tier 2 (bim-gis) offers, beyond {name}"
                )
            if self.mcp_enabled:
                raise ValueError(f"DATAREGIUM_MCP_ENABLED is tier 2 (bim-gis), beyond {name}")
            if self.app_relay_enabled:
                raise ValueError(f"DATAREGIUM_APP_RELAY_ENABLED is tier 2 (bim-gis), beyond {name}")
            if self.bim_enabled:
                raise ValueError(f"DATAREGIUM_BIM_ENABLED is tier 2 (bim-gis), beyond {name}")
            if self.git_enabled:
                raise ValueError(f"DATAREGIUM_GIT_ENABLED is tier 2 (bim-gis), beyond {name}")
        if self.ifcgraph_enabled:
            raise ValueError(f"DATAREGIUM_IFC_DB_ENABLED is tier 3 (experimental), beyond {name}")
        if self.store_url is None:
            raise ValueError(
                f"{name} keeps the server's own data in PostgreSQL alone: set DATAREGIUM_STORE_URL (F58 a), or "
                "DATAREGIUM_TIER=experimental to keep it in the graph"
            )
        return self

    @field_validator("workcopy_graph_uri")
    @classmethod
    def _workcopy_uri(cls, value: str | None) -> str | None:
        value = (value or "").strip() or None
        if value is not None and not value.startswith(GRAPH_URI_SCHEMES):
            raise ValueError(f"DATAREGIUM_WORKCOPY_GRAPH_URI must use one of {', '.join(GRAPH_URI_SCHEMES)}")
        return value

    @field_validator("git_remote_hosts")
    @classmethod
    def _check_git_remote_hosts(cls, value: list[str]) -> list[str]:
        hosts = [host.strip().lower() for host in value]
        for host in hosts:
            if not HOST_NAME.fullmatch(host):
                raise ValueError("DATAREGIUM_GIT_REMOTE_HOSTS names hosts, as github.com, without a scheme or a port")
        return hosts

    @field_validator("bsdd_api_url")
    @classmethod
    def _check_bsdd_api_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        if not value.startswith(("http://", "https://")):
            raise ValueError("DATAREGIUM_BSDD_API_URL must start with http:// or https://")
        return value

    @field_validator("dataspatium_url")
    @classmethod
    def _check_dataspatium_url(cls, value: str | None) -> str | None:
        """The pages make it a link, so only an http(s) address: never another scheme such as javascript:."""
        value = (value or "").strip() or None
        if value is not None and not value.lower().startswith(("http://", "https://")):
            raise ValueError("DATAREGIUM_DATASPATIUM_URL must start with http:// or https://")
        return value

    @field_validator("graph_public_bolt_url")
    @classmethod
    def _check_public_bolt_url(cls, value: str | None) -> str | None:
        value = (value or "").strip() or None
        if value is not None and not value.startswith(GRAPH_URI_SCHEMES):
            raise ValueError(f"DATAREGIUM_GRAPH_PUBLIC_BOLT_URL must use one of {', '.join(GRAPH_URI_SCHEMES)}")
        return value

    @model_validator(mode="after")
    def _production_guards(self) -> Self:
        if self.environment == "production":
            if not self.public_url.startswith("https://"):
                raise ValueError(
                    "DATAREGIUM_PUBLIC_URL must be https in production "
                    "(set DATAREGIUM_ENVIRONMENT=development for local testing)"
                )
            if self.graph_public_bolt_url and not self.graph_public_bolt_url.startswith(SECURE_GRAPH_URI_SCHEMES):
                # A published database port carries the database password; never announce it in the clear.
                raise ValueError(
                    "DATAREGIUM_GRAPH_PUBLIC_BOLT_URL must use bolt+s:// or neo4j+s:// in production (docs/en/deploy/bolt.md)"
                )
            if self.uses_graph and not self.graph_password.get_secret_value():
                raise ValueError("DATAREGIUM_GRAPH_PASSWORD is required in production")
            if self.store_url is not None and not self.store_password.get_secret_value():
                raise ValueError("DATAREGIUM_STORE_PASSWORD is required in production with DATAREGIUM_STORE_URL")
            if self.has_store and not self.store_graph_password.get_secret_value():
                raise ValueError(
                    "DATAREGIUM_STORE_GRAPH_PASSWORD is required in production with DATAREGIUM_STORE_GRAPH_URI"
                )
            if len(self.secret_key.get_secret_value()) < MIN_SECRET_KEY_LENGTH:
                raise ValueError(
                    f"DATAREGIUM_SECRET_KEY must have at least {MIN_SECRET_KEY_LENGTH} characters in production"
                )
            previous = self.secret_key_previous.get_secret_value()
            if previous and len(previous) < MIN_SECRET_KEY_LENGTH:
                raise ValueError(
                    f"DATAREGIUM_SECRET_KEY_PREVIOUS must have at least {MIN_SECRET_KEY_LENGTH} characters in production"
                )
            if self.allow_localhost_redirects:
                raise ValueError("DATAREGIUM_ALLOW_LOCALHOST_REDIRECTS is only allowed outside production")
            if self.bsdd_enabled and not self.bsdd_api_url.startswith("https://"):
                raise ValueError("DATAREGIUM_BSDD_API_URL must be https in production")
        elif self.environment == "local":
            host = urlsplit(self.public_url).hostname or ""
            if not self.public_url.startswith(("http://", "https://")) or host not in LOOPBACK_HOSTS:
                raise ValueError(
                    "DATAREGIUM_PUBLIC_URL must be the loopback in the local environment, such as http://127.0.0.1:8000"
                )
            if self.uses_graph and not self.graph_password.get_secret_value():
                raise ValueError(
                    "DATAREGIUM_GRAPH_PASSWORD is required in the local environment (dataregium init --local)"
                )
            if self.store_url is not None and not self.store_password.get_secret_value():
                raise ValueError(
                    "DATAREGIUM_STORE_PASSWORD is required in the local environment with DATAREGIUM_STORE_URL "
                    "(dataregium init --local)"
                )
            if self.has_store and not self.store_graph_password.get_secret_value():
                raise ValueError(
                    "DATAREGIUM_STORE_GRAPH_PASSWORD is required in the local environment with a store of its own"
                )
            if len(self.secret_key.get_secret_value()) < MIN_SECRET_KEY_LENGTH:
                raise ValueError(
                    f"DATAREGIUM_SECRET_KEY must have at least {MIN_SECRET_KEY_LENGTH} characters in the local environment"
                )
            if "*" in self.cors_origins:
                raise ValueError(
                    "DATAREGIUM_CORS_ORIGINS must name the origins in the local environment; '*' is not allowed there"
                )
            if self.graph_public_bolt_url:
                raise ValueError("DATAREGIUM_GRAPH_PUBLIC_BOLT_URL is not used in the local environment")
        elif not self.secret_key.get_secret_value():
            # Development and tests: a generated key, kept in the data directory so that
            # forms and sessions survive a restart and every worker signs the same way.
            object.__setattr__(self, "secret_key", SecretStr(_stored_secret_key(self.data_dir)))
        if self.local_sign_in != "password" and self.environment != "local":
            raise ValueError(
                "DATAREGIUM_LOCAL_SIGN_IN is only for the local environment; other servers ask for a password"
            )
        if self.file_return_enabled and self.environment != "local":
            raise ValueError("DATAREGIUM_FILE_RETURN_ENABLED is only for the local environment")
        if self.upload_part_bytes > self.max_upload_bytes:
            raise ValueError("DATAREGIUM_UPLOAD_PART_BYTES cannot exceed DATAREGIUM_MAX_UPLOAD_BYTES")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def named_origins(self) -> list[str]:
        """The origins ``cors_origins`` names, which the MCP endpoint is open to: neither ``*`` nor ``null``."""
        return [origin.lower() for origin in self.cors_origins if origin.lower() not in ("*", "null")]

    @property
    def registers_localhost(self) -> bool:
        """Whether a client may register a way back to http://localhost: everywhere with
        ``DATAREGIUM_ALLOW_LOCALHOST_REDIRECTS``, and while the MCP endpoint is on for a sign-in to it alone (F40 b)."""
        return self.allow_localhost_redirects or self.mcp_enabled

    @property
    def is_local(self) -> bool:
        """The engine on a person's own computer (ADR 0023): loopback only, with a Host check."""
        return self.environment == "local"

    @property
    def trusts_this_computer(self) -> bool:
        """Whether the local engine takes its owner's word without a password: a browser it has signed in approves an
        application with one press (F310 b)."""
        return self.is_local and self.local_sign_in != "password"

    def serves(self, role: str) -> bool:
        """Whether this process serves a role (ADR 0033): the core or an installed module, all of them unless
        DATAREGIUM_ROLES names some."""
        if self.roles is not None:
            return role in self.roles
        return role == "core" or role in self.modules

    def offers(self, api: str) -> bool:
        """Whether the server offers an API: "bcf-3.0", "bcf-2.1", "documents", or "foundation", which comes with
        the two that need it."""
        if api == "foundation":
            return "bcf-3.0" in self.apis or "documents" in self.apis
        return api in self.apis

    @property
    def api_docs_on(self) -> bool:
        """Whether /docs is served: the explicit setting, or everywhere except production."""
        return self.api_docs_enabled if self.api_docs_enabled is not None else not self.is_production

    @property
    def database_name(self) -> str:
        """The graph database to use, by explicit setting or by dialect default."""
        if self.graph_database:
            return self.graph_database
        return {GraphDialect.NEO4J: "neo4j", GraphDialect.MEMGRAPH: "memgraph"}[self.graph_dialect]

    @property
    def bim_on(self) -> bool:
        """Whether the BIM functions on the IFC files run: in tier 2 with DATAREGIUM_BIM_ENABLED, and with IFC-DB, which
        brings them along with its graph."""
        return self.bim_enabled or self.ifcgraph_enabled

    @property
    def files_answer(self) -> bool:
        """Whether the geometry and the elements are read from the files, without a graph: in tier 2, with the
        server's own data in PostgreSQL."""
        return self.bim_enabled and not self.ifcgraph_enabled and self.store_url is not None

    @property
    def geometry_on(self) -> bool:
        """Whether ``GET …/ifc-geometry`` answers: with IFC-DB's spatial layer in tier 3, and in tier 2."""
        return self.ifcgraph_spatial and (self.ifcgraph_enabled or self.files_answer)

    @property
    def ifc_runs_on(self) -> bool:
        """Whether heavy work on a model may be ordered (ADR 0043)."""
        return self.ifc_runs_enabled and self.bim_on and self.store_url is not None

    @property
    def git_on(self) -> bool:
        """Whether the projects' repositories are written (ADR 0030): with DATAREGIUM_GIT_ENABLED and the server's own
        data in PostgreSQL; a server whose own data is in the graph gets none (F99 a)."""
        return self.git_enabled and self.store_url is not None

    @property
    def open_files_on(self) -> bool:
        """Whether a version may be made openly available (ADR 0046): with the server's own data in PostgreSQL."""
        return self.open_files_enabled and self.store_url is not None

    @property
    def git_remotes_on(self) -> bool:
        """Whether a project's repository may be mirrored to a forge (ADR 0032): with the repositories and a host."""
        return self.git_remotes_enabled and self.git_on and bool(self.git_remote_hosts)

    @property
    def github_app_on(self) -> bool:
        """Whether the mirrors may push with the GitHub App (F206 c): with the mirrors, github.com among the hosts, and
        the app's id and key."""
        return (
            self.git_remotes_on
            and "github.com" in self.git_remote_hosts
            and self.git_github_app_id is not None
            and self.git_github_app_key_file is not None
        )

    @property
    def merge_on(self) -> bool:
        """Whether an upload on an older base is merged (ADR 0030): with the repositories, the BIM functions, whose
        workers read the files for the report, and IFC Three-Way Merge, which the ifc-db extra brings (F227 b)."""
        import importlib.util  # the package itself, as the core imports no module's code (ADR 0033)

        return self.git_on and self.bim_on and importlib.util.find_spec("ifc3way") is not None

    @property
    def uses_graph(self) -> bool:
        """Whether the server keeps anything in a graph: not when PostgreSQL holds its own data and IFC-DB is off
        (tiers 1 and 2, F58 a), the IFC graph's being the models' alone (ADR 0029). Nor does a process that serves the
        geodata module alone, which in tier 3 has no way to the graph (compose.geo.yaml)."""
        return self.store_url is None or (self.ifcgraph_enabled and (self.serves("core") or self.serves("cde")))

    @property
    def has_workcopy(self) -> bool:
        return self.workcopy_graph_uri is not None

    @property
    def has_store(self) -> bool:
        return self.store_graph_uri is not None

    @property
    def store_database_name(self) -> str:
        if self.store_graph_database:
            return self.store_graph_database
        return {GraphDialect.NEO4J: "neo4j", GraphDialect.MEMGRAPH: "memgraph"}[self.store_graph_dialect]

    @property
    def workcopy_database_name(self) -> str:
        if self.workcopy_graph_database:
            return self.workcopy_graph_database
        return {GraphDialect.NEO4J: "neo4j", GraphDialect.MEMGRAPH: "memgraph"}[self.workcopy_graph_dialect]

    def url(self, path: str) -> str:
        """Absolute URL for a server path, built from the public URL."""
        return f"{self.public_url}/{path.lstrip('/')}"
