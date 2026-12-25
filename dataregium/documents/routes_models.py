# This file was generated with the assistance of an AI coding tool.
"""Information models as sets of containers: an extension of the Documents API (ADR 0035, F240 a, F242 c; step 10 d1;
K16).

An information model is the project's: a name, a description and a responsible team, and a list of member
containers. A container can be in several models (federation), whatever its files are: IFC models, GeoPackage and
GeoJSON layers, drawings. Membership is the container's, not its revision's, so it changes without a new revision,
and every change is a row in the model's journal. Under ``/documents/1.0/projects/{project_id}``:

* ``GET``/``POST …/information-models``: the project's models, for every member; an editor or a manager makes one.
* ``GET``/``PATCH``/``DELETE …/information-models/{model_id}``: one with its members; changed by its team (or any
  editor when it has none) and the managers, under If-Match; deleted by a manager. The containers stay.
* ``PUT``/``DELETE …/information-models/{model_id}/members/{document_id}``: a container in or out, under If-Match.
* ``GET …/information-models/{model_id}/journal``: who changed it and when.

A member sees only the containers it may see (step c), in ``members`` and ``member_count`` alike, and the ETag is of
what the caller sees. They need the server's own data in PostgreSQL (F232 a); without it they answer 404.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from dataregium import audit
from dataregium.accounts.roles import Role, at_least
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, UsersDep, client_ip
from dataregium.documents.routes_containers import (
    MAX_PAGE,
    ProjectId,
    _base,
    _database,
    _etag,
    _invalid,
    _role,
    _team,
)
from dataregium.errors import CODE_CONFLICT, ApiError
from dataregium.ids import is_uuid, new_id, normalize_guid
from dataregium.postgres.database import Postgres, Tx
from dataregium.store.oauth2.tokens import Principal
from dataregium.timeutil import now_iso

TAG = "Information models (extension)"
router = APIRouter(prefix="/documents/1.0", tags=[TAG])

ModelId = Annotated[str, Path(alias="model_id", max_length=64)]
MemberId = Annotated[str, Path(alias="document_id", max_length=64)]
NAME = 200
DESCRIPTION = 4000

#: The project's models a member sees, each with the number of its containers the member sees.
MODELS = """
SELECT im.id AS model_id, im.name, im.description, im.team_id, t.name AS team_name, im.created_at, im.created_by,
       im.updated_at, im.updated_by, container_insider(im.team_id, m.role, m.user_id) AS insider,
       (SELECT count(*) FROM information_model_members x JOIN documents d ON d.document_id = x.document_id
        WHERE x.model_id = im.id AND container_visible(d.document_id, d.team_id, m.role, m.user_id)) AS member_count,
       count(*) OVER () AS total
FROM information_models im
JOIN memberships m ON m.project_id = im.project_id AND m.user_id = $1
LEFT JOIN teams t ON t.id = im.team_id
WHERE im.project_id = $2 AND ($3::text IS NULL OR im.id = $3)
ORDER BY im.name COLLATE "C", im.id COLLATE "C"
LIMIT $4 OFFSET $5
"""
#: A model's containers the member sees, each with its latest revision and version the member sees (step c).
MEMBERS = """
SELECT d.document_id, d.information_id, d.title, d.container_type, coalesce(d.path, '/') AS path, x.added_at,
       x.added_by, r.number AS revision_number, r.code AS revision_code, r.state AS revision_state, v.version_index,
       v.file_name, v.size_in_bytes, v.sha256
