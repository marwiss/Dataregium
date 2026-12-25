# This file was generated with the assistance of an AI coding tool.
"""The registry of the installation's processes (ADR 0033): each process, whatever roles it serves, writes its row in
every round of the cleaner, and the administration reads which roles run, in which version, and when each process was
last seen. Only with the server's own data in PostgreSQL, the one store with which the roles run apart."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from dataregium.postgres.database import Postgres
from dataregium.timeutil import now_iso, parse_iso, to_iso

#: A row outlives its last round by this many rounds, and by at least :data:`MIN_GRACE_SECONDS`.
GRACE_ROUNDS = 3
MIN_GRACE_SECONDS = 180
#: At most this many processes are listed; an installation runs a handful.
MAX_LISTED = 100

SEEN = """
INSERT INTO server_processes (process_id, roles, version, started_at, seen_at, expires_at)
VALUES ($1, $2, $3, $4, $5, $6)
ON CONFLICT (process_id) DO UPDATE
SET roles = EXCLUDED.roles, version = EXCLUDED.version, seen_at = EXCLUDED.seen_at, expires_at = EXCLUDED.expires_at
"""
GONE = "DELETE FROM server_processes WHERE process_id = $1"
RUNNING = """
SELECT process_id, roles, version, started_at, seen_at FROM server_processes
WHERE expires_at >= $1 ORDER BY started_at, process_id LIMIT $2
"""


def _expiry(seen_at: str, interval_seconds: float) -> str:
    grace = max(GRACE_ROUNDS * interval_seconds, MIN_GRACE_SECONDS)
    return to_iso(parse_iso(seen_at) + timedelta(seconds=grace))


async def seen(
    postgres: Postgres, process_id: str, roles: list[str], version: str, started_at: str, interval_seconds: float
) -> None:
    """This process's row, written again; the cleaner takes the rows of processes that stopped without removing
    theirs once they expire."""
    moment = now_iso()
    await postgres.execute(SEEN, process_id, roles, version, started_at, moment, _expiry(moment, interval_seconds))


async def gone(postgres: Postgres, process_id: str) -> None:
    """This process's row removed as it stops."""
    await postgres.execute(GONE, process_id)


async def running(postgres: Postgres) -> list[dict[str, Any]]:
    """The processes seen lately, the earliest started first."""
    rows = await postgres.run(RUNNING, now_iso(), MAX_LISTED)
    return [{**row, "roles": list(row["roles"])} for row in rows]


def running_roles(rows: list[dict[str, Any]]) -> set[str]:
    return {role for row in rows for role in row["roles"]}
