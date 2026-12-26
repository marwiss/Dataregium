# This file was generated with the assistance of an AI coding tool.
"""What each version of an IFC document changed since the IFC version before it (F300 d), in PostgreSQL alone: one row
per version, kept as long as the version. The first version's lists every element as added.
"""

from __future__ import annotations

from typing import Any

from dataregium.postgres.database import Postgres
from dataregium.timeutil import now_iso

#: The form of the kept comparisons: raised when what is compared changes, so that the server makes them again.
FORM = 5  # 2: unit_scale, moved, host and replaced; 3: unread; 4: replaced_unsure; 5: why in replaced
MAX_VERSIONS = 500  # the latest versions an element's history reaches

#: The newest version without a comparison of this form, and the IFC version before it. ``.ifczip`` is IFC too.
MISSING = """
SELECT v.id, v.storage_key, v.file_name, v.commit, v.document_id, v.version_index, d.project_id,
       p.version_index AS from_index, p.storage_key AS from_key, p.file_name AS from_name, p.commit AS from_commit
FROM document_versions v
JOIN documents d ON d.document_id = v.document_id
LEFT JOIN version_diffs x ON x.version_id = v.id AND x.form = $1
LEFT JOIN LATERAL (
    SELECT o.version_index, o.storage_key, o.file_name, o.commit FROM document_versions o
    WHERE o.document_id = v.document_id AND o.version_index < v.version_index
      AND lower(o.file_name) SIMILAR TO '%.(ifc|ifczip)'
    ORDER BY o.version_index DESC LIMIT 1
) p ON true
WHERE x.version_id IS NULL AND lower(v.file_name) SIMILAR TO '%.(ifc|ifczip)'
ORDER BY v.creation_date COLLATE "C" DESC, v.version_index DESC LIMIT 1
"""
KEEP = """
INSERT INTO version_diffs (version_id, from_index, form, guids, report, error, created_at)
SELECT v.id, $2, $3, $4, $5, $6, $7 FROM document_versions v WHERE v.id = $1
ON CONFLICT (version_id) DO UPDATE SET from_index = excluded.from_index, form = excluded.form, guids = excluded.guids,
    report = excluded.report, error = excluded.error, created_at = excluded.created_at
"""
FIND = """
SELECT report FROM version_diffs WHERE version_id = $1 AND from_index = $2 AND form = $3 AND report IS NOT NULL
"""
#: The versions of a document the user sees. A comparison with a version the user does not see says nothing here.
HISTORY = """
SELECT v.version_index, v.version_number, v.commit, v.creation_date, v.author, x.version_id IS NOT NULL AS compared,
       x.error IS NOT NULL OR NOT s.seen AS untold, CASE WHEN s.seen AND $3 = ANY(x.guids) THEN x.report END AS report
FROM memberships m
JOIN documents d ON d.project_id = m.project_id
JOIN document_versions v ON v.document_id = d.document_id
LEFT JOIN version_diffs x ON x.version_id = v.id AND x.form = $4
CROSS JOIN LATERAL (
    SELECT x.from_index IS NULL OR index_visible(d.document_id, x.from_index, m.role, m.user_id) AS seen
) s
WHERE m.user_id = $1 AND d.document_id = $2 AND lower(v.file_name) SIMILAR TO '%.(ifc|ifczip)'
  AND index_visible(d.document_id, v.version_index, m.role, m.user_id)
ORDER BY v.version_index DESC LIMIT $5
"""


async def missing(postgres: Postgres) -> dict[str, Any] | None:
    return await postgres.one(MISSING, FORM)


async def keep(
    postgres: Postgres, version_id: str, from_index: int | None, guids: list[str], report: str | None, error: str | None
) -> None:
    await postgres.execute(KEEP, version_id, from_index, FORM, guids, report, error, now_iso())


async def find(postgres: Postgres, version_id: str, from_index: int) -> str | None:
    """The kept comparison of a version with ``from_index``, packed; None when that is not the version before it."""
    row = await postgres.one(FIND, version_id, from_index, FORM)
    return str(row["report"]) if row else None


async def history(postgres: Postgres, *, user_id: str, document_id: str, guid: str) -> list[dict[str, Any]]:
    """The versions the user sees, the oldest first, each with its packed comparison when it names ``guid``."""
    return (await postgres.run(HISTORY, user_id, document_id, guid, FORM, MAX_VERSIONS))[::-1]
