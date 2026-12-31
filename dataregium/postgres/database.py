# This file was generated with the assistance of an AI coding tool.
"""A thin layer over asyncpg's pool, in the shape of :class:`dataregium.graph.graph.Graph` (ADR 0029).

Repositories receive a :class:`Postgres` and run statements through it, in three ways:

* ``await postgres.run(query, *args)`` and ``one`` for the rows of a single auto-committed statement,
  ``execute`` for the number of rows a write touched,
* ``await postgres.write(work)`` for several statements in one transaction, retried when PostgreSQL rolls it back
  for a deadlock or a serialization failure,
* the ``Tx`` inside such a function, with the same three methods.

A statement is a literal with numbered parameters (``$1``), which asyncpg binds on the server in a prepared
statement; rows come back as dictionaries, ``jsonb`` as Python values. The pool is made on first use, so that
nothing connects until a statement runs, as the graph's driver does. asyncpg comes with the ``postgres`` extra.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import time
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any, TypeVar

from dataregium.logging import get_logger

log = get_logger(__name__)

T = TypeVar("T")

APPLICATION_NAME = "dataregium"
MAX_CONNECTIONS = 10
WRITE_ATTEMPTS = 5  # a transaction PostgreSQL rolled back (SQLSTATE class 40) is run again, at growing intervals
WRITE_RETRY_SECONDS = 0.05
#: The advisory lock every process of a server that runs jobs shares for as long as it lives.
ALIVE_KEY = 0x0DA7A2E7


class NotText(Exception):
    """A text PostgreSQL cannot hold, as one with a NUL character."""

    def __init__(self, sqlstate: str | None = None) -> None:
        super().__init__("a text has a character the database cannot hold")
        self.sqlstate = sqlstate


class PostgresUnavailable(RuntimeError):
    """PostgreSQL cannot be reached, or went away: the API answers 503, the command line says FAIL."""


def _outage(exc: BaseException) -> bool:
    """Whether an error means that PostgreSQL cannot be reached or went away, rather than that it refused a
    statement: a refused or lost connection, a connection that timed out, a server that starts or stops, no
    connection left, or a password it does not take."""
    from asyncpg.exceptions import (
        AdminShutdownError,
        CannotConnectNowError,
        CrashShutdownError,
        InvalidAuthorizationSpecificationError,
        PostgresConnectionError,
        TooManyConnectionsError,
    )

    gone = (AdminShutdownError, CannotConnectNowError, CrashShutdownError, PostgresConnectionError)
    refused = (InvalidAuthorizationSpecificationError, TooManyConnectionsError)
    return isinstance(exc, (OSError, TimeoutError, *gone, *refused))


def _of_the_driver(exc: BaseException) -> bool:
    """Whether asyncpg itself raised the error, as it does for a statement or a rollback on a connection that was cut
    under it: only on a connection that is closed does that mean an outage."""
    from asyncpg.exceptions import InterfaceError, InternalClientError

    return isinstance(exc, (InterfaceError, InternalClientError))


def _why(exc: BaseException) -> str:
    """What a PostgreSQL that answers refuses a connection for, in the operator's words; empty for anything else."""
    from asyncpg.exceptions import InvalidAuthorizationSpecificationError, InvalidCatalogNameError

    cause = exc.__cause__ or exc
    if isinstance(cause, InvalidAuthorizationSpecificationError):
        return "it does not take the user in DATAREGIUM_STORE_URL with the password in DATAREGIUM_STORE_PASSWORD"
    if isinstance(cause, InvalidCatalogNameError):
        return "it has no database with the name in DATAREGIUM_STORE_URL"
    return ""


def _not_text(exc: BaseException) -> bool:
    """Whether PostgreSQL refused a value for a character it cannot hold: a NUL, in a text or in ``jsonb``."""
    from asyncpg.exceptions import CharacterNotInRepertoireError, UntranslatableCharacterError

    return isinstance(exc, (CharacterNotInRepertoireError, UntranslatableCharacterError))


def _count(status: str) -> int:
    """The rows a command touched, from its status: ``DELETE 3``, ``INSERT 0 1``, ``UPDATE 0``."""
    last = status.rsplit(" ", 1)[-1]
    return int(last) if last.isdigit() else 0


class Tx:
    """Statements on one connection, inside a transaction when made by :meth:`Postgres.write`."""

    def __init__(self, connection: Any) -> None:
        self._connection = connection

    async def run(self, query: str, /, *args: Any) -> list[dict[str, Any]]:
        return [dict(record) for record in await self._connection.fetch(query, *args)]

    async def one(self, query: str, /, *args: Any) -> dict[str, Any] | None:
        record = await self._connection.fetchrow(query, *args)
        return dict(record) if record is not None else None

    async def execute(self, query: str, /, *args: Any) -> int:
        return _count(await self._connection.execute(query, *args))

    async def script(self, text: str) -> None:
        """Several statements without parameters: a migration of the package's own (``dataregium.postgres.schema``)."""
        await self._connection.execute(text)


async def _init_connection(connection: Any) -> None:
    """``json`` and ``jsonb`` as Python values rather than their text."""
    for name in ("json", "jsonb"):
        await connection.set_type_codec(
            name,
            encoder=lambda value: json.dumps(value, separators=(",", ":")),
            decoder=json.loads,
            schema="pg_catalog",
        )


