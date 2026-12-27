# This file was generated with the assistance of an AI coding tool.
"""Health checks shown on the settings page and printed by ``dataregium doctor``."""

from __future__ import annotations

import asyncio
import os
import re
import socket
import struct
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from neo4j.exceptions import Neo4jError

from dataregium import __version__
from dataregium.graph.driver import ping_within
from dataregium.graph.graph import Graph
from dataregium.graph.schema import KEYED
from dataregium.modules import installed
from dataregium.postgres.database import Postgres
from dataregium.postgres.schema import applied, migrations
from dataregium.settings import Settings, in_a_container, names_unread
from dataregium.storage import LocalStorage
from dataregium.timeutil import now, now_iso
from dataregium.ui.i18n import translate

NTP_EPOCH_OFFSET = 2_208_988_800  # seconds from 1900-01-01 (NTP epoch) to 1970-01-01 (Unix epoch)
NTP_PORT = 123
BACKUP_LATE = timedelta(days=2)  # compose.prod.yaml makes one a day
BACKUP_NAME = re.compile(r"dataregium-backup-(\d{8}T\d{6}Z)(\.tar\.age)?")
MAX_CLOCK_OFFSET_SECONDS = 5.0  # codes live 60 s and tokens carry expiry times: the clock must be roughly right


@dataclass(frozen=True)
class Check:
    """One check's result. Its words live in the language catalogues: ``check.<key>`` names it and
    ``check.detail.<detail_key>`` says how it went; a value that needs no words goes in ``value``."""

    key: str
    ok: bool
    detail_key: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    value: str = ""
    warning: bool = False  # the server works, and somebody should look at it all the same

    def name_in(self, lang: str) -> str:
        return translate(lang, f"check.{self.key}")

    def detail_in(self, lang: str) -> str:
        return translate(lang, f"check.detail.{self.detail_key}", **self.params) if self.detail_key else self.value

    @property
    def word(self) -> str:
        """How it went, for the command line: only ``FAIL`` ends it with an error."""
        return "FAIL" if not self.ok else "WARN" if self.warning else "OK"

    @property
    def name(self) -> str:
        """In English, for the command line and the administration API."""
        return self.name_in("en")

    @property
    def detail(self) -> str:
        return self.detail_in("en")


def ntp_offset_from_response(data: bytes, sent: float, received: float) -> float | None:
    """The local clock's offset from the server's transmit timestamp in an SNTP response (RFC 4330)."""
    if len(data) < 48:
        return None
    seconds, fraction = struct.unpack("!II", data[40:48])
    server_time = seconds - NTP_EPOCH_OFFSET + fraction / 2**32
    return server_time - (sent + received) / 2


def ntp_offset_seconds(server: str, timeout: float = 1.5) -> float | None:
    """Ask an NTP server what time it is, SNTP client mode, and return the offset; None when it does not answer."""
    request = b"\x1b" + bytes(47)  # leap indicator 0, version 3, mode 3 (client)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sent = time.time_ns() / 1e9
            sock.sendto(request, (server, NTP_PORT))
            data, _ = sock.recvfrom(48)
            received = time.time_ns() / 1e9
    except OSError:
        return None
    return ntp_offset_from_response(data, sent, received)


async def clock_check(server: str) -> Check:
    """Compare the server clock with NTP; expiry times are only as good as the clock."""
    if not server:
        return Check("clock", True, "not_checked_no_ntp", {"now": now_iso()})
    offset = await asyncio.to_thread(ntp_offset_seconds, server)
    if offset is None:
        return Check("clock", True, "not_checked_ntp", {"server": server, "port": NTP_PORT, "now": now_iso()})
    return Check(
        "clock",
        abs(offset) <= MAX_CLOCK_OFFSET_SECONDS,
        "clock_offset",
        {"offset": f"{offset:+.2f}", "server": server, "now": now_iso()},
    )


async def schema_check(graph: Graph, key: str = "schema") -> Check:
    """The unique constraints the server relies on; it creates them when it starts, in each of its graphs."""
    try:
        rows = await graph.schema_rows(graph.dialect.list_constraints)
    except Neo4jError as exc:
        return Check(key, False, "schema_unlisted", {"code": exc.code})
    counts = {"found": len(rows), "expected": len(KEYED)}
    complete = len(rows) >= len(KEYED)
    return Check(key, complete, "schema_count" if complete else "schema_short", counts)


