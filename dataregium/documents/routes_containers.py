# This file was generated with the assistance of an AI coding tool.
"""Information containers: an extension of the Documents API (ADR 0035, B-103, B-104, B-107, B-108; step 10 a).

A document is a container; ``document_id`` stays its identity, and the Documents API 1.0 is unchanged. Under
``/documents/1.0/projects/{project_id}``:

* ``GET``/``PUT …/container-template``: the project's template, for every member; a manager sets it from a shipped
  one or whole, guarded by If-Match.
* ``GET …/teams``: the project's teams for every member, by id and name and whether the caller is in each (F289 a),
  so that the one who makes a container or an information model names its team; not their members.
* ``GET …/containers``: the containers a member sees, filtered by path, type, classification and team, a page at a
  time, with an ETag; ``GET …/containers/{document_id}``: one.
* ``PATCH …/containers/{document_id}``: its fields (the information identifier is built from them and the template's
  code lists), title, description, type, classification and path, by an editor or a manager; its team by a manager.

Every read starts at the caller's membership; a project or a container the caller cannot see is 404. They need the
server's own data in PostgreSQL (F232 a); without it they answer 404. The revisions, their states and the team's
visibility of work in progress are later parts (steps b and c), announced when they are built.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Collection
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from dataregium import audit
from dataregium.accounts.roles import Role, may_upload
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, StorageDep, UsersDep, client_ip
from dataregium.documents import containers, delivery, locks, requirements, revisions, trash
from dataregium.documents.containers import Template, TemplateError
from dataregium.documents.routes_api import conflict_is_open, plan_upload
from dataregium.documents.schemas import MAX_MESSAGE, MAX_NAME, UploadFileDetail, UploadFileDetails
from dataregium.errors import CODE_CONFLICT, CODE_UPLOAD_TOO_LARGE, CODE_VALIDATION, ApiError
from dataregium.ids import is_uuid, new_id, normalize_guid
from dataregium.ifcgraph.service import IfcGraphDep
from dataregium.postgres.database import Postgres, Tx
from dataregium.repos.deps import GitDep
from dataregium.store.documents.sessions import STATE_METADATA, UploadSessionsDep
from dataregium.store.documents.versions import DocumentsDep
from dataregium.store.oauth2.tokens import Principal
from dataregium.store.protocols import UserStore
from dataregium.timeutil import later_iso, now_iso

TAG = "Information containers (extension)"
router = APIRouter(prefix="/documents/1.0", tags=[TAG])

ProjectId = Annotated[str, Path(alias="project_id", max_length=64)]
DocumentId = Annotated[str, Path(alias="document_id", max_length=64)]
MAX_PAGE = 1000

TEMPLATE = "SELECT body, etag FROM container_templates WHERE project_id = $1"
TEMPLATE_SET = """
INSERT INTO container_templates (project_id, body, etag, updated_by, updated_at)
VALUES ($1, $2::jsonb, $3, $4, $5)
ON CONFLICT (project_id) DO UPDATE SET body = EXCLUDED.body, etag = EXCLUDED.etag,
    updated_by = EXCLUDED.updated_by, updated_at = EXCLUDED.updated_at
WHERE container_templates.etag = $6 OR $6 IS NULL
RETURNING etag
"""
#: The containers of a project a member sees, each with its latest version and its lock. $3 is a normal path, ``/``
#: for all; $10 is now, $11 to $15 the search (F256 a): text in the title, description or identifier, the state,
#: status and code of the latest revision the member sees, fields the container has, as a JSON object,
#: and $16 the SHA-256 of the latest version the member sees.
CONTAINERS = """
SELECT d.document_id, d.title, d.information_id, d.fields, d.description, d.container_type, d.classification,
       coalesce(d.path, '/') AS path, d.team_id, t.name AS team_name, v.version_index, v.commit, v.file_name,
       v.size_in_bytes, v.sha256, r.id AS revision_id, r.number AS revision_number, r.code AS revision_code,
       r.status AS revision_status, r.state AS revision_state, r.changed_at AS revision_changed_at,
       r.versions AS revision_versions,
       container_insider(d.team_id, m.role, m.user_id) AS insider, handover_state(d.project_id) AS handover_state,
       k.username AS lock_username, k.taken_at AS lock_taken_at, k.expires_at AS lock_expires_at,
       k.note AS lock_note, k.user_id = m.user_id AS lock_mine,
       count(*) OVER () AS total
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
LEFT JOIN teams t ON t.id = d.team_id
LEFT JOIN container_locks k ON k.document_id = d.document_id AND k.expires_at > $10
LEFT JOIN LATERAL (
    SELECT x.version_index, x.commit, x.file_name, x.size_in_bytes, x.sha256 FROM document_versions x
    WHERE x.document_id = d.document_id AND version_visible(x.revision_id, d.team_id, m.role, m.user_id)
    ORDER BY x.version_index DESC LIMIT 1
) v ON true
LEFT JOIN LATERAL (
    SELECT y.id, y.number, y.code, y.status, y.state, y.changed_at,
           (SELECT count(*) FROM document_versions z WHERE z.revision_id = y.id) AS versions
    FROM document_revisions y
    WHERE y.document_id = d.document_id AND (y.state <> 'wip' OR container_insider(d.team_id, m.role, m.user_id))
    ORDER BY y.number DESC LIMIT 1
) r ON true
WHERE d.project_id = $2 AND container_visible(d.document_id, d.team_id, m.role, m.user_id)
  AND ($3 = '/' OR coalesce(d.path, '/') = $3 OR starts_with(coalesce(d.path, '/'), $3 || '/'))
  AND ($4::text IS NULL OR d.container_type = $4)
  AND ($5::text IS NULL OR d.classification = $5)
  AND ($6::text IS NULL OR d.team_id = $6)
  AND ($7::text[] IS NULL OR d.document_id = ANY($7::text[]))
  AND ($11::text IS NULL OR strpos(lower(d.title), $11) > 0 OR strpos(lower(coalesce(d.description, '')), $11) > 0
       OR strpos(lower(coalesce(d.information_id, '')), $11) > 0)
  AND ($12::text IS NULL OR r.state = $12)
  AND ($13::text IS NULL OR r.status = $13)
  AND ($14::text IS NULL OR r.code = $14)
  AND ($15::jsonb IS NULL OR d.fields @> $15::jsonb)
  AND ($16::text IS NULL OR v.sha256 = $16)
