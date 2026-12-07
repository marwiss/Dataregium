# This file was generated with the assistance of an AI coding tool.
"""Organisations and their requirements: an extension of the Documents API (ADR 0035, F243, F244; step 10 d3; K15).

The server's administrator keeps the organisations, their assets and members, and links projects to them
(``opencde.organisations``). Here a member reads its organisations, and an organisation's managers keep its OIR and
its assets' AIR, which reach the containers of its projects as a project's own requirements do. Under
``/documents/1.0``:

* ``GET organisations``, ``GET organisations/{organisation_id}``: the caller's organisations, with its role and the
  assets; 404 for one the caller is no member of.
* ``GET``/``POST organisations/{organisation_id}/information-requirements`` and ``GET``/``PATCH``/``DELETE …/{r}``:
  the organisation's OIR and AIR, for its members; a manager writes, under If-Match; ``DELETE`` retires.
* ``PUT``/``GET organisations/{organisation_id}/information-requirements/{r}/ids``: an ``ids`` requirement's own IDS
  file (SA-261), which a manager replaces under If-Match and every member reads.
* ``GET projects/{project_id}/organisation``: the project's organisation and asset, for every member of the project.

An organisation's managers see its requirements, never its projects' content (B-85). The checks are the IFC schema,
STEP, the gherkin rules, an IDS file of the requirement's own and the geodata module's (F245 a). They need
PostgreSQL (F232 a).
"""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, HTTPException, Path, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from opencde import audit, organisations
from opencde.auth.dependencies import DocumentsPrincipal
from opencde.bcf.binary import filename_from_content_disposition
from opencde.deps import AuditLogDep, PostgresDep, SettingsDep, StorageDep, UsersDep, client_ip
from opencde.documents.routes_containers import MAX_PAGE, ProjectId, _base, _database, _etag, _role
from opencde.documents.routes_requirements import (
    CODE,
    DESCRIPTION,
    RETIRE,
    TEXT,
    TITLE,
    CheckGiven,
    requirement_view,
)
from opencde.errors import CODE_CONFLICT, CODE_VALIDATION, ApiError
from opencde.ids import is_uuid, new_id, normalize_guid
from opencde.ifcgraph.service import IfcGraphDep
from opencde.postgres.database import Postgres, Tx
from opencde.storage import make_key
from opencde.store.oauth2.tokens import Principal
from opencde.timeutil import now_iso

TAG = "Organisations (extension)"
PATH = "/documents/1.0"
router = APIRouter(prefix=PATH, tags=[TAG])

OrganisationId = Annotated[str, Path(alias="organisation_id", max_length=64)]
RequirementId = Annotated[str, Path(alias="requirement_id", max_length=64)]