FROM information_model_members x
JOIN information_models im ON im.id = x.model_id
JOIN documents d ON d.document_id = x.document_id
JOIN memberships m ON m.project_id = im.project_id AND m.user_id = $1
LEFT JOIN LATERAL (
    SELECT y.version_index, y.file_name, y.size_in_bytes, y.sha256 FROM document_versions y
    WHERE y.document_id = d.document_id AND version_visible(y.revision_id, d.team_id, m.role, m.user_id)
    ORDER BY y.version_index DESC LIMIT 1
) v ON true
LEFT JOIN LATERAL (
    SELECT z.number, z.code, z.state FROM document_revisions z
    WHERE z.document_id = d.document_id AND (z.state <> 'wip' OR container_insider(d.team_id, m.role, m.user_id))
    ORDER BY z.number DESC LIMIT 1
) r ON true
WHERE x.model_id = $2 AND container_visible(d.document_id, d.team_id, m.role, m.user_id)
ORDER BY coalesce(d.path, '/') COLLATE "C", d.information_id COLLATE "C", d.title COLLATE "C", d.document_id
"""
MODEL_LOCK = "SELECT id FROM information_models WHERE id = $1 AND project_id = $2 FOR UPDATE"
MODEL_INSERT = """
INSERT INTO information_models (id, project_id, name, description, team_id, created_at, created_by, updated_at,
                                updated_by)
SELECT $1, p.project_id, $3, $4, $5, $6, $7, $6, $7 FROM projects p WHERE p.project_id = $2
RETURNING id
"""
MODEL_UPDATE = """
UPDATE information_models SET name = $2, description = $3, team_id = $4, updated_at = $5, updated_by = $6
WHERE id = $1
"""
MODEL_TOUCH = "UPDATE information_models SET updated_at = $2, updated_by = $3 WHERE id = $1"
MODEL_DELETE = "DELETE FROM information_models WHERE id = $1"
NAME_TAKEN = "SELECT 1 FROM information_models WHERE project_id = $1 AND name = $2 AND id <> $3"
MEMBER_ADD = """
INSERT INTO information_model_members (model_id, document_id, added_at, added_by) VALUES ($1, $2, $3, $4)
ON CONFLICT (model_id, document_id) DO NOTHING
RETURNING document_id
"""
MEMBER_REMOVE = "DELETE FROM information_model_members WHERE model_id = $1 AND document_id = $2 RETURNING document_id"
#: Whether a container of the project is one the member sees, to be added.
CONTAINER_SEEN = """
SELECT d.document_id FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
WHERE d.project_id = $2 AND d.document_id = $3 AND container_visible(d.document_id, d.team_id, m.role, m.user_id)
"""
JOURNAL_ADD = """
INSERT INTO information_model_journal (id, model_id, seq, at, username, action, document_id)
SELECT $1, $2, coalesce(max(j.seq), 0) + 1, $3, $4, $5, $6 FROM information_model_journal j WHERE j.model_id = $2
"""
#: The journal; a row about a container the member does not see is left out (step c).
JOURNAL = """
SELECT j.at, j.username, j.action, j.document_id
FROM information_models im
JOIN memberships m ON m.project_id = im.project_id AND m.user_id = $1
JOIN information_model_journal j ON j.model_id = im.id
LEFT JOIN documents d ON d.document_id = j.document_id
WHERE im.project_id = $2 AND im.id = $3
  AND (j.document_id IS NULL OR d.document_id IS NULL OR container_visible(d.document_id, d.team_id, m.role, m.user_id))
ORDER BY j.seq
LIMIT $4 OFFSET $5
"""


class ModelPOST(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=NAME, pattern=r"^[^\x00-\x1f\x7f]+$")
    description: str | None = Field(None, max_length=DESCRIPTION)
    team_id: str | None = Field(None, max_length=64)


class ModelPATCH(BaseModel):
    """What to change; what is left out stays. ``null`` clears the description or the team."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=1, max_length=NAME, pattern=r"^[^\x00-\x1f\x7f]+$")
    description: str | None = Field(None, max_length=DESCRIPTION)
    team_id: str | None = Field(None, max_length=64)


def _actions(role: Role, insider: bool) -> list[str]:
    """What the caller may do with the model: its team or any editor when it has none, and the managers."""
    found = ["update", "add", "remove"] if at_least(role, Role.EDITOR) and insider else []
    return found + (["delete"] if role is Role.MANAGER else [])


def _model(row: dict[str, Any], role: Role) -> dict[str, Any]:
    return {
        "model_id": row["model_id"],
        "name": row["name"],
        "description": row["description"] or "",
        "team": {"team_id": row["team_id"], "name": row["team_name"]} if row["team_id"] else None,
        "member_count": int(row["member_count"]),
        "created_at": row["created_at"],
        "created_by": row["created_by"],
        "updated_at": row["updated_at"],
        "updated_by": row["updated_by"],
        "actions": _actions(role, bool(row["insider"])),
    }


