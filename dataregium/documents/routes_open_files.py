# This file was generated with the assistance of an AI coding tool.
"""Versions made openly available (B-142, ADR 0046), an extension of the Documents API: a project's manager opens one
with ``PUT …/versions/{version_index}/open`` and withdraws it with ``DELETE``, and ``GET …/open-files`` lists the
project's. Under ``/open/{open_id}`` anyone reads what the file is and fetches it, without signing in and from any web
page. Everything here answers 404 until the operator allows it (``DATAREGIUM_OPEN_FILES_ENABLED``)."""

from __future__ import annotations

from email.utils import format_datetime
from typing import Annotated, Any, Literal

import anyio
from fastapi import APIRouter, HTTPException, Path, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from dataregium import audit
from dataregium.accounts.roles import Role
from dataregium.admin.access import NO_STORE, AdminForm, text
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.bcf.binary import attachment_header
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, StorageDep, UsersDep, client_ip
from dataregium.documents import open_files, open_latest
from dataregium.documents.routes_containers import TAG, ProjectId, _role
from dataregium.documents.step import is_step
from dataregium.errors import CODE_CONFLICT, ApiError
from dataregium.ids import is_uuid, normalize_guid
from dataregium.postgres.database import Postgres
from dataregium.repos.deps import GitDep
from dataregium.repos.reading import restore, restore_record
from dataregium.settings import Settings
from dataregium.storage import LocalStorage
from dataregium.store.documents.versions import DocumentsDep, VersionRecord
from dataregium.timeutil import parse_iso
from dataregium.ui.templating import render
from dataregium.web.dependencies import WebUserDep, first_on_account, page_context, signin_redirect

router = APIRouter(prefix="/documents/1.0", tags=[TAG])
page_router = APIRouter(prefix="/documents/1.0", include_in_schema=False)
public_router = APIRouter(prefix="/open", tags=[TAG])

PURPOSE = "open-file"
#: Requests a minute from one address for what is open: a page, its description and the parts of a file.
RATE = "120/minute"
DocumentId = Annotated[str, Path(alias="document_id", max_length=64)]
VersionIndex = Annotated[int, Path(alias="version_index", ge=1, le=1_000_000_000)]
OpenId = Annotated[str, Path(alias="open_id", max_length=64)]
Licence = Literal["CC-BY-4.0", "CC-BY-SA-4.0", "CC0-1.0"]
#: Any web page may read what is open to all; no cookie or token is sent with it or read.
ANYWHERE = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Expose-Headers": "Content-Disposition, Content-Length, Content-Range, ETag, Accept-Ranges, Link",
    "Cross-Origin-Resource-Policy": "cross-origin",
}