ORDER BY coalesce(d.path, '/') COLLATE "C", d.information_id COLLATE "C", d.title COLLATE "C", d.document_id
LIMIT $8 OFFSET $9
"""
#: The container's columns a change writes, locked, so that the If-Match check and the write see the same row.
CONTAINER_LOCK = """
SELECT d.information_id, d.fields, d.title, d.description, d.container_type, d.classification,
       coalesce(d.path, '/') AS path, d.team_id
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
WHERE d.project_id = $2 AND d.document_id = $3
FOR UPDATE OF d
"""
CONTAINER_UPDATE = """
UPDATE documents SET information_id = $3, fields = $4::jsonb, title = $5, description = $6, container_type = $7,
    classification = $8, path = $9, team_id = $10
WHERE project_id = $1 AND document_id = $2
"""
IDENTIFIER_TAKEN = """
SELECT 1 FROM documents WHERE project_id = $1 AND information_id = $2 AND document_id <> $3
"""
TEAM_OF_PROJECT = "SELECT name FROM teams WHERE id = $1 AND project_id = $2"
#: The information models of the member's project a container is in (step 10 d1; every member sees the models).
MODELS_OF_DOCUMENTS = """
SELECT x.document_id, im.id AS model_id, im.name
FROM information_model_members x
JOIN information_models im ON im.id = x.model_id
JOIN memberships m ON m.project_id = im.project_id AND m.user_id = $1
WHERE x.document_id = ANY($2::text[])
ORDER BY im.name COLLATE "C", im.id COLLATE "C"
"""


class TemplatePUT(BaseModel):
    """A shipped template by name, or a whole template; one of them."""

    model_config = ConfigDict(extra="forbid")

    preset: str | None = Field(None, max_length=40, description="A template the server ships, by name.")
    template: Template | None = None

    @model_validator(mode="after")
    def _one(self) -> TemplatePUT:
        if (self.preset is None) == (self.template is None):
            raise ValueError("give either preset or template")
        return self


class _Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fields: dict[str, str] | None = Field(None, max_length=containers.MAX_FIELDS)
    description: str | None = Field(None, max_length=4000)
    container_type: str | None = Field(None, max_length=40)
    classification: str | None = Field(None, max_length=60)
    path: str | None = Field(None, max_length=containers.PATH)
    team_id: str | None = Field(None, max_length=64)


class ContainerPATCH(_Metadata):
    """The fields to change; what is left out stays. ``null`` clears an optional field."""

    title: str | None = Field(None, min_length=1, max_length=containers.TITLE, pattern=r"^[^\x00-\x1f\x7f]+$")


def _database(postgres: Postgres | None) -> Postgres:
    if postgres is None:
        raise HTTPException(404, "Information containers need the server's own data in PostgreSQL")
    return postgres


def _etag(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return '"' + hashlib.sha256(text.encode("utf-8")).hexdigest()[:32] + '"'


def _invalid(message: str, field: str | None = None) -> ApiError:
    """400 with the field that is wrong where it is known (F290 a), so that a client need not read the words."""
    return ApiError(400, message, code=CODE_VALIDATION, details={"field": field} if field else None)


async def _role(users: UserStore, principal: Principal, project_id: str) -> tuple[str, Role]:
    """The project's canonical id and the caller's role in it; 404 for a project the caller is no member of."""
    if not is_uuid(project_id):
        raise HTTPException(404, "Project not found")
    pid = normalize_guid(project_id)
    role = await users.project_role(principal.user_id, pid)
    if role is None:
        raise HTTPException(404, "Project not found")
    return pid, role


async def _template(postgres: Postgres | Tx, project_id: str) -> tuple[Template, str]:
    row = await postgres.one(TEMPLATE, project_id)
    if row is None:
        neutral = containers.preset(containers.DEFAULT)
        return neutral, _etag(neutral.model_dump())
    return Template.model_validate(row["body"]), row["etag"]


def _actions(
    role: Role,
    insider: bool,
    revision: dict[str, Any] | None,
    versions: int,
    lock: dict[str, Any] | None = None,
    trashable: bool = False,
) -> list[str]:
    """What the caller may do with the container now: by role (K8), and only in the container's team or as a
    manager (K14), while nobody else holds its lock (F257 a); the routes ask this list before a change."""
    state = revision["state"] if revision else None
    writer = may_upload(role) and insider
    held = lock is not None and not lock["mine"]
    unlock = ["unlock"] if lock is not None and (lock["mine"] or (writer and role is Role.MANAGER)) else []
    if held:
        return unlock
    found = ["update", "upload"] if writer else []
    if writer and state == revisions.WIP and versions:
        found.append("share")
    if role is Role.MANAGER and state == revisions.SHARED:
        found.append("publish")
    if writer and state in (revisions.SHARED, revisions.PUBLISHED):
        found.append("revise")
    if writer and state == revisions.WIP:
        found.append("requirements")
    if writer:
        found.append("lock")
    if trashable:
        found.append("trash")
    return found + unlock


def _container(
    row: dict[str, Any],
    base: str,
    role: Role,
    summary: dict[str, int] | None = None,
    trashable: Collection[str] = (),
) -> dict[str, Any]:
    revision = None
    if row["revision_id"] is not None:
        revision = {
            "revision_id": row["revision_id"],
            "number": row["revision_number"],
            "code": row["revision_code"],
            "status": row["revision_status"],
            "state": row["revision_state"],
            "changed_at": row["revision_changed_at"],
        }
    latest = None
    if row["version_index"] is not None:
        latest = {
            "version_index": row["version_index"],
            "commit": row["commit"],
            "files": [{"file_name": row["file_name"], "size_in_bytes": row["size_in_bytes"], "sha256": row["sha256"]}],
        }
    lock = None
    if row["lock_username"] is not None:
        lock = {
            "held_by": row["lock_username"],
            "since": row["lock_taken_at"],
            "until": row["lock_expires_at"],
            "note": row["lock_note"],
            "mine": bool(row["lock_mine"]),
        }
    return {
        "document_id": row["document_id"],
        "information_id": row["information_id"],
        "fields": row["fields"] or {},
        "title": row["title"],
        "description": row["description"] or "",
        "container_type": row["container_type"],
        "classification": row["classification"],
        "path": row["path"],
        "team": {"team_id": row["team_id"], "name": row["team_name"]} if row["team_id"] else None,
        "latest_version": latest,
        "revision": revision,
        "actions": _actions(
            role,
            bool(row["insider"]),
            revision,
            int(row["revision_versions"] or 0),
            lock,
            row["document_id"] in trashable,
        ),
        "lock": lock,
        "requirements_summary": summary or requirements.counted([]),
        "handover_state": row["handover_state"],
        "links": {"document_versions": f"{base}/documents/{row['document_id']}/versions"},
    }


async def _summaries(database: Postgres | Tx, user_id: str, pid: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Each listed container's requirements, counted on the latest revision the caller sees (step 10 d2)."""
    found = await requirements.for_caller(database, user_id, pid, rows)
    return {rid: requirements.counted(entries) for rid, (_, entries) in found.items()}


