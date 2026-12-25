# This file was generated with the assistance of an AI coding tool.
"""The status of each element of the building on site (F278 a, SA-285): a journal per information model, an extension
under ``/documents/1.0/projects/{project_id}``.

* ``POST …/information-models/{model_id}/element-status``: one entry, an element by its GlobalId and a status of the
  template's ``element_status_codes``, when (``at``) and why (``note``). A performer and every role above write; the
  entry names the writer and the writer's team. ``client_id`` (a UUID v4) makes it idempotent per writer: the same
  again answers 200 with the entry already recorded, a new one 201.
* ``POST …/element-status/batch``: 1 to 500 such entries in one call, each answered by itself: ``recorded``,
  ``present`` for one recorded already, or ``refused`` with why.
* ``GET`` the same as the first: ``{items, next}`` in the order recorded, for every member; ``?since=`` with an earlier ``next``
  gives what came after it.

Entries are only added: a later status of an element is a new entry. They need the server's own data in PostgreSQL
(F232 a); without it they answer 404.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from dataregium import audit
from dataregium.accounts.roles import Role
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import AuditLogDep, PostgresDep, UsersDep, client_ip
from dataregium.documents.routes_containers import TEAMS_OF_MEMBER, ProjectId, _database, _invalid, _role, _template
from dataregium.documents.routes_models import MODEL_LOCK, TAG, ModelId
from dataregium.ids import new_id
from dataregium.postgres.database import Tx
from dataregium.timeutil import now_iso, to_iso

router = APIRouter(prefix="/documents/1.0", tags=[TAG])

MAX_PAGE = 1000
MAX_BATCH = 500
URL = "/projects/{project_id}/information-models/{model_id}/element-status"
NOT_A_CODE = "status is not one of the template's element_status_codes"
WRITERS = (Role.PERFORMER, Role.CONTRIBUTOR, Role.EDITOR, Role.MANAGER)

#: The model, from the caller's membership.
MODEL = """
SELECT im.id FROM information_models im
JOIN memberships m ON m.project_id = im.project_id AND m.user_id = $1
WHERE im.project_id = $2 AND im.id = $3
"""
ENTRY_ADD = """
INSERT INTO element_statuses (id, project_id, model_id, seq, global_id, status, at, recorded_at, user_id, username,
                              team_id, client_id, note)
