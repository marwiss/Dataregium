# This file was generated with the assistance of an AI coding tool.
"""Uploaded type libraries: an organisation's, an asset's and a user's, an extension of the Documents API (ADR 0038, F260,
F261 a; PLAN 12 b and c), and the server's in the JSON administration API.

Under ``/documents/1.0``:

* ``GET``/``POST organisations/{organisation_id}/type-libraries``: the organisation's libraries, for its members; a
  manager uploads a new one, the file as the request body and its name in ``Content-Disposition``, with ``name`` in
  the query. ``POST …/{library_id}/versions`` uploads its next version, and ``DELETE …/{library_id}`` removes it.
  The files of the projects linked to the organisation reach them.
* The same under ``organisations/{organisation_id}/assets/{asset_id}/type-libraries`` for one of the organisation's
  assets: its members read, its managers keep them, and the files of the projects linked to that asset reach them.
* The same under ``users/me/type-libraries`` for the caller's own libraries, which the caller's change sets reach
  from every project the caller is a member of.
* The same under ``/admin/api/type-libraries`` for the server's, which every file of every project reaches; for
  administrators, and removing needs an authentication from the last ten minutes.

A library is an IFC file (``.ifc`` or ``.ifczip``). Each upload is a version of its own and the earlier ones stay, as
the types models took from them name them; removing a library removes its versions and their files. The file's name
is data: it is kept as text and never becomes a path.
"""

from __future__ import annotations

import asyncio
import hashlib
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response

from dataregium import audit
from dataregium.admin.api import IdPath, _listing
from dataregium.admin.api import _record as _admin_record
from dataregium.auth.dependencies import AdminPrincipal, DocumentsPrincipal, FreshAdminPrincipal
from dataregium.bcf.binary import filename_from_content_disposition, receive_upload
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, StorageDep, client_ip
from dataregium.documents import open_latest, type_libraries
from dataregium.documents.routes_requirements import TEXT
from dataregium.errors import CODE_CONFLICT, CODE_VALIDATION, ApiError
from dataregium.ids import is_uuid, new_id, normalize_guid
from dataregium.postgres.database import Postgres, Tx
from dataregium.ratelimit import RATE_UPLOAD, limiter
from dataregium.settings import Settings
from dataregium.storage import LocalStorage, make_key
from dataregium.timeutil import now_iso

TAG = "Type libraries (extension)"
router = APIRouter(prefix="/documents/1.0", tags=[TAG])
#: The server's libraries, in the JSON administration API: for an administrator, as the rest of ``/admin/api``.
admin_router = APIRouter(prefix="/admin/api", tags=["Administration (extension)"])

OrganisationId = Annotated[str, Path(alias="organisation_id", max_length=64)]
AssetId = Annotated[str, Path(alias="asset_id", max_length=64)]
LibraryId = Annotated[str, Path(alias="library_id", max_length=64)]
LibraryName = Annotated[
    str, Query(min_length=1, max_length=type_libraries.NAME, pattern=TEXT, description="The library's name.")
]
SUFFIXES = {".ifc": "ifc", ".ifczip": "ifczip"}
#: The routes that take a library's file as the body and count its bytes themselves, beside the JSON body limit.
UPLOAD_PATHS = (
    r"^/admin/api/type-libraries(?:/[^/]+/versions)?$",
    r"^/documents/1\.0/organisations/[^/]+/type-libraries(?:/[^/]+/versions)?$",
    r"^/documents/1\.0/organisations/[^/]+/assets/[^/]+/type-libraries(?:/[^/]+/versions)?$",
    r"^/documents/1\.0/users/me/type-libraries(?:/[^/]+/versions)?$",
)
FILE_NAME = 255


def database_of(postgres: Postgres | None) -> Postgres:
    if postgres is None:
        raise HTTPException(404, "Type libraries need the server's own data in PostgreSQL")
    return postgres


def library_id_of(value: str) -> str:
    if not is_uuid(value):
        raise HTTPException(404, "Type library not found")
    return normalize_guid(value)


def _hash(storage: LocalStorage, key: str) -> str:
    digest = hashlib.sha256()
    with storage.open_read(key) as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


