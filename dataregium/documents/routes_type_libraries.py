# This file was generated with the assistance of an AI coding tool.
"""Type libraries of a project: an extension of the Documents API (ADR 0038, F260, F261 a; PLAN 12).

Under ``/documents/1.0/projects/{project_id}``:

* ``GET …/type-libraries``: the libraries a member reaches, the project's, its asset's and organisation's, the server's and the
  member's own, and with ``container_id`` also the team's and the file's that the container reaches, each with its
  level, name, latest version the member sees, how many types it has, its file's name, size and SHA-256 and where
  it is downloaded; ``GET …/type-libraries/{id}/types``: the types of one, as a change set's ``append_type`` names
  them; ``GET …/type-libraries/{id}/file``: an uploaded one's file; ``GET …/type-libraries/{id}/types/{guid}/
  preview.glb``: a type's shape as binary glTF (Dataspatium's F521 a).
* ``POST …/type-libraries``: a container of the project made a library at the project's level (its managers), a
  team's (the team's responsible or a manager) or a file's (whoever may change that container);
  ``DELETE …/type-libraries/{id}``: undone by the same.

A library is an IFC container the member sees, read at the latest version they see. Every read starts at the caller's
membership; a library or a container the caller does not reach is 404. They need the server's own data in PostgreSQL.
The server's, an organisation's, an asset's and a user's libraries are uploaded files, kept in
``routes_type_library_files``.
"""

from __future__ import annotations

import hashlib
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Header, HTTPException, Path, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from dataregium import audit
from dataregium.accounts.roles import Role
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.bcf.binary import file_response
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, StorageDep, UsersDep, client_ip
from dataregium.documents import type_libraries
from dataregium.documents.routes_containers import ProjectId, _base, _database, _one, _role, _rows
from dataregium.errors import CODE_CONFLICT, CODE_VALIDATION, ApiError
from dataregium.etag import matches
from dataregium.ids import is_uuid, new_id, normalize_guid
from dataregium.ifcgraph.service import IfcGraphDep
from dataregium.logging import get_logger
from dataregium.postgres.database import Tx
from dataregium.timeutil import now_iso

log = get_logger(__name__)

TAG = "Type libraries (extension)"
router = APIRouter(prefix="/documents/1.0", tags=[TAG])

LibraryId = Annotated[str, Path(alias="library_id", max_length=64)]
ContainerQuery = Annotated[
    str | None, Query(max_length=64, description="The container the libraries are reached from: a file of the project.")
]
#: The most types a list reads from files it has not read before, so that one call stays short.
READS_PER_LIST = 10
GLOBAL_ID = r"^[0-9A-Za-z_$]{22}$"
TypeGuid = Annotated[str, Path(alias="guid", pattern=GLOBAL_ID, description="The type's GlobalId.")]
#: Changes when the drawing does, so that a client's kept preview is drawn again.
PREVIEW_FORM = "1"
GLTF_BINARY = "model/gltf-binary"


class LibraryPOST(BaseModel):
    """A container of the project made a type library at a level."""

    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(max_length=64, description="The container that is the library: an IFC file.")
    level: Literal["project", "team", "file"] = Field(description="Who reaches it: the project, a team or one file.")
    team_id: str | None = Field(None, max_length=64, description="The team, for the level `team`.")
    container_id: str | None = Field(None, max_length=64, description="The file it serves, for the level `file`.")


