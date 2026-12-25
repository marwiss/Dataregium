# This file was generated with the assistance of an AI coding tool.
"""What the checks found in a file, kept by its content (F293 a, step 2).

The key is the SHA-256 of the file as it was checked and of everything the result depends on, which
``IfcGraphService`` puts together; a result is the project's own and never answers for another project. It expires: what
a check asks of the world outside, such as bSDD, may have a new answer by then.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from dataregium.postgres.database import Postgres
from dataregium.timeutil import later_iso, now_iso

KEPT_SECONDS = 30 * 86_400
ASKED_SECONDS = 86_400  # with bSDD, whose dictionaries change without the server being told

FIND = "SELECT fields FROM check_results WHERE project_id = $1 AND content_key = $2 AND expires_at > $3"
KEEP = """
INSERT INTO check_results (project_id, content_key, fields, created_at, expires_at)
SELECT p.project_id, $2, $3::jsonb, $4, $5 FROM projects p WHERE p.project_id = $1
ON CONFLICT (content_key)
DO UPDATE SET fields = excluded.fields, created_at = excluded.created_at, expires_at = excluded.expires_at
"""


def content_key(project_id: str, facts: dict[str, Any]) -> str:
    """One key of the project, a file's sum and what checks it."""
    return hashlib.sha256(json.dumps([project_id, facts], sort_keys=True).encode("utf-8")).hexdigest()


async def find(postgres: Postgres, project_id: str, key: str) -> dict[str, Any] | None:
    row = await postgres.one(FIND, project_id, key, now_iso())
    return dict(row["fields"]) if row else None


async def keep(postgres: Postgres, project_id: str, key: str, fields: dict[str, Any], seconds: int) -> None:
    await postgres.execute(KEEP, project_id, key, fields, now_iso(), later_iso(seconds))