async def receive(request: Request, storage: LocalStorage, settings: Settings) -> dict[str, Any]:
    """The request body kept as a library's file under a key the server makes: its name (from
    ``Content-Disposition``), key, size and SHA-256. 400 for a file that is no IFC file or is empty, 413 past the
    limit."""
    file_name = filename_from_content_disposition(request.headers.get("content-disposition")) or "types.ifc"
    file_name = file_name[:FILE_NAME]
    suffix = next((s for e, s in SUFFIXES.items() if file_name.lower().endswith(e)), None)
    if suffix is None:
        raise ApiError(
            400, "A type library is an .ifc or .ifczip file", code=CODE_VALIDATION, details={"field": "file"}
        )
    key = make_key("type-libraries", new_id(), suffix)
    size = await receive_upload(request, storage, key, min(settings.max_upload_bytes, type_libraries.MAX_BYTES))
    if size == 0:
        storage.delete(key)
        raise ApiError(400, "The file is empty", code=CODE_VALIDATION, details={"field": "file"})
    return {
        "file_name": file_name,
        "storage_key": key,
        "size": size,
        "sha256": await asyncio.to_thread(_hash, storage, key),
    }


async def _within_quota(
    tx: Tx, level: str, organisation_id: str | None, user_id: str | None, size: int, asset_id: str | None = None
) -> None:
    """413 when the owner's libraries would hold more than :data:`type_libraries.MAX_TOTAL_BYTES` with ``size``."""
    held = await tx.one(type_libraries.UPLOADED_BYTES, level, organisation_id, user_id, asset_id)
    if int(held["n"] if held else 0) + size > type_libraries.MAX_TOTAL_BYTES[level]:
        raise HTTPException(
            413, f"The {level}'s type libraries hold at most {type_libraries.MAX_TOTAL_BYTES[level]} bytes"
        )


async def add_version(
    database: Postgres,
    storage: LocalStorage,
    received: dict[str, Any],
    *,
    library_id: str,
    level: str,
    organisation_id: str | None,
    user_id: str | None,
    by: str,
    asset_id: str | None = None,
) -> int:
    """The received file as the library's next version; 404 for a library not of this level and owner, 409 past
    :data:`type_libraries.MAX_VERSIONS`. The file is deleted again when it is not kept."""

    async def work(tx: Tx) -> int:
        row = await tx.one(type_libraries.UPLOADED_LOCK, library_id, level, organisation_id, user_id, asset_id)
        if row is None:
            raise HTTPException(404, "Type library not found")
        if int(row["last"]) >= type_libraries.MAX_VERSIONS:
            raise ApiError(
                409, f"A type library keeps at most {type_libraries.MAX_VERSIONS} versions", code=CODE_CONFLICT
            )
        await _within_quota(tx, level, organisation_id, user_id, int(received["size"]), asset_id)
        version = int(row["last"]) + 1
        await tx.execute(
            type_libraries.VERSION_ADD,
            library_id,
            version,
            received["file_name"],
            received["size"],
            received["sha256"],
            received["storage_key"],
            by,
            now_iso(),
        )
        await open_latest.follow_library(tx, library_id, version)  # where every version is opened (F331 b)
        return version

    try:
        return await database.write(work)
    except BaseException:
        storage.delete(received["storage_key"])
        raise


async def add_library(
    database: Postgres,
    storage: LocalStorage,
    received: dict[str, Any],
    *,
    name: str,
    level: str,
    organisation_id: str | None,
    user_id: str | None,
    by: str,
    asset_id: str | None = None,
) -> str:
    """A new library of the level with the received file as its first version; 400 past the level's limit."""

    async def work(tx: Tx) -> str:
        count = await tx.one(type_libraries.UPLOADED_COUNT, level, organisation_id, user_id, asset_id)
        if count is not None and int(count["n"]) >= type_libraries.MAX_UPLOADED[level]:
            raise ApiError(
                400,
                f"At most {type_libraries.MAX_UPLOADED[level]} type libraries at this level",
                code=CODE_VALIDATION,
                details={"field": "name"},
            )
        await _within_quota(tx, level, organisation_id, user_id, int(received["size"]), asset_id)
        library_id = new_id()
        await tx.execute(
            type_libraries.UPLOADED_ADD, library_id, level, organisation_id, user_id, name, by, now_iso(), asset_id
        )
        await tx.execute(
            type_libraries.VERSION_ADD,
            library_id,
            1,
            received["file_name"],
            received["size"],
            received["sha256"],
            received["storage_key"],
            by,
            now_iso(),
        )
        return library_id

    try:
        return await database.write(work)
    except BaseException:
        storage.delete(received["storage_key"])
        raise