async def postgres_checks(settings: Settings, postgres: Postgres) -> list[Check]:
    """PostgreSQL of the server's own data (ADR 0029): whether it answers, and its migrations beside those the
    server ships, which it applies when it starts."""
    where = {"url": postgres.url}
    if not await postgres.ping(settings.graph_connect_timeout_seconds):
        return [Check("store", False, "postgres_silent", where), Check("store_schema", False, "schema_no_database")]
    had = await applied(postgres)
    shipped = migrations()
    unknown = sorted(set(had) - {migration.version for migration in shipped})
    if unknown:
        named = ", ".join(f"{version:04d}" for version in unknown)
        return [
            Check("store", True, "postgres_ok", where),
            Check("store_schema", False, "migrations_newer", {"unknown": named}),
        ]
    counts = {"applied": len(had), "shipped": len(shipped), "last": had[max(had)] if had else "-"}
    complete = len(had) == len(shipped)
    return [
        Check("store", True, "postgres_ok", where),
        Check("store_schema", complete, "migrations_count" if complete else "migrations_short", counts),
    ]


async def store_checks(settings: Settings, graph: Graph, store: Graph | None, postgres: Postgres | None) -> list[Check]:
    """The server's own data when it is not in the IFC graph's connection: in a graph of its own (ADR 0027), whether
    it answers and its constraints; in PostgreSQL (ADR 0029), whether it answers and its migrations."""
    if postgres is not None:
        return await postgres_checks(settings, postgres)
    if store is None or store is graph:
        return [Check("store", True, "store_shared")]
    reachable = await ping_within(store.driver, store.database, settings.graph_connect_timeout_seconds)
    where = {"dialect": store.dialect.name.value, "uri": settings.store_graph_uri, "database": store.database}
    return [
        Check("store", reachable, "graph_ok" if reachable else "graph_silent", where),
        await schema_check(store, "store_schema") if reachable else Check("store_schema", False, "schema_no_database"),
    ]