SELECT $1, $2, $3, coalesce(max(e.seq), 0) + 1, $4, $5, $6, $7, $8, $9, $10, $11, $12
FROM element_statuses e WHERE e.model_id = $3
"""
_COLUMNS = """
SELECT e.seq, e.global_id, e.status, e.at, e.recorded_at, e.username AS by, e.team_id, t.name AS team_name, e.note
FROM element_statuses e LEFT JOIN teams t ON t.id = e.team_id
"""
ENTRY = _COLUMNS + "WHERE e.model_id = $1 AND e.project_id = $2 AND e.username = $3 AND e.client_id = $4"
ENTRIES = _COLUMNS + "WHERE e.model_id = $1 AND e.project_id = $2 AND e.seq > $3 ORDER BY e.seq LIMIT $4"


class ElementStatusPOST(BaseModel):
    model_config = ConfigDict(extra="forbid")

    global_id: str = Field(pattern=r"^[0-9A-Za-z_$]{22}$", description="The element's IFC GlobalId.")
    status: str = Field(min_length=1, max_length=40, description="One of the template's `element_status_codes`.")
    at: datetime = Field(description="When the element came to have the status, with its offset.")
    client_id: str = Field(max_length=36, description="A UUID v4 the client makes, so that a retry adds nothing.")
    note: str | None = Field(None, max_length=4000)

    @field_validator("client_id")
    @classmethod
    def _uuid4(cls, value: str) -> str:
        if uuid.UUID(value).version != 4:
            raise ValueError("client_id is a UUID v4")
        return str(uuid.UUID(value))

    @field_validator("at")
    @classmethod
    def _aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("at has an offset, such as Z")
        return value


class ElementStatusEntry(BaseModel):
    global_id: str
    status: str
    at: str
    recorded_at: str
    by: str = Field(description="The writer, by user name.")
    team_id: str | None = Field(None, description="The writer's team, when the writer is in one alone.")
    team_name: str | None = None
    note: str | None = None


class ElementStatusPage(BaseModel):
    items: list[ElementStatusEntry]
    next: str = Field(description="The cursor to give as `since` for what comes after these.")


class ElementStatusBatchPOST(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ElementStatusPOST] = Field(min_length=1, max_length=MAX_BATCH)


class ElementStatusAnswer(BaseModel):
    client_id: str = Field(description="The item's, so that the client knows which it is.")
    result: Literal["recorded", "present", "refused"]
    entry: ElementStatusEntry | None = Field(None, description="The entry as it is recorded; null for a refused one.")
    field: str | None = Field(None, description="What a refused item has wrong: `status`.")
    message: str | None = None


class ElementStatusBatch(BaseModel):
    items: list[ElementStatusAnswer] = Field(description="One for each item of the call, in its order.")


def _entry(row: dict[str, Any]) -> dict[str, Any]:
    return {name: row[name] for name in ElementStatusEntry.model_fields}


async def _model(database: Any, user_id: str, pid: str, model_id: str) -> None:
    if await database.one(MODEL, user_id, pid, model_id) is None:
        raise HTTPException(404, "Information model not found")


@dataclass(frozen=True)
class _Writer:
    """Who records the statuses of which model: checked once for a call."""

    database: Any
    pid: str
    model_id: str
    user_id: str
    username: str
    team_id: str | None
    codes: frozenset[str]

    async def lock(self, tx: Tx) -> None:
        if await tx.one(MODEL_LOCK, self.model_id, self.pid) is None:  # the model went in between
            raise HTTPException(404, "Information model not found")

    async def record(self, tx: Tx, item: ElementStatusPOST) -> tuple[bool, dict[str, Any]]:
        """Whether the item was added, and the entry its ``client_id`` has."""
        recorded = await tx.one(ENTRY, self.model_id, self.pid, self.username, item.client_id)
        if recorded is not None:
            return False, recorded
        values = (item.global_id, item.status, to_iso(item.at), now_iso(), self.user_id, self.username)
        await tx.execute(ENTRY_ADD, new_id(), self.pid, self.model_id, *values, self.team_id, item.client_id, item.note)
        return True, await tx.one(ENTRY, self.model_id, self.pid, self.username, item.client_id) or {}


async def _writer(users: Any, postgres: Any, principal: Any, project_id: str, model_id: str) -> _Writer:
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    await _model(database, principal.user_id, pid, model_id)
    if role not in WRITERS:
        raise HTTPException(403, "A performer or a role above records an element's status")
    template, _ = await _template(database, pid)
    teams = await database.run(TEAMS_OF_MEMBER, pid, principal.user_id)
    team_id = teams[0]["id"] if len(teams) == 1 else None
    codes = frozenset(code.code for code in template.element_status_codes)
    return _Writer(database, pid, model_id, principal.user_id, principal.username, team_id, codes)


@router.get(
    URL,
    summary="Information models (extension): the elements' statuses on site",
    response_model=ElementStatusPage,
)
async def element_statuses(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    model_id: ModelId,
    users: UsersDep,
    postgres: PostgresDep,
    since: Annotated[str, Query(pattern=r"^[0-9]{1,18}$")] = "0",
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = MAX_PAGE,
) -> dict[str, Any]:
    """The journal in the order recorded, for every member; ``since`` with an earlier ``next`` gives the rest."""
    database = _database(postgres)
    pid, _ = await _role(users, principal, project_id)
    await _model(database, principal.user_id, pid, model_id)
    rows = await database.run(ENTRIES, model_id, pid, int(since), limit)
    return {"items": [_entry(row) for row in rows], "next": str(rows[-1]["seq"]) if rows else since}


@router.post(
    URL,
    summary="Information models (extension): record an element's status on site",
    status_code=201,
    response_model=ElementStatusEntry,
)
async def element_status_add(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    model_id: ModelId,
    body: ElementStatusPOST,
    users: UsersDep,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
    response: Response,
) -> dict[str, Any]:
    """A performer or any role above records an element's status for the writer's team; 400 naming ``status`` for
    one the template lacks. The same ``client_id`` again answers 200 with what was recorded."""
    writer = await _writer(users, postgres, principal, project_id, model_id)
    if body.status not in writer.codes:
        raise _invalid(NOT_A_CODE, "status")

    async def work(tx: Tx) -> tuple[bool, dict[str, Any]]:
        await writer.lock(tx)
        return await writer.record(tx, body)

    added, row = await writer.database.write(work)
    if not added:
        response.status_code = 200
        return _entry(row)
    await audit.record(
        audit_log,
        "models.element_status",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": writer.pid, "model_id": model_id, "status": body.status},
    )
    return _entry(row)


@router.post(
    URL + "/batch",
    summary="Information models (extension): record many elements' statuses on site",
    response_model=ElementStatusBatch,
)
async def element_statuses_add(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    model_id: ModelId,
    body: ElementStatusBatchPOST,
    users: UsersDep,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    """Each item as a call of its own, in order and in one transaction: `recorded`, `present` where its `client_id` is
    recorded already, also earlier in the same call, or `refused` for a status the template lacks, which stops none of
    the others. An item of the wrong form is 400 for the call, naming it, and then none is recorded."""
    writer = await _writer(users, postgres, principal, project_id, model_id)

    async def work(tx: Tx) -> list[dict[str, Any]]:
        await writer.lock(tx)
        answers: list[dict[str, Any]] = []
        for item in body.items:
            if item.status not in writer.codes:
                wrong = {"result": "refused", "field": "status", "message": NOT_A_CODE}
                answers.append({"client_id": item.client_id, **wrong})
                continue
            added, row = await writer.record(tx, item)
            answers.append(
                {"client_id": item.client_id, "result": "recorded" if added else "present", "entry": _entry(row)}
            )
        return answers

    answers = await writer.database.write(work)
    recorded = [answer["entry"]["status"] for answer in answers if answer["result"] == "recorded"]
    if recorded:
        await audit.record(
            audit_log,
            "models.element_status",
            actor=principal.user_id,
            client_id=principal.client_id,
            ip=client_ip(request),
            details={
                "project_id": writer.pid,
                "model_id": model_id,
                "status": ", ".join(sorted(set(recorded))),
                "count": len(recorded),
            },
        )
    return {"items": answers}