def _member(row: dict[str, Any]) -> dict[str, Any]:
    revision = None
    if row["revision_number"] is not None:
        revision = {"number": row["revision_number"], "code": row["revision_code"], "state": row["revision_state"]}
    latest = None
    if row["version_index"] is not None:
        latest = {
            "version_index": row["version_index"],
            "files": [{"file_name": row["file_name"], "size_in_bytes": row["size_in_bytes"], "sha256": row["sha256"]}],
        }
    return {
        "document_id": row["document_id"],
        "information_id": row["information_id"],
        "title": row["title"],
        "container_type": row["container_type"],
        "path": row["path"],
        "revision": revision,
        "latest_version": latest,
        "added_at": row["added_at"],
        "added_by": row["added_by"],
    }


def _id(value: str, what: str) -> str:
    if not is_uuid(value):
        raise HTTPException(404, f"{what} not found")
    return normalize_guid(value)


async def _view(database: Postgres | Tx, user_id: str, pid: str, model_id: str, role: Role) -> dict[str, Any]:
    """The model with its members as the caller sees them; 404 when there is none."""
    rows = await database.run(MODELS, user_id, pid, model_id, 1, 0)
    if not rows:
        raise HTTPException(404, "Information model not found")
    members = [_member(row) for row in await database.run(MEMBERS, user_id, model_id)]
    return {**_model(rows[0], role), "members": members}


async def _journal(tx: Tx, model_id: str, username: str, action: str, document_id: str | None = None) -> None:
    await tx.execute(JOURNAL_ADD, new_id(), model_id, now_iso(), username, action, document_id)


def _name_taken() -> ApiError:
    return ApiError(
        409, "Another information model of the project has this name", code=CODE_CONFLICT, details={"field": "name"}
    )


async def _write(database: Postgres, work: Any) -> Any:
    try:
        return await database.write(work)
    except Exception as exc:  # two writes at once with the same name: the unique index decides
        if not any(kind.__name__ == "UniqueViolationError" for kind in type(exc).__mro__):
            raise
        raise _name_taken() from None


async def _guarded(
    database: Postgres,
    principal: Principal,
    pid: str,
    model_id: str,
    role: Role,
    if_match: str | None,
    action: str,
    change: Any,
) -> dict[str, Any]:
    """Run ``change`` on the locked model when the caller may ``action`` it and its ETag is still the caller's: 428
    without If-Match, 412 when it has changed since. Returns the model as the caller sees it afterwards."""
    current = await _view(database, principal.user_id, pid, model_id, role)
    if action not in current["actions"]:
        raise HTTPException(403, "Only the model's team or a manager changes it, with an editor's role")
    if if_match is None:
        raise HTTPException(428, "Send If-Match with the information model's ETag")
    if if_match != _etag(current):
        raise HTTPException(412, "The information model has changed since it was read")

    async def work(tx: Tx) -> None:
        if await tx.one(MODEL_LOCK, model_id, pid) is None:
            raise HTTPException(404, "Information model not found")
        if _etag(await _view(tx, principal.user_id, pid, model_id, role)) != if_match:
            raise HTTPException(412, "The information model has changed since it was read")
        await change(tx)

    await _write(database, work)
    return await _view(database, principal.user_id, pid, model_id, role)


async def _audit(request: Request, audit_log: Any, principal: Principal, event: str, **details: Any) -> None:
    await audit.record(
        audit_log,
        event,
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details=details,
    )


