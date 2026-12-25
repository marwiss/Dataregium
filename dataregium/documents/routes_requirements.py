# This file was generated with the assistance of an AI coding tool.
"""Information requirements: an extension of the Documents API (ADR 0035, F241, F242 c, F244; step 10 d2; K15).

The project's requirements (PIR) and a team's as the appointed party (EIR), each with a check and a scope; the
logic is in ``requirements``. Under ``/documents/1.0/projects/{project_id}``:

* ``GET``/``POST …/information-requirements``: the project's requirements, for every member; a manager makes one.
* ``GET``/``PATCH``/``DELETE …/information-requirements/{requirement_id}``: one; a manager changes it or retires it
  (``DELETE``), under If-Match. A frozen revision keeps its copy.
* ``GET …/containers/{document_id}/requirements``: a revision's requirements with their results, the latest the
  caller sees or ``?revision=n``.
* ``PUT …/containers/{document_id}/requirements/{requirement_id}``: the container's team or a manager adds one or
  takes one out with a reason while the revision is in wip, under the container's If-Match; journalled.

Every member sees the project's requirements; an IDS container the caller may not see is not named (step c). They
need the server's own data in PostgreSQL (F232 a); without it they answer 404.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from dataregium import audit
from dataregium.accounts.roles import Role
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, UsersDep, client_ip
from dataregium.documents import requirements, revisions
from dataregium.documents.routes_containers import (
    MAX_PAGE,
    REASON,
    DocumentId,
    ProjectId,
    _base,
    _database,
    _did,
    _etag,
    _held,
    _invalid,
    _one,
    _role,
)
from dataregium.errors import CODE_CONFLICT, CODE_VALIDATION, ApiError
from dataregium.ids import is_uuid, new_id, normalize_guid
from dataregium.postgres.database import Postgres, Tx
from dataregium.store.oauth2.tokens import Principal
from dataregium.timeutil import now_iso

TAG = "Information requirements (extension)"
router = APIRouter(prefix="/documents/1.0", tags=[TAG])

RequirementId = Annotated[str, Path(alias="requirement_id", max_length=64)]
CODE = 40
TITLE = 200
DESCRIPTION = 4000
TEXT = r"^[^\x00-\x1f\x7f]+$"

#: The requirements that reach the member's project, OIR, AIR, PIR and EIR, each by code: the project's own and those
#: of its organisation and asset (step 10 d3).
LIST = """
SELECT q.id AS requirement_id, q.level, q.team_id, t.name AS team_name, q.code, q.title, q.description, q.check_kind,
       q.ids_document_id, q.container_types, q.classifications, q.retired_at, q.created_at, q.created_by,
       q.updated_at, q.updated_by, q.organisation_id, o.name AS organisation_name, q.asset_id, a.name AS asset_name,
       q.check_options, q.ids_file, count(*) OVER () AS total
FROM projects p
JOIN memberships m ON m.project_id = p.project_id AND m.user_id = $1
JOIN information_requirements q
  ON q.project_id = p.project_id
  OR (q.project_id IS NULL AND q.organisation_id = p.organisation_id AND (q.level = 'OIR' OR q.asset_id = p.asset_id))
LEFT JOIN teams t ON t.id = q.team_id
LEFT JOIN organisations o ON o.id = q.organisation_id
LEFT JOIN assets a ON a.id = q.asset_id
WHERE p.project_id = $2 AND ($3 OR q.retired_at IS NULL) AND ($4::text IS NULL OR q.id = $4)
ORDER BY CASE q.level WHEN 'OIR' THEN 0 WHEN 'AIR' THEN 1 WHEN 'PIR' THEN 2 ELSE 3 END, q.code COLLATE "C",
         q.id COLLATE "C"
LIMIT $5 OFFSET $6
"""
LOCK = "SELECT id FROM information_requirements WHERE id = $1 AND project_id = $2 FOR UPDATE"
INSERT = """
INSERT INTO information_requirements (id, project_id, level, team_id, code, title, description, check_kind,
                                      ids_document_id, container_types, classifications, created_at, created_by,
                                      updated_at, updated_by, check_options)
