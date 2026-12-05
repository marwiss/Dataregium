# This file was generated with the assistance of an AI coding tool.
"""Type libraries a change set may take types from (ADR 0038, F260, F261 a; PLAN 12).

A library is an IFC file of types. ifc-model-ops's ``append_type``, ``update_type`` and ``lift_type`` name one by its
id (``library``), and the server opens it only when the proposer reaches it from the change set's container: a
project's library from every file of the project, a team's from the team's files, a file's from that file alone. A
project's, a team's and a file's library is a container of the project, read at the latest version the member sees.
Every lookup starts at the user's membership; an id that is unknown, unseen or not reached from the container is
refused alike, so that nothing is learnt of other libraries. The server's, an organisation's and a user's libraries
are uploaded files, and come in a later step.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from opencde.ids import is_uuid, normalize_guid
from opencde.timeutil import now_iso

if TYPE_CHECKING:
    from opencde.postgres.database import Postgres, Tx

#: The operations that read a library, and the most libraries one change set may name.
READING = ("append_type", "update_type", "lift_type")
MAX_PER_CHANGE_SET = 8
#: The levels a container of the project is a library at, and the most libraries one project keeps.
CONTAINER_LEVELS = ("project", "team", "file")
MAX_PER_PROJECT = 200
#: The most types read from one library's version; a library with more is listed with the first ones.
MAX_TYPES = 5000
TEXT = 255

#: The container-held libraries a member reaches: the project's always, and with container $3 (which the member must
#: see) the file's linked to it and the team's of its team. Each with its latest version the member sees, an IFC file,
#: and its types when they have been read. $4 is one library's id, or NULL for all.
REACHED = """
SELECT l.id AS library_id, l.level, l.team_id, l.container_id, d.document_id, d.title AS name, v.version_index,
       v.file_name, v.storage_key, v.creation_date AS updated_at, t.types
FROM memberships m
JOIN type_libraries l ON l.project_id = m.project_id AND l.document_id IS NOT NULL
JOIN documents d ON d.document_id = l.document_id AND d.project_id = m.project_id
JOIN LATERAL (
    SELECT x.version_index, x.file_name, x.storage_key, x.creation_date FROM document_versions x
    WHERE x.document_id = d.document_id AND version_visible(x.revision_id, d.team_id, m.role, m.user_id)
    ORDER BY x.version_index DESC LIMIT 1
) v ON true
LEFT JOIN type_library_types t ON t.document_id = d.document_id AND t.version_index = v.version_index
WHERE m.user_id = $1 AND m.project_id = $2 AND ($4::text IS NULL OR l.id = $4)
  AND container_visible(d.document_id, d.team_id, m.role, m.user_id)
  AND (lower(v.file_name) LIKE '%.ifc' OR lower(v.file_name) LIKE '%.ifczip')
  AND (l.level = 'project' OR EXISTS (
        SELECT 1 FROM documents c
        WHERE c.document_id = $3 AND c.project_id = m.project_id
          AND container_visible(c.document_id, c.team_id, m.role, m.user_id)
          AND ((l.level = 'file' AND l.container_id = c.document_id)
               OR (l.level = 'team' AND l.team_id = c.team_id))))
ORDER BY CASE l.level WHEN 'file' THEN 0 WHEN 'team' THEN 1 ELSE 2 END, d.title COLLATE "C", l.id
"""
#: One library of the project as its keeper sees it, whatever container it is reached from: to remove it.
ONE = """
SELECT l.id AS library_id, l.level, l.team_id, l.container_id, l.document_id
FROM memberships m JOIN type_libraries l ON l.project_id = m.project_id
WHERE m.user_id = $1 AND m.project_id = $2 AND l.id = $3
"""
ADD = """
INSERT INTO type_libraries (id, level, project_id, team_id, container_id, document_id, added_by, added_at)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
ON CONFLICT DO NOTHING
RETURNING id
"""
SAME = """
SELECT id FROM type_libraries
WHERE level = $1 AND document_id = $2 AND coalesce(team_id, '') = coalesce($3::text, '')
  AND coalesce(container_id, '') = coalesce($4::text, '')