@router.get("/projects/{project_id}/information-models", summary="Information models (extension): list them")
async def models_list(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    users: UsersDep,
    postgres: PostgresDep,
    request: Request,
    response: Response,
    top: Annotated[int, Query(alias="$top", ge=1, le=MAX_PAGE)] = MAX_PAGE,
    skip: Annotated[int, Query(alias="$skip", ge=0, le=10_000_000)] = 0,
    if_none_match: Annotated[str | None, Header(alias="If-None-Match", max_length=100)] = None,
) -> Any:
    """The project's information models by name, for every member, with the number of containers the caller sees in
    each. A fuller page has ``X-Total-Count`` and ``Link: rel="next"``; ``If-None-Match`` answers 304."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    rows = await database.run(MODELS, principal.user_id, pid, None, top, skip)
    items = [_model(row, role) for row in rows]
    total = int(rows[0]["total"]) if rows else 0
    etag = _etag([items, total])
    if if_none_match == etag:
        return Response(status_code=304, headers={"ETag": etag})
    response.headers["ETag"] = etag
    response.headers["X-Total-Count"] = str(total)
    if skip + len(items) < total:
        following = request.url.include_query_params(**{"$skip": str(skip + len(items)), "$top": str(top)})
        response.headers["Link"] = f'<{following}>; rel="next"'
    return items


@router.post(
    "/projects/{project_id}/information-models",
    summary="Information models (extension): make one",
    status_code=201,
)
async def model_post(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    body: ModelPOST,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    response: Response,
) -> dict[str, Any]:
    """An editor or a manager makes a model, empty; its team is the maker's one team or ``team_id``, as a
    container's (F235 a). 409 with ``field: "name"`` when the project has a model of that name."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    if not at_least(role, Role.EDITOR):
        raise HTTPException(403, "Only an editor or a manager makes an information model")
    team_id = await _team(database, pid, principal.user_id, body.team_id, role)
    model_id = new_id()

    async def work(tx: Tx) -> None:
        if await tx.one(NAME_TAKEN, pid, body.name, model_id):
            raise _name_taken()
        made = await tx.one(
            MODEL_INSERT, model_id, pid, body.name, body.description or None, team_id, now_iso(), principal.username
        )
        if made is None:
            raise HTTPException(404, "Project not found")
        await _journal(tx, model_id, principal.username, "created")

    await _write(database, work)
    await _audit(request, audit_log, principal, "information_models.create", project_id=pid, model_id=model_id)
    found = await _view(database, principal.user_id, pid, model_id, role)
    response.headers["Location"] = f"{_base(settings)}/projects/{pid}/information-models/{model_id}"
    response.headers["ETag"] = _etag(found)
    return found


@router.get("/projects/{project_id}/information-models/{model_id}", summary="Information models (extension): one")
async def model_get(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    model_id: ModelId,
    users: UsersDep,
    postgres: PostgresDep,
    response: Response,
) -> dict[str, Any]:
    """The model with the containers in it the caller sees, each with its latest revision and version."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    found = await _view(database, principal.user_id, pid, _id(model_id, "Information model"), role)
    response.headers["ETag"] = _etag(found)
    return found


@router.patch(
    "/projects/{project_id}/information-models/{model_id}", summary="Information models (extension): change one"
)
async def model_patch(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    model_id: ModelId,
    body: ModelPATCH,
    users: UsersDep,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """Its name, description and, by a manager only, its team, under If-Match (428, 412)."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    mid = _id(model_id, "Information model")
    given = body.model_dump(exclude_unset=True)
    if "name" in given and given["name"] is None:
        raise _invalid("an information model keeps a name", "name")
    if "team_id" in given and role is not Role.MANAGER:
        raise HTTPException(403, "Only a manager names an information model's team")
    current = await _view(database, principal.user_id, pid, mid, role)
    name = given.get("name", current["name"])
    description = given.get("description", current["description"]) or None
    team_id = given.get("team_id", (current["team"] or {}).get("team_id"))
    if team_id is not None and team_id != (current["team"] or {}).get("team_id"):
        team_id = await _team(database, pid, principal.user_id, team_id, role)

    async def change(tx: Tx) -> None:
        if await tx.one(NAME_TAKEN, pid, name, mid):
            raise _name_taken()
        await tx.execute(MODEL_UPDATE, mid, name, description, team_id, now_iso(), principal.username)
        await _journal(tx, mid, principal.username, "changed")

    found = await _guarded(database, principal, pid, mid, role, if_match, "update", change)
    await _audit(request, audit_log, principal, "information_models.update", project_id=pid, model_id=mid)
    response.headers["ETag"] = _etag(found)
    return found


