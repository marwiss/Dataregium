# This file was generated with the assistance of an AI coding tool.
"""The fixed address of a type library or an IDS (F331, ADR 0050), an extension of the Documents API.

``GET /open/latest/{address_id}`` gives anyone the version its publisher opened last. A project's manager makes the
address of an IDS or of one of the project's type libraries with ``PUT …/documents/{document_id}/open-address``, and an
organisation's manager that of its uploaded ones, whose versions are opened here too, with
``PUT …/type-libraries/{library_id}/open-address``. The server's libraries are an administrator's, on the administration's
page. No tool of the MCP endpoint reaches any of it: a person publishes. 404 until the operator allows open files."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from dataregium import audit
from dataregium.accounts.roles import Role
from dataregium.admin.access import NO_STORE, AdminDep, AdminForm, not_found, text
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, StorageDep, UsersDep, client_ip
from dataregium.documents import open_files, open_latest
from dataregium.documents.routes_open_files import (
    ANYWHERE,
    DocumentId,
    OpenFile,
    OpenPUT,
    VersionIndex,
    database_of,
    described,
    given,
    names_in,
    sent,
)
from dataregium.documents.routes_type_library_files import TAG, LibraryId, library_id_of, listed
from dataregium.errors import CODE_CONFLICT, CODE_VALIDATION, ApiError
from dataregium.etag import matches
from dataregium.ids import is_uuid, normalize_guid
from dataregium.postgres.database import Postgres
from dataregium.repos.deps import GitDep
from dataregium.settings import Settings
from dataregium.store.documents.versions import DocumentsDep, VersionRecord
from dataregium.ui.templating import render
from dataregium.web.dependencies import page_context

router = APIRouter(prefix="/documents/1.0", tags=[TAG])
admin_router = APIRouter(prefix="/admin/cde/type-libraries", include_in_schema=False)
public_router = APIRouter(prefix="/open/latest", tags=[TAG])

PURPOSE = "admin-open-library"
AddressId = Annotated[str, Path(alias="address_id", max_length=64)]
CONFIRM = "Every new version is then public at once, also a draft: say so with confirm"


class AddressPUT(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    every_version: bool = Field(
        False, description="Open each new version as it is made, once one has been opened; otherwise each by itself."
    )
    confirm: bool = Field(False, description="With `every_version`: that every new version is public at once.")


class AddressOpen(BaseModel):
    """The version the address gives now."""

    version_index: int
    title: str
    licence: str
    sha256: str
    opened_at: str
    url: str = Field(description="That version's own page.")


class Address(BaseModel):
    id: str
    url: str = Field(description="The address to write in the file: the version opened last, for anyone.")
    about_url: str
    every_version: bool
    made_at: str
    open: AddressOpen | None = Field(description="Null while no version is open; the address then answers 404.")


class LibraryOpenFile(OpenFile):
    library_id: str
    version_index: int
    opened_by: str


class LibraryOpenState(BaseModel):
    open: LibraryOpenFile | None
    licences: dict[str, str]
    people: list[str] | None = Field(
        description="Names and contact details found in the file, at most 50; null for a file the server does not read."
    )


def _found(settings: Settings, row: dict[str, Any] | None) -> Address:
    if row is None:
        raise HTTPException(404, "There is no fixed address")
    return Address.model_validate(open_latest.described(settings.public_url, row))


def _said(body: AddressPUT) -> None:
    if body.every_version and not body.confirm:
        raise ApiError(400, CONFIRM, code=CODE_VALIDATION, details={"field": "confirm"})


async def _record(request: Request, audit_log: Any, principal: Any, event: str, **details: Any) -> None:
    await audit.record(
        audit_log, event, actor=principal.user_id, client_id=principal.client_id, ip=client_ip(request), details=details
    )


# ---- a document's ----------------------------------------------------------------------------------------------------


async def _document(users: Any, documents: Any, user_id: str, document_id: str, *, keep: bool = True) -> VersionRecord:
    """The document's latest version the user sees, and with ``keep`` for a manager of its project."""
    found = (
        await documents.latest_many(user_id=user_id, document_ids=[normalize_guid(document_id)])
        if is_uuid(document_id)
        else []
    )
    if not found:
        raise HTTPException(404, "Document not found")
    if keep and await users.project_role(user_id, found[0].project_id) is not Role.MANAGER:
        raise HTTPException(403, "Only a manager of the project makes its fixed addresses")
    return found[0]