async def headers_check(settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> Check:
    """Ask the server at its public address, which also tries the TLS certificate when the address is https."""
    url = settings.url("/healthz")
    try:
        async with httpx.AsyncClient(timeout=3.0, transport=transport) as client:
            response = await client.get(url)
    except httpx.HTTPError as exc:
        if "CERTIFICATE" in str(exc).upper():
            return Check("headers", False, "headers_certificate", {"url": url})
        return Check("headers", True, "headers_no_answer", {"url": url})
    wanted = ["x-content-type-options", "content-security-policy", "referrer-policy"]
    if settings.is_production:
        wanted.append("strict-transport-security")  # the proxy in front adds this one
    missing = [name for name in wanted if name not in response.headers]
    if missing:
        return Check("headers", False, "headers_missing", {"names": ", ".join(missing)})
    return Check("headers", True, "headers_present", {"url": url})


def listen_check(settings: Settings) -> Check:
    """Where the local engine listens (ADR 0023, F77 a): on the loopback, or on its container's own interfaces;
    the setting in a process outside a container fails, since serve refuses to start so."""
    if not settings.local_in_container:
        return Check("local_listen", True, "local_loopback")
    if in_a_container():
        return Check("local_listen", True, "local_in_container")
    return Check("local_listen", False, "local_not_in_container")


def local_sign_in_check(settings: Settings) -> Check:
    """How the owner signs in on the local engine (F310 b)."""
    return Check("local_sign_in", True, f"local_sign_in_{settings.local_sign_in}")


def reads_only(settings: Settings) -> bool:
    """Whether this process only reads the stored files: the geodata module's, beside the OpenCDE server that stores
    them (compose.geo.yaml mounts them read-only there); without that server the module stores its own."""
    return not settings.serves("core") and not settings.serves("cde") and "cde" in settings.modules


def storage_write_check(storage: LocalStorage) -> Check:
    probe = storage.root / ".write-probe"
    try:
        probe.write_bytes(b"ok")
        probe.unlink()
    except OSError as exc:
        return Check("storage", False, "storage_failed", {"path": str(storage.root), "error": type(exc).__name__})
    return Check("storage", True, "storage_ok", {"path": str(storage.root)})


def storage_read_check(storage: LocalStorage) -> Check:
    try:
        next(storage.root.iterdir(), None)
    except OSError as exc:
        return Check("storage", False, "storage_failed", {"path": str(storage.root), "error": type(exc).__name__})
    return Check("storage", True, "storage_readable", {"path": str(storage.root)})


def _files(path: Path) -> list[Path]:
    """The files of a backup: a folder's, or the one encrypted with age."""
    return [found for found in path.rglob("*") if found.is_file()] if path.is_dir() else [path]


def backup_check(settings: Settings) -> Check:
    """The last whole backup in the folder of the backups (F341 a), by the time in its name: ``dataregium backup``
    gives it that name when it is whole. A late one is a warning, not a fault, since the server works without."""
    if settings.backup_dir is None:
        return Check("backup", True, "backup_unwatched")
    where = {"path": str(settings.backup_dir)}
    try:
        names = [found for path in settings.backup_dir.iterdir() if (found := BACKUP_NAME.fullmatch(path.name))]
        times = [datetime.strptime(name[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC) for name in names]
        newest = settings.backup_dir / max(name[0] for name in names) if names else None
        size = sum(path.stat().st_size for path in _files(newest)) if newest is not None else 0
    except (OSError, ValueError) as exc:
        return Check("backup", True, "backup_unread", {**where, "error": type(exc).__name__}, warning=True)
    if not times:
        return Check("backup", True, "backup_none", where, warning=True)
    late = now() - max(times) > BACKUP_LATE
    said = {"at": f"{max(times):%Y-%m-%d %H:%M}", "count": len(times), "size": f"{size / 1e6:,.1f}".replace(",", " ")}
    return Check("backup", True, "backup_late" if late else "backup_ok", said, warning=late)


async def run_checks(
    settings: Settings,
    graph: Graph,
    storage: LocalStorage,
    *,
    store: Graph | None,
    postgres: Postgres | None,
    served_only: bool = False,
) -> list[Check]:
    """Every check, of the IFC graph ``graph`` and of the ``store`` of the server's own data beside it, or of
    ``postgres`` when it holds that data. Without IFC-DB a server with PostgreSQL uses no graph, and none is asked.
    With ``served_only``, as ``dataregium doctor`` runs, only the checks of the roles this process serves (ADR 0033):
    a process of the geodata module beside the OpenCDE server skips that server's rows and only reads the storage."""
    cde = settings.serves("cde") or not served_only
    checks = [Check("version", True, value=__version__), Check("environment", True, value=settings.environment)]
    checks.append(Check("tier", True, value=settings.tier.value))
    if unread := names_unread():  # a note, not a fault: the server runs with the setting's default
        named = ", ".join(f"{name} ({like}?)" if like else name for name, like in unread.items())
        checks.append(Check("settings", True, "settings_unread", {"names": named}))
    if settings.is_local:
        checks.append(listen_check(settings))
        checks.append(local_sign_in_check(settings))
    if cde:
        checks.append(Check("apis", True, value=", ".join(settings.apis)))
    for module in installed(settings):  # each module's own rows (ADR 0033)
        if module.doctor is not None and (settings.serves(module.name) or not served_only):
            checks += await module.doctor(settings, postgres)
    https = settings.public_url.startswith("https://")
    fine = https or settings.environment != "production"
    checks.append(
        Check("public_url", fine, value=settings.public_url)
        if https
        else Check("public_url", fine, "public_url_http", {"url": settings.public_url})
    )
    if postgres is not None and not (settings.ifcgraph_enabled and cde):
        checks.append(Check("graph", True, "graph_unused"))
    else:
        reachable = await ping_within(graph.driver, graph.database, settings.graph_connect_timeout_seconds)
        where = {"dialect": graph.dialect.name.value, "uri": settings.graph_uri, "database": settings.database_name}
        checks.append(Check("graph", reachable, "graph_ok" if reachable else "graph_silent", where))
        checks.append(await schema_check(graph) if reachable else Check("schema", False, "schema_no_database"))
    checks += await store_checks(settings, graph, store, postgres)
    if served_only and reads_only(settings):
        checks.append(storage_read_check(storage))
    else:
        checks.append(storage_write_check(storage))
    if cde:
        checks.append(await asyncio.to_thread(backup_check, settings))
    checks.append(Check("secret_key", len(settings.secret_key.get_secret_value()) >= 32, "secret_key"))
    checks.append(
        Check(
            "rate_limits",
            settings.rate_limits_enabled or settings.environment != "production",
            "rate_limits_on" if settings.rate_limits_enabled else "rate_limits_off",
        )
    )
    registration = "registration_on" if settings.dynamic_client_registration else "registration_off"
    checks.append(Check("dynamic_registration", True, registration))
    checks.append(Check("cors", True, "cors_origins", {"origins": ", ".join(settings.cors_origins)}))
    if settings.file_return_enabled:
        named = "null" in settings.cors_origins
        checks.append(Check("file_return", named, "file_return_on" if named else "file_return_no_null"))
    checks.append(await headers_check(settings))
    checks.append(await clock_check(settings.ntp_server))
    checks.append(Check("process", True, "process_pid", {"pid": os.getpid()}))
    return checks
