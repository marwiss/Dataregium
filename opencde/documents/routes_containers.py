# This file was generated with the assistance of an AI coding tool.
"""Information containers: an extension of the Documents API (ADR 0035, B-103, B-104, B-107, B-108; step 10 a).

A document is a container; ``document_id`` stays its identity, and the Documents API 1.0 is unchanged. Under
``/documents/1.0/projects/{project_id}``:

* ``GET``/``PUT …/container-template``: the project's template, for every member; a manager sets it from a shipped
  one or whole, guarded by If-Match.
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
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from opencde import audit
from opencde.accounts.roles import Role, may_upload
from opencde.auth.dependencies import DocumentsPrincipal
from opencde.deps import AuditLogDep, PostgresDep, SettingsDep, UsersDep, client_ip
from opencde.documents import containers
from opencde.documents.containers import Template, TemplateError
from opencde.errors import CODE_CONFLICT, CODE_VALIDATION, ApiError
from opencde.ids import is_uuid, normalize_guid
from opencde.postgres.database import Postgres, Tx
from opencde.store.oauth2.tokens import Principal
from opencde.store.protocols import UserStore
from opencde.timeutil import now_iso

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
#: The containers of a project a member sees, each with its latest version. $3 is a normal path, ``/`` for all.
CONTAINERS = """
SELECT d.document_id, d.title, d.information_id, d.fields, d.description, d.container_type, d.classification,
       coalesce(d.path, '/') AS path, d.team_id, t.name AS team_name, v.version_index, v.commit, v.file_name,
       v.size_in_bytes, v.sha256, count(*) OVER () AS total
FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
LEFT JOIN teams t ON t.id = d.team_id
LEFT JOIN LATERAL (
    SELECT x.version_index, x.commit, x.file_name, x.size_in_bytes, x.sha256 FROM document_versions x
    WHERE x.document_id = d.document_id ORDER BY x.version_index DESC LIMIT 1
) v ON true
WHERE d.project_id = $2
  AND ($3 = '/' OR coalesce(d.path, '/') = $3 OR starts_with(coalesce(d.path, '/'), $3 || '/'))
  AND ($4::text IS NULL OR d.container_type = $4)
  AND ($5::text IS NULL OR d.classification = $5)
  AND ($6::text IS NULL OR d.team_id = $6)
  AND ($7::text IS NULL OR d.document_id = $7)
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


class ContainerPATCH(BaseModel):
    """The fields to change; what is left out stays. ``null`` clears an optional field."""

    model_config = ConfigDict(extra="forbid")

    fields: dict[str, str] | None = Field(None, max_length=containers.MAX_FIELDS)
    title: str | None = Field(None, min_length=1, max_length=containers.TITLE, pattern=r"^[^\x00-\x1f\x7f]+$")
    description: str | None = Field(None, max_length=4000)
    container_type: str | None = Field(None, max_length=40)
    classification: str | None = Field(None, max_length=60)
    path: str | None = Field(None, max_length=containers.PATH)
    team_id: str | None = Field(None, max_length=64)


def _database(postgres: Postgres | None) -> Postgres:
    if postgres is None:
        raise HTTPException(404, "Information containers need the server's own data in PostgreSQL")
    return postgres


def _etag(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return '"' + hashlib.sha256(text.encode("utf-8")).hexdigest()[:32] + '"'


def _invalid(message: str) -> ApiError:
    return ApiError(400, message, code=CODE_VALIDATION)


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


def _container(row: dict[str, Any], base: str, role: Role) -> dict[str, Any]:
    latest = None
    if row["version_index"] is not None:
        latest = {
            "version_index": row["version_index"],
            "commit": row["commit"],
            "files": [{"file_name": row["file_name"], "size_in_bytes": row["size_in_bytes"], "sha256": row["sha256"]}],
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
        "actions": ["update"] if may_upload(role) else [],
        "links": {"document_versions": f"{base}/documents/{row['document_id']}/versions"},
    }


def _base(settings: Any) -> str:
    return f"{settings.public_url.rstrip('/')}/documents/1.0"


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
        raise _invalid(str(exc)) from None
    if template is None:  # the model holds one of the two
        raise _invalid("give either preset or template")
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
    top: Annotated[int, Query(alias="$top", ge=1, le=MAX_PAGE)] = MAX_PAGE,
    skip: Annotated[int, Query(alias="$skip", ge=0, le=10_000_000)] = 0,
    if_none_match: Annotated[str | None, Header(alias="If-None-Match", max_length=100)] = None,
) -> Any:
    """The containers a member sees under ``path`` (itself and below), by path, identifier and title. A fuller page
    has ``X-Total-Count`` and ``Link: rel="next"``; ``If-None-Match`` with the list's ETag answers 304."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    try:
        prefix = containers.normal_path(path)
    except TemplateError as exc:
        raise _invalid(str(exc)) from None
    rows = await database.run(
        CONTAINERS, principal.user_id, pid, prefix, container_type, classification, team_id, None, top, skip
    )
    base = _base(settings)
    items = [_container(row, base, role) for row in rows]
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


async def _one(database: Postgres, principal: Principal, pid: str, document_id: str, role: Role, base: str) -> Any:
    if not is_uuid(document_id):
        raise HTTPException(404, "Container not found")
    did = normalize_guid(document_id)
    rows = await database.run(CONTAINERS, principal.user_id, pid, "/", None, None, None, did, 1, 0)
    if not rows:
        raise HTTPException(404, "Container not found")
    return _container(rows[0], base, role)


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


def _checked(template: Template, current: dict[str, Any], body: ContainerPATCH) -> dict[str, Any]:
    """The container's columns after the change, the given ones held to the template; a TemplateError names what is
    wrong. What is left out stays as it is, also when the template has changed since it was set."""
    given = body.model_dump(exclude_unset=True)
    if "title" in given and given["title"] is None:
        raise TemplateError("a container keeps a title")
    fields, information_id = current["fields"], current["information_id"]
    if "fields" in given:
        fields = given["fields"] or {}
        information_id = containers.identifier(template, fields) if fields else None
    kind = current["container_type"]
    if "container_type" in given:
        kind = given["container_type"]
        if kind is not None and kind not in template.container_types:
            raise TemplateError(f"the container type takes no value {kind!r}")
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
    current = await _one(database, principal, pid, document_id, role, base)
    if not may_upload(role):
        raise HTTPException(403, "Your role does not change the project's containers")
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
        raise _invalid(str(exc)) from None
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
            raise _invalid("the project has no such team")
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
