# This file was generated with the assistance of an AI coding tool.
"""The fixed address of a type library or an IDS (F331, ADR 0050): it gives the version its publisher opened last.

The address is written in the file itself, so it is made before anything is open, and answers 404 until a version is and
again when none is. With ``every_version`` each later version is opened as it is made, once one has been opened by
hand: the notice of the names in the file and the choice of the licence are that first decision's.
"""

from __future__ import annotations

from typing import Any

from dataregium.ids import new_id
from dataregium.postgres.database import Postgres, Tx
from dataregium.timeutil import now_iso

#: The address of a document ($1) or of an uploaded library ($2), with the version it gives now.
FIND = """
SELECT a.id, a.every_version, a.made_at, o.id AS open_id, o.version_index, o.title, o.sha256, o.licence, o.opened_at
FROM open_addresses a
LEFT JOIN LATERAL (
    SELECT f.* FROM opened_files f WHERE f.document_id = a.document_id OR f.library_id = a.library_id
    ORDER BY f.opened_at COLLATE "C" DESC, f.version_index DESC LIMIT 1
) o ON true
WHERE a.document_id = $1 OR a.library_id = $2
"""
PUT = """
INSERT INTO open_addresses (id, document_id, library_id, every_version, made_at, made_by)
VALUES ($1, $2, $3, $4, $5, $6)
"""
CHANGE = """
UPDATE open_addresses SET every_version = $3, made_by = $4 WHERE document_id = $1 OR library_id = $2 RETURNING id
"""
REMOVE = "DELETE FROM open_addresses WHERE document_id = $1 OR library_id = $2 RETURNING id"
#: Whether the document is one an address is for: an IDS, or one of its project's type libraries.
SUITS = """
SELECT 1 FROM documents d
WHERE d.document_id = $1
  AND (EXISTS (SELECT 1 FROM type_libraries l WHERE l.document_id = d.document_id)
       OR lower((SELECT v.file_name FROM document_versions v WHERE v.document_id = d.document_id
                 ORDER BY v.version_index DESC LIMIT 1)) LIKE '%.ids')
"""
#: The one statement that begins at no user: the address's id is the whole of what the caller has.
LATEST = """
SELECT f.* FROM open_addresses a
JOIN opened_files f ON f.document_id = a.document_id OR f.library_id = a.library_id
WHERE a.id = $1
ORDER BY f.opened_at COLLATE "C" DESC, f.version_index DESC LIMIT 1
"""
#: A new version opened as the one opened last is, where the publisher chose every version.
FOLLOW_DOCUMENT = """
INSERT INTO open_files (id, project_id, version_id, title, licence, opened_at, opened_by)
SELECT $1, f.project_id, $3, f.title, f.licence, $4, a.made_by
FROM open_addresses a JOIN opened_files f ON f.document_id = a.document_id
WHERE a.document_id = $2 AND a.every_version
ORDER BY f.opened_at COLLATE "C" DESC, f.version_index DESC LIMIT 1
RETURNING opened_by
"""
FOLLOW_LIBRARY = """
INSERT INTO open_files (id, library_id, library_version, title, licence, opened_at, opened_by)
SELECT $1, f.library_id, $3, f.title, f.licence, $4, a.made_by
FROM open_addresses a JOIN opened_files f ON f.library_id = a.library_id
WHERE a.library_id = $2 AND a.every_version
ORDER BY f.opened_at COLLATE "C" DESC, f.version_index DESC LIMIT 1
RETURNING opened_by
"""


async def find(database: Postgres, *, document_id: str | None = None, library_id: str | None = None) -> Any:
    return await database.one(FIND, document_id, library_id)


async def suits(database: Postgres, document_id: str) -> bool:
    return await database.one(SUITS, document_id) is not None


async def put(
    database: Postgres,
    *,
    every_version: bool,
    username: str,
    document_id: str | None = None,
    library_id: str | None = None,
) -> None:
    """Make the address, or change whether it gives every version; its id stays, as it is written in files."""

    async def work(tx: Tx) -> None:
        if await tx.one(CHANGE, document_id, library_id, every_version, username) is None:
            await tx.execute(PUT, new_id(), document_id, library_id, every_version, now_iso(), username)

    await database.write(work)