SELECT $1, p.project_id, $3, $4, $5, $6, $7, $8, $9, $10::jsonb, $11::jsonb, $12, $13, $12, $13, $14::jsonb
FROM projects p WHERE p.project_id = $2
RETURNING id
"""
UPDATE = """
UPDATE information_requirements SET level = $2, team_id = $3, code = $4, title = $5, description = $6,
    check_kind = $7, ids_document_id = $8, container_types = $9::jsonb, classifications = $10::jsonb,
    updated_at = $11, updated_by = $12, check_options = $13::jsonb
WHERE id = $1
"""
RETIRE = "UPDATE information_requirements SET retired_at = $2, updated_at = $2, updated_by = $3 WHERE id = $1"
CODE_TAKEN = "SELECT 1 FROM information_requirements WHERE project_id = $1 AND code = $2 AND id <> $3"
TEAM_OF_PROJECT = "SELECT 1 FROM teams WHERE id = $1 AND project_id = $2"
CONTAINER_OF_PROJECT = "SELECT 1 FROM documents WHERE document_id = $1 AND project_id = $2"
#: A revision of a container by number, when the member sees it (step c: wip only in the team or as a manager).
REVISION_SEEN = """
SELECT y.id AS revision_id, y.number, y.code, y.state FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
JOIN document_revisions y ON y.document_id = d.document_id
WHERE d.project_id = $2 AND d.document_id = $3 AND y.number = $4
  AND (y.state <> 'wip' OR container_insider(d.team_id, m.role, m.user_id))
