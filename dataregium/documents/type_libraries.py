# This file was generated with the assistance of an AI coding tool.
"""Type libraries a change set may take types from (ADR 0038, F260, F261 a; PLAN 12).

A library is an IFC file of types. ifc-model-ops's ``append_type``, ``update_type`` and ``lift_type`` name one by its
id (``library``), and the server opens it only when the proposer reaches it from the change set's container: a
project's library from every file of the project, a team's from the team's files, a file's from that file alone. A
project's, a team's and a file's library is a container of the project, read at the latest version the member sees.
The server's (every project's files), an organisation's (the files of the projects linked to it), an asset's (the
files of the projects linked to that asset) and a user's (the files of every project the user is a member of, for that
user's change sets alone) are uploaded files with versions of their own, read at the latest. Every lookup starts at the user's membership; an id that is unknown, unseen or not
reached from the container is refused alike, so that nothing is learnt of other libraries.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from dataregium.ids import is_uuid, normalize_guid
from dataregium.timeutil import now_iso

if TYPE_CHECKING:
    from dataregium.postgres.database import Postgres, Tx

#: The operations that read a library, and the most libraries one change set may name.
READING = ("append_type", "update_type", "lift_type", "append_element", "append_flat")
MAX_PER_CHANGE_SET = 8
#: The levels a container of the project is a library at, and the most libraries one project keeps.
CONTAINER_LEVELS = ("project", "team", "file")
MAX_PER_PROJECT = 200
#: The levels of uploaded libraries, the most each keeps (the server, an organisation, an asset, a user), the most
#: versions of one library, the longest name and the largest file.
UPLOADED_LEVELS = ("server", "organisation", "asset", "user")
MAX_UPLOADED = {"server": 200, "organisation": 200, "asset": 100, "user": 20}
MAX_VERSIONS = 100
NAME = 200
MAX_BYTES = 200 * 1024 * 1024
#: The most bytes all the versions of one owner's libraries hold together.
MAX_TOTAL_BYTES = {"server": 10 * 1024**3, "organisation": 5 * 1024**3, "asset": 2 * 1024**3, "user": 500 * 1024**2}
#: The most types read from one library's version; a library with more is listed with the first ones.
MAX_TYPES = 5000
TEXT = 255

#: The libraries a member reaches. Of the containers: the project's always, and with container $3 (which the member
#: must see) the file's linked to it and the team's of its team, each at its latest version the member sees, an IFC
#: file. Of the uploaded ones: the server's, the organisation's and the asset's the project is linked to, and the
#: member's own, each at its latest version. Each with its types when they have been read; the file's first, the server's last. $4 is one
#: library's id, or NULL for all.
REACHED = """
SELECT * FROM (
SELECT l.id AS library_id, l.level, l.team_id, l.container_id, d.document_id, NULL::text AS organisation_id,
       NULL::text AS asset_id, d.title AS name, v.version_index, v.file_name, v.storage_key, v.creation_date AS updated_at, v.size_in_bytes,
       v.sha256, t.types
FROM memberships m
JOIN type_libraries l ON l.project_id = m.project_id AND l.document_id IS NOT NULL
JOIN documents d ON d.document_id = l.document_id AND d.project_id = m.project_id
JOIN LATERAL (
    SELECT x.version_index, x.file_name, x.storage_key, x.creation_date, x.size_in_bytes, x.sha256
    FROM document_versions x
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
UNION ALL
SELECT l.id, l.level, NULL, NULL, NULL, l.organisation_id, l.asset_id, l.name, v.version_index, v.file_name, v.storage_key,
       v.uploaded_at, v.size_in_bytes, v.sha256, t.types
FROM memberships m
JOIN projects p ON p.project_id = m.project_id
JOIN type_libraries l ON l.document_id IS NULL
     AND (l.level = 'server' OR (l.level = 'organisation' AND l.organisation_id = p.organisation_id)
          OR (l.level = 'asset' AND l.asset_id = p.asset_id AND l.organisation_id = p.organisation_id)
          OR (l.level = 'user' AND l.user_id = m.user_id))
JOIN LATERAL (
    SELECT x.version_index, x.file_name, x.storage_key, x.uploaded_at, x.size_in_bytes, x.sha256
    FROM type_library_versions x
    WHERE x.library_id = l.id ORDER BY x.version_index DESC LIMIT 1
) v ON true
LEFT JOIN type_library_types t ON t.library_id = l.id AND t.version_index = v.version_index
WHERE m.user_id = $1 AND m.project_id = $2 AND ($4::text IS NULL OR l.id = $4)
) r
ORDER BY CASE r.level WHEN 'file' THEN 0 WHEN 'user' THEN 1 WHEN 'team' THEN 2 WHEN 'project' THEN 3
                      WHEN 'asset' THEN 4 WHEN 'organisation' THEN 5 ELSE 6 END, r.name COLLATE "C", r.library_id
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
INSERT INTO type_library_types (document_id, library_id, version_index, types, read_at) VALUES ($1, $2, $3, $4, $5)
ON CONFLICT DO NOTHING
"""
#: The uploaded libraries of one level and owner ($1 level, $2 organisation or NULL, $3 user or NULL, $4 one id or
#: NULL, $5 asset or NULL), each with its versions, the newest first.
UPLOADED = """
SELECT l.id AS library_id, l.level, l.organisation_id, l.asset_id, l.user_id, l.name, l.added_by, l.added_at,
       coalesce(jsonb_agg(jsonb_build_object('version', v.version_index, 'file_name', v.file_name,
                                             'size_in_bytes', v.size_in_bytes, 'sha256', v.sha256,
                                             'uploaded_at', v.uploaded_at,
                                             'open', EXISTS (SELECT 1 FROM open_files o WHERE o.library_id = l.id
                                                             AND o.library_version = v.version_index))
                          ORDER BY v.version_index DESC) FILTER (WHERE v.library_id IS NOT NULL), '[]') AS versions
FROM type_libraries l LEFT JOIN type_library_versions v ON v.library_id = l.id
WHERE l.level = $1 AND l.document_id IS NULL AND l.organisation_id IS NOT DISTINCT FROM $2
  AND l.user_id IS NOT DISTINCT FROM $3 AND ($4::text IS NULL OR l.id = $4) AND l.asset_id IS NOT DISTINCT FROM $5
GROUP BY l.id
ORDER BY l.name COLLATE "C", l.id
"""
UPLOADED_COUNT = """
SELECT count(*) AS n FROM type_libraries
WHERE level = $1 AND document_id IS NULL AND organisation_id IS NOT DISTINCT FROM $2 AND user_id IS NOT DISTINCT FROM $3
  AND asset_id IS NOT DISTINCT FROM $4
"""
UPLOADED_BYTES = """
SELECT coalesce(sum(v.size_in_bytes), 0) AS n
FROM type_libraries l JOIN type_library_versions v ON v.library_id = l.id
WHERE l.level = $1 AND l.document_id IS NULL AND l.organisation_id IS NOT DISTINCT FROM $2
  AND l.user_id IS NOT DISTINCT FROM $3 AND l.asset_id IS NOT DISTINCT FROM $4
"""
UPLOADED_ADD = """
INSERT INTO type_libraries (id, level, organisation_id, user_id, name, added_by, added_at, asset_id)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
"""
#: The library locked while its next version is written, and the number that version gets.
UPLOADED_LOCK = """
SELECT l.id, coalesce((SELECT max(v.version_index) FROM type_library_versions v WHERE v.library_id = l.id), 0) AS last
FROM type_libraries l
WHERE l.id = $1 AND l.level = $2 AND l.document_id IS NULL AND l.organisation_id IS NOT DISTINCT FROM $3
  AND l.user_id IS NOT DISTINCT FROM $4 AND l.asset_id IS NOT DISTINCT FROM $5
FOR UPDATE
"""
VERSION_ADD = """
INSERT INTO type_library_versions (library_id, version_index, file_name, size_in_bytes, sha256, storage_key,
                                   uploaded_by, uploaded_at)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
"""
UPLOADED_KEYS = "SELECT storage_key FROM type_library_versions WHERE library_id = $1"
UPLOADED_REMOVE = "DELETE FROM type_libraries WHERE id = $1 AND document_id IS NULL"
#: The member's role in an organisation, for keeping its libraries.
ORGANISATION_ROLE = "SELECT role FROM organisation_members WHERE user_id = $1 AND organisation_id = $2"
#: One of the organisation's assets.
ASSET_OF = "SELECT 1 FROM assets WHERE id = $1 AND organisation_id = $2"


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


def file_url(base: str, row: dict[str, Any]) -> str:
    """Where the library's version is downloaded: a container's through the Documents API, an uploaded one's through
    ``…/type-libraries/{id}/file``. ``base`` is ``…/documents/1.0/projects/{project_id}``."""
    if row["document_id"]:
        api = base.rsplit("/projects/", 1)[0]
        return f"{api}/documents/{row['document_id']}/versions/{row['version_index']}/download"
    return f"{base}/type-libraries/{row['library_id']}/file"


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
        "organisation_id": row.get("organisation_id"),
        "asset_id": row.get("asset_id"),
        "file": {"file_name": row["file_name"], "size_in_bytes": row["size_in_bytes"], "sha256": row["sha256"]},
        "links": {"types": f"{base}/type-libraries/{row['library_id']}/types", "file": file_url(base, row)},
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
                    "shape": item["shape"] if isinstance(item.get("shape"), bool) else None,
                }
            )
    return out[:MAX_TYPES]


async def keep_types(database: Postgres, row: dict[str, Any], types: list[dict[str, Any]]) -> None:
    """The types read from a reached library's version, kept for the container's version or the uploaded one's."""
    document_id = row["document_id"]
    library_id = None if document_id else row["library_id"]
    await database.execute(TYPES_KEEP, document_id, library_id, int(row["version_index"]), types, now_iso())


def uploaded(row: dict[str, Any]) -> dict[str, Any]:
    """An uploaded library as its keeper's list gives it."""
    versions = row["versions"] if isinstance(row["versions"], list) else []
    return {
        "id": row["library_id"],
        "level": row["level"],
        "name": row["name"],
        "organisation_id": row["organisation_id"],
        "asset_id": row["asset_id"],
        "version": versions[0]["version"] if versions else None,
        "versions": versions,
        "added_at": row["added_at"],
    }