async def remove(database: Postgres, *, document_id: str | None = None, library_id: str | None = None) -> bool:
    return await database.one(REMOVE, document_id, library_id) is not None


async def latest(database: Postgres, address_id: str) -> dict[str, Any] | None:
    """The version opened last at the address, for anyone."""
    return await database.one(LATEST, address_id)


async def follow_document(tx: Tx, document_id: str, version_id: str) -> str | None:
    """Open a document's new version where every one is opened, for as long as the document is one an address is for;
    the username that decided it, or None."""
    if await tx.one(SUITS, document_id) is None:
        return None
    row = await tx.one(FOLLOW_DOCUMENT, new_id(), document_id, version_id, now_iso())
    return str(row["opened_by"]) if row else None


async def follow_library(tx: Tx, library_id: str, version_index: int) -> bool:
    return await tx.one(FOLLOW_LIBRARY, new_id(), library_id, version_index, now_iso()) is not None


async def address_form(
    database: Postgres, data: Any, username: str, *, fits: bool = True, **which: str
) -> tuple[str, dict[str, Any]] | None:
    """What the page's form does with the fixed address: the event and its details, or None when nothing changed. One
    of a document it does not fit any more (``fits``) can be stopped and removed, not made or begun again."""
    if data.get("action") == "address":
        every = data.get("every_version") == "yes"
        if every and data.get("confirm_every") != "yes":
            return None
        if not fits and (every or await find(database, **which) is None):
            return None
        await put(database, every_version=every, username=username, **which)
        return "open_address", {"every_version": every}
    if data.get("action") == "no_address" and await remove(database, **which):
        return "open_address_removed", {}
    return None


def described(public_url: str, row: dict[str, Any] | None) -> dict[str, Any] | None:
    """An address, as :data:`FIND` reads it, with the version it gives now in ``open``."""
    if row is None:
        return None
    base = f"{public_url.rstrip('/')}/open"
    url = f"{base}/latest/{row['id']}"
    now = {name: row[name] for name in ("version_index", "title", "licence", "sha256", "opened_at")}
    return {
        **{name: row[name] for name in ("id", "every_version", "made_at")},
        "url": url,
        "about_url": f"{url}/about",
        "open": None if row["open_id"] is None else {**now, "url": f"{base}/{row['open_id']}"},
    }


# ---- a version of an uploaded library, opened as a document's is (ADR 0046) -------------------------------------------

#: An uploaded library of an organisation or of one of its assets, with the user's role there.
KEEPER = """
SELECT m.role FROM organisation_members m JOIN type_libraries l ON l.organisation_id = m.organisation_id
WHERE m.user_id = $1 AND l.id = $2 AND l.level IN ('organisation', 'asset')
"""
LIBRARY_VERSION = """
SELECT v.library_id, v.version_index, v.file_name, v.storage_key, l.name
FROM type_library_versions v JOIN type_libraries l ON l.id = v.library_id
WHERE v.library_id = $1 AND v.version_index = $2
"""
LIBRARY_OPEN = "SELECT * FROM opened_files WHERE library_id = $1 AND version_index = $2"
OPEN_LIBRARY = """
INSERT INTO open_files (id, library_id, library_version, title, licence, opened_at, opened_by)
VALUES ($1, $2, $3, $4, $5, $6, $7) ON CONFLICT (library_id, library_version) DO NOTHING RETURNING id
"""
OPEN_OF_LIBRARY = """
SELECT * FROM opened_files WHERE library_id = $1 AND version_index <> $2 ORDER BY version_index DESC
"""
WITHDRAW_LIBRARY = "DELETE FROM open_files WHERE library_id = $1 AND library_version = $2 RETURNING id"


async def open_library(database: Postgres, row: dict[str, Any], *, title: str, licence: str, username: str) -> bool:
    """Make the version ``row``, of :data:`LIBRARY_VERSION`, openly available; False when it already is."""
    named = (row["library_id"], row["version_index"])
    return await database.one(OPEN_LIBRARY, new_id(), *named, title[:255], licence, now_iso(), username) is not None


async def withdraw_library(database: Postgres, library_id: str, version_index: int) -> bool:
    return await database.one(WITHDRAW_LIBRARY, library_id, version_index) is not None
