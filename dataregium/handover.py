# This file was generated with the assistance of an AI coding tool.
"""A project's handover to operation in PostgreSQL (ADR 0035, K17, F250 a-F253 a; step 10 e).

A manager closes the project with a date it is kept until. With an asset on the project (step 10 d3) the latest
revision of each container goes to the asset when it is published; a container whose latest revision is still in
``wip`` or ``shared`` is kept as it stands and named in ``not_handed_over``. With an information model only its
containers are handed over. Without an asset the project is archived alone. Afterwards every member acts as a viewer
(``member_role`` in migration 0024), and every container's journal says it was closed. Once ``retain_until`` has
passed the project is ``expired``: the administration shows it, and the server never deletes it by itself (F251 a).
A server administrator may reopen it with a reason (F253 a); what was handed over stays handed over.

The functions run inside the caller's transaction where they write; the project's row is locked first, so that two
closings wait for each other.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from dataregium.ids import new_id
from dataregium.timeutil import now_iso

if TYPE_CHECKING:
    from dataregium.postgres.database import Postgres, Tx

OPEN, CLOSED, EXPIRED = "open", "closed", "expired"
PUBLISHED = "published"  # a revision's state, as dataregium.documents.revisions has it
MAX_YEARS = 100
REASON = 2000
DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")

PROJECT_LOCK = "SELECT project_id, organisation_id, asset_id FROM projects WHERE project_id = $1 FOR UPDATE"
#: The latest closing, also one that was reopened, with the project's state now.
RECORD = """
SELECT h.closed_at, h.closed_by, h.retain_until, h.reason, h.organisation_id, h.asset_id, h.model_id,
       h.reopened_at, h.reopened_by, h.reopen_reason, handover_state(h.project_id) AS state
FROM project_handovers h WHERE h.project_id = $1
"""
STATE = "SELECT handover_state($1) AS state"
#: What the member sees of the containers of the latest closing: a container it may see, as everywhere else.
CONTAINERS = """
SELECT c.document_id, d.information_id, d.title, c.handed_over, c.revision_number, c.code, c.state, c.version_index
FROM handover_containers c
JOIN documents d ON d.document_id = c.document_id
JOIN memberships m ON m.project_id = c.project_id AND m.user_id = $1
WHERE c.project_id = $2 AND container_visible(d.document_id, d.team_id, m.role, m.user_id)
ORDER BY coalesce(d.path, '/') COLLATE "C", d.information_id COLLATE "C", d.title COLLATE "C", d.document_id
"""
#: Each container of the project with its latest revision and its latest published one, and whether it is a member
#: of the model ($2, or every container when it is null).
CANDIDATES = """
SELECT d.document_id, latest.id AS latest_id, latest.number AS latest_number, latest.code AS latest_code,
       latest.state AS latest_state,
       (SELECT max(v.version_index) FROM document_versions v WHERE v.revision_id = latest.id) AS version_index,
       ($2::text IS NULL OR EXISTS (
           SELECT 1 FROM information_model_members x WHERE x.model_id = $2 AND x.document_id = d.document_id
       )) AS chosen
FROM documents d
LEFT JOIN LATERAL (
    SELECT r.id, r.number, r.code, r.state FROM document_revisions r
    WHERE r.document_id = d.document_id ORDER BY r.number DESC LIMIT 1
) latest ON true
WHERE d.project_id = $1
ORDER BY d.document_id
"""
MODEL_OF_PROJECT = "SELECT 1 FROM information_models WHERE id = $1 AND project_id = $2"
CLOSE = """
INSERT INTO project_handovers (project_id, closed_at, closed_by, retain_until, reason, organisation_id, asset_id,
                               model_id)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
ON CONFLICT (project_id) DO UPDATE SET closed_at = EXCLUDED.closed_at, closed_by = EXCLUDED.closed_by,
    retain_until = EXCLUDED.retain_until, reason = EXCLUDED.reason, organisation_id = EXCLUDED.organisation_id,
    asset_id = EXCLUDED.asset_id, model_id = EXCLUDED.model_id, reopened_at = NULL, reopened_by = NULL,
    reopen_reason = NULL