"""
REVISION_HELD = "SELECT state, changed_at FROM document_revisions WHERE id = $1"
REVISION_TOUCH = "UPDATE document_revisions SET changed_at = $2, changed_by = $3 WHERE id = $1"
CHOICE = "SELECT source, applies, reason FROM revision_requirements WHERE revision_id = $1 AND requirement_id = $2"
CHOICE_SET = """
INSERT INTO revision_requirements (revision_id, requirement_id, source, applies, reason) VALUES ($1, $2, $3, $4, $5)
ON CONFLICT (revision_id, requirement_id) DO UPDATE
SET source = EXCLUDED.source, applies = EXCLUDED.applies, reason = EXCLUDED.reason
"""
CHOICE_CLEAR = "DELETE FROM revision_requirements WHERE revision_id = $1 AND requirement_id = $2"


class CheckGiven(BaseModel):
    """A check: ``kind`` is one of the server's ``check_kinds`` in the capabilities, and the geodata module's take
    options of their own (``crs`` for ``geodata_crs``, ``layers`` for ``geodata_layers``)."""

    model_config = ConfigDict(extra="allow")

    kind: str = Field(min_length=1, max_length=40, pattern=r"^[a-z_]+$")
    ids_document_id: str | None = Field(None, max_length=64, description="For `ids`: an IDS container of the project.")

    def options(self, settings: Any) -> dict[str, Any] | None:
        """The check's options, normalised; 400 with ``field: "check"`` for a check the server does not offer or
        options that do not hold."""
        try:
            return requirements.options_of(settings, self.kind, dict(self.model_extra or {}))
        except ValueError as exc:
            raise ApiError(400, str(exc), code=CODE_VALIDATION, details={"field": "check"}) from None


class RequirementPOST(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: Literal["PIR", "EIR"]
    team_id: str | None = Field(None, max_length=64, description="For an EIR: the appointed team.")
    code: str = Field(min_length=1, max_length=CODE, pattern=TEXT)
    title: str = Field(min_length=1, max_length=TITLE, pattern=TEXT)
    description: str | None = Field(None, max_length=DESCRIPTION)
    check: CheckGiven
    container_types: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(
        default_factory=list, max_length=50
    )
    classifications: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(
        default_factory=list, max_length=200
    )


class RequirementPATCH(BaseModel):
    """What to change; what is left out stays. ``null`` clears the description or the team."""

    model_config = ConfigDict(extra="forbid")

    level: Literal["PIR", "EIR"] | None = None
    team_id: str | None = Field(None, max_length=64)
    code: str | None = Field(None, min_length=1, max_length=CODE, pattern=TEXT)
    title: str | None = Field(None, min_length=1, max_length=TITLE, pattern=TEXT)
    description: str | None = Field(None, max_length=DESCRIPTION)
    check: CheckGiven | None = None
    container_types: list[Annotated[str, Field(min_length=1, max_length=40)]] | None = Field(None, max_length=50)
    classifications: list[Annotated[str, Field(min_length=1, max_length=60)]] | None = Field(None, max_length=200)


class ChoicePUT(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    applies: bool
    reason: str | None = Field(None, max_length=REASON)


def _id(value: str, what: str) -> str:
    if not is_uuid(value):
        raise HTTPException(404, f"{what} not found")
    return normalize_guid(value)


def requirement_view(row: dict[str, Any], manager: bool, seen: set[str], base: str = "") -> dict[str, Any]:
    """A requirement as a member reads it; ``manager`` when the caller keeps it (the project's or the
    organisation's manager). An organisation's own IDS file has its ``url`` under ``base`` where that is given."""
    named = row["ids_document_id"]
    own = bool(row["organisation_id"])
    url = (
        f"{base}/organisations/{row['organisation_id']}/information-requirements/{row['requirement_id']}/ids"
        if own and base
        else None
    )
    check = requirements.check_of(
        row["check_kind"],
        named if named in seen else None,
        row["check_options"],
        row.get("ids_file"),
        own=own,
        file_url=url,
    )
    if row["check_kind"] == "ids" and not own and named not in seen:
        check.pop("ids_document_id")
    retired = row["retired_at"] is not None
    return {
        "requirement_id": row["requirement_id"],
        "level": row["level"],
        "team": {"team_id": row["team_id"], "name": row["team_name"]} if row["team_id"] else None,
        **requirements.owners(row),
        "code": row["code"],
        "title": row["title"],
        "description": row["description"] or "",
        "check": check,
        "file_types": list(requirements.file_types_of(row["check_kind"])),
        "container_types": list(row["container_types"] or []),
        "classifications": list(row["classifications"] or []),
        "retired": retired,
        "retired_at": row["retired_at"],
        "created_at": row["created_at"],
        "created_by": row["created_by"],
        "updated_at": row["updated_at"],
        "updated_by": row["updated_by"],
        "actions": ["update", "retire"] if manager and not retired else [],
    }


async def _rows(
    database: Postgres | Tx, user_id: str, pid: str, role: Role, *, retired: bool, one: str | None, top: int, skip: int
) -> tuple[list[dict[str, Any]], int]:
    rows = await database.run(LIST, user_id, pid, retired, one, top, skip)
    named = [row["ids_document_id"] for row in rows if row["ids_document_id"]]
    seen = await requirements.seen(database, user_id, pid, named)
    # an OIR or an AIR is kept in its organisation, so the project's managers do not change it here
    return [requirement_view(row, role is Role.MANAGER and not row["organisation_id"], seen) for row in rows], int(
        rows[0]["total"]
    ) if rows else 0


async def _view(database: Postgres | Tx, user_id: str, pid: str, requirement_id: str, role: Role) -> dict[str, Any]:
    found, _ = await _rows(database, user_id, pid, role, retired=True, one=requirement_id, top=1, skip=0)
    if not found:
        raise HTTPException(404, "Information requirement not found")
    return found[0]


def _code_taken() -> ApiError:
    return ApiError(
        409,
        "Another information requirement of the project has this code",
        code=CODE_CONFLICT,
        details={"field": "code"},
    )


async def _checked(database: Postgres | Tx, pid: str, wanted: dict[str, Any]) -> None:
    """400 for a requirement whose owner or check does not hold: an EIR names a team of the project and a PIR none,
    and an ``ids`` check names a container of the project while the others name none."""
    if wanted["level"] == "EIR":
        if wanted["team_id"] is None or await database.one(TEAM_OF_PROJECT, wanted["team_id"], pid) is None:
            raise _invalid("an EIR names a team of the project with team_id", "team_id")
    elif wanted["team_id"] is not None:
        raise _invalid("a PIR is the project's and names no team", "team_id")
    named = wanted["ids_document_id"]
    if wanted["check_kind"] == "ids":
        if named is None or not is_uuid(named) or await database.one(CONTAINER_OF_PROJECT, named, pid) is None:
            raise _invalid("an ids check names an IDS container of the project with ids_document_id", "check")
    elif named is not None:
        raise _invalid("only an ids check names an IDS container", "check")


async def _write(database: Postgres, work: Any) -> Any:
    try:
        return await database.write(work)
    except Exception as exc:  # two writes at once with the same code: the unique index decides
        if not any(kind.__name__ == "UniqueViolationError" for kind in type(exc).__mro__):
            raise
        raise _code_taken() from None


async def _audit(request: Request, audit_log: Any, principal: Principal, event: str, **details: Any) -> None:
    await audit.record(
        audit_log, event, actor=principal.user_id, client_id=principal.client_id, ip=client_ip(request), details=details
    )


@router.get(
    "/projects/{project_id}/information-requirements", summary="Information requirements (extension): list them"
)
async def requirements_list(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    users: UsersDep,
    postgres: PostgresDep,
    request: Request,
    response: Response,
    retired: bool = False,
    top: Annotated[int, Query(alias="$top", ge=1, le=MAX_PAGE)] = MAX_PAGE,
    skip: Annotated[int, Query(alias="$skip", ge=0, le=10_000_000)] = 0,
    if_none_match: Annotated[str | None, Header(alias="If-None-Match", max_length=100)] = None,
) -> Any:
    """The project's requirements, PIR before EIR, by code, for every member; ``?retired=true`` with the retired. A
    fuller page has ``X-Total-Count`` and ``Link: rel="next"``; ``If-None-Match`` answers 304."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    items, total = await _rows(database, principal.user_id, pid, role, retired=retired, one=None, top=top, skip=skip)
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
    "/projects/{project_id}/information-requirements",
    summary="Information requirements (extension): make one",
    status_code=201,
)
async def requirement_post(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    body: RequirementPOST,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    response: Response,
) -> dict[str, Any]:
    """A manager makes a requirement: a PIR, or an EIR of a team. 409 with ``field: "code"`` when the project has
    one with that code, retired ones included."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    if role is not Role.MANAGER:
        raise HTTPException(403, "Only a manager of the project sets its information requirements")
    options = body.check.options(settings)
    wanted = {
        "level": body.level,
        "team_id": body.team_id,
        "check_kind": body.check.kind,
        "ids_document_id": normalize_guid(body.check.ids_document_id)
        if body.check.ids_document_id and is_uuid(body.check.ids_document_id)
        else body.check.ids_document_id,
    }
    await _checked(database, pid, wanted)
    rid = new_id()

    async def work(tx: Tx) -> None:
        if await tx.one(CODE_TAKEN, pid, body.code, rid):
            raise _code_taken()
        made = await tx.one(
            INSERT,
            rid,
            pid,
            body.level,
            body.team_id,
            body.code,
            body.title,
            body.description or None,
            body.check.kind,
            wanted["ids_document_id"],
            sorted(set(body.container_types)),
            sorted(set(body.classifications)),
            now_iso(),
            principal.username,
            options,
        )
        if made is None:
            raise HTTPException(404, "Project not found")

    await _write(database, work)
    await _audit(request, audit_log, principal, "information_requirements.create", project_id=pid, requirement_id=rid)
    found = await _view(database, principal.user_id, pid, rid, role)
    response.headers["Location"] = f"{_base(settings)}/projects/{pid}/information-requirements/{rid}"
    response.headers["ETag"] = _etag(found)
    return found


@router.get(
    "/projects/{project_id}/information-requirements/{requirement_id}",
    summary="Information requirements (extension): one",
)
async def requirement_get(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    requirement_id: RequirementId,
    users: UsersDep,
    postgres: PostgresDep,
    response: Response,
) -> dict[str, Any]:
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    found = await _view(database, principal.user_id, pid, _id(requirement_id, "Information requirement"), role)
    response.headers["ETag"] = _etag(found)
    return found


async def _guarded(
    database: Postgres, principal: Principal, pid: str, rid: str, role: Role, if_match: str | None, change: Any
) -> None:
    """Run ``change`` on the locked requirement when the caller is a manager and its ETag is still the caller's: 428
    without If-Match, 412 when it has changed since."""
    current = await _view(database, principal.user_id, pid, rid, role)
    if role is not Role.MANAGER or current["organisation"] is not None:
        raise HTTPException(403, "Only a manager of the project changes its information requirements")
    if current["retired"]:
        raise ApiError(409, "The information requirement is retired", code=CODE_CONFLICT)
    if if_match is None:
        raise HTTPException(428, "Send If-Match with the information requirement's ETag")
    if if_match != _etag(current):
        raise HTTPException(412, "The information requirement has changed since it was read")

    async def work(tx: Tx) -> None:
        if await tx.one(LOCK, rid, pid) is None:
            raise HTTPException(404, "Information requirement not found")
        if _etag(await _view(tx, principal.user_id, pid, rid, role)) != if_match:
            raise HTTPException(412, "The information requirement has changed since it was read")
        await change(tx)

    await _write(database, work)


@router.patch(
    "/projects/{project_id}/information-requirements/{requirement_id}",
    summary="Information requirements (extension): change one",
)
async def requirement_patch(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    requirement_id: RequirementId,
    body: RequirementPATCH,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """A manager changes a requirement under If-Match (428, 412); revisions in wip follow it, frozen ones keep
    theirs. A retired one is 409."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    rid = _id(requirement_id, "Information requirement")
    given = body.model_dump(exclude_unset=True)
    for kept in ("level", "code", "title", "check", "container_types", "classifications"):
        if kept in given and given[kept] is None:
            raise _invalid(f"an information requirement keeps its {kept}", kept)
    current = await _view(database, principal.user_id, pid, rid, role)
    held = next((r for r in await database.run(requirements.REQUIREMENTS, pid) if r["requirement_id"] == rid), None)
    if held is None:
        raise HTTPException(404, "Information requirement not found")
    check = body.check if "check" in given and body.check is not None else None
    named = check.ids_document_id if check else held["ids_document_id"]
    options = check.options(settings) if check else held["check_options"]
    wanted = {
        "level": given.get("level", current["level"]),
        "team_id": given.get("team_id", (current["team"] or {}).get("team_id")),
        "code": given.get("code", current["code"]),
        "title": given.get("title", current["title"]),
        "description": given.get("description", current["description"]) or None,
        "check_kind": check.kind if check else held["check_kind"],
        "ids_document_id": normalize_guid(named) if named and is_uuid(named) else named,
        "container_types": sorted(set(given.get("container_types", current["container_types"]))),
        "classifications": sorted(set(given.get("classifications", current["classifications"]))),
    }
    await _checked(database, pid, wanted)

    async def change(tx: Tx) -> None:
        if await tx.one(CODE_TAKEN, pid, wanted["code"], rid):
            raise _code_taken()
        await tx.execute(
            UPDATE,
            rid,
            wanted["level"],
            wanted["team_id"],
            wanted["code"],
            wanted["title"],
            wanted["description"],
            wanted["check_kind"],
            wanted["ids_document_id"],
            wanted["container_types"],
            wanted["classifications"],
            now_iso(),
            principal.username,
            options,
        )

    await _guarded(database, principal, pid, rid, role, if_match, change)
    await _audit(request, audit_log, principal, "information_requirements.update", project_id=pid, requirement_id=rid)
    found = await _view(database, principal.user_id, pid, rid, role)
    response.headers["ETag"] = _etag(found)
    return found