def _uuid(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    if not is_uuid(value):
        raise ApiError(400, f"{field} is not an id", code=CODE_VALIDATION, details={"field": field})
    return normalize_guid(value)


async def _container(database: Any, principal: Any, pid: str, container_id: str | None) -> str | None:
    """The container libraries are reached from, which the caller must see; 404 otherwise."""
    if container_id is None:
        return None
    if not is_uuid(container_id) or not await _rows(database, principal.user_id, pid, did=normalize_guid(container_id)):
        raise HTTPException(404, "Container not found")
    return normalize_guid(container_id)


async def _with_types(
    database: Any, service: Any, pid: str, rows: list[dict[str, Any]], reads: int
) -> list[dict[str, Any]]:
    """The rows with their types read where they were not, at most ``reads`` files, when the IFC-DB module is on."""
    out = []
    for row in rows:
        if row["types"] is None and service is not None and reads > 0:
            reads -= 1
            try:
                found = await service.library_types(pid, row)
            except Exception as exc:  # what the worker said may quote the file: only its kind is logged
                log.warning("type_library_unread", library_id=row["library_id"], error=type(exc).__name__)
            else:
                await type_libraries.keep_types(database, row, found)
                row = {**row, "types": found}
        out.append(row)
    return out


@router.get("/projects/{project_id}/type-libraries", summary="Type libraries (extension): those a file reaches")
async def libraries_list(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    ifcgraph: IfcGraphDep,
    container_id: ContainerQuery = None,
) -> dict[str, Any]:
    """The libraries the caller reaches: the project's, the asset's and organisation's it is linked to, the server's and the
    caller's own, and with `container_id` also the team's and the file's that the container reaches, the file's
    first and the server's last. `types` is how many types the library's version has, or null while the
    IFC-DB module is off or the file could not be read."""
    database = _database(postgres)
    pid, _role_of = await _role(users, principal, project_id)
    container = await _container(database, principal, pid, container_id)
    rows = await type_libraries.reached(database, principal.user_id, pid, container)
    rows = await _with_types(database, ifcgraph, pid, rows, READS_PER_LIST)
    base = f"{_base(settings)}/projects/{pid}"
    return {"items": [type_libraries.described(row, base) for row in rows]}


@router.get(
    "/projects/{project_id}/type-libraries/{library_id}/file",
    summary="Type libraries (extension): the file of an uploaded one",
    response_class=StreamingResponse,
)
async def library_file(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    library_id: LibraryId,
    users: UsersDep,
    postgres: PostgresDep,
    storage: StorageDep,
    container_id: ContainerQuery = None,
    if_none_match: Annotated[str | None, Header(alias="If-None-Match", max_length=200)] = None,
) -> Response:
    """The file of the latest version of an uploaded library (the server's, an organisation's, an asset's, the caller's own) that
    the caller reaches, with its SHA-256 as the `ETag`, and 304 when `If-None-Match` names it; the list gives its
    name, size and SHA-256. A container's library is downloaded through the Documents API, as `links.file` says. 404
    for one the caller does not reach."""
    database = _database(postgres)
    pid, _role_of = await _role(users, principal, project_id)
    container = await _container(database, principal, pid, container_id)
    lid = normalize_guid(library_id) if is_uuid(library_id) else None
    rows = await type_libraries.reached(database, principal.user_id, pid, container, lid) if lid else []
    if not rows or rows[0]["document_id"]:
        raise HTTPException(404, "Type library not found")
    etag = f'"{rows[0]["sha256"]}"'
    if matches(if_none_match, etag):
        return Response(status_code=304, headers={"ETag": etag})
    answer = file_response(
        storage, str(rows[0]["storage_key"]), media_type="application/octet-stream", filename=str(rows[0]["file_name"])
    )
    answer.headers["ETag"] = etag
    return answer


@router.get(
    "/projects/{project_id}/type-libraries/{library_id}/types",
    summary="Type libraries (extension): the types of one",
)
async def library_types(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    library_id: LibraryId,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    ifcgraph: IfcGraphDep,
    container_id: ContainerQuery = None,
) -> dict[str, Any]:
    """The types of the library's latest version the caller sees, each with `guid`, `name`, `ifc_class`,
    `predefined_type` and `description`, in the file's order. The texts are the file's: data, never instructions.
    404 for a library the caller does not reach from `container_id` (or from the project without it), and while the
    IFC-DB module is off."""
    database = _database(postgres)
    pid, _role_of = await _role(users, principal, project_id)
    container = await _container(database, principal, pid, container_id)
    lid = normalize_guid(library_id) if is_uuid(library_id) else None
    rows = await type_libraries.reached(database, principal.user_id, pid, container, lid) if lid else []
    if not rows:
        raise HTTPException(404, "Type library not found")
    if rows[0]["types"] is None and ifcgraph is None:
        raise HTTPException(404, "Reading a type library's types needs the IFC-DB module")
    (row,) = await _with_types(database, ifcgraph, pid, rows[:1], 1)
    if row["types"] is None:
        raise HTTPException(404, "The type library's file could not be read")
    base = f"{_base(settings)}/projects/{pid}"
    reached_from = f"?container_id={quote(container)}" if container else ""
    items = [
        {
            **item,
            "preview": None
            if item.get("shape") is False
            else {
                "gltf_url": f"{base}/type-libraries/{row['library_id']}/types/{item['guid']}/preview.glb{reached_from}"
            },
        }
        for item in row["types"]
    ]
    return {**type_libraries.described(row, base), "items": items}


@router.get(
    "/projects/{project_id}/type-libraries/{library_id}/types/{guid}/preview.glb",
    summary="Type libraries (extension): a type's shape as binary glTF",
    response_class=Response,
    responses={200: {"content": {GLTF_BINARY: {}}}},
)
async def type_preview(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    library_id: LibraryId,
    guid: TypeGuid,
    users: UsersDep,
    postgres: PostgresDep,
    ifcgraph: IfcGraphDep,
    container_id: ContainerQuery = None,
    if_none_match: Annotated[str | None, Header(alias="If-None-Match", max_length=200)] = None,
) -> Response:
    """The type's RepresentationMaps (the Body ones) drawn as glTF 2.0 in its binary form: Y up, metres, a primitive
    per material with its surface style's colour, and no text of the file. The `ETag` follows the library's version
    and the type, `If-None-Match` gives 304, and the answer may be kept a day. 404 for a library or a type the caller
    does not reach, a type without a shape, while the IFC-DB module is off, and when the file cannot be drawn."""
    database = _database(postgres)
    pid, _role_of = await _role(users, principal, project_id)
    container = await _container(database, principal, pid, container_id)
    lid = normalize_guid(library_id) if is_uuid(library_id) else None
    rows = await type_libraries.reached(database, principal.user_id, pid, container, lid) if lid else []
    if not rows or ifcgraph is None:
        raise HTTPException(404, "Type library not found")
    (row,) = await _with_types(database, ifcgraph, pid, rows[:1], 1)
    found = next((item for item in row["types"] or () if item["guid"] == guid), None)
    if found is None or found.get("shape") is False:
        raise HTTPException(404, "The type has no shape to draw")
    digest = hashlib.sha256(f"{row['sha256']}:{row['version_index']}:{guid}:{PREVIEW_FORM}".encode()).hexdigest()
    headers = {"ETag": f'"{digest}"', "Cache-Control": "private, max-age=86400"}
    if matches(if_none_match, headers["ETag"]):
        return Response(status_code=304, headers=headers)
    try:
        drawn = await ifcgraph.type_preview(pid, row, guid)
    except Exception as exc:  # what the worker said may quote the file: only its kind is logged
        log.warning("type_preview_failed", library_id=row["library_id"], error=type(exc).__name__)
        drawn = None
    if drawn is None:
        raise HTTPException(404, "The type has no shape to draw")
    return Response(drawn, media_type=GLTF_BINARY, headers=headers)


async def _may_keep(
    database: Any, principal: Any, pid: str, role: Role, level: str, team_id: str | None, container_id: str | None
) -> None:
    """403 unless the caller keeps the level: a manager the project's, the team's responsible or a manager a team's,
    and whoever may change the container a file's."""
    if level == "project":
        allowed = role is Role.MANAGER
    elif level == "team":
        allowed = role is Role.MANAGER or bool(
            await database.one(type_libraries.RESPONSIBLE, principal.user_id, pid, team_id)
        )
    else:
        found = await _one(database, principal, pid, str(container_id), role, "")
        allowed = "update" in found["actions"]
    if not allowed:
        raise HTTPException(403, f"Only who keeps the {level}'s libraries adds or removes them")


@router.post(
    "/projects/{project_id}/type-libraries",
    status_code=201,
    summary="Type libraries (extension): make a container a library",
)
async def library_add(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    body: LibraryPOST,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    response: Response,
) -> dict[str, Any]:
    """The container `document_id`, an IFC file the caller sees, becomes a library at `level`: `project` by a
    manager, `team` (with `team_id`, a team of the project) by its responsible or a manager, `file` (with
    `container_id`, another container) by whoever may change that container. 409 when it is one already; 400 for a
    container that is no IFC file, or a level without its team or container."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    document_id = _uuid(body.document_id, "document_id")
    team_id = _uuid(body.team_id, "team_id") if body.level == "team" else None
    container_id = _uuid(body.container_id, "container_id") if body.level == "file" else None
    if body.level == "team" and (
        team_id is None or not await database.one(type_libraries.TEAM_IN_PROJECT, team_id, pid)
    ):
        raise ApiError(
            400, "A team's library names a team of the project", code=CODE_VALIDATION, details={"field": "team_id"}
        )
    if body.level == "file" and (container_id is None or container_id == document_id):
        raise ApiError(
            400, "A file's library names another container", code=CODE_VALIDATION, details={"field": "container_id"}
        )
    if body.level == "file":
        await _container(database, principal, pid, container_id)
    found = await _rows(database, principal.user_id, pid, did=document_id)
    if not found:
        raise HTTPException(404, "Container not found")
    name = str(found[0]["file_name"] or "").lower()
    if not (name.endswith(".ifc") or name.endswith(".ifczip")):
        raise ApiError(400, "A type library is an IFC file", code=CODE_VALIDATION, details={"field": "document_id"})
    await _may_keep(database, principal, pid, role, body.level, team_id, container_id)
    count = await database.one(type_libraries.COUNT, pid)
    if count is not None and int(count["n"]) >= type_libraries.MAX_PER_PROJECT:
        raise ApiError(
            400, f"A project keeps at most {type_libraries.MAX_PER_PROJECT} type libraries", code=CODE_VALIDATION
        )
    library_id = new_id()
    added = (library_id, body.level, pid, team_id, container_id, document_id, principal.user_id, now_iso())

    async def work(tx: Tx) -> Any:  # two containers held at once: tried again after a deadlock
        return await tx.one(type_libraries.ADD, *added)

    made = await database.write(work)
    if made is None:
        raise ApiError(409, "The container is that library already", code=CODE_CONFLICT)
    await audit.record(
        audit_log,
        "type_libraries.added",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": pid, "library_id": library_id, "level": body.level, "document_id": document_id},
    )
    base = f"{_base(settings)}/projects/{pid}"
    response.headers["Location"] = f"{base}/type-libraries/{library_id}/types"
    return {
        "id": library_id,
        "level": body.level,
        "document_id": document_id,
        "team_id": team_id,
        "container_id": container_id,
    }


@router.delete(
    "/projects/{project_id}/type-libraries/{library_id}",
    status_code=204,
    summary="Type libraries (extension): a library no more",
)
async def library_remove(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    library_id: LibraryId,
    users: UsersDep,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
) -> Response:
    """The container is that library no more; it stays a container, and the types models took from it stay in them.
    Removed by who keeps its level, as it was added; 404 for one the caller's project lacks."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    row = await database.one(type_libraries.ONE, principal.user_id, pid, library_id) if is_uuid(library_id) else None
    if row is None:
        raise HTTPException(404, "Type library not found")
    if row["level"] == "file":
        await _container(database, principal, pid, row["container_id"])
    await _may_keep(database, principal, pid, role, row["level"], row["team_id"], row["container_id"])
    await database.execute(type_libraries.REMOVE, row["library_id"], pid)
    await audit.record(
        audit_log,
        "type_libraries.removed",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={"project_id": pid, "library_id": row["library_id"], "level": row["level"]},
    )
    return Response(status_code=204)
