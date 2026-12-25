# This file was generated with the assistance of an AI coding tool.
"""The authority's decision on a container revision (F277 a, SA-285): an extension under ``/documents/1.0``.

A building permit's documents go to the municipality's board, whose decision (granted, refused, or a supplement
requested) is recorded on the revision that was submitted, once, and signed by the server as the status is (ADR
0039), with ``kind`` ``container_revision_decision``.

* ``POST …/projects/{project_id}/containers/{document_id}/revisions/{revision_id}/decision``: a manager records it,
  with ``If-Match`` and the container's ETag (428 without, 412 when stale). 201; 409 when the revision has one.
* ``GET`` the same: the decision, for every member who sees the revision; 404 before.
"""

from __future__ import annotations

import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from dataregium import audit
from dataregium.accounts.roles import Role
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, UsersDep, client_ip
from dataregium.documents import revisions
from dataregium.documents.routes_containers import TAG, _base, _database, _did, _etag, _one, _role
from dataregium.documents.routes_revision_signatures import REVISION, DocumentId, ProjectId, RevisionId
from dataregium.errors import CODE_CONFLICT, ApiError
from dataregium.kpl import signing
from dataregium.postgres.database import Tx
from dataregium.timeutil import now_iso

router = APIRouter(prefix="/documents/1.0", tags=[TAG])

KIND = "container_revision_decision"
DECISION_ADD = """
INSERT INTO revision_decisions (revision_id, project_id, document_id, case_number, outcome, decided_on, authority,
                                note, decided_by, recorded_at, key_id, signed, signature)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
ON CONFLICT (revision_id) DO NOTHING
RETURNING revision_id
"""
DECISION = """
SELECT case_number, outcome, decided_on, authority, note, decided_by, recorded_at, key_id, signed, signature
FROM revision_decisions WHERE revision_id = $1 AND project_id = $2
"""


class DecisionPOST(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_number: str = Field(min_length=1, max_length=100, description="The authority's case number.")
    outcome: Literal["granted", "refused", "supplement_requested"]
    decided_on: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$", description="The day of the decision.")
    authority: str = Field(min_length=1, max_length=200, description="Who decided, such as a building committee.")
    note: str | None = Field(None, max_length=4000)

    @field_validator("decided_on")
    @classmethod
    def _a_day(cls, value: str) -> str:
        datetime.date.fromisoformat(value)  # a day that is one: 2026-02-30 is refused
        return value


class Signature(BaseModel):
    key_id: str
    algorithm: str
    signed: str = Field(
        description="The signed text, RFC 8785's canonical JSON with `kind` `container_revision_decision`."
    )
    signature: str
    signed_at: str


class Decision(BaseModel):
    case_number: str
    outcome: Literal["granted", "refused", "supplement_requested"]
    decided_on: str
    authority: str
    note: str | None = None
    decided_by: str = Field(description="The manager who recorded it, by user name.")
    recorded_at: str
    signature: Signature


def _answer(row: dict[str, Any]) -> dict[str, Any]:
    return {
        **{name: row[name] for name in ("case_number", "outcome", "decided_on", "authority", "note", "decided_by")},
        "recorded_at": row["recorded_at"],
        "signature": {
            "key_id": row["key_id"],
            "algorithm": signing.ALGORITHM,
            "signed": row["signed"],
            "signature": row["signature"],
            "signed_at": row["recorded_at"],
        },
    }


@router.get(
    "/projects/{project_id}/containers/{document_id}/revisions/{revision_id}/decision",
    summary="Information containers (extension): the authority's decision on a revision",
    response_model=Decision,
)
async def revision_decision(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    revision_id: RevisionId,
    users: UsersDep,
    postgres: PostgresDep,
) -> dict[str, Any]:
    """The decision, for every member who sees the revision; 404 before one is recorded."""
    database = _database(postgres)
    pid, _ = await _role(users, principal, project_id)
    found = await database.one(REVISION, principal.user_id, pid, _did(document_id), revision_id)
    if found is None:
        raise HTTPException(404, "Revision not found")
    row = await database.one(DECISION, revision_id, pid)
    if row is None:
        raise HTTPException(404, "The revision has no decision")
    return _answer(row)


@router.post(
    "/projects/{project_id}/containers/{document_id}/revisions/{revision_id}/decision",
    summary="Information containers (extension): record the authority's decision on a revision",
    status_code=201,
    response_model=Decision,
)
async def revision_decide(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    revision_id: RevisionId,
    body: DecisionPOST,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """A manager records the decision once, with the container's ETag in ``If-Match``; the server signs it with the
    revision as it holds it. 409 when the revision has a decision."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    current = await _one(database, principal, pid, document_id, role, _base(settings))
    did = current["document_id"]
    if await database.one(REVISION, principal.user_id, pid, did, revision_id) is None:
        raise HTTPException(404, "Revision not found")
    if role is not Role.MANAGER:
        raise HTTPException(403, "Only a manager records a decision")
    if if_match is None:
        raise HTTPException(428, "Send If-Match with the container's ETag")
    if if_match != _etag(current):
        raise HTTPException(412, "The container has changed since it was read")
    key, key_id = await signing.signer(database, settings.data_dir)

    async def work(tx: Tx) -> dict[str, Any] | None:
        await tx.one(revisions.DOCUMENT_LOCK, did)  # no move of the container meanwhile
        found = await tx.one(REVISION, principal.user_id, pid, did, revision_id)
        if found is None:
            raise HTTPException(404, "Revision not found")
        recorded_at = now_iso()
        text = signing.canonical(
            {
                "kind": KIND,
                "v": 1,
                "server": settings.public_url.rstrip("/"),
                "project_id": pid,
                "document_id": did,
                "information_id": found["information_id"],
                "revision_id": found["revision_id"],
                "revision_number": found["number"],
                "code": found["code"],
                "status": found["status"],
                "case_number": body.case_number,
                "outcome": body.outcome,
                "decided_on": body.decided_on,
                "authority": body.authority,
                "note": body.note,
                "user": {"id": principal.username, "name": principal.display_name},
                "key_id": key_id,
                "signed_at": recorded_at,
            }
        )
        signature = signing.sign(key, text)
        row = {
            **body.model_dump(),
            "decided_by": principal.username,
            "recorded_at": recorded_at,
            "key_id": key_id,
            "signed": text,
            "signature": signature,
        }
        added = await tx.one(
            DECISION_ADD,
            revision_id,
            pid,
            did,
            body.case_number,
            body.outcome,
            body.decided_on,
            body.authority,
            body.note,
            principal.username,
            recorded_at,
            key_id,
            text,
            signature,
        )
        if added is None:
            return None
        await revisions.journal(
            tx,
            did,
            principal.username,
            "decided",
            to_state=found["state"],
            revision_number=found["number"],
            code=found["code"],
            status=found["status"],
            outcome=body.outcome,
        )
        return row

    made = await database.write(work)
    if made is None:
        raise ApiError(409, "The revision has a decision already", code=CODE_CONFLICT)
    await audit.record(
        audit_log,
        "containers.decided",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": pid, "document_id": did, "revision_id": revision_id, "outcome": body.outcome},
    )
    response.headers["Location"] = str(request.url)
    return _answer(made)