class Postgres:
    """Entry point for the store's statements in PostgreSQL; one instance per application."""

    def __init__(self, url: str, password: str, *, connect_timeout_seconds: float) -> None:
        if importlib.util.find_spec("asyncpg") is None:
            raise RuntimeError("DATAREGIUM_STORE_URL needs the postgres extra: dataregium[postgres]")
        self.url = url  # never holds the password (the settings refuse one), so it can be logged and shown
        self._password = password
        self._timeout = connect_timeout_seconds
        self._pool: Any = None
        self.refusal = ""  # why it refused the last ping's connection, when it answered and did
        self._lock = asyncio.Lock()
        self._alive: Any = None  # the connection that says this process is here, once `alone` was asked

    async def alone(self) -> bool:
        """Whether no other process of the server that has asked is here now. PostgreSQL knows: each holds a shared
        lock on a connection of its own, which goes with the process however it ended. False when it cannot be told."""
        import asyncpg

        try:
            async with self._lock:
                if self._alive is None or self._alive.is_closed():
                    self._alive = await asyncpg.connect(
                        self.url,
                        password=self._password or None,
                        timeout=self._timeout,
                        command_timeout=self._timeout,
                        server_settings={"application_name": APPLICATION_NAME},
                    )
                    await self._alive.execute("SELECT pg_advisory_lock_shared($1)", ALIVE_KEY)
                if not await self._alive.fetchval("SELECT pg_try_advisory_lock($1)", ALIVE_KEY):
                    return False
                await self._alive.execute("SELECT pg_advisory_unlock($1)", ALIVE_KEY)
                return True
        except (OSError, TimeoutError, asyncpg.PostgresError, asyncpg.InterfaceError) as exc:
            log.warning("postgres_alone_unknown", error=type(exc).__name__)
            return False

    async def _connections(self) -> Any:
        if self._pool is None:
            async with self._lock:
                if self._pool is None:
                    import asyncpg

                    self._pool = await asyncpg.create_pool(
                        self.url,
                        password=self._password or None,
                        min_size=0,
                        max_size=MAX_CONNECTIONS,
                        timeout=self._timeout,
                        init=_init_connection,
                        server_settings={"application_name": APPLICATION_NAME},
                    )
        return self._pool

    @asynccontextmanager
    async def _connection(self, *, transaction: bool = False) -> AsyncGenerator[Any, None]:
        """A connection of the pool, in a transaction when asked. A PostgreSQL that cannot be reached or went away
        is :class:`PostgresUnavailable`, never the driver's error, whose text names hosts and ports; a value with a
        character no text holds is :class:`NotText`; every other error is raised as it is."""
        lost = False
        try:
            async with (await self._connections()).acquire() as connection:
                try:
                    if not transaction:
                        yield connection
                        return
                    async with connection.transaction():
                        yield connection
                except Exception:
                    lost = connection.is_closed()
                    raise
        except Exception as exc:
            if _outage(exc) or (lost and _of_the_driver(exc)):
                raise PostgresUnavailable(f"PostgreSQL at {self.url} does not answer") from exc
            if _not_text(exc):
                raise NotText(getattr(exc, "sqlstate", None)) from exc
            raise

    async def run(self, query: str, /, *args: Any) -> list[dict[str, Any]]:
        async with self._connection() as connection:
            return await Tx(connection).run(query, *args)

    async def one(self, query: str, /, *args: Any) -> dict[str, Any] | None:
        async with self._connection() as connection:
            return await Tx(connection).one(query, *args)

    async def execute(self, query: str, /, *args: Any) -> int:
        async with self._connection() as connection:
            return await Tx(connection).execute(query, *args)

    async def write(self, work: Callable[[Tx], Awaitable[T]]) -> T:
        from asyncpg.exceptions import TransactionRollbackError

        attempt = 0
        while True:
            attempt += 1
            try:
                async with self._connection(transaction=True) as connection:
                    return await work(Tx(connection))
            except TransactionRollbackError:
                if attempt >= WRITE_ATTEMPTS:
                    raise
                log.debug("postgres_transaction_retried", attempt=attempt)
                await asyncio.sleep(WRITE_RETRY_SECONDS * attempt)

    async def ping(self, seconds: float) -> bool:
        """True when the database answers a trivial statement within ``seconds``."""
        try:
            async with asyncio.timeout(seconds):
                return await self.one("SELECT 1 AS ok") == {"ok": 1}
        except Exception as exc:  # refused, unknown host, wrong password, a timeout: all of them mean "unreachable"
            self.refusal = _why(exc)
            log.warning("postgres_ping_failed", error_type=type(exc).__name__)
            return False

    async def close(self) -> None:
        if self._alive is not None:
            await self._alive.close()
            self._alive = None
        if self._pool is not None:
            await self._pool.close()
            self._pool = None


async def wait_for_postgres(postgres: Postgres, timeout_seconds: float, step_seconds: float = 1.0) -> None:
    """Wait until the database answers, or raise. Containers start in any order. The tries count as waiting too: one
    against an address that is silent takes seconds of its own."""
    until = time.monotonic() + timeout_seconds
    while not await postgres.ping(min(step_seconds, 2.0) + 2.0):
        if time.monotonic() >= until:
            why = postgres.refusal or f"it did not answer within {timeout_seconds}s"
            raise PostgresUnavailable(f"PostgreSQL at {postgres.url}: {why}")
        await asyncio.sleep(min(step_seconds, max(until - time.monotonic(), 0.0)))
        step_seconds = min(step_seconds * 1.5, 5.0)
