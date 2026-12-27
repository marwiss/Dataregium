# This file was generated with the assistance of an AI coding tool.
"""The administration's page for the server's type libraries (ADR 0038), the OpenCDE module's page under
``/admin/cde/`` (ADR 0033): the list with each library's versions, the upload of a new library or of a library's next
version from a form without JavaScript, and removal with the administrator's password. The JSON administration API
under ``/admin/api/type-libraries`` does the same for scripts."""

from __future__ import annotations

from typing import Annotated, Any

import anyio
from fastapi import APIRouter, HTTPException, Path, Request
from fastapi.responses import Response

from dataregium.admin.access import (
    AdminDep,
    AdminForm,
    admin_context,
    not_found,
    password_confirmed,
    redirect_with_notice,
    text,
)
from dataregium.bcf.binary import sanitize_filename
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, StorageDep, UsersDep
from dataregium.documents import type_libraries
from dataregium.documents.assembly import store_stream
from dataregium.documents.routes_type_library_files import (
    SUFFIXES,
    add_library,
    add_version,
    listed,
    remove_library,
)
from dataregium.errors import ApiError
from dataregium.ids import is_uuid, new_id, normalize_guid
from dataregium.storage import LocalStorage, TooLargeError, make_key
from dataregium.ui.templating import render

PAGE = "/admin/cde/type-libraries"
router = APIRouter(prefix=PAGE, include_in_schema=False)
#: The page's forms carry a file, which the form parser streams; the size is counted as it is kept.
UPLOAD_PATHS = (r"^/admin/cde/type-libraries(?:/[^/]+)?$",)
PURPOSE = "admin-type-libraries"

LibraryId = Annotated[str, Path(alias="library_id", max_length=64)]


class Refused(Exception):
    """A file the page does not keep: none, empty, not an .ifc or .ifczip file, or past the limit."""


async def _kept(form: Any, storage: LocalStorage, max_bytes: int) -> dict[str, Any]:
    """The form's file kept under a key the server makes, as ``receive`` keeps an upload of the JSON API."""
    upload = form.get("file")
    if upload is None or isinstance(upload, str) or not upload.filename:
        raise Refused
    file_name = sanitize_filename(upload.filename)
    suffix = next((s for e, s in SUFFIXES.items() if file_name.lower().endswith(e)), None)
    if suffix is None:
        raise Refused
    key = make_key("type-libraries", new_id(), suffix)
    try:
        size, sha256 = await anyio.to_thread.run_sync(store_stream, storage, upload.file, key, max_bytes)
    except TooLargeError:
        raise Refused from None
    if size == 0:
        storage.delete(key)
        raise Refused
    return {"file_name": file_name, "storage_key": key, "size": size, "sha256": sha256}


@router.get("")
async def libraries_page(request: Request, admin: AdminDep, postgres: PostgresDep, settings: SettingsDep) -> Response:
    found = await listed(postgres, "server", None, None) if postgres is not None else []
    return render(
        request,
        "admin/type_libraries.html",
        admin_context(
            request,
            admin,
            "type_libraries",
            libraries=found,
            available=postgres is not None,
            open_files=settings.open_files_on,
            max_bytes=min(settings.max_upload_bytes, type_libraries.MAX_BYTES),
            max_versions=type_libraries.MAX_VERSIONS,
            name_length=type_libraries.NAME,
            form_token=AdminForm(request, admin, PURPOSE).token(),
            tokens={library["id"]: AdminForm(request, admin, PURPOSE, library["id"]).token() for library in found},
        ),
    )


@router.post("")
async def library_add(
    request: Request,
    admin: AdminDep,
    postgres: PostgresDep,
    storage: StorageDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
) -> Response:
    if postgres is None:
        raise not_found()
    form = AdminForm(request, admin, PURPOSE)
    async with request.form(max_files=1, max_fields=4) as data:
        if not form.check(data.get("form_token")):
            return redirect_with_notice(PAGE, "form_expired")
        name = text(data, "name", max_length=type_libraries.NAME)
        if not name or any(ord(c) < 32 or ord(c) == 127 for c in name):
            return redirect_with_notice(PAGE, "invalid")
        try:
            received = await _kept(data, storage, min(settings.max_upload_bytes, type_libraries.MAX_BYTES))
        except Refused:
            return redirect_with_notice(PAGE, "file_refused")
    try:
        library_id = await add_library(
            postgres, storage, received, name=name, level="server", organisation_id=None, user_id=None,
            by=admin.user.id,
        )  # fmt: skip
    except (ApiError, HTTPException):
        return redirect_with_notice(PAGE, "file_refused")
    await form.record(audit_log, "type_library_added", library_id=library_id)
    return redirect_with_notice(PAGE, "created")


@router.post("/{library_id}")
async def library_action(
    request: Request,
    admin: AdminDep,
    library_id: LibraryId,
    postgres: PostgresDep,
    storage: StorageDep,
    settings: SettingsDep,
    users: UsersDep,
    audit_log: AuditLogDep,
) -> Response:
    if postgres is None or not is_uuid(library_id):
        raise not_found()
    lid = normalize_guid(library_id)
    if not await listed(postgres, "server", None, None, lid):
        raise not_found()
    form = AdminForm(request, admin, PURPOSE, lid)
    async with request.form(max_files=1, max_fields=4) as data:
        if not form.check(data.get("form_token")):
            return redirect_with_notice(PAGE, "form_expired")
        action = text(data, "action", max_length=16)
        if action == "remove":
            if not await password_confirmed(request, users, admin.user, data.get("confirm_password")):
                return redirect_with_notice(PAGE, "wrong_password")
            try:
                await remove_library(
                    postgres, storage, library_id=lid, level="server", organisation_id=None, user_id=None
                )
            except HTTPException:
                raise not_found() from None
            await form.record(audit_log, "type_library_removed", library_id=lid)
            return redirect_with_notice(PAGE, "deleted")
        if action != "version":
            return redirect_with_notice(PAGE, "invalid")
        try:
            received = await _kept(data, storage, min(settings.max_upload_bytes, type_libraries.MAX_BYTES))
        except Refused:
            return redirect_with_notice(PAGE, "file_refused")
    try:
        version = await add_version(
            postgres, storage, received, library_id=lid, level="server", organisation_id=None, user_id=None,
            by=admin.user.id,
        )  # fmt: skip
    except (ApiError, HTTPException):
        return redirect_with_notice(PAGE, "file_refused")
    await form.record(audit_log, "type_library_version", library_id=lid, version=version)
    return redirect_with_notice(PAGE, "saved")