@router.delete(
    "/projects/{project_id}/information-requirements/{requirement_id}",
    summary="Information requirements (extension): retire one",
    status_code=204,
)
async def requirement_delete(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    requirement_id: RequirementId,
    users: UsersDep,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> Response:
    """A manager retires a requirement under If-Match: revisions in wip no longer have it, frozen revisions keep their
    copy, and its code stays taken."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    rid = _id(requirement_id, "Information requirement")

    async def change(tx: Tx) -> None:
        await tx.execute(RETIRE, rid, now_iso(), principal.username)

    await _guarded(database, principal, pid, rid, role, if_match, change)
    await _audit(request, audit_log, principal, "information_requirements.retire", project_id=pid, requirement_id=rid)
    return Response(status_code=204)


def _subject(container: dict[str, Any], revision: dict[str, Any]) -> dict[str, Any]:
    return {
        "revision_id": revision["revision_id"],
        "revision_state": revision["state"],
        "team_id": (container["team"] or {}).get("team_id"),
        "container_type": container["container_type"],
        "classification": container["classification"],
    }


async def _of_revision(
    database: Postgres, principal: Principal, pid: str, container: dict[str, Any], revision: dict[str, Any] | None
) -> dict[str, Any]:
    if revision is None:
        return {"revision": None, "frozen": False, "frozen_at": None, "requirements": []}
    found = await requirements.for_caller(database, principal.user_id, pid, [_subject(container, revision)])
    assessed, entries = found[revision["revision_id"]]
    return {
        "revision": {"number": revision["number"], "code": revision["code"], "state": revision["state"]},
        "frozen": assessed.frozen_at is not None,
        "frozen_at": assessed.frozen_at,
        "requirements": entries,
    }


@router.get(
    "/projects/{project_id}/containers/{document_id}/requirements",
    summary="Information requirements (extension): a container's",
)
async def container_requirements(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    response: Response,
    revision: Annotated[int | None, Query(ge=1, le=1_000_000)] = None,
) -> dict[str, Any]:
    """The requirements of the latest revision the caller sees, or of ``revision``, each with its result on the
    revision's latest version; frozen once the revision was shared. The ETag is the container's, for ``PUT``."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    container = await _one(database, principal, pid, _did(document_id), role, _base(settings))
    chosen = container["revision"]
    if revision is not None:
        chosen = await database.one(REVISION_SEEN, principal.user_id, pid, container["document_id"], revision)
        if chosen is None:
            raise HTTPException(404, "Revision not found")
    response.headers["ETag"] = _etag(container)
    return await _of_revision(database, principal, pid, container, chosen)


@router.put(
    "/projects/{project_id}/containers/{document_id}/requirements/{requirement_id}",
    summary="Information requirements (extension): add one to a container or take it out",
)
async def container_requirement_put(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    requirement_id: RequirementId,
    body: ChoicePUT,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """The container's team or a manager adds a requirement to the revision in wip (``applies: true``) or takes one
    out with a ``reason`` (F244), under the container's If-Match (428, 412). 409 with ``state`` outside wip. A choice
    that changes nothing keeps the ETag; one that does is journalled and answers with the container's new ETag."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    base = _base(settings)
    container = await _held(database, principal, pid, _did(document_id), role, base, if_match)
    rid = _id(requirement_id, "Information requirement")
    revision = container["revision"]
    if "update" not in container["actions"]:
        raise HTTPException(403, "Only the container's team or a manager chooses its requirements")
    if revision is None or "requirements" not in container["actions"]:
        state = (revision or {}).get("state")
        raise ApiError(
            409, "Requirements are chosen while the revision is in wip", code=CODE_CONFLICT, details={"state": state}
        )
    if not body.applies and not (body.reason or "").strip():
        raise _invalid("give the reason a requirement is taken out", "reason")
    requirement = next(
        (r for r in await database.run(requirements.REQUIREMENTS, pid) if r["requirement_id"] == rid), None
    )
    if requirement is None:
        raise HTTPException(404, "Information requirement not found")
    if requirement["retired_at"] is not None:
        raise ApiError(409, "The information requirement is retired", code=CODE_CONFLICT)
    did = container["document_id"]
    scoped = requirements.in_scope(requirement, _subject(container, revision))
    reason = (body.reason or "").strip() or None
    changed: list[bool] = []

    async def work(tx: Tx) -> None:
        await tx.one(revisions.DOCUMENT_LOCK, did)
        held = await tx.one(REVISION_HELD, revision["revision_id"])
        if held is None or held["state"] != revisions.WIP or held["changed_at"] != revision["changed_at"]:
            raise HTTPException(412, "The container has changed since it was read")
        before = await tx.one(CHOICE, revision["revision_id"], rid)
        if body.applies and scoped:
            after = None
        elif scoped:
            after = {"source": "scope", "applies": False, "reason": reason}
        elif body.applies or before is not None:
            after = {"source": "added", "applies": body.applies, "reason": reason}
        else:
            after = None  # nothing to take out
        if (dict(before) if before else None) == after:
            return
        if after is None:
            await tx.execute(CHOICE_CLEAR, revision["revision_id"], rid)
        else:
            await tx.execute(CHOICE_SET, revision["revision_id"], rid, after["source"], after["applies"], reason)
        await tx.execute(REVISION_TOUCH, revision["revision_id"], now_iso(), principal.username)
        await revisions.journal(
            tx,
            did,
            principal.username,
            "requirement_added" if body.applies else "requirement_removed",
            revision_number=revision["number"],
            reason=reason,
            requirement_id=rid,
        )
        changed.append(True)

    await database.write(work)
    if changed:
        await _audit(
            request,
            audit_log,
            principal,
            "containers.requirement",
            project_id=pid,
            document_id=did,
            requirement_id=rid,
            applies=body.applies,
        )
    found = await _one(database, principal, pid, did, role, base)
    response.headers["ETag"] = _etag(found)
    return await _of_revision(database, principal, pid, found, found["revision"])
