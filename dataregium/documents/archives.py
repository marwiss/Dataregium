# This file was generated with the assistance of an AI coding tool.
"""The archive of a published version (F9 a), and when it need not be kept (F802 a).

An archive is made of its version's file, its name and the moment it was published, and of nothing else, so that it
can be made again. Where ``DATAREGIUM_GIT_FILES_KEPT_DAYS`` is set, the cleaner's round takes away the archive of a version
nobody has signed, once it has not been downloaded for that many days and making it again gives the same bytes; the
download then makes it (:func:`present`). An archive of a signed version stays, as does one that comes out otherwise.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import os
import shutil
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from typing import TYPE_CHECKING, Any

from dataregium.ids import new_id
from dataregium.logging import get_logger
from dataregium.repos.reading import restore_record
from dataregium.storage import LocalStorage

if TYPE_CHECKING:
    from dataregium.postgres.database import Postgres
    from dataregium.repos.git import Git
    from dataregium.store.documents.versions import VersionRecord

log = get_logger(__name__)

DAY = 86_400
PAGE = 200
MAX_MADE = 50  # archives one round makes again to compare; the rest wait for the next
CHUNK = 1024 * 1024

#: The archives of the versions that nobody has signed, neither the version nor its revision, by id.
UNSIGNED = """
SELECT pub.id, pub.storage_key, pub.sha256, pub.published_at, v.file_name, v.storage_key AS source_key
FROM publications pub JOIN document_versions v ON v.id = pub.version_id
WHERE pub.id COLLATE "C" > $1
  AND NOT EXISTS (SELECT 1 FROM version_signatures s WHERE s.version_id = v.id)
  AND NOT EXISTS (SELECT 1 FROM revision_signatures r WHERE r.revision_id = v.revision_id)
ORDER BY pub.id COLLATE "C" LIMIT $2
"""
MADE_AGAIN = "UPDATE publications SET size_in_bytes = $2::bigint, sha256 = $3 WHERE id = $1"


def archive_names(file_name: str) -> tuple[str, str]:
    """The name of the file inside the archive, its last part only, and the archive's own name."""
    inner = PureWindowsPath(file_name).name or "document"  # a name with a folder or a drive never reaches the archive
    if inner.lower().endswith(".ifc"):
        return inner, inner[: -len(".ifc")] + ".ifczip"
    return inner, inner + ".zip"


def write_archive(
    storage: LocalStorage, source_key: str, key: str, inner: str, published_at: str, *, keep: bool = True
) -> tuple[int, str]:
    """The version's file zipped into storage under ``key``, with the archive's size and SHA-256; with ``keep`` off
    only those, and nothing is stored."""
    source, target = storage.path(source_key), storage.path(key)
    tmp = target.with_name(f"{target.name}.{new_id()}.tmp")
    entry = zipfile.ZipInfo(inner, datetime.fromisoformat(published_at).astimezone(UTC).timetuple()[:6])
    entry.compress_type = zipfile.ZIP_DEFLATED
    entry.create_system = 3  # the same on every system
    entry.external_attr = 0o644 << 16
    entry.file_size = source.stat().st_size  # so that a file over 4 GB is written as one
    try:
        with zipfile.ZipFile(tmp, "w") as archive, source.open("rb") as read, archive.open(entry, "w") as write:
            shutil.copyfileobj(read, write, CHUNK)
        with tmp.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        size = tmp.stat().st_size
        if keep:
            os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return size, digest


async def present(
    git: Git | None,
    storage: LocalStorage,
    postgres: Postgres | None,
    record: VersionRecord,
    publication: dict[str, Any],
) -> None:
    """Make the archive again when it is not in the storage. Another release of the compression may pack the same file
    in other bytes: the publication then says the size and the sum of what is handed out."""
    key = str(publication["storage_key"])
    path = storage.path(key)
    with contextlib.suppress(OSError):  # downloaded now: the round leaves it for as many days again
        os.utime(path)
    if path.is_file():
        return
    await restore_record(git, storage, record)
    inner, _ = archive_names(record.file_name)
    size, sha256 = await asyncio.to_thread(
        write_archive, storage, record.storage_key, key, inner, str(publication["published_at"])
    )
    if sha256 != publication["sha256"] and postgres is not None:
        await postgres.execute(MADE_AGAIN, publication["id"], size, sha256)
        log.warning("published_archive_differs", publication_id=publication["id"])
    log.info("published_archive_made_again", publication_id=publication["id"], bytes=size)


async def prune_archives(storage: LocalStorage, postgres: Postgres, days: float) -> int:
    """One round: the archives no signature holds that can be made again byte for byte. Returns how many went."""
    before = datetime.now(UTC).timestamp() - days * DAY
    removed = made = 0
    after = ""
    while made < MAX_MADE and (rows := await postgres.run(UNSIGNED, after, PAGE)):
        after = str(rows[-1]["id"])
        for row in rows:
            path = storage.path(str(row["storage_key"]))
            if made >= MAX_MADE or not _older(path, before) or not storage.exists(str(row["source_key"])):
                continue
            made += 1
            inner, _ = archive_names(str(row["file_name"]))
            args = (storage, str(row["source_key"]), str(row["storage_key"]), inner, str(row["published_at"]))
            try:
                _, sha256 = await asyncio.to_thread(write_archive, *args, keep=False)
                if sha256 != row["sha256"]:
                    os.utime(path)  # packed otherwise, as before 0.1.1: it stays, and is not tried again every round
                elif _older(path, before):  # nobody downloaded it meanwhile
                    path.unlink()
                    removed += 1
            except OSError as exc:
                log.warning("published_archive_left", publication_id=row["id"], error_type=type(exc).__name__)
    if removed:
        log.info("published_archives_removed", count=removed)
    return removed


def _older(path: Path, before: float) -> bool:
    return path.is_file() and path.stat().st_mtime <= before