#: The caller's organisations, with its role in each (``organisation_members`` is the MEMBER_OF of an organisation).
MINE = """
SELECT o.id AS organisation_id, o.name, o.description, om.role, count(*) OVER () AS total
FROM organisation_members om JOIN organisations o ON o.id = om.organisation_id
WHERE om.user_id = $1 AND ($2::text IS NULL OR o.id = $2)
ORDER BY o.name COLLATE "C", o.id COLLATE "C"
LIMIT $3 OFFSET $4
"""
#: An organisation's OIR and AIR for one of its members, OIR before AIR, by code.
LIST = """
SELECT q.id AS requirement_id, q.level, NULL::text AS team_id, NULL::text AS team_name, q.code, q.title,
       q.description, q.check_kind, q.ids_document_id, q.container_types, q.classifications, q.retired_at,
       q.created_at, q.created_by, q.updated_at, q.updated_by, q.organisation_id, o.name AS organisation_name,
       q.asset_id, a.name AS asset_name, q.check_options, q.ids_file, count(*) OVER () AS total
FROM organisation_members om
JOIN organisations o ON o.id = om.organisation_id
JOIN information_requirements q ON q.organisation_id = o.id AND q.project_id IS NULL
LEFT JOIN assets a ON a.id = q.asset_id
WHERE om.user_id = $1 AND o.id = $2 AND ($3 OR q.retired_at IS NULL) AND ($4::text IS NULL OR q.id = $4)
ORDER BY CASE q.level WHEN 'OIR' THEN 0 ELSE 1 END, q.code COLLATE "C", q.id COLLATE "C"
LIMIT $5 OFFSET $6
"""
LOCK = """
SELECT id FROM information_requirements WHERE id = $1 AND organisation_id = $2 AND project_id IS NULL FOR UPDATE
"""
INSERT = """
INSERT INTO information_requirements (id, organisation_id, level, asset_id, code, title, description, check_kind,
                                      container_types, classifications, created_at, created_by, updated_at,
                                      updated_by, check_options)
SELECT $1, o.id, $3, $4, $5, $6, $7, $8, $9::jsonb, $10::jsonb, $11, $12, $11, $12, $13::jsonb
FROM organisations o WHERE o.id = $2
RETURNING id
"""
UPDATE = """
UPDATE information_requirements SET level = $2, asset_id = $3, code = $4, title = $5, description = $6,
    check_kind = $7, container_types = $8::jsonb, classifications = $9::jsonb, updated_at = $10, updated_by = $11,
    check_options = $12::jsonb, ids_file = CASE WHEN $7 = 'ids' THEN ids_file END
WHERE id = $1
"""
CODE_TAKEN = """
SELECT 1 FROM information_requirements WHERE organisation_id = $1 AND project_id IS NULL AND code = $2 AND id <> $3
"""
ASSET_OF = "SELECT 1 FROM assets WHERE id = $1 AND organisation_id = $2"
IDS_FILE = "SELECT ids_file FROM information_requirements WHERE id = $1 AND organisation_id = $2 AND project_id IS NULL"
SET_IDS_FILE = (
    "UPDATE information_requirements SET ids_file = $2::jsonb, updated_at = $3, updated_by = $4 WHERE id = $1"
)
#: The projects an OIR reaches (every project of the organisation) or an AIR (those of its asset), to check again.
REACHED = """
SELECT p.project_id FROM information_requirements q
JOIN projects p ON p.organisation_id = q.organisation_id AND (q.level = 'OIR' OR p.asset_id = q.asset_id)
WHERE q.id = $1 AND q.project_id IS NULL
ORDER BY p.project_id
LIMIT 500
"""
#: The largest IDS file a requirement holds, and what the file must name to be taken for one.
MAX_IDS_BYTES = 10 * 1024 * 1024
IDS_NAMESPACE = b"http://standards.buildingsmart.org/IDS"


Kinds = list[Annotated[str, Field(min_length=1, max_length=40)]]
Classes = list[Annotated[str, Field(min_length=1, max_length=60)]]