@router.get(
    "/documents/{document_id}/open-address", summary="Open files (extension): the fixed address of a library or an IDS"
)
async def document_address(
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    users: UsersDep,
    documents: DocumentsDep,
    postgres: PostgresDep,
    settings: SettingsDep,
) -> Address:
    """For whoever sees the document, so that one who uploads knows beforehand that the version will be public; 404
    while it has none."""
    database = database_of(settings, postgres)
    record = await _document(users, documents, principal.user_id, document_id, keep=False)
    return _found(settings, await open_latest.find(database, document_id=record.document_id))


@router.put(
    "/documents/{document_id}/open-address",
    summary="Open files (extension): make or change the fixed address of a library or an IDS",
)
async def document_address_put(
    request: Request,
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    body: AddressPUT,
    users: UsersDep,
    documents: DocumentsDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> Address:
    """A manager's, for an IDS or one of the project's type libraries (409 for another document, but one that
    was such keeps its address, whose ``every_version`` ends by itself and can be stopped). Again, it keeps its id. It
    opens nothing by itself."""
    database = database_of(settings, postgres)
    record = await _document(users, documents, principal.user_id, document_id)
    _said(body)
    if not await open_latest.suits(database, record.document_id) and (
        body.every_version or await open_latest.find(database, document_id=record.document_id) is None
    ):
        raise ApiError(409, "Only an IDS or a type library has a fixed address", code=CODE_CONFLICT)
    await open_latest.put(
        database, document_id=record.document_id, every_version=body.every_version, username=principal.username
    )
    await _record(
        request, audit_log, principal, "documents.open_address", project_id=record.project_id,
        document_id=record.document_id, every_version=body.every_version,
    )  # fmt: skip
    return _found(settings, await open_latest.find(database, document_id=record.document_id))


@router.delete(
    "/documents/{document_id}/open-address",
    summary="Open files (extension): remove the fixed address of a library or an IDS",
    status_code=204,
)
async def document_address_remove(
    request: Request,
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    users: UsersDep,
    documents: DocumentsDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> Response:
    """The address stops working for good, also in the files that name it; the versions that are open stay open."""
    database = database_of(settings, postgres)
    record = await _document(users, documents, principal.user_id, document_id)
    if not await open_latest.remove(database, document_id=record.document_id):
        raise HTTPException(404, "There is no fixed address")
    await _record(
        request, audit_log, principal, "documents.open_address_removed", project_id=record.project_id,
        document_id=record.document_id,
    )  # fmt: skip
    return Response(status_code=204)


# ---- an uploaded library's -------------------------------------------------------------------------------------------


async def _library(database: Postgres, user_id: str, library_id: str) -> str:
    """The id of a library of an organisation, or of one of its assets, for its managers; 404 for whoever is outside
    it, and for the server's and a user's own."""
    lid = library_id_of(library_id)
    row = await database.one(open_latest.KEEPER, user_id, lid)
    if row is None:
        raise HTTPException(404, "Type library not found")
    if row["role"] != "manager":
        raise HTTPException(403, "Only the organisation's managers open its type libraries")
    return lid


async def _version(database: Postgres, library_id: str, version_index: int) -> dict[str, Any]:
    row = await database.one(open_latest.LIBRARY_VERSION, library_id, version_index)
    if row is None:
        raise HTTPException(404, "Type library version not found")
    return row


async def _state(database: Postgres, settings: Settings, storage: Any, row: dict[str, Any]) -> LibraryOpenState:
    found = await database.one(open_latest.LIBRARY_OPEN, row["library_id"], row["version_index"])
    return LibraryOpenState(
        open=LibraryOpenFile.model_validate(described(settings, found)) if found else None,
        licences=open_files.LICENCES,
        people=await names_in(storage, row["storage_key"], row["file_name"]),
    )


@router.get(
    "/type-libraries/{library_id}/versions/{version_index}/open",
    summary="Open files (extension): whether a version of an organisation's library is openly available",
)
async def library_open_state(
    principal: DocumentsPrincipal,
    library_id: LibraryId,
    version_index: VersionIndex,
    postgres: PostgresDep,
    settings: SettingsDep,
    storage: StorageDep,
) -> LibraryOpenState:
    """For the organisation's managers, as a document's version tells it."""
    database = database_of(settings, postgres)
    row = await _version(database, await _library(database, principal.user_id, library_id), version_index)
    return await _state(database, settings, storage, row)


@router.put(
    "/type-libraries/{library_id}/versions/{version_index}/open",
    summary="Open files (extension): make a version of an organisation's library openly available",
    status_code=201,
)
async def library_open(
    request: Request,
    principal: DocumentsPrincipal,
    library_id: LibraryId,
    version_index: VersionIndex,
    body: OpenPUT,
    postgres: PostgresDep,
    settings: SettingsDep,
    storage: StorageDep,
    audit_log: AuditLogDep,
) -> LibraryOpenFile:
    """As a document's version is opened: this version and no other, under a licence, and 409 with the same reasons."""
    database = database_of(settings, postgres)
    row = await _version(database, await _library(database, principal.user_id, library_id), version_index)
    named = await names_in(storage, row["storage_key"], row["file_name"])
    if named and not body.people:
        details = {"reason": "people", "people": named}
        raise ApiError(409, "The file names people; say that this may be public", code=CODE_CONFLICT, details=details)
    if not await open_latest.open_library(
        database, row, title=body.title or row["name"], licence=body.licence, username=principal.username
    ):
        raise ApiError(409, "The version is openly available already", code=CODE_CONFLICT, details={"reason": "open"})
    named_as = {"library_id": row["library_id"], "version": row["version_index"]}
    await _record(request, audit_log, principal, "type_libraries.open", **named_as)
    found = await database.one(open_latest.LIBRARY_OPEN, row["library_id"], row["version_index"])
    return LibraryOpenFile.model_validate(described(settings, dict(found or {})))


@router.delete(
    "/type-libraries/{library_id}/versions/{version_index}/open",
    summary="Open files (extension): withdraw a version of an organisation's library from open access",
    status_code=204,
)
async def library_withdraw(
    request: Request,
    principal: DocumentsPrincipal,
    library_id: LibraryId,
    version_index: VersionIndex,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> Response:
    """The version's address stops working at once, and the fixed one gives the version opened before it, if any."""
    database = database_of(settings, postgres)
    lid = await _library(database, principal.user_id, library_id)
    if not await open_latest.withdraw_library(database, lid, version_index):
        raise HTTPException(404, "The version is not openly available")
    await _record(request, audit_log, principal, "type_libraries.withdraw", library_id=lid, version=version_index)
    return Response(status_code=204)


@router.get(
    "/type-libraries/{library_id}/open-address",
    summary="Open files (extension): the fixed address of an organisation's library",
)
async def library_address(
    principal: DocumentsPrincipal, library_id: LibraryId, postgres: PostgresDep, settings: SettingsDep
) -> Address:
    database = database_of(settings, postgres)
    lid = await _library(database, principal.user_id, library_id)
    return _found(settings, await open_latest.find(database, library_id=lid))


@router.put(
    "/type-libraries/{library_id}/open-address",
    summary="Open files (extension): make or change the fixed address of an organisation's library",
)
async def library_address_put(
    request: Request,
    principal: DocumentsPrincipal,
    library_id: LibraryId,
    body: AddressPUT,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> Address:
    """As a document's, for the organisation's managers."""
    database = database_of(settings, postgres)
    lid = await _library(database, principal.user_id, library_id)
    _said(body)
    await open_latest.put(database, library_id=lid, every_version=body.every_version, username=principal.username)
    details = {"library_id": lid, "every_version": body.every_version}
    await _record(request, audit_log, principal, "type_libraries.open_address", **details)
    return _found(settings, await open_latest.find(database, library_id=lid))


@router.delete(
    "/type-libraries/{library_id}/open-address",
    summary="Open files (extension): remove the fixed address of an organisation's library",
    status_code=204,
)
async def library_address_remove(
    request: Request,
    principal: DocumentsPrincipal,
    library_id: LibraryId,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> Response:
    database = database_of(settings, postgres)
    lid = await _library(database, principal.user_id, library_id)
    if not await open_latest.remove(database, library_id=lid):
        raise HTTPException(404, "There is no fixed address")
    await _record(request, audit_log, principal, "type_libraries.open_address_removed", library_id=lid)
    return Response(status_code=204)


# ---- the server's libraries, on the administration's page ------------------------------------------------------------


async def _servers(database: Postgres, library_id: str) -> dict[str, Any]:
    """The latest version of one of the server's libraries, as the page shows it."""
    found = await listed(database, "server", None, None, normalize_guid(library_id)) if is_uuid(library_id) else []
    if not found or not found[0]["version"]:
        raise not_found()
    row = await _version(database, found[0]["id"], int(found[0]["version"]))
    return {**row, "title": row["name"], "version_number": row["version_index"]}


@admin_router.get("/{library_id}/open")
async def server_open_form(
    request: Request,
    admin: AdminDep,
    library_id: LibraryId,
    postgres: PostgresDep,
    settings: SettingsDep,
    storage: StorageDep,
) -> Response:
    """The decision to make the library's latest version openly available, the withdrawal of each that is, and the fixed
    address."""
    database = database_of(settings, postgres)
    row = await _servers(database, library_id)
    context = page_context(
        request,
        admin,
        record=row,
        state=await _state(database, settings, storage, row),
        address=open_latest.described(
            settings.public_url, await open_latest.find(database, library_id=row["library_id"])
        ),
        fixed=True,
        fits=True,
        earlier=[
            described(settings, dict(found))
            for found in await database.run(open_latest.OPEN_OF_LIBRARY, row["library_id"], row["version_index"])
        ],
        action=request.url.path,
        back="/admin/cde/type-libraries",
        form_token=AdminForm(request, admin, PURPOSE, row["library_id"]).token(),
    )
    return render(request, "documents/make_open.html", context, headers=NO_STORE)


@admin_router.post("/{library_id}/open")
async def server_open_submit(
    request: Request,
    admin: AdminDep,
    library_id: LibraryId,
    postgres: PostgresDep,
    settings: SettingsDep,
    storage: StorageDep,
    audit_log: AuditLogDep,
) -> Response:
    """A form that does not hold shows the page again and changes nothing."""
    database = database_of(settings, postgres)
    row = await _servers(database, library_id)
    data = await request.form()
    form = AdminForm(request, admin, PURPOSE, row["library_id"])
    lid, version, username = row["library_id"], row["version_index"], admin.user.username
    if form.check(data.get("form_token")):
        action = data.get("action")
        licence, title = text(data, "licence", max_length=32), text(data, "title", max_length=open_files.TITLE)
        if action == "withdraw":
            asked = text(data, "version", max_length=9)  # an earlier one, or the latest
            withdrawn = int(asked) if asked.isdecimal() else version
            if await open_latest.withdraw_library(database, lid, withdrawn):
                await form.record(audit_log, "type_library_withdraw", library_id=lid, version=withdrawn)
        elif action == "open" and str(version) == data.get("version"):  # and not one uploaded meanwhile
            if (
                data.get("confirm") == "yes"
                and licence in open_files.LICENCES
                and title.isprintable()
                and (data.get("people") == "yes" or not await names_in(storage, row["storage_key"], row["file_name"]))
                and await open_latest.open_library(
                    database, row, title=title or row["name"], licence=licence, username=username
                )
            ):
                await form.record(audit_log, "type_library_open", library_id=lid, version=version)
        elif (changed := await open_latest.address_form(database, data, username, library_id=lid)) is not None:
            await form.record(audit_log, f"type_library_{changed[0]}", library_id=lid, **changed[1])
    return RedirectResponse(request.url.path, status_code=303, headers=NO_STORE)


# ---- for anyone ------------------------------------------------------------------------------------------------------


async def _latest(settings: Settings, postgres: Postgres | None, address_id: str) -> dict[str, Any]:
    database = database_of(settings, postgres)
    row = await open_latest.latest(database, normalize_guid(address_id)) if is_uuid(address_id) else None
    if row is None:
        raise HTTPException(404, "No version is open at this address", headers=ANYWHERE)
    return row


@public_router.get("/{address_id}/about", summary="Open files (extension): what a fixed address gives now")
async def latest_about(
    address_id: AddressId, response: Response, settings: SettingsDep, postgres: PostgresDep
) -> OpenFile:
    """As ``/open/{open_id}/about``, of the version opened last; ``url`` and ``file_url`` are that version's own."""
    row = await _latest(settings, postgres, address_id)
    response.headers.update(ANYWHERE)
    return OpenFile.model_validate(described(settings, row))


@public_router.head("/{address_id}", include_in_schema=False)
@public_router.get(
    "/{address_id}",
    summary="Open files (extension): the version of a library or an IDS opened last",
    response_class=FileResponse,
)
async def latest_file(
    request: Request,
    address_id: AddressId,
    settings: SettingsDep,
    postgres: PostgresDep,
    storage: StorageDep,
    git: GitDep,
) -> Response:
    """The file itself, for anyone and from any web page, without a redirect. ``ETag`` is its SHA-256, so ``HEAD`` tells
    whether there is a newer one, and ``If-None-Match`` gives 304. ``Link`` has the licence."""
    row = await _latest(settings, postgres, address_id)
    if matches(request.headers.get("if-none-match"), f'"{row["sha256"]}"'):
        return Response(status_code=304, headers=sent(row))
    return await given(row, storage, git)