WHERE project_handovers.reopened_at IS NOT NULL
RETURNING project_id
"""
#: A container's outcome; one handed over at an earlier closing stays so when it is not handed over again.
CONTAINER_KEEP = """
INSERT INTO handover_containers (project_id, document_id, handed_over, at, revision_id, revision_number, code, state,
                                 version_index)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
ON CONFLICT (project_id, document_id) DO UPDATE SET handed_over = EXCLUDED.handed_over, at = EXCLUDED.at,
    revision_id = EXCLUDED.revision_id, revision_number = EXCLUDED.revision_number, code = EXCLUDED.code,
    state = EXCLUDED.state, version_index = EXCLUDED.version_index
WHERE EXCLUDED.handed_over OR NOT handover_containers.handed_over
"""
REOPEN = """
UPDATE project_handovers SET reopened_at = $2, reopened_by = $3, reopen_reason = $4
WHERE project_id = $1 AND reopened_at IS NULL
RETURNING project_id
"""
#: Each project's state, for the administration's list.
STATES = "SELECT project_id, handover_state(project_id) AS state FROM project_handovers WHERE reopened_at IS NULL"
#: What has been handed over to an asset, from every project closed on it, for a member of the asset's organisation.
#: A row of a container's journal, as dataregium.documents.revisions writes one; the core does not import the module.
JOURNAL_ADD = """
INSERT INTO container_journal (id, document_id, seq, at, username, action, from_state, to_state, revision_number,
                               code, outcome, reason)
SELECT $1, $2, coalesce(max(j.seq), 0) + 1, $3, $4, $5, $6, $6, $7, $8, $9, $10
FROM container_journal j WHERE j.document_id = $2
"""
ASSET_INFORMATION = """
SELECT h.project_id, p.name AS project_name, h.closed_at, c.document_id, d.information_id, d.title,
       d.container_type, d.classification, c.revision_number, c.code, c.version_index, c.at AS handed_over_at,
       v.file_name, v.size_in_bytes, v.sha256, count(*) OVER () AS total
FROM organisation_members om
JOIN assets a ON a.organisation_id = om.organisation_id
JOIN project_handovers h ON h.asset_id = a.id
JOIN projects p ON p.project_id = h.project_id
JOIN handover_containers c ON c.project_id = h.project_id AND c.handed_over
JOIN documents d ON d.document_id = c.document_id
LEFT JOIN document_versions v ON v.document_id = c.document_id AND v.version_index = c.version_index
WHERE om.user_id = $1 AND om.organisation_id = $2 AND a.id = $3
ORDER BY p.name COLLATE "C", h.project_id, d.information_id COLLATE "C", d.title COLLATE "C", d.document_id
LIMIT $4 OFFSET $5
"""
#: One handed-over version's file, for a member of the asset's organisation.
ASSET_FILE = """
SELECT d.project_id, d.document_id, v.file_name, v.storage_key, v.commit
FROM organisation_members om
JOIN assets a ON a.organisation_id = om.organisation_id
JOIN project_handovers h ON h.asset_id = a.id
JOIN handover_containers c ON c.project_id = h.project_id AND c.handed_over
JOIN documents d ON d.document_id = c.document_id
JOIN document_versions v ON v.document_id = c.document_id AND v.version_index = c.version_index
WHERE om.user_id = $1 AND om.organisation_id = $2 AND a.id = $3 AND c.document_id = $4
"""


class HandoverError(ValueError):
    """A closing the request or the project does not allow; ``field`` names the part of the request, or ``code``
    says what is in the way."""

    def __init__(self, message: str, *, field: str | None = None, code: str | None = None) -> None:
        super().__init__(message)
        self.field = field
        self.code = code


def retain_until(value: str, today: date | None = None) -> str:
    """The date the project is kept until: today or later, and at most a hundred years from now."""
    today = today or date.fromisoformat(now_iso()[:10])
    if not DATE.match(value):
        raise HandoverError("retain_until is a date as YYYY-MM-DD", field="retain_until")
    try:
        given = date.fromisoformat(value)
    except ValueError:
        raise HandoverError("retain_until is a date as YYYY-MM-DD", field="retain_until") from None
    if given < today:
        raise HandoverError("retain_until is in the past", field="retain_until")
    if given > today + timedelta(days=round(365.25 * MAX_YEARS)):
        raise HandoverError(f"retain_until is at most {MAX_YEARS} years from now", field="retain_until")
    return value


async def view(database: Postgres | Tx, user_id: str, project_id: str) -> dict[str, Any]:
    """The project's handover as the member sees it: its state, the latest closing, and the containers it may see."""
    record = await database.one(RECORD, project_id)
    state = record["state"] if record else OPEN
    found: dict[str, Any] = {
        "state": state,
        "closed_at": None,
        "closed_by": None,
        "retain_until": None,
        "reason": None,
        "asset_id": None,
        "model_id": None,
        "reopened_at": None,
        "handed_over": [],
        "not_handed_over": [],
    }
    if record is None:
        return found
    found.update(
        closed_at=record["closed_at"],
        closed_by=record["closed_by"],
        retain_until=record["retain_until"],
        reason=record["reason"],
        asset_id=record["asset_id"],
        model_id=record["model_id"],
        reopened_at=record["reopened_at"],
    )
    for row in await database.run(CONTAINERS, user_id, project_id):
        entry = {"document_id": row["document_id"], "information_id": row["information_id"], "title": row["title"]}
        if row["handed_over"]:
            found["handed_over"].append({**entry, "revision_number": row["revision_number"], "code": row["code"]})
        elif record["asset_id"]:  # without an asset nothing is handed over, and nothing is missing
            found["not_handed_over"].append({**entry, "state": row["state"]})
    return found


