# This file was generated with the assistance of an AI coding tool.
"""The quantities and room boundaries that do not follow the forms in a version the server merged, in PostgreSQL alone:
one row per version, kept as long as the version.
"""

from __future__ import annotations

from typing import Any

from dataregium.postgres.database import Postgres
from dataregium.timeutil import now_iso

#: The newest version the server merged that has not been read, and the version it was merged with, the latest then. One
#: the client merged says its own base there, and what it holds is the client's to tell.
MISSING = """
SELECT v.id, v.storage_key, v.file_name, v.commit, v.document_id, d.project_id,
       o.storage_key AS from_key, o.file_name AS from_name, o.commit AS from_commit
FROM document_versions v
JOIN documents d ON d.document_id = v.document_id
CROSS JOIN LATERAL (
    SELECT max(e -> 'value' ->> 0) FILTER (WHERE e ->> 'name' = 'merged_with_version_index') AS latest,
           max(e -> 'value' ->> 0) FILTER (WHERE e ->> 'name' = 'base_version_index') AS base
    FROM jsonb_array_elements(v.metadata) e
) m
JOIN document_versions o ON o.document_id = v.document_id AND o.version_index = m.latest::integer
WHERE v.metadata @> '[{"name": "merged_with_version_index"}]' AND m.latest IS DISTINCT FROM m.base
  AND NOT EXISTS (SELECT 1 FROM version_stale_values x WHERE x.version_id = v.id)
ORDER BY v.creation_date COLLATE "C" DESC, v.version_index DESC LIMIT 1
"""
KEEP = """
INSERT INTO version_stale_values (version_id, count, elements, untried, untried_count, created_at)
SELECT v.id, $2, $3, $4, $5, $6 FROM document_versions v WHERE v.id = $1
ON CONFLICT (version_id) DO NOTHING
"""
FIND = "SELECT count, elements, untried, untried_count FROM version_stale_values WHERE version_id = $1"


async def missing(postgres: Postgres) -> dict[str, Any] | None:
    return await postgres.one(MISSING)


async def keep(
    postgres: Postgres,
    version_id: str,
    *,
    count: int | None,
    elements: list[str],
    untried: str | None,
    untried_count: int,
) -> None:
    await postgres.execute(KEEP, version_id, count, elements, untried, untried_count, now_iso())


async def find(postgres: Postgres, version_id: str) -> dict[str, Any] | None:
    """What was found of a version, which the caller has seen that the user sees; None before it is read."""
    return await postgres.one(FIND, version_id)