"""
COUNT = "SELECT count(*) AS n FROM type_libraries WHERE project_id = $1"
REMOVE = "DELETE FROM type_libraries WHERE id = $1 AND project_id = $2"
#: Whether the member is the team's responsible (a team of the project).
RESPONSIBLE = """
SELECT 1 FROM teams t JOIN memberships m ON m.project_id = t.project_id AND m.user_id = $1
WHERE t.id = $3 AND t.project_id = $2 AND t.responsible_user_id = $1
"""
TEAM_IN_PROJECT = "SELECT 1 FROM teams WHERE id = $1 AND project_id = $2"
TYPES_KEEP = """
INSERT INTO type_library_types (document_id, version_index, types, read_at) VALUES ($1, $2, $3, $4)
ON CONFLICT DO NOTHING
"""


class LibraryRefused(Exception):
    """A library a change set names that the proposer does not reach from its container; said alike for every cause."""

    def __init__(self) -> None:
        super().__init__(
            "library names no type library this file reaches: give the id of one that GET …/type-libraries lists "
            "for the container"
        )


async def check(
    database: Postgres | None, user_id: str, project_id: str, container_id: str, ops: list[Any] | None
) -> None:
    """Raises :class:`LibraryRefused` when the operations name a library the member does not reach from the
    container, or any library where the server keeps no data of its own in PostgreSQL."""
    names = named(ops)
    if not names:
        return
    if database is None:
        raise LibraryRefused()
    await reach(database, user_id, project_id, container_id, names)


def named(ops: list[Any] | None) -> list[str]:
    """The libraries the operations name, each once, in their order."""
    found: list[str] = []
    for op in ops or []:
        if isinstance(op, dict) and op.get("tool") in READING and isinstance(op.get("library"), str):
            name = op["library"].strip()
            if name and name not in found:
                found.append(name)
    return found


async def reached(
    database: Postgres | Tx, user_id: str, project_id: str, container_id: str | None, library_id: str | None = None
) -> list[dict[str, Any]]:
    """The libraries the member reaches, as :data:`REACHED` reads them."""
    return await database.run(REACHED, user_id, project_id, container_id, library_id)


async def reach(
    database: Postgres | Tx, user_id: str, project_id: str, container_id: str, names: list[str]
) -> dict[str, dict[str, Any]]:
    """The libraries ``names`` gives, each as :data:`REACHED` reads it, keyed by the name as given; raises
    :class:`LibraryRefused` for any the member does not reach from the container, or for too many."""
    if not names:
        return {}
    if len(names) > MAX_PER_CHANGE_SET:
        raise LibraryRefused()
    rows = {row["library_id"]: row for row in await reached(database, user_id, project_id, container_id)}
    out: dict[str, dict[str, Any]] = {}
    for name in names:
        row = rows.get(normalize_guid(name)) if is_uuid(name) else None
        if row is None:
            raise LibraryRefused()
        out[name] = row
    return out


def described(row: dict[str, Any], base: str) -> dict[str, Any]:
    """A library as the list gives it."""
    types = row.get("types")
    return {
        "id": row["library_id"],
        "level": row["level"],
        "name": row["name"],
        "version": row["version_index"],
        "types": len(types) if isinstance(types, list) else None,
        "updated_at": row["updated_at"],
        "document_id": row["document_id"],
        "team_id": row["team_id"],
        "container_id": row["container_id"],
        "links": {"types": f"{base}/type-libraries/{row['library_id']}/types"},
    }


def address(base: str, row: dict[str, Any]) -> str:
    """The library's stable address with its version, written as the origin of a type taken from it."""
    return f"{base}/type-libraries/{row['library_id']}?version={row['version_index']}"


def types_of(found: Any) -> list[dict[str, Any]]:
    """The worker's types, each checked and cut, at most :data:`MAX_TYPES`."""

    def text(value: Any) -> str | None:
        return str(value)[:TEXT] if isinstance(value, str) and value else None

    out = []
    for item in found if isinstance(found, list) else []:
        if isinstance(item, dict) and isinstance(item.get("guid"), str):
            out.append(
                {
                    "guid": item["guid"][:22],
                    "name": text(item.get("name")),
                    "ifc_class": text(item.get("ifc_class")),
                    "predefined_type": text(item.get("predefined_type")),
                    "description": text(item.get("description")),
                }
            )
    return out[:MAX_TYPES]


async def keep_types(database: Postgres, document_id: str, version_index: int, types: list[dict[str, Any]]) -> None:
    await database.execute(TYPES_KEEP, document_id, version_index, types, now_iso())