async def close(
    tx: Tx,
    project_id: str,
    username: str,
    *,
    retain: str,
    reason: str | None,
    model_id: str | None,
) -> None:
    """Close the locked project: keep each container's outcome, journal it, and make the members viewers."""
    project = await tx.one(PROJECT_LOCK, project_id)
    if project is None:
        raise HandoverError("project not found", code="not_found")
    state = await tx.one(STATE, project_id)
    if state is None or state["state"] != OPEN:
        raise HandoverError("the project is closed", code="closed")
    if model_id is not None and await tx.one(MODEL_OF_PROJECT, model_id, project_id) is None:
        raise HandoverError("the information model is not one of the project's", field="model_id")
    at = now_iso()
    asset_id = project["asset_id"]
    await tx.one(CLOSE, project_id, at, username, retain, reason, project["organisation_id"], asset_id, model_id)
    for row in await tx.run(CANDIDATES, project_id, model_id):
        state = row["latest_state"]
        handed = bool(asset_id) and bool(row["chosen"]) and state == PUBLISHED
        if asset_id and row["chosen"]:
            await tx.execute(
                CONTAINER_KEEP,
                project_id,
                row["document_id"],
                handed,
                at,
                row["latest_id"],
                row["latest_number"],
                row["latest_code"],
                state,
                row["version_index"],
            )
        outcome = "handed_over" if handed else "archived"
        await _journal(tx, row, username, "closed", at, outcome, reason)


async def reopen(tx: Tx, project_id: str, username: str, reason: str) -> bool:
    """Open a closed project again (F253 a), journalled in each container; False when it is not closed."""
    at = now_iso()
    if await tx.one(REOPEN, project_id, at, username, reason) is None:
        return False
    for row in await tx.run(CANDIDATES, project_id, None):
        await _journal(tx, row, username, "reopened", at, None, reason)
    return True


async def _journal(
    tx: Tx, row: dict[str, Any], username: str, action: str, at: str, outcome: str | None, reason: str | None
) -> None:
    """The container's journal says the project was closed or opened, with its latest revision as it stands."""
    await tx.execute(
        JOURNAL_ADD,
        new_id(),
        row["document_id"],
        at,
        username,
        action,
        row["latest_state"],
        row["latest_number"],
        row["latest_code"],
        outcome,
        reason,
    )


async def states(database: Postgres) -> dict[str, str]:
    """The closed and expired projects' states, by project; a project not named is open."""
    return {row["project_id"]: row["state"] for row in await database.run(STATES)}
