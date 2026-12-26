# This file was generated with the assistance of an AI coding tool.
"""A version that a project's manager has made openly available (B-142, ADR 0046).

It takes a decision on that very version, with a licence, and holds for no later one. The address carries a random id;
whoever has it reads the title, the licence and the checksum, and fetches the file. Nothing else of the project is told:
not its name, its members or the document's ids. A withdrawal ends it, but copies already fetched remain.
"""

from __future__ import annotations

import re
from typing import IO, Any

from dataregium.documents.revisions import journal
from dataregium.documents.schemas import DocumentMetadataEntry
from dataregium.documents.step import MAX_LINE
from dataregium.documents.trash import LOCK
from dataregium.ids import new_id
from dataregium.postgres.database import Postgres, Tx
from dataregium.settings import Settings
from dataregium.timeutil import now_iso

MOST = 1000  # how many the list gives
TITLE = 255  # characters
#: The licences a file is opened under, by their SPDX ids, and where each is read.
LICENCES = {
    "CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/",
    "CC-BY-SA-4.0": "https://creativecommons.org/licenses/by-sa/4.0/",
    "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
}

VERSION = "SELECT id FROM document_versions WHERE document_id = $1 AND version_index = $2"
ADD = """
INSERT INTO open_files (id, project_id, version_id, title, licence, opened_at, opened_by)
VALUES ($1, $2, $3, $4, $5, $6, $7) ON CONFLICT (version_id) DO NOTHING RETURNING id
"""
REMOVE = """
DELETE FROM open_files o USING document_versions v
WHERE v.id = o.version_id AND o.project_id = $1 AND v.document_id = $2 AND v.version_index = $3
RETURNING o.id
"""
LISTED = """
SELECT o.id, o.title, o.licence, o.opened_at, o.opened_by, v.document_id, v.version_index, v.file_name,
       v.size_in_bytes, v.sha256
FROM open_files o JOIN document_versions v ON v.id = o.version_id JOIN documents d ON d.document_id = v.document_id
WHERE o.project_id = $1 AND ($2::text IS NULL OR v.document_id = $2) AND ($3::integer IS NULL OR v.version_index = $3)
ORDER BY o.opened_at COLLATE "C" DESC, o.id
LIMIT $4
"""
#: The one statement that begins at no user: the id is the whole of what the caller has.
OPEN = "SELECT * FROM opened_files WHERE id = $1"
#: What a version's metadata says while it is open.
OF_VERSION = "SELECT id, licence FROM open_files WHERE version_id = $1"


async def put(
    database: Postgres,
    project_id: str,
    document_id: str,
    version_index: int,
    *,
    title: str,
    licence: str,
    username: str,
) -> str | None:
    """Make the version openly available and return its id; None when it already is or the project has no such one."""

    async def work(tx: Tx) -> str | None:
        if await tx.one(LOCK, project_id, document_id) is None:  # held against the trash, which locks it too
            return None
        version = await tx.one(VERSION, document_id, version_index)
        if version is None:
            return None
        made = await tx.one(ADD, new_id(), project_id, version["id"], title, licence, now_iso(), username)
        if made is None:
            return None
        await journal(tx, document_id, username, "made_open", version_index=version_index)
        return str(made["id"])

    return await database.write(work)


async def withdraw(database: Postgres, project_id: str, document_id: str, version_index: int, username: str) -> bool:
    """End the version's open access; False when it had none."""

    async def work(tx: Tx) -> bool:
        if await tx.one(REMOVE, project_id, document_id, version_index) is None:
            return False
        await journal(tx, document_id, username, "withdrawn", version_index=version_index)
        return True

    return await database.write(work)


async def listed(
    database: Postgres, project_id: str, document_id: str | None = None, version_index: int | None = None
) -> list[dict[str, Any]]:
    """What the project has made openly available, the latest first, or whether one of its versions is."""
    return [dict(row) for row in await database.run(LISTED, project_id, document_id, version_index, MOST)]


async def opened(database: Postgres, open_id: str) -> dict[str, Any] | None:
    """The open file with that id, for anyone."""
    rows = await database.run(OPEN, open_id)
    return dict(rows[0]) if rows else None


async def metadata(database: Postgres | None, settings: Settings, version_id: str) -> list[DocumentMetadataEntry]:
    """What a version's metadata says while anyone may fetch it, so that whoever uploaded it knows (F331 b)."""
    if database is None or not settings.open_files_on:
        return []
    row = await database.one(OF_VERSION, version_id)
    if row is None:
        return []
    url = f"{settings.public_url.rstrip('/')}/open/{row['id']}"
    return [
        DocumentMetadataEntry(name="open_url", value=[url], data_type="string"),
        DocumentMetadataEntry(name="open_licence", value=[str(row["licence"])], data_type="string"),
    ]


# ---- what a file says of people -------------------------------------------------------------------------------------

MOST_NAMED = 50
_HEADER = 1 << 16  # the most of a file's start searched for its FILE_NAME
_TEXT = rb"'(?:[^']|'')*'"
_FILE_NAME = re.compile(
    rb"FILE_NAME\s*\(\s*" + _TEXT + rb"\s*,\s*" + _TEXT + rb"\s*,\s*\(((?:[^')]|" + _TEXT + rb")*)\)", re.IGNORECASE
)
_PERSON = re.compile(rb"^\s*#[0-9]+\s*=\s*IFC(?:PERSON|TELECOMADDRESS)\s*\((.*)", re.IGNORECASE | re.DOTALL)
_STRING = re.compile(_TEXT)
_WIDE = re.compile(r"\\X([24])\\([0-9A-Fa-f]*)\\X0\\")
_NARROW = re.compile(r"\\X\\([0-9A-Fa-f]{2})")
#: What programs write where nobody is named, the neutral user of ifc-model-ops among them.
_NOBODY = frozenset({"", "user", "unknown", "undefined", "none", "nobody", "author", "office", "home", "n/a", "-"})


def _wide(found: re.Match[str]) -> str:
    try:
        return bytes.fromhex(found.group(2)).decode("utf-16-be" if found.group(1) == "2" else "utf-32-be", "replace")
    except ValueError:
        return found.group(0)


def _read(raw: bytes) -> str:
    """A STEP string (ISO 10303-21) as text."""
    text = raw[1:-1].decode("utf-8", "replace").replace("''", "'")
    text = _NARROW.sub(lambda found: chr(int(found.group(1), 16)), _WIDE.sub(_wide, text))
    return " ".join(text.split())


def people(stream: IO[bytes]) -> list[str]:
    """The names and contact details an IFC file in STEP gives, at most ``MOST_NAMED``: its header's authors, its
    persons and the addresses for telephone and e-mail, one instance a line as programs write them. A help for the one
    who decides, and no proof that a file without any says nothing of anyone. Blocking: run it in a thread."""
    found: dict[str, None] = {}

    def take(raw: bytes) -> None:
        words = [_read(one) for one in _STRING.findall(raw)]
        if text := " ".join(word for word in words if word.lower() not in _NOBODY)[:200]:
            found[text] = None

    if header := _FILE_NAME.search(stream.read(_HEADER)):
        take(header.group(1))
    stream.seek(0)
    while len(found) < MOST_NAMED and (line := stream.readline(MAX_LINE)):
        if match := _PERSON.match(line):
            take(match.group(1))
    return list(found)
