# This file was generated with the assistance of an AI coding tool.
"""The caller and their projects, as the geodata module sees them (F222 a, SA-191; step 8.1 part 8).

``GET /geo/1.0/projects`` lets a client find a project on a server that has the geodata module but no OpenCDE APIs,
so no Foundation API, without the user typing the project's id: the signed-in user and the projects they are a member
of, each with its role, the number of layers the module has read, when it last finished reading a file, and links to
the project's geodata and, where the module takes files itself, to its files. It is an extension under the module's
own name and promises none of buildingSMART's APIs. Every row starts at the caller's membership (B-85).
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import PostgresDep, SettingsDep
from dataregium.geo import files
from dataregium.geo.routes import OTHER_PARAMETERS, _checked, _database

router = APIRouter(prefix="/geo/1.0", tags=["Geodata (extension)"])

#: The caller's projects, with the layers the collections show (the latest version read of each document, no
#: layer whose name has a slash) and the end of the last reading that finished.
PROJECTS = """
SELECT p.project_id, p.name, member_role(m.project_id, m.role) AS role,
       (SELECT count(*) FROM geo.layers l
        WHERE l.project_id = p.project_id AND strpos(l.name, '/') = 0
          AND l.version_index = (SELECT max(o.version_index) FROM geo.layers o WHERE o.document_id = l.document_id)
       ) AS layers,
       (SELECT max(i.finished_at) FROM geo.imports i WHERE i.project_id = p.project_id AND i.state = 'done')
           AS last_import_at
FROM memberships m JOIN projects p ON p.project_id = m.project_id
WHERE m.user_id = $1
ORDER BY p.name COLLATE "C", p.project_id
"""


class Link(BaseModel):
    rel: str
    type: str
    href: str
    title: str | None = None


class GeoUser(BaseModel):
    """The signed-in user, as the Foundation API's current-user names them."""

    id: str
    name: str


class GeoProject(BaseModel):
    project_id: str
    name: str
    role: Literal["viewer", "contributor", "editor", "manager"]
    layers: int
    last_import_at: str | None
    links: list[Link]


class GeoProjects(BaseModel):
    user: GeoUser
    projects: list[GeoProject]
    links: list[Link]


@router.get(
    "/projects",
    summary="Geodata (extension): the signed-in user and their projects",
    response_model=GeoProjects,
)
async def projects(
    request: Request, principal: DocumentsPrincipal, postgres: PostgresDep, settings: SettingsDep
) -> GeoProjects:
    _checked(request, OTHER_PARAMETERS)
    rows = await _database(postgres).run(PROJECTS, principal.user_id)
    root = f"{settings.public_url.rstrip('/')}/geo/1.0/projects"
    takes_files = files.here(settings)
    listed = []
    for row in rows:
        base = f"{root}/{row['project_id']}"
        links = [Link(rel="self", type="application/json", href=f"{base}/", title="The project's geodata")]
        if takes_files:
            links.append(Link(rel="files", type="application/json", href=f"{base}/files", title="Its geodata files"))
        listed.append(
            GeoProject(
                project_id=row["project_id"],
                name=row["name"],
                role=row["role"],
                layers=row["layers"],
                last_import_at=row["last_import_at"],
                links=links,
            )
        )
    return GeoProjects(
        user=GeoUser(id=principal.username, name=principal.display_name),
        projects=listed,
        links=[Link(rel="self", type="application/json", href=root, title="This list")],
    )
