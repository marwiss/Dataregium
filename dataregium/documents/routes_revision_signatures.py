# This file was generated with the assistance of an AI coding tool.
"""The server's signature on a container revision's status (ADR 0039, F265 a): an extension under
``/documents/1.0``.

* ``POST …/projects/{project_id}/containers/{document_id}/revisions/{revision_id}/signature``: a manager has a shared
  or published revision signed; no body, since everything signed is the server's own record. 201; 409 when the
  revision is signed in its state already or is in work.
* ``GET`` the same: the latest signature, for every member who sees the revision; 404 before.
* ``GET /documents/1.0/signing-key``: the server's public keys, which also sign the verifikat.
* ``GET /documents/1.0/jwks``: the same keys as a JWK Set (RFC 7517), for the JWS signatures (F266 d).

The signed text is RFC 8785's canonical JSON of the revision as the server holds it, with ``kind``
``container_revision_status``, so that it is never read as a control plan's verifikat, which has no ``kind``.
"""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path, Request, Response

from dataregium import audit
from dataregium.accounts.roles import Role
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, UsersDep, client_ip
from dataregium.documents import revisions
from dataregium.documents.routes_containers import TAG, _database, _did, _role
from dataregium.errors import CODE_CONFLICT, ApiError
from dataregium.kpl import signing
from dataregium.postgres.database import Tx
from dataregium.timeutil import now_iso

router = APIRouter(prefix="/documents/1.0", tags=[TAG])

KIND = "container_revision_status"
JWK_SET = "application/jwk-set+json"
ProjectId = Annotated[str, Path(alias="project_id", max_length=64)]
DocumentId = Annotated[str, Path(alias="document_id", max_length=64)]
RevisionId = Annotated[str, Path(alias="revision_id", max_length=64, pattern=r"^[0-9A-Za-z-]{1,64}$")]

#: The revision, from the caller's membership: one in work only for those who see the team's work (F236 a).
REVISION = """
SELECT d.document_id, d.information_id, r.id AS revision_id, r.number, r.code, r.status, r.state
FROM memberships m
JOIN documents d ON d.project_id = m.project_id
JOIN document_revisions r ON r.document_id = d.document_id
WHERE m.user_id = $1 AND d.project_id = $2 AND d.document_id = $3 AND r.id = $4
  AND (r.state <> 'wip' OR container_insider(d.team_id, m.role, m.user_id))
"""
#: The revision's latest version: what the status is given to.
LATEST_VERSION = """
SELECT version_index, file_name, sha256 FROM document_versions WHERE revision_id = $1
ORDER BY version_index DESC LIMIT 1
"""
SIGNATURE_ADD = """
INSERT INTO revision_signatures (revision_id, state, project_id, document_id, key_id, signed, signature, signed_at)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
ON CONFLICT (revision_id, state) DO NOTHING
RETURNING key_id
"""
SIGNATURE = """
SELECT key_id, signed, signature, signed_at FROM revision_signatures WHERE revision_id = $1
ORDER BY signed_at DESC LIMIT 1
"""


def _answer(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "key_id": row["key_id"],
        "algorithm": signing.ALGORITHM,
        "signed": row["signed"],
        "signature": row["signature"],
        "signed_at": row["signed_at"],
    }


@router.get("/signing-key", summary="Information containers (extension): the server's public signing keys")
async def signing_key(postgres: PostgresDep) -> dict[str, Any]:
    """Every key the server has signed with, the active one without ``retired_at``: the control plans' too."""
    return {"keys": await signing.keys(_database(postgres))}


@router.get(
    "/jwks",
    summary="Information containers (extension): the server's public signing keys as a JWK Set",
    response_class=Response,
)
async def key_set(postgres: PostgresDep) -> Response:
    """The keys of ``/signing-key`` as a JWK Set (RFC 7517), the retired ones too: they verify older signatures."""
    body = json.dumps(signing.jwks(await signing.keys(_database(postgres))), separators=(",", ":"))
    return Response(body, media_type=JWK_SET)


@router.get(
    "/projects/{project_id}/containers/{document_id}/revisions/{revision_id}/signature",
    summary="Information containers (extension): a revision's signature",
)
async def revision_signature(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    revision_id: RevisionId,
    users: UsersDep,
    postgres: PostgresDep,
) -> dict[str, Any]:
    """The revision's latest signature, for every member who sees the revision; 404 before it is signed."""
    database = _database(postgres)
    pid, _ = await _role(users, principal, project_id)
    did = _did(document_id)
    if await database.one(REVISION, principal.user_id, pid, did, revision_id) is None:
        raise HTTPException(404, "Revision not found")
    row = await database.one(SIGNATURE, revision_id)
    if row is None:
        raise HTTPException(404, "The revision is not signed")
    return _answer(row)


@router.post(
    "/projects/{project_id}/containers/{document_id}/revisions/{revision_id}/signature",
    summary="Information containers (extension): sign a revision's status",
    status_code=201,
)
async def revision_sign(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    revision_id: RevisionId,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    """A manager has a shared or published revision signed: its code, status and state, and the file of its latest
    version by name and SHA-256, as the server holds them. Once per state; 409 for a revision in work or one signed
    in its state already."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    did = _did(document_id)
    if await database.one(REVISION, principal.user_id, pid, did, revision_id) is None:
        raise HTTPException(404, "Revision not found")
    if role is not Role.MANAGER:
        raise HTTPException(403, "Only a manager has a revision signed")
    key, key_id = await signing.signer(database, settings.data_dir)

    async def work(tx: Tx) -> dict[str, Any] | None:
        await tx.one(revisions.DOCUMENT_LOCK, did)  # no move of the container meanwhile
        found = await tx.one(REVISION, principal.user_id, pid, did, revision_id)
        if found is None:
            raise HTTPException(404, "Revision not found")
        if found["state"] not in (revisions.SHARED, revisions.PUBLISHED):
            raise ApiError(409, "Only a shared or published revision is signed", code=CODE_CONFLICT)
        version = await tx.one(LATEST_VERSION, revision_id)
        signed_at = now_iso()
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
                "state": found["state"],
                "version_index": version["version_index"] if version else None,
                "files": [{"file_name": version["file_name"], "sha256": version["sha256"]}] if version else [],
                "user": {"id": principal.username, "name": principal.display_name},
                "key_id": key_id,
                "signed_at": signed_at,
            }
        )
        signature = signing.sign(key, text)
        added = await tx.one(SIGNATURE_ADD, revision_id, found["state"], pid, did, key_id, text, signature, signed_at)
        if added is None:
            return None
        await revisions.journal(
            tx,
            did,
            principal.username,
            "signed",
            to_state=found["state"],
            revision_number=found["number"],
            code=found["code"],
            status=found["status"],
            version_index=version["version_index"] if version else None,
        )
        return {"key_id": key_id, "signed": text, "signature": signature, "signed_at": signed_at}

    made = await database.write(work)
    if made is None:
        raise ApiError(409, "The revision is signed in its state already", code=CODE_CONFLICT)
    await audit.record(
        audit_log,
        "containers.signed",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": pid, "document_id": did, "revision_id": revision_id, "key_id": key_id},
    )
    return _answer(made)
