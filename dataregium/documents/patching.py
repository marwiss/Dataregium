# This file was generated with the assistance of an AI coding tool.
"""A STEP patch received and applied to its base version (F282 a, F284 a), with the answers the client gets: shared by
a topic's proposal (``PUT …/snippet``) and an upload session's file (``POST …/upload-sessions/{id}/patches/{file}``).
"""

from __future__ import annotations

from typing import Any

import anyio
from fastapi import HTTPException

from dataregium.documents import patch as step_patch
from dataregium.documents.step import is_step
from dataregium.errors import (
    CODE_BASE_CHANGED,
    CODE_INVALID_PATCH,
    CODE_PATCH_MISMATCH,
    CODE_UPLOAD_TOO_LARGE,
    ApiError,
)
from dataregium.ids import normalize_guid
from dataregium.repos.git import Git
from dataregium.repos.reading import restore_record
from dataregium.repos.writer import clean
from dataregium.storage import LocalStorage

MAX_PROVENANCE = 200  # an AI model's name or a tool call's, as the change set's provenance holds them


async def read_received(storage: LocalStorage, key: str) -> step_patch.IfcPatch:
    """The patch in the body received at ``key``; 422 ``invalid_patch`` with ``field`` when it is not one."""
    raw = await anyio.to_thread.run_sync(_read_bytes, storage, key)
    try:
        return await anyio.to_thread.run_sync(step_patch.read, raw)
    except step_patch.PatchRefused as refused:
        raise _refused(refused) from None


async def base_of(documents: Any, user_id: str, patch: step_patch.IfcPatch, project_id: str) -> Any:
    """The version the patch names, one of an IFC document in STEP of the project that the user sees; 400 otherwise."""
    record = await documents.version(
        user_id=user_id, document_id=normalize_guid(patch.base.document_id), version_index=patch.base.version_index
    )
    if record is None or record.project_id != project_id or not is_step(record.file_name):
        raise HTTPException(400, "The base is not a version of an IFC document of this project")
    return record


async def apply_to(
    storage: LocalStorage, git: Git | None, record: Any, patch: step_patch.IfcPatch, key: str, max_bytes: int
) -> None:
    """The file the patch makes of the base ``record``, written at ``key``: an old version's file read back out of
    git first (F94 c). 409 ``base_changed``, 422 ``invalid_patch`` or ``patch_mismatch`` and 413 ``upload_too_large``
    tell the client to send the whole file; nothing is left at ``key`` then."""
    await restore_record(git, storage, record)
    try:
        await anyio.to_thread.run_sync(_apply, storage, record.storage_key, patch, key, max_bytes)
    except step_patch.BaseChanged:
        raise ApiError(409, "The base version's bytes are not those the patch names", code=CODE_BASE_CHANGED) from None
    except step_patch.PatchRefused as refused:
        raise _refused(refused) from None
    except step_patch.Mismatch:
        raise ApiError(
            422, "The patch makes another file than the one it names: send the whole file", code=CODE_PATCH_MISMATCH
        ) from None
    except step_patch.TooLarge:
        raise ApiError(413, f"The patched file exceeds {max_bytes} bytes", code=CODE_UPLOAD_TOO_LARGE) from None


def provenance(patch: step_patch.IfcPatch) -> dict[str, str]:
    """``ai_model`` and ``tool_call`` where the patch names them, without control characters."""
    given = patch.provenance
    return {
        name: clean(value, MAX_PROVENANCE)
        for name, value in (
            ("ai_model", given.ai_model if given else None),
            ("tool_call", given.tool_call if given else None),
        )
        if value and clean(value, MAX_PROVENANCE)
    }


def _refused(refused: step_patch.PatchRefused) -> ApiError:
    return ApiError(
        422,
        f"The body is not a STEP patch its base takes: {refused}",
        code=CODE_INVALID_PATCH,
        details={"field": refused.field} if refused.field else None,
    )


def _read_bytes(storage: LocalStorage, key: str) -> bytes:
    with storage.open_read(key) as handle:
        return handle.read()


def _apply(storage: LocalStorage, base_key: str, patch: step_patch.IfcPatch, key: str, max_bytes: int) -> None:
    base = _read_bytes(storage, base_key)
    target = storage.path(key)
    try:
        with target.open("wb") as out:
            step_patch.apply(base, patch, out, max_bytes)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
