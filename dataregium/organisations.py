# This file was generated with the assistance of an AI coding tool.
"""Organisations and assets (ADR 0035, F243; step 10 d3): records at server level in PostgreSQL.

The server's administrator keeps them: an organisation with its members (users, ``member`` or ``manager``) and
teams, its assets, and the projects linked to it and, optionally, to one of its assets. An organisation's managers
keep its OIR and its assets' AIR (``routes_organisations``); they never see the projects' content by being managers
there (B-85). An organisation or an asset is deleted only while no project and no requirement names it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from dataregium.ids import new_id
from dataregium.timeutil import now_iso

if TYPE_CHECKING:
    from dataregium.postgres.database import Postgres, Tx

ROLES = ("member", "manager")
NAME = 200
DESCRIPTION = 4000

ALL = """
SELECT o.id AS organisation_id, o.name, o.description, o.created_at, o.created_by, o.updated_at, o.updated_by
FROM organisations o ORDER BY o.name COLLATE "C", o.id COLLATE "C"
"""
ONE = """
SELECT o.id AS organisation_id, o.name, o.description, o.created_at, o.created_by, o.updated_at, o.updated_by
FROM organisations o WHERE o.id = $1
"""
INSERT = """
INSERT INTO organisations (id, name, description, created_at, created_by, updated_at, updated_by)
VALUES ($1, $2, $3, $4, $5, $4, $5)
"""
UPDATE = "UPDATE organisations SET name = $2, description = $3, updated_at = $4, updated_by = $5 WHERE id = $1"
DELETE = "DELETE FROM organisations WHERE id = $1"
NAME_TAKEN = "SELECT 1 FROM organisations WHERE name = $1 AND id <> $2"
#: What keeps an organisation or an asset from being deleted: its type libraries too, whose files a cascade would
#: leave behind.
IN_USE = """
SELECT (SELECT count(*) FROM projects p WHERE p.organisation_id = $1 AND ($2::text IS NULL OR p.asset_id = $2))
     + (SELECT count(*) FROM information_requirements q
        WHERE q.organisation_id = $1 AND ($2::text IS NULL OR q.asset_id = $2))
     + (SELECT count(*) FROM type_libraries l
        WHERE l.organisation_id = $1 AND ($2::text IS NULL OR l.asset_id = $2)) AS n
"""
MEMBERS = """
SELECT u.id AS user_id, u.username, u.full_name, om.role, om.since
FROM organisation_members om JOIN users u ON u.id = om.user_id
WHERE om.organisation_id = $1 ORDER BY u.username COLLATE "C"
"""
MEMBER_SET = """
INSERT INTO organisation_members (organisation_id, user_id, role, since)
SELECT $1, u.id, $3, $4 FROM users u WHERE u.id = $2
ON CONFLICT (organisation_id, user_id) DO UPDATE SET role = EXCLUDED.role
RETURNING user_id
"""
MEMBER_REMOVE = "DELETE FROM organisation_members WHERE organisation_id = $1 AND user_id = $2"
TEAMS = """
SELECT t.id AS team_id, t.name, p.project_id, p.name AS project_name, ot.since
FROM organisation_teams ot JOIN teams t ON t.id = ot.team_id JOIN projects p ON p.project_id = t.project_id
WHERE ot.organisation_id = $1 ORDER BY p.name COLLATE "C", t.name COLLATE "C"
"""
TEAM_ADD = """
INSERT INTO organisation_teams (organisation_id, team_id, since) SELECT $1, t.id, $3 FROM teams t WHERE t.id = $2
ON CONFLICT DO NOTHING
"""
TEAM_REMOVE = "DELETE FROM organisation_teams WHERE organisation_id = $1 AND team_id = $2"
#: Every team of the server with its project, to choose from.
ALL_TEAMS = """
SELECT t.id AS team_id, t.name, p.project_id, p.name AS project_name
FROM teams t JOIN projects p ON p.project_id = t.project_id ORDER BY p.name COLLATE "C", t.name COLLATE "C"
"""
ASSETS = """
SELECT a.id AS asset_id, a.organisation_id, a.name, a.description, a.created_at, a.created_by, a.updated_at,
       a.updated_by
