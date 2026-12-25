# This file was generated with the assistance of an AI coding tool.
"""Binary storage for documents, snapshots, bitmaps and BIM snippets.

Keys are built by the server from UUIDs and a fixed category, never from
anything a client sent, so a key can only ever point inside the storage root.
The local file system is the first backend; an object store can implement the
same small interface later.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import BinaryIO, Protocol

import anyio

from dataregium.ids import is_uuid
from dataregium.logging import get_logger

log = get_logger(__name__)

CATEGORIES = frozenset(
    {
        "documents",
        "parts",
        "prechecks",
        "proposals",
        "runs",  # the file a run's trial makes, while it is checked (ADR 0043)
        "geometry",
        "snapshots",
        "bitmaps",
        "snippets",
        "bcf-documents",
        "backups",
        "published",
        "type-libraries",  # the uploaded type libraries' versions (ADR 0038)
        "requirements",  # an organisation's IDS files on its OIR and AIR (SA-261)
        "copies",  # the working copies an AI edits through IfcMCP (ADR 0031), until they expire
    }
)
_SUFFIX = re.compile(r"^[a-z0-9]{1,8}$")


def make_key(category: str, object_id: str, suffix: str = "") -> str:
    """``snapshots/<uuid>.png``; raises if any part is not of the expected shape."""
    if category not in CATEGORIES:
        raise ValueError(f"unknown storage category {category!r}")
    if not is_uuid(object_id):
        raise ValueError("storage keys are built from UUIDs only")
    if suffix and not _SUFFIX.match(suffix):
        raise ValueError(f"unsafe suffix {suffix!r}")
    return f"{category}/{object_id}" + (f".{suffix}" if suffix else "")


#: The namespace of :func:`stable_key`'s UUIDs, fixed so that a scope always gives the same key.
_STABLE = uuid.UUID("acb08ccd-be9e-4af0-974a-091bcb402565")


def stable_key(category: str, scope: str, suffix: str = "") -> str:
    """The key of a file each new write replaces, as a topic's snippet: a UUID the server derives from ``scope``
    (version 5), so that the same scope gives the same key and nothing the client sent stands in the path."""
    return make_key(category, str(uuid.uuid5(_STABLE, scope)), suffix)


def snippet_key(project_id: str, topic_guid: str) -> str:
    """The file of a topic's BIM snippet, which each upload replaces."""
    return stable_key("snippets", f"{project_id}/{topic_guid}", "bin")


class Storage(Protocol):
    def exists(self, key: str) -> bool: ...
    def size(self, key: str) -> int: ...
    def open_read(self, key: str) -> BinaryIO: ...
    def write_bytes(self, key: str, data: bytes) -> None: ...
    async def write_stream(self, key: str, chunks: AsyncIterator[bytes], max_bytes: int) -> int: ...
    def delete(self, key: str) -> None: ...
    def iter_keys(self, category: str) -> Iterator[str]: ...


class TooLargeError(ValueError):
    """The stream exceeded the allowed number of bytes."""


class LocalStorage:
    """Files under one root directory, one sub-directory per category."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        for category in CATEGORIES:
            (self.root / category).mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        category, _, name = key.partition("/")
        if category not in CATEGORIES or "/" in name or "\\" in name or ".." in name or not name:
            raise ValueError(f"invalid storage key {key!r}")
        return self.root / category / name

    def exists(self, key: str) -> bool:
        return self.path(key).is_file()

    def size(self, key: str) -> int:
        return self.path(key).stat().st_size

    def open_read(self, key: str) -> BinaryIO:
        return self.path(key).open("rb")

    def sha256(self, key: str) -> str:
        """The SHA-256 of a stored file, read a piece at a time."""
        with self.path(key).open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").hexdigest()

    def write_bytes(self, key: str, data: bytes) -> None:
        target = self.path(key)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, target)

    async def write_stream(self, key: str, chunks: AsyncIterator[bytes], max_bytes: int) -> int:
        """Write a request body chunk by chunk, counting bytes; never trusts Content-Length."""
        target = self.path(key)
        tmp = target.with_suffix(target.suffix + ".tmp")
        written = 0
        try:
            async with await anyio.open_file(tmp, "wb") as handle:
                async for chunk in chunks:
                    written += len(chunk)
                    if written > max_bytes:
                        raise TooLargeError(f"body exceeds {max_bytes} bytes")
                    await handle.write(chunk)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        os.replace(tmp, target)
        return written

    def delete(self, key: str) -> None:
        self.path(key).unlink(missing_ok=True)

    def replace(self, source: str, target: str) -> None:
        """Put the file at ``source`` in the place of ``target``, in one step."""
        os.replace(self.path(source), self.path(target))

    def iter_keys(self, category: str) -> Iterator[str]:
        if category not in CATEGORIES:
            raise ValueError(f"unknown storage category {category!r}")
        for entry in sorted((self.root / category).iterdir()):
            if entry.is_file() and not entry.name.endswith(".tmp"):
                yield f"{category}/{entry.name}"

    def copy_in(self, source: Path, key: str) -> int:
        """Copy an existing file into storage, there under its key only when it is whole; returns its size."""
        target = self.path(key)
        tmp = target.with_suffix(target.suffix + ".tmp")
        shutil.copyfile(source, tmp)
        os.replace(tmp, target)
        return target.stat().st_size


def delete_geometry(storage: LocalStorage, model_id: str) -> int:
    """Delete the geometry records of a model or an extract, the facts beside them and the glTF files built from
    them. Returns how many files went. A file
    that cannot be removed, as one a download holds open on Windows, stays and is named in the log, and the model's
    other files still go."""
    gone = 0
    for key in list(storage.iter_keys("geometry")):
        if key.startswith(f"geometry/{model_id}."):
            try:
                storage.delete(key)
            except OSError as exc:
                log.warning("geometry_file_left", model_id=model_id, storage_key=key, error_type=type(exc).__name__)
                continue
            gone += 1
    return gone