class RequirementPOST(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: Literal["OIR", "AIR"]
    asset_id: str | None = Field(None, max_length=64, description="For an AIR: one of the organisation's assets.")
    code: str = Field(min_length=1, max_length=CODE, pattern=TEXT)
    title: str = Field(min_length=1, max_length=TITLE, pattern=TEXT)
    description: str | None = Field(None, max_length=DESCRIPTION)
    check: CheckGiven
    container_types: Kinds = Field(default_factory=list, max_length=50)
    classifications: Classes = Field(default_factory=list, max_length=200)


class RequirementPATCH(BaseModel):
    """What to change; what is left out stays. ``null`` clears the description or the asset."""

    model_config = ConfigDict(extra="forbid")

    level: Literal["OIR", "AIR"] | None = None
    asset_id: str | None = Field(None, max_length=64)
    code: str | None = Field(None, min_length=1, max_length=CODE, pattern=TEXT)
    title: str | None = Field(None, min_length=1, max_length=TITLE, pattern=TEXT)
    description: str | None = Field(None, max_length=DESCRIPTION)
    check: CheckGiven | None = None
    container_types: Kinds | None = Field(None, max_length=50)
    classifications: Classes | None = Field(None, max_length=200)


def _id(value: str, what: str) -> str:
    if not is_uuid(value):
        raise HTTPException(404, f"{what} not found")
    return normalize_guid(value)


def _invalid(message: str, field: str) -> ApiError:
    return ApiError(400, message, code=CODE_VALIDATION, details={"field": field})


def _code_taken() -> ApiError:
    return ApiError(
        409, "Another requirement of the organisation has this code", code=CODE_CONFLICT, details={"field": "code"}
    )


async def _audit(request: Request, audit_log: Any, principal: Principal, event: str, **details: Any) -> None:
    await audit.record(
        audit_log, event, actor=principal.user_id, client_id=principal.client_id, ip=client_ip(request), details=details
    )


async def _organisation(database: Postgres | Tx, user_id: str, organisation_id: str) -> dict[str, Any]:
    """The organisation as its member sees it; 404 for anyone else."""
    rows = await database.run(MINE, user_id, _id(organisation_id, "Organisation"), 1, 0)
    if not rows:
        raise HTTPException(404, "Organisation not found")
    return _shown(rows[0], await database.run(organisations.ASSETS, rows[0]["organisation_id"]))


def _shown(row: dict[str, Any], assets: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "organisation_id": row["organisation_id"],
        "name": row["name"],
        "description": row["description"] or "",
        "role": row["role"],
        "assets": [
            {"asset_id": a["asset_id"], "name": a["name"], "description": a["description"] or ""} for a in assets
        ],
        "actions": ["requirements"] if row["role"] == "manager" else [],
    }


@router.get("/organisations", summary="Organisations (extension): the caller's")
async def organisations_list(
    principal: DocumentsPrincipal,
    postgres: PostgresDep,
    request: Request,
    response: Response,
    top: Annotated[int, Query(alias="$top", ge=1, le=MAX_PAGE)] = MAX_PAGE,
    skip: Annotated[int, Query(alias="$skip", ge=0, le=10_000_000)] = 0,
    if_none_match: Annotated[str | None, Header(alias="If-None-Match", max_length=100)] = None,
) -> Any:
    """The organisations the caller is a member of, by name, with its role and their assets; ``actions`` is
    ``["requirements"]`` where it is a manager."""
    database = _database(postgres)
    rows = await database.run(MINE, principal.user_id, None, top, skip)
    items = [_shown(row, await database.run(organisations.ASSETS, row["organisation_id"])) for row in rows]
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


@router.get("/organisations/{organisation_id}", summary="Organisations (extension): one")
async def organisation_get(
    principal: DocumentsPrincipal, organisation_id: OrganisationId, postgres: PostgresDep, response: Response
) -> dict[str, Any]:
    found = await _organisation(_database(postgres), principal.user_id, organisation_id)
    response.headers["ETag"] = _etag(found)
    return found


async def _rows(
    database: Postgres | Tx,
    user_id: str,
    oid: str,
    manager: bool,
    *,
    retired: bool,
    one: str | None,
    top: int,
    skip: int,
) -> tuple[list[dict[str, Any]], int]:
    rows = await database.run(LIST, user_id, oid, retired, one, top, skip)
    return [requirement_view(row, manager, set(), PATH) for row in rows], int(rows[0]["total"]) if rows else 0


async def _view(database: Postgres | Tx, user_id: str, oid: str, rid: str, manager: bool) -> dict[str, Any]:
    found, _ = await _rows(database, user_id, oid, manager, retired=True, one=rid, top=1, skip=0)
    if not found:
        raise HTTPException(404, "Information requirement not found")
    return found[0]


async def _owner(database: Postgres, oid: str, level: str, asset_id: str | None, kind: str) -> str | None:
    """400 naming the field for an owner or a check an organisation's requirement cannot have; the asset's id."""
    if level == "OIR":
        if asset_id is not None:
            raise _invalid("an OIR is the organisation's and names no asset", "asset_id")
        return None
    aid = normalize_guid(asset_id) if asset_id and is_uuid(asset_id) else None
    if aid is None or await database.one(ASSET_OF, aid, oid) is None:
        raise _invalid("an AIR names one of the organisation's assets with asset_id", "asset_id")
    return aid


async def _write(database: Postgres, work: Any) -> Any:
    try:
        return await database.write(work)
    except Exception as exc:  # two writes at once with the same code: the unique index decides
        if not any(kind.__name__ == "UniqueViolationError" for kind in type(exc).__mro__):
            raise
        raise _code_taken() from None


@router.get(
    "/organisations/{organisation_id}/information-requirements",
    summary="Organisations (extension): its requirements",
)
async def requirements_list(
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    postgres: PostgresDep,
    request: Request,
    response: Response,
    retired: bool = False,
    top: Annotated[int, Query(alias="$top", ge=1, le=MAX_PAGE)] = MAX_PAGE,
    skip: Annotated[int, Query(alias="$skip", ge=0, le=10_000_000)] = 0,
    if_none_match: Annotated[str | None, Header(alias="If-None-Match", max_length=100)] = None,
) -> Any:
    """The organisation's OIR and AIR, OIR first, by code, for its members; ``?retired=true`` with the retired."""
    database = _database(postgres)
    organisation = await _organisation(database, principal.user_id, organisation_id)
    oid, manager = organisation["organisation_id"], organisation["role"] == "manager"
    items, total = await _rows(database, principal.user_id, oid, manager, retired=retired, one=None, top=top, skip=skip)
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
    "/organisations/{organisation_id}/information-requirements",
    summary="Organisations (extension): make a requirement",
    status_code=201,
)
async def requirement_post(
    request: Request,
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    body: RequirementPOST,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    response: Response,
) -> dict[str, Any]:
    """A manager of the organisation makes an OIR, or an AIR of one of its assets. 400 with ``field`` for an owner
    or a check that does not hold; 409 with ``field: "code"`` when the organisation has one with that code."""
    database = _database(postgres)
    organisation = await _organisation(database, principal.user_id, organisation_id)
    if organisation["role"] != "manager":
        raise HTTPException(403, "Only a manager of the organisation sets its requirements")
    oid = organisation["organisation_id"]
    if body.check.ids_document_id is not None:
        raise _invalid("an OIR or an AIR holds its own IDS file and names no container", "check")
    aid = await _owner(database, oid, body.level, body.asset_id, body.check.kind)
    options = body.check.options(settings)
    rid = new_id()

    async def work(tx: Tx) -> None:
        if await tx.one(CODE_TAKEN, oid, body.code, rid):
            raise _code_taken()
        made = await tx.one(
            INSERT,
            rid,
            oid,
            body.level,
            aid,
            body.code,
            body.title,
            body.description or None,
            body.check.kind,
            sorted(set(body.container_types)),
            sorted(set(body.classifications)),
            now_iso(),
            principal.username,
            options,
        )
        if made is None:
            raise HTTPException(404, "Organisation not found")

    await _write(database, work)
    await _audit(
        request, audit_log, principal, "organisation_requirements.create", organisation_id=oid, requirement_id=rid
    )
    found = await _view(database, principal.user_id, oid, rid, True)
    base = _base(settings)
    response.headers["Location"] = f"{base}/organisations/{oid}/information-requirements/{rid}"
    response.headers["ETag"] = _etag(found)
    return found


