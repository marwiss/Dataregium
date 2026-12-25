# This file was generated with the assistance of an AI coding tool.
"""What was taken out of an IFC file, kept by its content (tier 2, PLAN 18): one row per project and content, whose
files are its geometry records, the glTF built from them and the facts of its elements (``ifcgraph/facts.py``).

The key is the SHA-256 the version has and what reads it, so that the same bytes are read once in a project and never
answer for another. A row expires a while after it was last asked for, and its files go with it: soon when what it was
asked for is not the latest version of its document (F802 a).
"""

from __future__ import annotations

from typing import Any

from dataregium.ids import new_id
from dataregium.postgres.database import Postgres
from dataregium.timeutil import later_iso, now_iso

DAY = 86_400
KEPT_SECONDS = 30 * DAY
OLD_SECONDS = DAY  # a version with a newer one after it
FAILED_SECONDS = DAY  # a file that could not be read is tried again another day, as after a time limit
QUEUED, RUNNING, DONE = "queued", "running", "done"

FIND = "SELECT * FROM model_extracts WHERE content_key = $1 AND expires_at > $2"
QUEUE = """
INSERT INTO model_extracts (extract_id, project_id, content_key, state, created_at, expires_at)
SELECT $1, p.project_id, $3, $4, $5, $6 FROM projects p WHERE p.project_id = $2
ON CONFLICT (content_key) DO NOTHING
"""
TOUCH = "UPDATE model_extracts SET expires_at = $2 WHERE extract_id = $1 AND expires_at < $3"
#: Queued, or running since before a stopped server's time ran out.
CLAIM = """
UPDATE model_extracts SET state = $2, started_at = $3
WHERE extract_id = $1 AND (state = $4 OR (state = $2 AND started_at < $5)) RETURNING extract_id
"""
FINISH = """
UPDATE model_extracts SET state = $2, geometry_error = $3, facts_error = $4, expires_at = $5
WHERE extract_id = $1 RETURNING extract_id
"""
SOONER = "UPDATE model_extracts SET expires_at = $2 WHERE content_key = ANY($1::text[]) AND expires_at > $2"
OF_PROJECT = "SELECT extract_id FROM model_extracts WHERE project_id = $1"


async def find(postgres: Postgres, project_id: str, key: str, kept: int = KEPT_SECONDS) -> dict[str, Any]:
    """The row of a content, queued when there is none; one that is used is kept ``kept`` seconds more."""
    row = await postgres.one(FIND, key, now_iso())
    if row is None:
        await postgres.execute(QUEUE, new_id(), project_id, key, QUEUED, now_iso(), later_iso(kept))
        # An expired row the cleaner has not reached yet stands in the way until it does: it is read as it is.
        row = await postgres.one("SELECT * FROM model_extracts WHERE content_key = $1", key)
        if row is None:
            raise LookupError("the project is gone")
    elif row["state"] == DONE and not row["geometry_error"] and not row["facts_error"]:
        await postgres.execute(TOUCH, row["extract_id"], later_iso(kept), later_iso(kept - DAY))
    return row


async def claim(postgres: Postgres, extract_id: str, given_up: str) -> bool:
    return await postgres.one(CLAIM, extract_id, RUNNING, now_iso(), QUEUED, given_up) is not None


async def finish(
    postgres: Postgres,
    extract_id: str,
    geometry_error: str | None,
    facts_error: str | None,
    kept: int = KEPT_SECONDS,
) -> bool:
    """Whether the row was still there: a project deleted meanwhile leaves the files to whoever wrote them."""
    seconds = FAILED_SECONDS if geometry_error or facts_error else kept
    return await postgres.one(FINISH, extract_id, DONE, geometry_error, facts_error, later_iso(seconds)) is not None


async def sooner(postgres: Postgres, keys: list[str]) -> None:
    """The contents a newer version has replaced: gone in a day, unless they are asked for as a latest version."""
    if keys:
        await postgres.execute(SOONER, keys, later_iso(OLD_SECONDS))


async def of_project(postgres: Postgres, project_id: str) -> list[str]:
    return [str(row["extract_id"]) for row in await postgres.run(OF_PROJECT, project_id)]


async def again(postgres: Postgres, extract_id: str) -> None:
    """Queue a row whose files are gone."""
    await postgres.execute(
        "UPDATE model_extracts SET state = $2 WHERE extract_id = $1 AND state = $3", extract_id, QUEUED, DONE
    )
