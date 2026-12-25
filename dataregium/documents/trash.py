# This file was generated with the assistance of an AI coding tool.
"""The trash for documents that ended up in the wrong place (F312 a, ADR 0045).

A manager puts a document there and takes it back. While it is there no other statement finds it: ``documents`` is a
view without the trash (migration 0044), and only this module and what belongs to a whole project read
``document_rows``. Everything about the document stays as it was, its versions, checksums, journal and issues, and is
there again when it is taken back. What the project has published, had decided, handed over or made openly available stays, and so does a file
of requirements that a team or a requirement is checked against.
"""

from __future__ import annotations

from typing import Any

from dataregium.documents.revisions import journal
from dataregium.postgres.database import Postgres, Tx
from dataregium.timeutil import now_iso

REASON = 1000  # characters
MOST = 1000  # how many the list gives

#: What keeps each of the documents out of the trash, the first that holds.
KEPT = """
SELECT d.document_id, CASE
    WHEN EXISTS (SELECT 1 FROM container_locks k
                 WHERE k.document_id = d.document_id AND k.user_id <> $3 AND k.expires_at > $4) THEN 'locked'
    WHEN EXISTS (SELECT 1 FROM publications p JOIN document_versions v ON v.id = p.version_id
                 WHERE v.document_id = d.document_id)
      OR EXISTS (SELECT 1 FROM document_revisions r WHERE r.document_id = d.document_id AND r.state = 'published')
        THEN 'published'
    WHEN EXISTS (SELECT 1 FROM revision_decisions x WHERE x.document_id = d.document_id) THEN 'decided'
    WHEN EXISTS (SELECT 1 FROM handover_containers h WHERE h.document_id = d.document_id) THEN 'handed_over'
    WHEN EXISTS (SELECT 1 FROM open_files o JOIN document_versions v ON v.id = o.version_id
                 WHERE v.document_id = d.document_id) THEN 'open'
    WHEN EXISTS (SELECT 1 FROM teams t WHERE t.ids_document_id = d.document_id)
      OR EXISTS (SELECT 1 FROM information_requirements q WHERE q.ids_document_id = d.document_id)
        THEN 'in_use'
END AS reason
FROM documents d WHERE d.project_id = $1 AND d.document_id = ANY($2::text[])
"""
LOCK = "SELECT document_id FROM documents WHERE project_id = $1 AND document_id = $2 FOR UPDATE"
PUT = """
UPDATE document_rows SET trashed_at = $3, trashed_by = $4, trash_reason = $5
WHERE project_id = $1 AND document_id = $2 AND trashed_at IS NULL
RETURNING document_id
"""
BACK = """
UPDATE document_rows SET trashed_at = NULL, trashed_by = NULL, trash_reason = NULL
WHERE project_id = $1 AND document_id = $2 AND trashed_at IS NOT NULL
RETURNING document_id
"""
LISTED = """
SELECT d.document_id, d.title, d.information_id, d.trashed_at, d.trashed_by, d.trash_reason AS reason,
       v.file_name, count(w.id) AS versions, coalesce(sum(w.size_in_bytes), 0)::bigint AS size_in_bytes
FROM document_rows d
LEFT JOIN document_versions v ON v.document_id = d.document_id AND v.version_index = d.latest_index
LEFT JOIN document_versions w ON w.document_id = d.document_id
WHERE d.project_id = $1 AND d.trashed_at IS NOT NULL
GROUP BY d.document_id, v.file_name
ORDER BY d.trashed_at COLLATE "C" DESC, d.document_id
LIMIT $2
"""

MESSAGES = {
    "locked": "Someone else is working on this document",
    "published": "A published document is not put in the trash",
    "decided": "A document that an authority has decided on is not put in the trash",
    "handed_over": "A document that has been handed over is not put in the trash",
    "open": "A document that is openly available is not put in the trash; withdraw it first",
    "in_use": "Models are checked against this document; take it out of the team or the requirement first",
}


class Kept(ValueError):
    """The document is not put in the trash; ``reason`` is one of ``MESSAGES``."""

    def __init__(self, reason: str) -> None:
        super().__init__(MESSAGES[reason])
        self.reason = reason


class Taken(ValueError):
    """Another container has the document's information identifier by now."""


async def kept(database: Postgres | Tx, project_id: str, documents: list[str], user_id: str) -> dict[str, str]:
    """Why, by id, those of the documents are not put in the trash that a manager may not put there now."""
    if not documents:
        return {}
    rows = await database.run(KEPT, project_id, documents, user_id, now_iso())
    return {row["document_id"]: row["reason"] for row in rows if row["reason"]}


async def put(
    database: Postgres, project_id: str, document_id: str, *, user_id: str, username: str, reason: str | None
) -> bool:
    """Put the project's document in the trash; False when the project has no such document outside it."""

    async def work(tx: Tx) -> bool:
        if await tx.one(LOCK, project_id, document_id) is None:
            return False
        if reasons := await kept(tx, project_id, [document_id], user_id):
            raise Kept(reasons[document_id])
        await journal(tx, document_id, username, "trashed", reason=reason)
        return await tx.one(PUT, project_id, document_id, now_iso(), username, reason) is not None

    return await database.write(work)


async def take_back(database: Postgres, project_id: str, document_id: str, username: str) -> bool:
    """Take the document out of the trash; False when it is not there."""

    async def work(tx: Tx) -> bool:
        if await tx.one(BACK, project_id, document_id) is None:
            return False
        await journal(tx, document_id, username, "restored")
        return True

    try:
        return await database.write(work)
    except Exception as exc:
        if not any(kind.__name__ == "UniqueViolationError" for kind in type(exc).__mro__):
            raise
        raise Taken("Another container has this information identifier") from None


async def listed(database: Postgres, project_id: str) -> list[dict[str, Any]]:
    """What is in the project's trash, the latest first."""
    return [dict(row) for row in await database.run(LISTED, project_id, MOST)]