@router.get(
    "/organisations/{organisation_id}/information-requirements/{requirement_id}",
    summary="Organisations (extension): one requirement",
)
async def requirement_get(
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    requirement_id: RequirementId,
    postgres: PostgresDep,
    response: Response,
) -> dict[str, Any]:
    database = _database(postgres)
    organisation = await _organisation(database, principal.user_id, organisation_id)
    manager = organisation["role"] == "manager"
    found = await _view(
        database, principal.user_id, organisation["organisation_id"], _id(requirement_id, "Requirement"), manager
    )
    response.headers["ETag"] = _etag(found)
    return found


async def _guarded(
    database: Postgres, principal: Principal, organisation_id: str, requirement_id: str, if_match: str | None
) -> tuple[str, str, dict[str, Any]]:
    """The organisation's and the requirement's ids and the requirement, when the caller manages it and its ETag is
    still the caller's: 403, 409 for a retired one, 428, 412."""
    organisation = await _organisation(database, principal.user_id, organisation_id)
    oid, rid = organisation["organisation_id"], _id(requirement_id, "Requirement")
    current = await _view(database, principal.user_id, oid, rid, organisation["role"] == "manager")
    if organisation["role"] != "manager":
        raise HTTPException(403, "Only a manager of the organisation changes its requirements")
    if current["retired"]:
        raise ApiError(409, "The information requirement is retired", code=CODE_CONFLICT)
    if if_match is None:
        raise HTTPException(428, "Send If-Match with the information requirement's ETag")
    if if_match != _etag(current):
        raise HTTPException(412, "The information requirement has changed since it was read")
    return oid, rid, current


async def _locked(tx: Tx, principal: Principal, oid: str, rid: str, if_match: str) -> None:
    if await tx.one(LOCK, rid, oid) is None:
        raise HTTPException(404, "Information requirement not found")
    if _etag(await _view(tx, principal.user_id, oid, rid, True)) != if_match:
        raise HTTPException(412, "The information requirement has changed since it was read")