class OpenPUT(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    licence: Licence = Field(description="The licence whoever fetches the file gets, by its SPDX id.")
    title: str | None = Field(
        None,
        min_length=1,
        max_length=open_files.TITLE,
        pattern=r"^[^\x00-\x1f\x7f]*\S[^\x00-\x1f\x7f]*$",
        description="What everyone reads; the document's title when left out.",
    )
    confirm: Literal[True] = Field(description="That the project may let anyone fetch the file, use it and keep it.")
    people: bool = Field(False, description="That the names the file gives may be made public too.")


class OpenFile(BaseModel):
    """What everyone reads of an open file."""

    id: str
    title: str
    file_name: str
    size_in_bytes: int
    sha256: str
    licence: str
    licence_url: str
    opened_at: str
    url: str = Field(description="The page to share.")
    file_url: str


class ProjectOpenFile(OpenFile):
    document_id: str
    version_index: int
    opened_by: str


class OpenState(BaseModel):
    open: ProjectOpenFile | None
    licences: dict[str, str] = Field(description="The licences to choose from, by SPDX id, and where each is read.")
    people: list[str] | None = Field(
        description="Names and contact details found in the file, at most 50; null for a file the server does not read."
    )


def database_of(settings: Settings, postgres: Postgres | None) -> Postgres:
    if postgres is None or not settings.open_files_enabled:
        raise HTTPException(404, "This server has no open files")
    return postgres


def described(settings: Settings, row: dict[str, Any]) -> dict[str, Any]:
    url = f"{settings.public_url.rstrip('/')}/open/{row['id']}"
    return {**row, "licence_url": open_files.LICENCES[row["licence"]], "url": url, "file_url": f"{url}/file"}


async def people_in(git: Any, storage: LocalStorage, record: VersionRecord) -> list[str] | None:
    """The names a version's file gives; None for a file that is not IFC in STEP, which is not read."""
    if not is_step(record.file_name):
        return None
    await restore_record(git, storage, record)
    return await names_in(storage, record.storage_key, record.file_name)


async def names_in(storage: LocalStorage, key: str, file_name: str) -> list[str] | None:
    """The names a stored file gives, as :func:`people_in` tells them."""
    if not is_step(file_name):
        return None
    if not storage.exists(key):
        raise HTTPException(404, "File not found")

    def read() -> list[str]:
        with storage.open_read(key) as stream:
            return open_files.people(stream)

    return await anyio.to_thread.run_sync(read)


async def managed(users: Any, documents: Any, user_id: str, document_id: str, version_index: int) -> VersionRecord:
    """The version, for a manager of its project; 404 for whoever does not see it and 403 for another member."""
    record = (
        await documents.version(user_id=user_id, document_id=normalize_guid(document_id), version_index=version_index)
        if is_uuid(document_id)
        else None
    )
    if record is None:
        raise HTTPException(404, "Document version not found")
    if await users.project_role(user_id, record.project_id) is not Role.MANAGER:
        raise HTTPException(403, "Only a manager of the project makes a file openly available")
    return record


async def _state(database: Postgres, settings: Settings, git: Any, storage: Any, record: VersionRecord) -> OpenState:
    rows = await open_files.listed(database, record.project_id, record.document_id, record.version_index)
    return OpenState(
        open=ProjectOpenFile.model_validate(described(settings, rows[0])) if rows else None,
        licences=open_files.LICENCES,
        people=await people_in(git, storage, record),
    )


@router.get(
    "/projects/{project_id}/open-files", summary="Open files (extension): what the project has made openly available"
)
async def project_open_files(
    principal: DocumentsPrincipal, project_id: ProjectId, users: UsersDep, postgres: PostgresDep, settings: SettingsDep
) -> list[ProjectOpenFile]:
    """The versions anyone may fetch, the latest opened first and at most 1,000, for a manager."""
    database = database_of(settings, postgres)
    pid, role = await _role(users, principal, project_id)
    if role is not Role.MANAGER:
        raise HTTPException(403, "Only a manager of the project sees the list of its open files")
    return [ProjectOpenFile.model_validate(described(settings, row)) for row in await open_files.listed(database, pid)]


@router.get(
    "/documents/{document_id}/versions/{version_index}/open",
    summary="Open files (extension): whether a version is openly available",
)
async def version_open_state(
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    version_index: VersionIndex,
    users: UsersDep,
    documents: DocumentsDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    storage: StorageDep,
    git: GitDep,
) -> OpenState:
    """For a manager: the open file if the version is one, the licences, and the names and contact details in it."""
    database = database_of(settings, postgres)
    record = await managed(users, documents, principal.user_id, document_id, version_index)
    return await _state(database, settings, git, storage, record)


@router.put(
    "/documents/{document_id}/versions/{version_index}/open",
    summary="Open files (extension): make a version openly available",
    status_code=201,
)
async def version_open(
    request: Request,
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    version_index: VersionIndex,
    body: OpenPUT,
    users: UsersDep,
    documents: DocumentsDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    storage: StorageDep,
    git: GitDep,
    audit_log: AuditLogDep,
) -> ProjectOpenFile:
    """A manager lets anyone fetch this version, and no later one, under a licence. 409 with ``reason`` ``open`` when it
    is open already, and ``people`` with the names found when the file gives any and ``people`` is not true."""
    database = database_of(settings, postgres)
    record = await managed(users, documents, principal.user_id, document_id, version_index)
    named = await people_in(git, storage, record)
    if named and not body.people:
        details = {"reason": "people", "people": named}
        raise ApiError(409, "The file names people; say that this may be public", code=CODE_CONFLICT, details=details)
    made = await open_files.put(
        database,
        record.project_id,
        record.document_id,
        record.version_index,
        title=body.title or record.title,
        licence=body.licence,
        username=principal.username,
    )
    if made is None:
        raise ApiError(409, "The version is openly available already", code=CODE_CONFLICT, details={"reason": "open"})
    await recorded(audit_log, request, "documents.open", principal.user_id, record, client_id=principal.client_id)
    (row,) = await open_files.listed(database, record.project_id, record.document_id, record.version_index)
    return ProjectOpenFile.model_validate(described(settings, row))


@router.delete(
    "/documents/{document_id}/versions/{version_index}/open",
    summary="Open files (extension): withdraw a version from open access",
    status_code=204,
)
async def version_withdraw(
    request: Request,
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    version_index: VersionIndex,
    users: UsersDep,
    documents: DocumentsDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> Response:
    """The address stops working at once; copies already fetched remain with whoever has them."""
    database = database_of(settings, postgres)
    record = await managed(users, documents, principal.user_id, document_id, version_index)
    if not await open_files.withdraw(
        database, record.project_id, record.document_id, record.version_index, principal.username
    ):
        raise HTTPException(404, "The version is not openly available")
    await recorded(audit_log, request, "documents.withdraw", principal.user_id, record, client_id=principal.client_id)
    return Response(status_code=204)


async def recorded(
    audit_log: Any,
    request: Request,
    action: str,
    user_id: str,
    record: VersionRecord,
    client_id: str | None = None,
    **more: Any,
) -> None:
    await audit.record(
        audit_log,
        action,
        actor=user_id,
        client_id=client_id,
        ip=client_ip(request),
        details={
            "project_id": record.project_id,
            "document_id": record.document_id,
            "version_index": record.version_index,
            **more,
        },
    )


# ---- the manager's page ----------------------------------------------------------------------------------------------


@page_router.get("/documents/{document_id}/versions/{version_index}/details/open")
async def open_form(
    request: Request,
    document_id: DocumentId,
    version_index: VersionIndex,
    web_user: WebUserDep,
    users: UsersDep,
    documents: DocumentsDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    storage: StorageDep,
    git: GitDep,
) -> Response:
    """The decision to make the version openly available, or its withdrawal."""
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    database = database_of(settings, postgres)
    record = await managed(users, documents, web_user.user.id, document_id, version_index)
    fits = await open_latest.suits(database, record.document_id)
    address = await open_latest.find(database, document_id=record.document_id)
    context = page_context(
        request,
        web_user,
        record=record,
        state=await _state(database, settings, git, storage, record),
        action=request.url.path,
        back=request.url.path.removesuffix("/open"),
        fixed=fits or address is not None,
        fits=fits,
        address=open_latest.described(settings.public_url, address),
        form_token=AdminForm(request, web_user, PURPOSE, record.version_id).token(),
    )
    return render(request, "documents/make_open.html", context, headers=NO_STORE)


@page_router.post("/documents/{document_id}/versions/{version_index}/details/open")
async def open_submit(
    request: Request,
    document_id: DocumentId,
    version_index: VersionIndex,
    web_user: WebUserDep,
    users: UsersDep,
    documents: DocumentsDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    storage: StorageDep,
    git: GitDep,
    audit_log: AuditLogDep,
) -> Response:
    """What the API's PUT and DELETE do; a form that does not hold shows the page again and changes nothing."""
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    database = database_of(settings, postgres)
    record = await managed(users, documents, web_user.user.id, document_id, version_index)
    data = await request.form()
    username = web_user.user.username
    named = (record.project_id, record.document_id, record.version_index)
    if AdminForm(request, web_user, PURPOSE, record.version_id).check(data.get("form_token")):
        licence, title = text(data, "licence", max_length=32), text(data, "title", max_length=open_files.TITLE)
        if data.get("action") == "withdraw":
            if await open_files.withdraw(database, *named, username):
                await recorded(audit_log, request, "documents.withdraw", web_user.user.id, record)
        elif (
            data.get("action") == "open"
            and data.get("confirm") == "yes"
            and licence in open_files.LICENCES
            and title.isprintable()
            and (data.get("people") == "yes" or not await people_in(git, storage, record))
            and await open_files.put(database, *named, title=title or record.title, licence=licence, username=username)
        ):
            await recorded(audit_log, request, "documents.open", web_user.user.id, record)
        else:
            fits = await open_latest.suits(database, record.document_id)
            changed = await open_latest.address_form(
                database, data, username, fits=fits, document_id=record.document_id
            )
            if changed is not None:
                await recorded(audit_log, request, f"documents.{changed[0]}", web_user.user.id, record, **changed[1])
    return RedirectResponse(request.url.path, status_code=303, headers=NO_STORE)


# ---- for anyone ------------------------------------------------------------------------------------------------------


async def _opened(settings: Settings, postgres: Postgres | None, open_id: str) -> dict[str, Any]:
    database = database_of(settings, postgres)  # and where nothing can be open, no other web page reads the answer
    row = await open_files.opened(database, normalize_guid(open_id)) if is_uuid(open_id) else None
    if row is None:  # never there and withdrawn look the same
        raise HTTPException(404, "There is no open file at this address", headers=ANYWHERE)
    return row


@public_router.get("/{open_id}", include_in_schema=False)
async def open_page(
    request: Request, open_id: OpenId, web_user: WebUserDep, settings: SettingsDep, postgres: PostgresDep
) -> Response:
    row = described(settings, await _opened(settings, postgres, open_id))
    return render(request, "documents/open.html", page_context(request, web_user, file=row))


@public_router.get("/{open_id}/about", summary="Open files (extension): what an open file is")
async def open_about(open_id: OpenId, response: Response, settings: SettingsDep, postgres: PostgresDep) -> OpenFile:
    """Title, file name, size, SHA-256 and licence, for anyone; 404 once it is withdrawn."""
    row = await _opened(settings, postgres, open_id)
    response.headers.update(ANYWHERE)
    return OpenFile.model_validate(described(settings, row))


@public_router.get("/{open_id}/file", summary="Open files (extension): fetch an open file", response_class=FileResponse)
async def open_file(
    open_id: OpenId, settings: SettingsDep, postgres: PostgresDep, storage: StorageDep, git: GitDep
) -> FileResponse:
    """The file as an attachment, for anyone and from any web page, whole or the part ``Range`` asks for."""
    return await given(await _opened(settings, postgres, open_id), storage, git)


def sent(row: dict[str, Any]) -> dict[str, str]:
    """The headers an open file goes out with, but those of its content."""
    return {
        **ANYWHERE,
        "ETag": f'"{row["sha256"]}"',
        "Last-Modified": format_datetime(parse_iso(row["opened_at"]), usegmt=True),  # the file's own is the upload's
        "Link": f'<{open_files.LICENCES[row["licence"]]}>; rel="license"',
    }


async def given(row: dict[str, Any], storage: LocalStorage, git: Any) -> FileResponse:
    key = str(row["storage_key"])
    if row["document_id"] is not None:  # an uploaded library's file is always kept
        await restore(
            git,
            storage,
            storage_key=key,
            project_id=row["project_id"],
            document_id=row["document_id"],
            file_name=row["file_name"],
            commit=row["commit"],
        )
    if not storage.exists(key):
        raise HTTPException(404, "File not found", headers=ANYWHERE)
    headers = {**sent(row), "Content-Disposition": attachment_header(row["file_name"])}
    return FileResponse(storage.path(key), media_type="application/octet-stream", headers=headers)