@router.delete(
    "/projects/{project_id}/information-models/{model_id}",
    summary="Information models (extension): delete one",
    status_code=204,
)
async def model_delete(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    model_id: ModelId,
    users: UsersDep,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> Response:
    """A manager deletes the model under If-Match, with its journal; its containers stay as they are."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    mid = _id(model_id, "Information model")
    current = await _view(database, principal.user_id, pid, mid, role)
    if "delete" not in current["actions"]:
        raise HTTPException(403, "Only a manager deletes an information model")
    if if_match is None:
        raise HTTPException(428, "Send If-Match with the information model's ETag")

    async def work(tx: Tx) -> None:
        if await tx.one(MODEL_LOCK, mid, pid) is None:
            raise HTTPException(404, "Information model not found")
        if _etag(await _view(tx, principal.user_id, pid, mid, role)) != if_match:
            raise HTTPException(412, "The information model has changed since it was read")
        await tx.execute(MODEL_DELETE, mid)

    await database.write(work)
    await _audit(request, audit_log, principal, "information_models.delete", project_id=pid, model_id=mid)
    return Response(status_code=204)


async def _membership(
    request: Request,
    principal: Principal,
    project_id: str,
    model_id: str,
    document_id: str,
    users: Any,
    postgres: Postgres | None,
    audit_log: Any,
    response: Response,
    if_match: str | None,
    adding: bool,
) -> dict[str, Any]:
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    mid = _id(model_id, "Information model")
    did = _id(document_id, "Container")
    if await database.one(CONTAINER_SEEN, principal.user_id, pid, did) is None:
        raise HTTPException(404, "Container not found")
    changed: list[bool] = []

    async def change(tx: Tx) -> None:
        done = await tx.one(
            MEMBER_ADD if adding else MEMBER_REMOVE,
            *((mid, did, now_iso(), principal.username) if adding else (mid, did)),
        )
        if done is not None:
            changed.append(True)
            await tx.execute(MODEL_TOUCH, mid, now_iso(), principal.username)
            await _journal(tx, mid, principal.username, "added" if adding else "removed", did)

    found = await _guarded(database, principal, pid, mid, role, if_match, "add" if adding else "remove", change)
    if changed:
        event = "information_models.add" if adding else "information_models.remove"
        await _audit(request, audit_log, principal, event, project_id=pid, model_id=mid, document_id=did)
    response.headers["ETag"] = _etag(found)
    return found


@router.put(
    "/projects/{project_id}/information-models/{model_id}/members/{document_id}",
    summary="Information models (extension): put a container in",
)
async def member_put(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    model_id: ModelId,
    document_id: MemberId,
    users: UsersDep,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """A container the caller sees goes into the model, under If-Match; one already there changes nothing and keeps
    the ETag. The answer is the model with its new ETag."""
    return await _membership(
        request, principal, project_id, model_id, document_id, users, postgres, audit_log, response, if_match, True
    )


@router.delete(
    "/projects/{project_id}/information-models/{model_id}/members/{document_id}",
    summary="Information models (extension): take a container out",
)
async def member_delete(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    model_id: ModelId,
    document_id: MemberId,
    users: UsersDep,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """The container leaves the model, under If-Match; the container stays as it is."""
    return await _membership(
        request, principal, project_id, model_id, document_id, users, postgres, audit_log, response, if_match, False
    )


@router.get(
    "/projects/{project_id}/information-models/{model_id}/journal",
    summary="Information models (extension): who changed it and when",
)
async def model_journal(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    model_id: ModelId,
    users: UsersDep,
    postgres: PostgresDep,
    top: Annotated[int, Query(alias="$top", ge=1, le=MAX_PAGE)] = MAX_PAGE,
    skip: Annotated[int, Query(alias="$skip", ge=0, le=10_000_000)] = 0,
) -> list[dict[str, Any]]:
    """The model's journal, the oldest first: ``created``, ``changed``, ``added`` and ``removed`` with the container;
    a row about a container the caller does not see is left out."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    mid = _id(model_id, "Information model")
    await _view(database, principal.user_id, pid, mid, role)
    return await database.run(JOURNAL, principal.user_id, pid, mid, top, skip)