FROM assets a WHERE a.organisation_id = $1 ORDER BY a.name COLLATE "C", a.id COLLATE "C"
"""
ASSET = """
SELECT a.id AS asset_id, a.organisation_id, a.name, a.description, a.created_at, a.created_by, a.updated_at,
       a.updated_by
FROM assets a WHERE a.id = $1
"""
ASSET_INSERT = """
INSERT INTO assets (id, organisation_id, name, description, created_at, created_by, updated_at, updated_by)
SELECT $1, o.id, $3, $4, $5, $6, $5, $6 FROM organisations o WHERE o.id = $2
RETURNING id
"""
ASSET_UPDATE = "UPDATE assets SET name = $2, description = $3, updated_at = $4, updated_by = $5 WHERE id = $1"
ASSET_DELETE = "DELETE FROM assets WHERE id = $1"
ASSET_NAME_TAKEN = "SELECT 1 FROM assets WHERE organisation_id = $1 AND name = $2 AND id <> $3"
PROJECTS = """
SELECT p.project_id, p.name, p.asset_id, a.name AS asset_name
FROM projects p LEFT JOIN assets a ON a.id = p.asset_id
WHERE p.organisation_id = $1 ORDER BY p.name COLLATE "C"
"""
#: A project's organisation and asset.
OF_PROJECT = """
SELECT p.organisation_id, o.name AS organisation_name, p.asset_id, a.name AS asset_name
FROM projects p LEFT JOIN organisations o ON o.id = p.organisation_id LEFT JOIN assets a ON a.id = p.asset_id
WHERE p.project_id = $1
"""
PROJECT_LINK = "UPDATE projects SET organisation_id = $2, asset_id = $3 WHERE project_id = $1 RETURNING project_id"


class OrganisationError(ValueError):
    """A change the records do not allow; ``status`` is the HTTP status, ``field`` what it is about."""

    def __init__(self, message: str, status: int = 400, field: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.field = field


def _named(name: str | None) -> str:
    value = (name or "").strip()
    if not value or len(value) > NAME or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise OrganisationError("give a name of 1 to 200 characters without control characters", field="name")
    return value


def _described(description: str | None) -> str | None:
    value = (description or "").strip()
    if len(value) > DESCRIPTION:
        raise OrganisationError("the description is longer than 4000 characters", field="description")
    return value or None


async def all_organisations(database: Postgres) -> list[dict[str, Any]]:
    return await database.run(ALL)


async def detail(database: Postgres | Tx, organisation_id: str) -> dict[str, Any] | None:
    """The organisation with its members, teams, assets and projects, as the administration shows it."""
    found = await database.one(ONE, organisation_id)
    if found is None:
        return None
    return {
        **found,
        "members": await database.run(MEMBERS, organisation_id),
        "teams": await database.run(TEAMS, organisation_id),
        "assets": await database.run(ASSETS, organisation_id),
        "projects": await database.run(PROJECTS, organisation_id),
    }


async def create(database: Postgres, name: str, description: str | None, username: str) -> str:
    named, described = _named(name), _described(description)
    organisation_id = new_id()

    async def work(tx: Tx) -> None:
        if await tx.one(NAME_TAKEN, named, organisation_id):
            raise OrganisationError("another organisation has this name", 409, "name")
        await tx.execute(INSERT, organisation_id, named, described, now_iso(), username)

    await database.write(work)
    return organisation_id


async def change(database: Postgres, organisation_id: str, given: dict[str, Any], username: str) -> None:
    current = await database.one(ONE, organisation_id)
    if current is None:
        raise OrganisationError("organisation not found", 404)
    named = _named(given["name"]) if "name" in given else current["name"]
    described = _described(given["description"]) if "description" in given else current["description"]

    async def work(tx: Tx) -> None:
        if await tx.one(NAME_TAKEN, named, organisation_id):
            raise OrganisationError("another organisation has this name", 409, "name")
        await tx.execute(UPDATE, organisation_id, named, described, now_iso(), username)

    await database.write(work)


async def delete(database: Postgres, organisation_id: str) -> None:
    async def work(tx: Tx) -> None:
        if await tx.one(ONE, organisation_id) is None:
            raise OrganisationError("organisation not found", 404)
        if int((await tx.one(IN_USE, organisation_id, None) or {"n": 0})["n"]):
            raise OrganisationError("the organisation has projects, requirements or type libraries", 409)
        await tx.execute(DELETE, organisation_id)

    await database.write(work)


async def set_member(database: Postgres, organisation_id: str, user_id: str, role: str) -> None:
    if role not in ROLES:
        raise OrganisationError("the role is member or manager", field="role")
    if await database.one(ONE, organisation_id) is None:
        raise OrganisationError("organisation not found", 404)
    if await database.one(MEMBER_SET, organisation_id, user_id, role, now_iso()) is None:
        raise OrganisationError("user not found", 404)


async def remove_member(database: Postgres, organisation_id: str, user_id: str) -> None:
    await database.execute(MEMBER_REMOVE, organisation_id, user_id)


async def add_team(database: Postgres, organisation_id: str, team_id: str) -> None:
    if await database.one(ONE, organisation_id) is None:
        raise OrganisationError("organisation not found", 404)
    if not any(row["team_id"] == team_id for row in await database.run(ALL_TEAMS)):
        raise OrganisationError("team not found", 404)
    await database.execute(TEAM_ADD, organisation_id, team_id, now_iso())


async def remove_team(database: Postgres, organisation_id: str, team_id: str) -> None:
    await database.execute(TEAM_REMOVE, organisation_id, team_id)


async def create_asset(
    database: Postgres, organisation_id: str, name: str, description: str | None, username: str
) -> str:
    named, described = _named(name), _described(description)
    asset_id = new_id()

    async def work(tx: Tx) -> None:
        if await tx.one(ASSET_NAME_TAKEN, organisation_id, named, asset_id):
            raise OrganisationError("the organisation has an asset of this name", 409, "name")
        if await tx.one(ASSET_INSERT, asset_id, organisation_id, named, described, now_iso(), username) is None:
            raise OrganisationError("organisation not found", 404)

    await database.write(work)
    return asset_id


async def change_asset(database: Postgres, asset_id: str, given: dict[str, Any], username: str) -> None:
    current = await database.one(ASSET, asset_id)
    if current is None:
        raise OrganisationError("asset not found", 404)
    named = _named(given["name"]) if "name" in given else current["name"]
    described = _described(given["description"]) if "description" in given else current["description"]

    async def work(tx: Tx) -> None:
        if await tx.one(ASSET_NAME_TAKEN, current["organisation_id"], named, asset_id):
            raise OrganisationError("the organisation has an asset of this name", 409, "name")
        await tx.execute(ASSET_UPDATE, asset_id, named, described, now_iso(), username)

    await database.write(work)


async def delete_asset(database: Postgres, asset_id: str) -> None:
    async def work(tx: Tx) -> None:
        current = await tx.one(ASSET, asset_id)
        if current is None:
            raise OrganisationError("asset not found", 404)
        if int((await tx.one(IN_USE, current["organisation_id"], asset_id) or {"n": 0})["n"]):
            raise OrganisationError("the asset has projects, requirements or type libraries", 409)
        await tx.execute(ASSET_DELETE, asset_id)

    await database.write(work)


async def of_project(database: Postgres | Tx, project_id: str) -> dict[str, Any]:
    row = await database.one(OF_PROJECT, project_id) or {}
    organisation = asset = None
    if row.get("organisation_id"):
        organisation = {"organisation_id": row["organisation_id"], "name": row["organisation_name"]}
    if row.get("asset_id"):
        asset = {"asset_id": row["asset_id"], "name": row["asset_name"]}
    return {"organisation": organisation, "asset": asset}


async def link_project(database: Postgres, project_id: str, organisation_id: str | None, asset_id: str | None) -> None:
    """Name a project's organisation and asset; an asset is one of the organisation's. None clears them."""
    if asset_id is not None and organisation_id is None:
        raise OrganisationError("an asset needs its organisation", field="asset_id")
    if organisation_id is not None and await database.one(ONE, organisation_id) is None:
        raise OrganisationError("organisation not found", field="organisation_id")
    if asset_id is not None:
        asset = await database.one(ASSET, asset_id)
        if asset is None or asset["organisation_id"] != organisation_id:
            raise OrganisationError("the asset is not one of the organisation's", field="asset_id")
    if await database.one(PROJECT_LINK, project_id, organisation_id, asset_id) is None:
        raise OrganisationError("project not found", 404)