@router.patch(
    "/organisations/{organisation_id}/information-requirements/{requirement_id}",
    summary="Organisations (extension): change a requirement",
)
async def requirement_patch(
    request: Request,
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    requirement_id: RequirementId,
    body: RequirementPATCH,
    postgres: PostgresDep,
    settings: SettingsDep,
    storage: StorageDep,
    audit_log: AuditLogDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """A manager of the organisation changes a requirement under If-Match; revisions in wip follow it, frozen ones
    keep theirs. A check that is no longer ``ids`` lets the requirement's IDS file go."""
    database = _database(postgres)
    given = body.model_dump(exclude_unset=True)
    for kept in ("level", "code", "title", "check", "container_types", "classifications"):
        if kept in given and given[kept] is None:
            raise _invalid(f"an information requirement keeps its {kept}", kept)
    oid, rid, current = await _guarded(database, principal, organisation_id, requirement_id, if_match)
    level = given.get("level", current["level"])
    kind = body.check.kind if body.check is not None else current["check"]["kind"]
    asset = given["asset_id"] if "asset_id" in given else (current["asset"] or {}).get("asset_id")
    if "level" in given and level == "OIR" and "asset_id" not in given:
        asset = None
    if body.check is not None and body.check.ids_document_id is not None:
        raise _invalid("an OIR or an AIR holds its own IDS file and names no container", "check")
    aid = await _owner(database, oid, level, asset, kind)
    if body.check is not None:
        options = body.check.options(settings)
    else:
        options = {k: v for k, v in current["check"].items() if k not in ("kind", "ids_document_id", "ids_file")}
        options = options or None
    wanted = {
        "code": given.get("code", current["code"]),
        "title": given.get("title", current["title"]),
        "description": given.get("description", current["description"]) or None,
        "container_types": sorted(set(given.get("container_types", current["container_types"]))),
        "classifications": sorted(set(given.get("classifications", current["classifications"]))),
    }

    async def work(tx: Tx) -> str | None:
        await _locked(tx, principal, oid, rid, if_match or "")
        if await tx.one(CODE_TAKEN, oid, wanted["code"], rid):
            raise _code_taken()
        held = await tx.one(IDS_FILE, rid, oid)
        await tx.execute(
            UPDATE,
            rid,
            level,
            aid,
            wanted["code"],
            wanted["title"],
            wanted["description"],
            kind,
            wanted["container_types"],
            wanted["classifications"],
            now_iso(),
            principal.username,
            options,
        )
        return _key_of(held) if kind != "ids" else None

    gone = await _write(database, work)
    if gone:
        storage.delete(gone)
    await _audit(
        request, audit_log, principal, "organisation_requirements.update", organisation_id=oid, requirement_id=rid
    )
    found = await _view(database, principal.user_id, oid, rid, True)
    response.headers["ETag"] = _etag(found)
    return found


@router.delete(
    "/organisations/{organisation_id}/information-requirements/{requirement_id}",
    summary="Organisations (extension): retire a requirement",
    status_code=204,
)
async def requirement_delete(
    request: Request,
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    requirement_id: RequirementId,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> Response:
    """A manager of the organisation retires a requirement under If-Match: revisions in wip no longer have it,
    frozen ones keep their copy, and its code stays taken."""
    database = _database(postgres)
    oid, rid, _ = await _guarded(database, principal, organisation_id, requirement_id, if_match)

    async def work(tx: Tx) -> None:
        await _locked(tx, principal, oid, rid, if_match or "")
        await tx.execute(RETIRE, rid, now_iso(), principal.username)

    await _write(database, work)
    await _audit(
        request, audit_log, principal, "organisation_requirements.retire", organisation_id=oid, requirement_id=rid
    )
    return Response(status_code=204)


def _held(row: dict[str, Any] | None) -> dict[str, Any] | None:
    """A requirement's IDS file as it is kept, None without one."""
    held = (row or {}).get("ids_file")
    if isinstance(held, str):
        held = json.loads(held)
    return held if isinstance(held, dict) and held.get("storage_key") else None


def _key_of(row: dict[str, Any] | None) -> str | None:
    held = _held(row)
    return str(held["storage_key"]) if held else None


async def _ids_body(request: Request) -> bytes:
    """The IDS file in the request's body: 413 past :data:`MAX_IDS_BYTES`, 400 for what names no IDS."""
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) > MAX_IDS_BYTES:
            raise HTTPException(413, f"An IDS file holds at most {MAX_IDS_BYTES} bytes")
    if not received:
        raise _invalid("send the IDS file as the request's body", "body")
    if IDS_NAMESPACE not in received[:65536]:
        raise _invalid("the body is no IDS file: it names no http://standards.buildingsmart.org/IDS", "body")
    return bytes(received)


@router.put(
    "/organisations/{organisation_id}/information-requirements/{requirement_id}/ids",
    summary="Organisations (extension): put a requirement's IDS file",
)
async def requirement_ids_put(
    request: Request,
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    requirement_id: RequirementId,
    postgres: PostgresDep,
    storage: StorageDep,
    ifcgraph: IfcGraphDep,
    audit_log: AuditLogDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """A manager of the organisation gives an ``ids`` requirement its IDS file, or replaces it, under If-Match with
    the requirement's ETag: the body is the file (``application/xml``, at most 10 MiB), named in ``Content-Disposition``.
    The IFC files of the projects it reaches are checked again, and the revisions in wip are judged against the new
    file once they are; frozen ones keep their result. 400 for a requirement whose check is not ``ids`` and for a
    body that is no IDS file."""
    database = _database(postgres)
    oid, rid, current = await _guarded(database, principal, organisation_id, requirement_id, if_match)
    if current["check"]["kind"] != "ids":
        raise _invalid("only an ids requirement holds an IDS file", "check")
    data = await _ids_body(request)
    named = filename_from_content_disposition(request.headers.get("content-disposition"))
    name = (named or "")[:200] or f"{current['code']}.ids"
    key = make_key("requirements", new_id(), "ids")
    storage.write_bytes(key, data)
    held = {
        "name": name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "uploaded_at": now_iso(),
        "storage_key": key,
    }

    async def work(tx: Tx) -> str | None:
        await _locked(tx, principal, oid, rid, if_match or "")
        before = await tx.one(IDS_FILE, rid, oid)
        await tx.execute(SET_IDS_FILE, rid, held, held["uploaded_at"], principal.username)
        return _key_of(before)

    try:
        gone = await _write(database, work)
    except BaseException:
        storage.delete(key)
        raise
    if gone:
        storage.delete(gone)
    if ifcgraph is not None:
        for row in await database.run(REACHED, rid):
            await ifcgraph.recheck_after_ids(row["project_id"])
    await _audit(
        request,
        audit_log,
        principal,
        "organisation_requirements.ids_file",
        organisation_id=oid,
        requirement_id=rid,
        sha256=held["sha256"],
    )
    found = await _view(database, principal.user_id, oid, rid, True)
    response.headers["ETag"] = _etag(found)
    return found


@router.get(
    "/organisations/{organisation_id}/information-requirements/{requirement_id}/ids",
    summary="Organisations (extension): a requirement's IDS file",
    response_class=FileResponse,
)
async def requirement_ids_get(
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    requirement_id: RequirementId,
    postgres: PostgresDep,
    storage: StorageDep,
    request: Request,
) -> Response:
    """The requirement's IDS file, for every member of the organisation; 404 before one is uploaded."""
    database = _database(postgres)
    organisation = await _organisation(database, principal.user_id, organisation_id)
    oid, rid = organisation["organisation_id"], _id(requirement_id, "Requirement")
    held = _held(await database.one(IDS_FILE, rid, oid))
    if held is None:
        raise HTTPException(404, "The information requirement has no IDS file")
    key = str(held["storage_key"])
    etag = f'"{held["sha256"]}"'
    headers = {"ETag": etag, "Cache-Control": "private, no-cache", "X-Content-Type-Options": "nosniff"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return FileResponse(storage.path(key), media_type="application/xml", filename=str(held["name"]), headers=headers)


@router.get("/projects/{project_id}/organisation", summary="Organisations (extension): a project's")
async def project_organisation(
    principal: DocumentsPrincipal, project_id: ProjectId, users: UsersDep, postgres: PostgresDep, response: Response
) -> dict[str, Any]:
    """The organisation the project is for and its asset, ``null`` where there is none, for every member."""
    database = _database(postgres)
    pid, _ = await _role(users, principal, project_id)
    found = await organisations.of_project(database, pid)
    response.headers["ETag"] = _etag(found)
    return found
