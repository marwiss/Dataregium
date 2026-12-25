# This file was generated with the assistance of an AI coding tool.
"""The orders of heavy work on a model (ADR 0043), in PostgreSQL alone: one row per run, kept ``KEPT_SECONDS``.

A run that proposes a change, or checks a version, names the proposal or the check it ordered (``job_id``) and has that
job's state; one that only tries a change has its state, its change set and its result in its own row. Every read
starts at the user and reaches a run through the membership: a run is its orderer's, and the project managers'.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from dataregium.ids import new_id
from dataregium.postgres.database import Postgres, Tx
from dataregium.timeutil import later_iso, now_iso

KEPT_SECONDS = 7 * 86_400
MAX_UNFINISHED = 3  # per person and project
QUEUED, RUNNING, DONE, FAILED, CANCELLED = "queued", "running", "done", "failed", "cancelled"
TIMED_OUT = "timed_out"
UNFINISHED = (QUEUED, RUNNING)
CHANGE, CHECK = "change", "check"
#: How a job's error begins when its worker was stopped at its limit (``ifcgraph/service.py``).
OVER_TIME = "TimedOut:"

# A run with the state of the job it ordered; a job that is gone was replaced by a newer one.
SEEN = """
SELECT r.run_id, r.project_id, r.user_id, r.author, r.kind, r.document_id, r.version_index, r.propose, r.topic_guid,
       r.job_id, r.result, r.created_at, r.expires_at,
       CASE WHEN r.state = 'cancelled' OR r.job_id IS NULL THEN r.state
            ELSE coalesce(p.state, v.state, 'gone') END AS state,
       coalesce(r.error, p.fields ->> 'error', v.fields ->> 'error') AS error,
       coalesce(r.started_at, p.running_at, v.running_at) AS started_at,
       coalesce(r.finished_at, p.fields ->> 'checked_at', v.fields ->> 'checked_at') AS finished_at
FROM ifc_runs r
JOIN memberships m ON m.project_id = r.project_id AND m.user_id = $1
LEFT JOIN proposals p ON p.id = r.job_id AND r.kind = 'change'
LEFT JOIN validations v ON v.id = r.job_id AND r.kind = 'check'
WHERE r.project_id = $2 AND r.expires_at > $3 AND index_visible(r.document_id, r.version_index, m.role, m.user_id)
"""
ONE = SEEN + "  AND r.run_id = $4 AND (r.user_id = $1 OR member_role(m.project_id, m.role) = 'manager')"
LISTED = (
    SEEN
    + """  AND (r.user_id = $1 OR ($4 AND member_role(m.project_id, m.role) = 'manager'))
ORDER BY r.created_at COLLATE "C" DESC, r.run_id COLLATE "C" LIMIT 100"""
)
OWN = SEEN + '  AND r.user_id = $1 ORDER BY r.created_at COLLATE "C" DESC, r.run_id COLLATE "C"'
USER_LOCK = "SELECT id FROM users WHERE id = $1 FOR NO KEY UPDATE"
INSERT = """
INSERT INTO ifc_runs (run_id, project_id, user_id, author, kind, order_key, document_id, version_index, propose,
                      change_set, storage_key, state, created_at, expires_at)
SELECT $3, m.project_id, m.user_id, $4, $5, $6, d.document_id, $8, $9, $10, $11, 'queued', $12, $13
FROM memberships m JOIN documents d ON d.project_id = m.project_id AND d.document_id = $7
WHERE m.user_id = $1 AND m.project_id = $2
RETURNING run_id
"""
ORDER_KEY = "SELECT run_id FROM ifc_runs WHERE user_id = $1 AND project_id = $2 AND order_key = $3 AND expires_at > $4"
CLAIM = """
UPDATE ifc_runs SET state = 'running', started_at = $2 WHERE run_id = $1 AND state = 'queued'
RETURNING run_id, project_id, author, change_set, storage_key
"""
#: Only what still runs is finished, so that a cancelled run stays cancelled. The change set goes: the client has it.
FINISH = """
UPDATE ifc_runs SET state = $2, finished_at = $3, result = $4::jsonb, error = $5, change_set = NULL
WHERE run_id = $1 AND state = 'running'
"""
CANCEL = """
UPDATE ifc_runs SET state = 'cancelled', finished_at = $2, change_set = NULL, result = NULL WHERE run_id = $1
"""
INTERRUPTED = """
UPDATE ifc_runs SET state = 'queued' WHERE job_id IS NULL AND NOT propose AND kind = 'change'
  AND (state = 'queued' OR (state = 'running' AND started_at < $1)) RETURNING run_id