async def remove_library(
    database: Postgres,
    storage: LocalStorage,
    *,
    library_id: str,
    level: str,
    organisation_id: str | None,
    user_id: str | None,
    asset_id: str | None = None,
) -> None:
    """The library, its versions and their files removed; 404 for one not of this level and owner."""

    async def work(tx: Tx) -> list[str]:
        if await tx.one(type_libraries.UPLOADED_LOCK, library_id, level, organisation_id, user_id, asset_id) is None:
            raise HTTPException(404, "Type library not found")
        keys = [str(row["storage_key"]) for row in await tx.run(type_libraries.UPLOADED_KEYS, library_id)]
        await tx.execute(type_libraries.UPLOADED_REMOVE, library_id)
        return keys

    for key in await database.write(work):
        storage.delete(key)


async def listed(
    database: Postgres,
    level: str,
    organisation_id: str | None,
    user_id: str | None,
    library_id: str | None = None,
    asset_id: str | None = None,
) -> list[dict[str, Any]]:
    rows = await database.run(type_libraries.UPLOADED, level, organisation_id, user_id, library_id, asset_id)
    return [type_libraries.uploaded(row) for row in rows]


async def _record(request: Request, audit_log: Any, principal: Any, event: str, **details: Any) -> None:
    await audit.record(
        audit_log, event, actor=principal.user_id, client_id=principal.client_id, ip=client_ip(request), details=details
    )


async def _organisation(database: Postgres, user_id: str, organisation_id: str, *, keep: bool) -> str:
    """The organisation's id for one of its members, and with ``keep`` for one of its managers; 404 for anyone
    outside it, 403 for a member who may not keep its libraries."""
    if not is_uuid(organisation_id):
        raise HTTPException(404, "Organisation not found")
    oid = normalize_guid(organisation_id)
    row = await database.one(type_libraries.ORGANISATION_ROLE, user_id, oid)
    if row is None:
        raise HTTPException(404, "Organisation not found")
    if keep and row["role"] != "manager":
        raise HTTPException(403, "Only the organisation's managers keep its type libraries")
    return oid


# ---------------------------------------------------------------------------- an organisation's


@router.get("/organisations/{organisation_id}/type-libraries", summary="Type libraries (extension): an organisation's")
async def organisation_libraries(
    principal: DocumentsPrincipal, organisation_id: OrganisationId, postgres: PostgresDep
) -> dict[str, Any]:
    """The organisation's type libraries, each with its versions, the newest first; for its members."""
    database = database_of(postgres)
    oid = await _organisation(database, principal.user_id, organisation_id, keep=False)
    return {"items": await listed(database, "organisation", oid, None)}