async def _trashable(
    database: Postgres | Tx, user_id: str, pid: str, role: Role, rows: list[dict[str, Any]]
) -> set[str]:
    """Those of the listed containers that the caller may put in the trash now (F312 a): a manager."""
    if role is not Role.MANAGER:
        return set()
    listed = [row["document_id"] for row in rows]
    return set(listed) - set(await trash.kept(database, pid, listed, user_id))


def _base(settings: Any) -> str:
    return f"{settings.public_url.rstrip('/')}/documents/1.0"


def _fields_sought(given: list[str]) -> dict[str, str]:
    """``name:code`` pairs as the fields a container must have; 400 naming ``field`` for any other."""
    sought: dict[str, str] = {}
    for pair in given:
        name, colon, code = pair.partition(":")
        if (
            not colon
            or not re.fullmatch(containers.NAME, name)
            or not re.fullmatch(containers.CODE, code)
            or name in sought
        ):
            raise ApiError(400, "field is name:code, each name once", code=CODE_VALIDATION, details={"field": "field"})
        sought[name] = code
    return sought


async def _rows(
    database: Postgres | Tx,
    user_id: str,
    pid: str,
    *,
    path: str = "/",
    container_type: str | None = None,
    classification: str | None = None,
    team_id: str | None = None,
    did: str | list[str] | None = None,
    top: int = 1,
    skip: int = 0,
    search: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """The containers the member sees, as :data:`CONTAINERS` reads them."""
    given = search or {}
    return await database.run(
        CONTAINERS,
        user_id,
        pid,
        path,
        container_type,
        classification,
        team_id,
        [did] if isinstance(did, str) else did,
        top,
        skip,
        now_iso(),
        given.get("q"),
        given.get("state"),
        given.get("status"),
        given.get("revision"),
        given.get("fields"),
        given.get("sha256"),
    )


@router.get("/projects/{project_id}/container-template", summary="Information containers (extension): the template")
async def template_get(
    principal: DocumentsPrincipal, project_id: ProjectId, users: UsersDep, postgres: PostgresDep, response: Response
) -> dict[str, Any]:
    """The project's template for its containers, for every member; the neutral one until a manager sets one."""
    database = _database(postgres)
    pid, _ = await _role(users, principal, project_id)
    template, etag = await _template(database, pid)
    response.headers["ETag"] = etag
    return {**template.model_dump(), "presets": sorted(containers.PRESETS)}


#: The project's teams as a member sees them (F289 a), from the caller's membership: whether the caller is in each, as
#: a member or as the responsible, and never who else is.
TEAMS_SEEN = """
SELECT t.id AS team_id, t.name,
       (t.responsible_user_id = m.user_id
        OR EXISTS (SELECT 1 FROM team_members tm WHERE tm.team_id = t.id AND tm.user_id = m.user_id)) AS mine
FROM memberships m
JOIN teams t ON t.project_id = m.project_id
WHERE m.user_id = $1 AND m.project_id = $2
ORDER BY lower(t.name), t.id COLLATE "C"
"""


@router.get("/projects/{project_id}/teams", summary="Information containers (extension): the project's teams")
async def teams_get(
    principal: DocumentsPrincipal, project_id: ProjectId, users: UsersDep, postgres: PostgresDep
) -> dict[str, Any]:
    """The project's teams for every member (F289 a): ``team_id``, ``name`` and ``mine``, whether the caller is in
    the team, so that the one who makes a container or an information model names its team. Not the members: a
    manager reads those under ``/manage/1.0``."""
    database = _database(postgres)
    pid, _ = await _role(users, principal, project_id)
    found = [
        {"team_id": row["team_id"], "name": row["name"], "mine": bool(row["mine"])}
        for row in await database.run(TEAMS_SEEN, principal.user_id, pid)
    ]
    return {"items": found, "total": len(found)}


@router.put("/projects/{project_id}/container-template", summary="Information containers (extension): set it")
async def template_put(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    body: TemplatePUT,
    users: UsersDep,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """A manager's: a shipped template by name, or a whole one. 412 when ``If-Match`` names an older template."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    if role is not Role.MANAGER:
        raise HTTPException(403, "Only a manager of the project sets its template")
    try:
        template = containers.preset(body.preset) if body.preset is not None else body.template
    except TemplateError as exc:
        raise _invalid(str(exc), exc.field) from None
    if template is None:  # the model holds one of the two
        raise _invalid("give either preset or template", "preset")
    held = await database.one(TEMPLATE, pid)
    _, current = await _template(database, pid)
    if if_match is not None and if_match != current:
        raise HTTPException(412, "The template has changed since it was read")
    given = template.model_dump()
    etag = _etag(given)
    stored = await database.one(
        TEMPLATE_SET, pid, given, etag, principal.username, now_iso(), held["etag"] if held else None
    )
    if stored is None:
        raise HTTPException(412, "The template has changed since it was read")
    await audit.record(
        audit_log,
        "containers.template.set",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": pid, "template": template.name},
    )
    response.headers["ETag"] = etag
    return {**given, "presets": sorted(containers.PRESETS)}


@router.get("/projects/{project_id}/containers", summary="Information containers (extension): list them")
async def containers_list(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    request: Request,
    response: Response,
    path: Annotated[str | None, Query(max_length=containers.PATH)] = None,
    container_type: Annotated[str | None, Query(max_length=40)] = None,
    classification: Annotated[str | None, Query(max_length=60)] = None,
    team_id: Annotated[str | None, Query(max_length=64)] = None,
    q: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    state: Annotated[Literal["wip", "shared", "published"] | None, Query()] = None,
    status: Annotated[str | None, Query(pattern=containers.CODE)] = None,
    revision: Annotated[str | None, Query(pattern=containers.CODE)] = None,
    field: Annotated[list[str] | None, Query(max_length=containers.MAX_FIELDS)] = None,
    sha256: Annotated[str | None, Query(pattern=r"^[0-9A-Fa-f]{64}$")] = None,
    top: Annotated[int, Query(alias="$top", ge=1, le=MAX_PAGE)] = MAX_PAGE,
    skip: Annotated[int, Query(alias="$skip", ge=0, le=10_000_000)] = 0,
    if_none_match: Annotated[str | None, Header(alias="If-None-Match", max_length=100)] = None,
) -> Any:
    """The containers a member sees under ``path`` (itself and below), by path, identifier and title. The search
    (F256 a) narrows them: ``q`` is text in the title, description or information identifier, any case; ``state``,
    ``status`` and ``revision`` are the latest revision's the member sees; each ``field=name:code`` is a field of the
    identifier; ``sha256`` is the file's of the latest version the member sees. A fuller page has ``X-Total-Count`` and ``Link: rel="next"``; ``If-None-Match`` with the list's ETag
    answers 304."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    try:
        prefix = containers.normal_path(path)
    except TemplateError as exc:
        raise _invalid(str(exc), exc.field) from None
    search = {"q": q.lower() if q else None, "state": state, "status": status, "revision": revision}
    if field:
        search["fields"] = _fields_sought(field)
    if sha256:
        search["sha256"] = sha256.lower()
    rows = await _rows(
        database,
        principal.user_id,
        pid,
        path=prefix,
        container_type=container_type,
        classification=classification,
        team_id=team_id,
        top=top,
        skip=skip,
        search=search,
    )
    base = _base(settings)
    counts = await _summaries(database, principal.user_id, pid, rows)
    trashable = await _trashable(database, principal.user_id, pid, role, rows)
    items = [_container(row, base, role, counts.get(row["revision_id"]), trashable) for row in rows]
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


async def _one(database: Postgres | Tx, principal: Principal, pid: str, document_id: str, role: Role, base: str) -> Any:
    if not is_uuid(document_id):
        raise HTTPException(404, "Container not found")
    did = normalize_guid(document_id)
    found = await _several(database, principal, pid, [did], role, base)
    if did not in found:
        raise HTTPException(404, "Container not found")
    return found[did]


async def _several(
    database: Postgres | Tx, principal: Principal, pid: str, dids: list[str], role: Role, base: str
) -> dict[str, dict[str, Any]]:
    """The containers of ``dids`` that the member sees, by id, each as its own ``GET`` gives it, in as many
    statements for many as for one."""
    rows = await _rows(database, principal.user_id, pid, did=dids, top=len(dids))
    models: dict[str, list[dict[str, Any]]] = {}
    for row in await database.run(MODELS_OF_DOCUMENTS, principal.user_id, dids):
        models.setdefault(row["document_id"], []).append({"model_id": row["model_id"], "name": row["name"]})
    counts = await _summaries(database, principal.user_id, pid, rows)
    trashable = await _trashable(database, principal.user_id, pid, role, rows)
    return {
        row["document_id"]: {
            **_container(row, base, role, counts.get(row["revision_id"]), trashable),
            "information_models": models.get(row["document_id"], []),
        }
        for row in rows
    }


@router.get("/projects/{project_id}/containers/{document_id}", summary="Information containers (extension): one")
async def container_get(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    response: Response,
) -> dict[str, Any]:
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    found = await _one(database, principal, pid, document_id, role, _base(settings))
    response.headers["ETag"] = _etag(found)
    return found


def _checked(template: Template, current: dict[str, Any], body: ContainerPATCH | ContainerPOST) -> dict[str, Any]:
    """The container's columns after the change, the given ones held to the template; a TemplateError names what is
    wrong. What is left out stays as it is, also when the template has changed since it was set."""
    given = body.model_dump(exclude_unset=True)
    if "title" in given and given["title"] is None:
        raise TemplateError("a container keeps a title", "title")
    fields, information_id = current["fields"], current["information_id"]
    if "fields" in given:
        fields = given["fields"] or {}
        information_id = containers.identifier(template, fields) if fields else None
    kind = current["container_type"]
    if "container_type" in given:
        kind = given["container_type"]
        if kind is not None and kind not in template.container_types:
            raise TemplateError(f"the container type takes no value {kind!r}", "container_type")
    classification = current["classification"]
    if "classification" in given:
        classification = containers.classified(template, given["classification"])
    return {
        "fields": fields or None,
        "information_id": information_id,
        "title": given.get("title", current["title"]),
        "description": given.get("description", current["description"]) or None,
        "container_type": kind,
        "classification": classification,
        "path": containers.normal_path(given.get("path", current["path"])),
        "team_id": given.get("team_id", (current["team"] or {}).get("team_id")),
    }


@router.patch("/projects/{project_id}/containers/{document_id}", summary="Information containers (extension): change")
async def container_patch(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    body: ContainerPATCH,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """An editor or a manager changes a container's metadata; moving it is changing ``path``, and only a manager
    names its team. ``If-Match`` with the container's ETag is required: 428 without it, 412 when it is stale. Values
    outside the template are 400 naming the field, an information identifier another container has is 409."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    base = _base(settings)
    current = _unlocked(await _one(database, principal, pid, document_id, role, base))
    if "update" not in current["actions"]:
        raise HTTPException(403, "Only the container's team or a manager changes it, with an editor's role")
    if "team_id" in body.model_fields_set and role is not Role.MANAGER:
        raise HTTPException(403, "Only a manager names a container's team")
    if if_match is None:
        raise HTTPException(428, "Send If-Match with the container's ETag")
    if if_match != _etag(current):
        raise HTTPException(412, "The container has changed since it was read")
    template, _ = await _template(database, pid)
    try:
        wanted = _checked(template, current, body)
    except TemplateError as exc:
        raise _invalid(str(exc), exc.field) from None
    did = current["document_id"]

    def unchanged(row: dict[str, Any]) -> bool:
        """Whether the locked row is still what the caller read: a change in between makes the ETag stale."""
        held = (current["team"] or {}).get("team_id")
        return (row["information_id"], row["fields"] or {}, row["title"], row["description"] or "", row["path"]) == (
            current["information_id"],
            current["fields"],
            current["title"],
            current["description"],
            current["path"],
        ) and (row["container_type"], row["classification"], row["team_id"]) == (
            current["container_type"],
            current["classification"],
            held,
        )

    async def work(tx: Tx) -> None:
        row = await tx.one(CONTAINER_LOCK, principal.user_id, pid, did)
        if row is None:
            raise HTTPException(404, "Container not found")
        if not unchanged(row):
            raise HTTPException(412, "The container has changed since it was read")
        if wanted["team_id"] is not None and await tx.one(TEAM_OF_PROJECT, wanted["team_id"], pid) is None:
            raise _invalid("the project has no such team", "team_id")
        if wanted["information_id"] is not None and await tx.one(IDENTIFIER_TAKEN, pid, wanted["information_id"], did):
            raise ApiError(409, "Another container has this information identifier", code=CODE_CONFLICT)
        await tx.execute(
            CONTAINER_UPDATE,
            pid,
            did,
            wanted["information_id"],
            wanted["fields"],
            wanted["title"],
            wanted["description"],
            wanted["container_type"],
            wanted["classification"],
            wanted["path"],
            wanted["team_id"],
        )

    try:
        await database.write(work)
    except Exception as exc:  # two changes at once to the same identifier: the unique index decides
        if not any(kind.__name__ == "UniqueViolationError" for kind in type(exc).__mro__):
            raise
        raise ApiError(409, "Another container has this information identifier", code=CODE_CONFLICT) from None
    changed = sorted(body.model_fields_set)
    await audit.record(
        audit_log,
        "containers.update",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": pid, "document_id": did, "changed": changed},
    )
    found = await _one(database, principal, pid, did, role, base)
    response.headers["ETag"] = _etag(found)
    return found


# -- step b: creating, uploading, moving and the journal (K6, K7, K10 to K13; F237 b, F238 a) ---------------------

CONTAINER_INSERT = """
INSERT INTO documents (document_id, project_id, title, created_at, latest_index, information_id, fields, description,
                       container_type, classification, path, team_id)
SELECT $1, p.project_id, $3, $4, 0, $5, $6::jsonb, $7, $8, $9, $10, $11 FROM projects p WHERE p.project_id = $2
RETURNING document_id
"""
#: The teams of the project a user is in, as a member or as the responsible.
TEAMS_OF_MEMBER = """
SELECT t.id FROM teams t
WHERE t.project_id = $1
  AND (t.responsible_user_id = $2 OR EXISTS (SELECT 1 FROM team_members tm WHERE tm.team_id = t.id AND tm.user_id = $2))
ORDER BY t.id COLLATE "C"
"""
TEAMS_IN_PROJECT = "SELECT count(*) AS n FROM teams WHERE project_id = $1"
REVISIONS = """
SELECT r.id AS revision_id, r.number, r.code, r.status, r.state, r.created_at, r.created_by, r.changed_at, r.changed_by,
       coalesce(array_agg(v.version_index ORDER BY v.version_index) FILTER (WHERE v.version_index IS NOT NULL),
                '{}'::integer[]) AS version_indexes
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
JOIN document_revisions r ON r.document_id = d.document_id
LEFT JOIN document_versions v ON v.revision_id = r.id
WHERE d.project_id = $2 AND d.document_id = $3
  AND (r.state <> 'wip' OR container_insider(d.team_id, m.role, m.user_id))
GROUP BY r.id
ORDER BY r.number
"""
JOURNAL = """
SELECT j.at, j.username, j.action, j.from_state, j.to_state, j.revision_number, j.code, j.status, j.outcome, j.reason,
       j.version_index, j.commit, j.tag, j.requirement_id
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
JOIN container_journal j ON j.document_id = d.document_id
WHERE d.project_id = $2 AND d.document_id = $3
  AND (container_insider(d.team_id, m.role, m.user_id)
       OR (j.action IN ('transition', 'migrated', 'closed', 'reopened', 'signed', 'decided') AND j.to_state <> 'wip'))
ORDER BY j.seq
LIMIT $4 OFFSET $5
"""
REASON = 2000
FILE_ID = "file"  # the session_file_id of a container's one file


class FileGiven(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    file_name: str = Field(min_length=1, max_length=MAX_NAME, pattern=r"^[^\x00-\x1f\x7f]+$")
    size_in_bytes: int = Field(ge=1)


class ContainerPOST(_Metadata):
    """A new container: its metadata as in a change, a title, and the file of its first version if it has one."""

    title: str = Field(min_length=1, max_length=containers.TITLE, pattern=r"^[^\x00-\x1f\x7f]+$")
    file: FileGiven | None = None
    message: str | None = Field(None, max_length=MAX_MESSAGE)


class VersionPOST(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    file: FileGiven
    base_version_index: int | None = Field(None, ge=1, le=1_000_000_000)
    message: str | None = Field(None, max_length=MAX_MESSAGE)
    resolves_conflict_commit: str | None = Field(None, pattern=r"^[0-9a-f]{40}$")


class TransitionPOST(BaseModel):
    model_config = ConfigDict(extra="forbid")

    to: Literal["wip", "shared", "published"]
    outcome: Literal["approved", "rejected"] = "approved"
    reason: str | None = Field(None, max_length=REASON)
    status: str | None = Field(None, pattern=containers.CODE)


async def _team(database: Postgres, pid: str, user_id: str, given: str | None, role: Role) -> str | None:
    """The new container's team (F235 a): the one named, by a member of it or a manager; else the uploader's one
    team; a project without teams has none. 400 when it cannot be told."""
    if given is not None:
        if await database.one(TEAM_OF_PROJECT, given, pid) is None:
            raise _invalid("the project has no such team", "team_id")
        mine = [row["id"] for row in await database.run(TEAMS_OF_MEMBER, pid, user_id)]
        if role is not Role.MANAGER and given not in mine:
            raise HTTPException(403, "Only a manager gives a container to a team the uploader is not in")
        return given
    if not int((await database.one(TEAMS_IN_PROJECT, pid) or {"n": 0})["n"]):
        return None
    mine = [row["id"] for row in await database.run(TEAMS_OF_MEMBER, pid, user_id)]
    if len(mine) != 1:
        raise _invalid(
            "name the container's team with team_id: you are in " + ("no team" if not mine else "several"), "team_id"
        )
    return mine[0]


async def _upload(
    principal: Principal,
    pid: str,
    container: dict[str, Any],
    file: FileGiven,
    *,
    sessions: UploadSessionsDep,
    storage: StorageDep,
    settings: Any,
    base_version_index: int | None,
    message: str | None,
    resolves: str | None = None,
) -> dict[str, Any]:
    """The Documents API's part instructions for the container's next version, with the user's own token and without
    the browser step (F237 b); the completion makes the version, merging or answering 412 as the API does."""
    if file.size_in_bytes > settings.max_upload_bytes:
        raise ApiError(
            413, f"The file exceeds the maximum of {settings.max_upload_bytes} bytes", code=CODE_UPLOAD_TOO_LARGE
        )
    latest = container["latest_version"]
    if base_version_index is not None and latest is None:
        raise _invalid("base_version_index needs a version to build on", "base_version_index")
    entry = {
        "session_file_id": FILE_ID,
        "file_name": file.file_name,
        "document_id": container["document_id"],
        "existing_title": container["title"],
        "title": container["title"],
        "version_number": str((latest["version_index"] if latest else 0) + 1),
        "size_in_bytes": None,
        "state": "pending",
        "version_index": None,
        "base_version_index": base_version_index,
        "message": message,
        "project_id": pid,
    }
    if resolves is not None:
        entry["resolves_conflict_commit"] = resolves
    session_id, _ = await sessions.create(
        user_id=principal.user_id,
        username=principal.username,
        callback_url="",
        callback_expires_in=settings.documents_session_ttl_seconds,
        server_context=None,
        files=[entry],
    )
    await sessions.update(session_id, state=STATE_METADATA, project_id=pid, files=[entry])
    session = await sessions.by_id(session_id)
    if session is None:
        raise HTTPException(500, "The upload session was not kept")
    details = UploadFileDetails(files=[UploadFileDetail(session_file_id=FILE_ID, size_in_bytes=file.size_in_bytes)])
    planned = await plan_upload(session, details, sessions, storage, settings)
    return planned.model_dump(exclude_none=True)


def _unlocked(current: dict[str, Any]) -> dict[str, Any]:
    """The container, unless someone else holds its lock: 423 with ``field: "lock"``, who holds it and until when."""
    lock = current["lock"]
    if lock is not None and not lock["mine"]:
        raise locks.refused(lock["held_by"], lock["until"])
    return current


async def _held(
    database: Postgres, principal: Principal, pid: str, document_id: str, role: Role, base: str, if_match: str | None
) -> dict[str, Any]:
    """The container as the caller read it: 423 while someone else holds its lock, 428 without If-Match, 412 when
    it has changed since."""
    current = _unlocked(await _one(database, principal, pid, document_id, role, base))
    if if_match is None:
        raise HTTPException(428, "Send If-Match with the container's ETag")
    if if_match != _etag(current):
        raise HTTPException(412, "The container has changed since it was read")
    return current


@router.post(
    "/projects/{project_id}/containers",
    summary="Information containers (extension): create one",
    status_code=201,
)
async def container_post(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    body: ContainerPOST,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    sessions: UploadSessionsDep,
    storage: StorageDep,
    audit_log: AuditLogDep,
    response: Response,
) -> dict[str, Any]:
    """An editor or a manager creates a container with its first revision in wip. With ``file`` the answer has the
    Documents API's instructions to upload its first version in parts; without, the container is empty until one is
    uploaded (``…/versions``). The team is the uploader's one team, or ``team_id`` (F235 a)."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    if not may_upload(role):
        raise HTTPException(403, "Your role does not add containers to the project")
    template, _ = await _template(database, pid)
    empty = {
        "fields": {},
        "information_id": None,
        "title": body.title,
        "description": "",
        "container_type": None,
        "classification": None,
        "path": "/",
        "team": None,
    }
    try:
        wanted = _checked(template, empty, body)
    except TemplateError as exc:
        raise _invalid(str(exc), exc.field) from None
    team_id = await _team(database, pid, principal.user_id, body.team_id, role)
    did = new_id()

    async def work(tx: Tx) -> None:
        if wanted["information_id"] is not None and await tx.one(IDENTIFIER_TAKEN, pid, wanted["information_id"], did):
            raise ApiError(409, "Another container has this information identifier", code=CODE_CONFLICT)
        made = await tx.one(
            CONTAINER_INSERT,
            did,
            pid,
            wanted["title"],
            now_iso(),
            wanted["information_id"],
            wanted["fields"],
            wanted["description"],
            wanted["container_type"],
            wanted["classification"],
            wanted["path"],
            team_id,
        )
        if made is None:
            raise HTTPException(404, "Project not found")
        await revisions.opened(tx, did, principal.username, created=True)

    await _write(database, work)
    await audit.record(
        audit_log,
        "containers.create",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": pid, "document_id": did},
    )
    base = _base(settings)
    found = await _one(database, principal, pid, did, role, base)
    answer: dict[str, Any] = {"container": found}
    if body.file is not None:
        answer["upload"] = await _upload(
            principal,
            pid,
            found,
            body.file,
            sessions=sessions,
            storage=storage,
            settings=settings,
            base_version_index=None,
            message=body.message,
        )
    response.headers["Location"] = f"{base}/projects/{pid}/containers/{did}"
    response.headers["ETag"] = _etag(found)
    return answer


async def _write(database: Postgres, work: Any) -> None:
    try:
        await database.write(work)
    except Exception as exc:  # two writes at once to the same identifier: the unique index decides
        if not any(kind.__name__ == "UniqueViolationError" for kind in type(exc).__mro__):
            raise
        raise ApiError(409, "Another container has this information identifier", code=CODE_CONFLICT) from None


@router.post(
    "/projects/{project_id}/containers/{document_id}/versions",
    summary="Information containers (extension): upload its next version",
)
async def container_version(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    body: VersionPOST,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    sessions: UploadSessionsDep,
    storage: StorageDep,
    git: GitDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """The Documents API's instructions to upload the container's next version in parts with the caller's token. The
    version goes into the revision in wip, or opens one after a shared or published revision (K10)."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    current = await _held(database, principal, pid, document_id, role, _base(settings), if_match)
    if "upload" not in current["actions"]:
        raise HTTPException(403, "Only the container's team or a manager adds its versions, with an editor's role")
    if body.resolves_conflict_commit is not None:
        if body.base_version_index is None:
            raise _invalid("resolves_conflict_commit needs base_version_index", "resolves_conflict_commit")
        await conflict_is_open(git, pid, current["document_id"], body.resolves_conflict_commit)
    upload = await _upload(
        principal,
        pid,
        current,
        body.file,
        sessions=sessions,
        storage=storage,
        settings=settings,
        base_version_index=body.base_version_index,
        message=body.message,
        resolves=body.resolves_conflict_commit,
    )
    response.headers["ETag"] = _etag(current)
    return {"upload": upload}


@router.post(
    "/projects/{project_id}/containers/{document_id}/transitions",
    summary="Information containers (extension): move its revision",
)
async def container_transition(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    body: TransitionPOST,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    git: GitDep,
    storage: StorageDep,
    documents: DocumentsDep,
    ifcgraph: IfcGraphDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """wip → shared after check and review (an editor or a manager), shared → published by approval (a manager), and
    a new revision in wip after a shared or published one. ``rejected`` is kept in the journal and moves nothing.
    409 for a move the state does not allow, and with ``reason`` ``checking`` and ``Retry-After`` while the latest
    version is being tried against the project's IDS documents, which the server starts when it is to be published,
    or shared where an IDS requirement reaches it."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    base = _base(settings)
    current = await _held(database, principal, pid, document_id, role, base, if_match)
    allowed = role is Role.MANAGER if body.to == revisions.PUBLISHED else "upload" in current["actions"]
    if not allowed:
        raise HTTPException(403, "Your role does not make this move")
    if body.status is not None:
        template, _ = await _template(database, pid)
        if body.status not in {entry.code for entry in template.status_codes}:
            raise _invalid(f"the template has no status code {body.status!r}", "status")
    did = current["document_id"]
    if body.outcome != "rejected" and (
        await delivery.waits_to_be_shared(database, pid, current)
        if body.to == revisions.SHARED
        else body.to == revisions.PUBLISHED and "publish" in current["actions"]
    ):
        await delivery.ready(ifcgraph, git, storage, documents, user_id=principal.user_id, containers=[current])

    async def work(tx: Tx) -> revisions.Tagging | None:
        return await revisions.move(
            tx,
            project_id=pid,
            document_id=did,
            to=body.to,
            username=principal.username,
            outcome=body.outcome,
            reason=body.reason,
            status=body.status,
            git_on=git is not None,
        )

    try:
        tagging = await database.write(work)
    except revisions.TransitionError as exc:
        state = (current["revision"] or {}).get("state")
        raise ApiError(409, str(exc), code=CODE_CONFLICT, details={"state": state}) from None
    if tagging is not None:
        await revisions.tag(git, database, [tagging], principal.username, principal.user_id)
    await audit.record(
        audit_log,
        "containers.transition",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": pid, "document_id": did, "to": body.to, "outcome": body.outcome},
    )
    found = await _one(database, principal, pid, did, role, base)
    response.headers["ETag"] = _etag(found)
    return found


@router.get(
    "/projects/{project_id}/containers/{document_id}/revisions",
    summary="Information containers (extension): its revisions",
)
async def container_revisions(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    users: UsersDep,
    postgres: PostgresDep,
) -> list[dict[str, Any]]:
    """The container's revisions, the oldest first, each with its code, status, state and versions."""
    database = _database(postgres)
    pid, _ = await _role(users, principal, project_id)
    did = _did(document_id)
    rows = await database.run(REVISIONS, principal.user_id, pid, did)
    if not rows and not await _rows(database, principal.user_id, pid, did=did):
        raise HTTPException(404, "Container not found")
    return [{**row, "version_indexes": list(row["version_indexes"])} for row in rows]


@router.get(
    "/projects/{project_id}/containers/{document_id}/journal",
    summary="Information containers (extension): who moved it and when",
)
async def container_journal(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    users: UsersDep,
    postgres: PostgresDep,
    top: Annotated[int, Query(alias="$top", ge=1, le=MAX_PAGE)] = MAX_PAGE,
    skip: Annotated[int, Query(alias="$skip", ge=0, le=10_000_000)] = 0,
) -> list[dict[str, Any]]:
    """The container's journal (K7), the oldest first, for every member of the project."""
    database = _database(postgres)
    pid, _ = await _role(users, principal, project_id)
    did = _did(document_id)
    rows = await database.run(JOURNAL, principal.user_id, pid, did, top, skip)
    if not rows and not await _rows(database, principal.user_id, pid, did=did):
        raise HTTPException(404, "Container not found")
    return rows


def _did(document_id: str) -> str:
    if not is_uuid(document_id):
        raise HTTPException(404, "Container not found")
    return normalize_guid(document_id)


# -- step f: the lock while one person edits (F256 a-F258 a) ------------------------------------------------------

LOCK_HELD = "SELECT user_id, username, expires_at FROM container_locks WHERE document_id = $1"
LOCK_SET = """
INSERT INTO container_locks (document_id, project_id, user_id, username, taken_at, expires_at, note)
VALUES ($1, $2, $3, $4, $5, $6, $7)
ON CONFLICT (document_id) DO UPDATE SET user_id = EXCLUDED.user_id, username = EXCLUDED.username,
    taken_at = EXCLUDED.taken_at, expires_at = EXCLUDED.expires_at, note = EXCLUDED.note
"""
LOCK_DROP = "DELETE FROM container_locks WHERE document_id = $1 RETURNING user_id, username, expires_at"
LOCK_MINUTES = 240
LOCK_MAX_MINUTES = 1440
LOCK_NOTE = 200


class LockPUT(BaseModel):
    """How long the lock holds, and a note for the others."""

    model_config = ConfigDict(extra="forbid", strict=True)

    minutes: int = Field(
        LOCK_MINUTES, ge=1, le=LOCK_MAX_MINUTES, description="How long it holds; taken again renews it"
    )
    note: str | None = Field(None, max_length=LOCK_NOTE, pattern=r"^[^\x00-\x1f\x7f]*$")


@router.put(
    "/projects/{project_id}/containers/{document_id}/lock",
    summary="Information containers (extension): take or renew its lock",
)
async def container_lock_put(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    body: LockPUT,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    response: Response,
) -> dict[str, Any]:
    """The container's team or a manager, with an editor's role, takes the lock for ``minutes`` (240 when left out,
    at most 1440); the holder renews it the same way. Meanwhile every other write to the container through this
    extension is 423 with ``field: "lock"``, ``held_by`` and ``until``, as is this one for someone else. Taking it is
    journalled as ``locked``. The answer is the container, with ``lock`` and its new ETag."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    base = _base(settings)
    current = _unlocked(await _one(database, principal, pid, document_id, role, base))
    if "lock" not in current["actions"]:
        raise HTTPException(403, "Only the container's team or a manager locks it, with an editor's role")
    did = current["document_id"]
    note = (body.note or "").strip() or None

    async def work(tx: Tx) -> None:
        await tx.one(revisions.DOCUMENT_LOCK, did)
        at = now_iso()
        held = await tx.one(LOCK_HELD, did)
        live = held is not None and held["expires_at"] > at
        if live and held["user_id"] != principal.user_id:
            _unlocked({"lock": {"held_by": held["username"], "until": held["expires_at"], "mine": False}})
        until = later_iso(body.minutes * 60)
        await tx.execute(LOCK_SET, did, pid, principal.user_id, principal.username, at, until, note)
        if not live:
            await revisions.journal(tx, did, principal.username, "locked", reason=note)

    await database.write(work)
    await audit.record(
        audit_log,
        "containers.lock",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": pid, "document_id": did, "minutes": body.minutes},
    )
    found = await _one(database, principal, pid, did, role, base)
    response.headers["ETag"] = _etag(found)
    return found


@router.delete(
    "/projects/{project_id}/containers/{document_id}/lock",
    summary="Information containers (extension): release its lock",
)
async def container_lock_delete(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    document_id: DocumentId,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    response: Response,
) -> dict[str, Any]:
    """The holder releases the lock, or a manager releases anyone's; journalled as ``unlocked``, with ``outcome``
    ``released`` or ``overridden``. 403 for anyone else, and for one who may not lock it; a container without a lock is
    answered as it is."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    base = _base(settings)
    current = await _one(database, principal, pid, document_id, role, base)
    did = current["document_id"]
    if "unlock" not in current["actions"] and (current["lock"] is not None or "lock" not in current["actions"]):
        raise HTTPException(403, "Only the holder or a manager releases the container's lock")
    if current["lock"] is not None:

        async def work(tx: Tx) -> None:
            await tx.one(revisions.DOCUMENT_LOCK, did)
            gone = await tx.one(LOCK_DROP, did)
            if gone is None or gone["expires_at"] <= now_iso():
                return
            outcome = "released" if gone["user_id"] == principal.user_id else "overridden"
            await revisions.journal(tx, did, principal.username, "unlocked", outcome=outcome)

        await database.write(work)
        await audit.record(
            audit_log,
            "containers.unlock",
            actor=principal.user_id,
            client_id=principal.client_id,
            ip=client_ip(request),
            details={"project_id": pid, "document_id": did, "overridden": not current["lock"]["mine"]},
        )
        current = await _one(database, principal, pid, did, role, base)
    response.headers["ETag"] = _etag(current)
    return current