"""
#: An order the server stopped in the middle of, before the job it was to order was there.
HALFWAY = """
UPDATE ifc_runs SET state = 'failed', finished_at = $2, change_set = NULL,
       error = 'the server stopped before the run was ordered; order it again'
WHERE job_id IS NULL AND (propose OR kind = 'check') AND state = 'queued' AND created_at < $1
"""


class TooMany(Exception):
    """The person has ``MAX_UNFINISHED`` runs in the project that are not over."""


def order_key(kind: str, what: Any) -> str:
    """What makes two orders the same one, so that a request sent twice gives one run."""
    data = json.dumps([kind, what], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def seen(row: dict[str, Any]) -> dict[str, Any]:
    """A row with its state as a run's: the states of a proposal and of a check are ``done`` when they are over."""
    state = str(row["state"])
    error = row["error"]
    if state == "gone":
        state, error = FAILED, "a newer proposal or check took its place"
    elif state == FAILED and str(error or "").startswith(OVER_TIME):
        state = TIMED_OUT
    elif state not in (QUEUED, RUNNING, FAILED, CANCELLED):
        state = DONE
    over = state not in UNFINISHED
    return {
        **row,
        "state": state,
        "error": error if state in (FAILED, TIMED_OUT) else None,
        "finished_at": row["finished_at"] if over else None,
    }


async def order(
    postgres: Postgres,
    *,
    user_id: str,
    project_id: str,
    author: str,
    kind: str,
    key: str,
    document_id: str,
    version_index: int,
    propose: bool = False,
    change_set: str | None = None,
    storage_key: str | None = None,
    run_id: str | None = None,
) -> tuple[str, bool]:
    """The run's id, and whether it is new: the same order again gives the run there is, unless that one failed or was
    cancelled, or, for a check, is over. Raises :class:`TooMany`, and ``LookupError`` when the project or the document
    is gone."""

    async def work(tx: Tx) -> tuple[str, bool]:
        await tx.one(USER_LOCK, user_id)  # two requests at once give one run
        now = now_iso()
        own = {row["run_id"]: seen(row) for row in await tx.run(OWN, user_id, project_id, now)}
        again = UNFINISHED if kind == CHECK else (*UNFINISHED, DONE)
        for row in await tx.run(ORDER_KEY, user_id, project_id, key, now):
            if row["run_id"] in own and own[row["run_id"]]["state"] in again:
                return str(row["run_id"]), False
        if sum(row["state"] in UNFINISHED for row in own.values()) >= MAX_UNFINISHED:
            raise TooMany
        made = await tx.one(
            INSERT,
            user_id,
            project_id,
            run_id or new_id(),
            author,
            kind,
            key,
            document_id,
            version_index,
            propose,
            change_set,
            storage_key,
            now,
            later_iso(KEPT_SECONDS),
        )
        if made is None:
            raise LookupError("the project or the document is gone")
        return str(made["run_id"]), True

    return await postgres.write(work)


async def ordered(postgres: Postgres, run_id: str, job_id: str, topic_guid: str | None = None) -> None:
    """The job a run ordered, whose state is the run's from now on."""
    await postgres.execute(
        "UPDATE ifc_runs SET job_id = $2, topic_guid = $3, change_set = NULL WHERE run_id = $1",
        run_id,
        job_id,
        topic_guid,
    )


async def drop(postgres: Postgres, run_id: str) -> None:
    await postgres.execute("DELETE FROM ifc_runs WHERE run_id = $1", run_id)


async def get(postgres: Postgres, *, user_id: str, project_id: str, run_id: str) -> dict[str, Any] | None:
    row = await postgres.one(ONE, user_id, project_id, now_iso(), run_id)
    return seen(row) if row else None


async def listed(postgres: Postgres, *, user_id: str, project_id: str, mine: bool) -> list[dict[str, Any]]:
    """The newest hundred: a person's own, and everyone's for a manager who does not ask for ``mine``."""
    return [seen(row) for row in await postgres.run(LISTED, user_id, project_id, now_iso(), not mine)]


async def claim(postgres: Postgres, run_id: str) -> dict[str, Any] | None:
    return await postgres.one(CLAIM, run_id, now_iso())


async def finish(postgres: Postgres, run_id: str, result: dict[str, Any] | None, error: str | None) -> None:
    state = FAILED if error is not None else DONE
    await postgres.execute(FINISH, run_id, state, now_iso(), result or {}, error)


async def cancel(postgres: Postgres, run_id: str) -> None:
    await postgres.execute(CANCEL, run_id, now_iso())


async def interrupted(postgres: Postgres, given_up: str) -> list[str]:
    """The trials to start: those queued, and those that ran in a server that stopped."""
    await postgres.execute(HALFWAY, given_up, now_iso())
    return [str(row["run_id"]) for row in await postgres.run(INTERRUPTED, given_up)]