@router.post(
    "/organisations/{organisation_id}/type-libraries",
    status_code=201,
    summary="Type libraries (extension): upload one of an organisation's",
)
@limiter.limit(RATE_UPLOAD)
async def organisation_library_add(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    name: LibraryName,
    postgres: PostgresDep,
    storage: StorageDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    """The request body, an `.ifc` or `.ifczip` file named in `Content-Disposition`, becomes a new library of the
    organisation; for its managers. The files of the projects linked to it reach it."""
    database = database_of(postgres)
    oid = await _organisation(database, principal.user_id, organisation_id, keep=True)
    received = await receive(request, storage, settings)
    library_id = await add_library(
        database, storage, received, name=name, level="organisation", organisation_id=oid, user_id=None,
        by=principal.user_id,
    )  # fmt: skip
    await _record(
        request, audit_log, principal, "type_libraries.added", level="organisation", organisation_id=oid,
        library_id=library_id,
    )  # fmt: skip
    (made,) = await listed(database, "organisation", oid, None, library_id)
    response.headers["Location"] = f"{request.url.path}/{library_id}"
    return made


@router.post(
    "/organisations/{organisation_id}/type-libraries/{library_id}/versions",
    status_code=201,
    summary="Type libraries (extension): the next version of an organisation's",
)
@limiter.limit(RATE_UPLOAD)
async def organisation_library_version(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    library_id: LibraryId,
    postgres: PostgresDep,
    storage: StorageDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    """The request body as the library's next version; the earlier ones stay. For the organisation's managers."""
    database = database_of(postgres)
    oid = await _organisation(database, principal.user_id, organisation_id, keep=True)
    lid = library_id_of(library_id)
    if not await listed(database, "organisation", oid, None, lid):
        raise HTTPException(404, "Type library not found")
    received = await receive(request, storage, settings)
    version = await add_version(
        database, storage, received, library_id=lid, level="organisation", organisation_id=oid, user_id=None,
        by=principal.user_id,
    )  # fmt: skip
    await _record(
        request, audit_log, principal, "type_libraries.version", level="organisation", organisation_id=oid,
        library_id=lid, version=version,
    )  # fmt: skip
    (made,) = await listed(database, "organisation", oid, None, lid)
    return made


@router.delete(
    "/organisations/{organisation_id}/type-libraries/{library_id}",
    status_code=204,
    summary="Type libraries (extension): remove one of an organisation's",
)
async def organisation_library_remove(
    request: Request,
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    library_id: LibraryId,
    postgres: PostgresDep,
    storage: StorageDep,
    audit_log: AuditLogDep,
) -> Response:
    """The library, its versions and their files removed; the types models took from it stay in them."""
    database = database_of(postgres)
    oid = await _organisation(database, principal.user_id, organisation_id, keep=True)
    lid = library_id_of(library_id)
    await remove_library(database, storage, library_id=lid, level="organisation", organisation_id=oid, user_id=None)
    await _record(
        request, audit_log, principal, "type_libraries.removed", level="organisation", organisation_id=oid,
        library_id=lid,
    )  # fmt: skip
    return Response(status_code=204)


async def _asset(
    database: Postgres, user_id: str, organisation_id: str, asset_id: str, *, keep: bool
) -> tuple[str, str]:
    """The organisation's and the asset's ids for one of the organisation's members (with ``keep``, one of its
    managers); 404 for anyone outside it and for an asset that is not the organisation's."""
    oid = await _organisation(database, user_id, organisation_id, keep=keep)
    if not is_uuid(asset_id):
        raise HTTPException(404, "Asset not found")
    aid = normalize_guid(asset_id)
    if await database.one(type_libraries.ASSET_OF, aid, oid) is None:
        raise HTTPException(404, "Asset not found")
    return oid, aid


ASSET_LIBRARIES = "/organisations/{organisation_id}/assets/{asset_id}/type-libraries"


@router.get(ASSET_LIBRARIES, summary="Type libraries (extension): an asset's")
async def asset_libraries(
    principal: DocumentsPrincipal, organisation_id: OrganisationId, asset_id: AssetId, postgres: PostgresDep
) -> dict[str, Any]:
    """The asset's type libraries, each with its versions, the newest first; for the organisation's members."""
    database = database_of(postgres)
    oid, aid = await _asset(database, principal.user_id, organisation_id, asset_id, keep=False)
    return {"items": await listed(database, "asset", oid, None, None, aid)}


@router.post(ASSET_LIBRARIES, status_code=201, summary="Type libraries (extension): upload one of an asset's")
@limiter.limit(RATE_UPLOAD)
async def asset_library_add(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    asset_id: AssetId,
    name: LibraryName,
    postgres: PostgresDep,
    storage: StorageDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    """The request body, an `.ifc` or `.ifczip` file named in `Content-Disposition`, becomes a new library of the
    asset; for the organisation's managers. The files of the projects linked to the asset reach it."""
    database = database_of(postgres)
    oid, aid = await _asset(database, principal.user_id, organisation_id, asset_id, keep=True)
    received = await receive(request, storage, settings)
    library_id = await add_library(
        database, storage, received, name=name, level="asset", organisation_id=oid, user_id=None,
        by=principal.user_id, asset_id=aid,
    )  # fmt: skip
    await _record(
        request, audit_log, principal, "type_libraries.added", level="asset", organisation_id=oid, asset_id=aid,
        library_id=library_id,
    )  # fmt: skip
    (made,) = await listed(database, "asset", oid, None, library_id, aid)
    response.headers["Location"] = f"{request.url.path}/{library_id}"
    return made


@router.post(
    ASSET_LIBRARIES + "/{library_id}/versions",
    status_code=201,
    summary="Type libraries (extension): the next version of an asset's",
)
@limiter.limit(RATE_UPLOAD)
async def asset_library_version(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    asset_id: AssetId,
    library_id: LibraryId,
    postgres: PostgresDep,
    storage: StorageDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    """The request body as the library's next version; the earlier ones stay. For the organisation's managers."""
    database = database_of(postgres)
    oid, aid = await _asset(database, principal.user_id, organisation_id, asset_id, keep=True)
    lid = library_id_of(library_id)
    if not await listed(database, "asset", oid, None, lid, aid):
        raise HTTPException(404, "Type library not found")
    received = await receive(request, storage, settings)
    version = await add_version(
        database, storage, received, library_id=lid, level="asset", organisation_id=oid, user_id=None,
        by=principal.user_id, asset_id=aid,
    )  # fmt: skip
    await _record(
        request, audit_log, principal, "type_libraries.version", level="asset", organisation_id=oid, asset_id=aid,
        library_id=lid, version=version,
    )  # fmt: skip
    (made,) = await listed(database, "asset", oid, None, lid, aid)
    return made


@router.delete(
    ASSET_LIBRARIES + "/{library_id}", status_code=204, summary="Type libraries (extension): remove one of an asset's"
)
async def asset_library_remove(
    request: Request,
    principal: DocumentsPrincipal,
    organisation_id: OrganisationId,
    asset_id: AssetId,
    library_id: LibraryId,
    postgres: PostgresDep,
    storage: StorageDep,
    audit_log: AuditLogDep,
) -> Response:
    """The library, its versions and their files removed; the types models took from it stay in them."""
    database = database_of(postgres)
    oid, aid = await _asset(database, principal.user_id, organisation_id, asset_id, keep=True)
    lid = library_id_of(library_id)
    await remove_library(
        database, storage, library_id=lid, level="asset", organisation_id=oid, user_id=None, asset_id=aid
    )
    await _record(
        request, audit_log, principal, "type_libraries.removed", level="asset", organisation_id=oid, asset_id=aid,
        library_id=lid,
    )  # fmt: skip
    return Response(status_code=204)


# ---------------------------------------------------------------------------- the caller's own


@router.get("/users/me/type-libraries", summary="Type libraries (extension): the caller's own")
async def my_libraries(principal: DocumentsPrincipal, postgres: PostgresDep) -> dict[str, Any]:
    """The caller's own type libraries, each with its versions, the newest first."""
    return {"items": await listed(database_of(postgres), "user", None, principal.user_id)}


@router.post(
    "/users/me/type-libraries", status_code=201, summary="Type libraries (extension): upload one of the caller's own"
)
@limiter.limit(RATE_UPLOAD)
async def my_library_add(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    name: LibraryName,
    postgres: PostgresDep,
    storage: StorageDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    """The request body, an `.ifc` or `.ifczip` file named in `Content-Disposition`, becomes a library of the
    caller's own, which the caller's change sets reach in every project the caller is a member of."""
    database = database_of(postgres)
    received = await receive(request, storage, settings)
    library_id = await add_library(
        database, storage, received, name=name, level="user", organisation_id=None, user_id=principal.user_id,
        by=principal.user_id,
    )  # fmt: skip
    await _record(request, audit_log, principal, "type_libraries.added", level="user", library_id=library_id)
    (made,) = await listed(database, "user", None, principal.user_id, library_id)
    response.headers["Location"] = f"{request.url.path}/{library_id}"
    return made


@router.post(
    "/users/me/type-libraries/{library_id}/versions",
    status_code=201,
    summary="Type libraries (extension): the next version of one of the caller's own",
)
@limiter.limit(RATE_UPLOAD)
async def my_library_version(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    library_id: LibraryId,
    postgres: PostgresDep,
    storage: StorageDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    """The request body as the library's next version; the earlier ones stay."""
    database = database_of(postgres)
    lid = library_id_of(library_id)
    if not await listed(database, "user", None, principal.user_id, lid):
        raise HTTPException(404, "Type library not found")
    received = await receive(request, storage, settings)
    version = await add_version(
        database, storage, received, library_id=lid, level="user", organisation_id=None, user_id=principal.user_id,
        by=principal.user_id,
    )  # fmt: skip
    await _record(
        request, audit_log, principal, "type_libraries.version", level="user", library_id=lid, version=version
    )
    (made,) = await listed(database, "user", None, principal.user_id, lid)
    return made


@router.delete(
    "/users/me/type-libraries/{library_id}",
    status_code=204,
    summary="Type libraries (extension): remove one of the caller's own",
)
async def my_library_remove(
    request: Request,
    principal: DocumentsPrincipal,
    library_id: LibraryId,
    postgres: PostgresDep,
    storage: StorageDep,
    audit_log: AuditLogDep,
) -> Response:
    """The library, its versions and their files removed; the types models took from it stay in them."""
    database = database_of(postgres)
    lid = library_id_of(library_id)
    await remove_library(
        database, storage, library_id=lid, level="user", organisation_id=None, user_id=principal.user_id
    )
    await _record(request, audit_log, principal, "type_libraries.removed", level="user", library_id=lid)
    return Response(status_code=204)


# ---------------------------------------------------------------------------- the server's, for administrators


@admin_router.get("/type-libraries", summary="Administration (extension): the server's type libraries")
async def server_libraries(principal: AdminPrincipal, postgres: PostgresDep) -> dict[str, Any]:
    return _listing(await listed(database_of(postgres), "server", None, None))


@admin_router.post(
    "/type-libraries", status_code=201, summary="Administration (extension): upload a server type library"
)
@limiter.limit(RATE_UPLOAD)
async def server_library_add(
    request: Request,
    response: Response,
    principal: AdminPrincipal,
    name: LibraryName,
    postgres: PostgresDep,
    storage: StorageDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    """The request body, an `.ifc` or `.ifczip` file named in `Content-Disposition`, becomes a library of the
    server, which every file of every project reaches."""
    database = database_of(postgres)
    received = await receive(request, storage, settings)
    library_id = await add_library(
        database, storage, received, name=name, level="server", organisation_id=None, user_id=None,
        by=principal.user_id,
    )  # fmt: skip
    await _admin_record(request, audit_log, principal, "type_library_added", library_id=library_id)
    (made,) = await listed(database, "server", None, None, library_id)
    response.headers["Location"] = f"{request.url.path}/{library_id}"
    return made


@admin_router.post(
    "/type-libraries/{library_id}/versions",
    status_code=201,
    summary="Administration (extension): the next version of a server type library",
)
@limiter.limit(RATE_UPLOAD)
async def server_library_version(
    request: Request,
    response: Response,
    principal: AdminPrincipal,
    library_id: IdPath,
    postgres: PostgresDep,
    storage: StorageDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    database = database_of(postgres)
    lid = library_id_of(library_id)
    if not await listed(database, "server", None, None, lid):
        raise HTTPException(404, "Type library not found")
    received = await receive(request, storage, settings)
    version = await add_version(
        database, storage, received, library_id=lid, level="server", organisation_id=None, user_id=None,
        by=principal.user_id,
    )  # fmt: skip
    await _admin_record(request, audit_log, principal, "type_library_version", library_id=lid, version=version)
    (made,) = await listed(database, "server", None, None, lid)
    return made


@admin_router.delete(
    "/type-libraries/{library_id}", status_code=204, summary="Administration (extension): remove a server type library"
)
async def server_library_remove(
    request: Request,
    principal: FreshAdminPrincipal,
    library_id: IdPath,
    postgres: PostgresDep,
    storage: StorageDep,
    audit_log: AuditLogDep,
) -> Response:
    """The library, its versions and their files removed; the types models took from it stay in them."""
    lid = library_id_of(library_id)
    await remove_library(
        database_of(postgres), storage, library_id=lid, level="server", organisation_id=None, user_id=None
    )
    await _admin_record(request, audit_log, principal, "type_library_removed", library_id=lid)
    return Response(status_code=204)
