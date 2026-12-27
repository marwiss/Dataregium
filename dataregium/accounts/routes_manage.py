# This file was generated with the assistance of an AI coding tool.
"""Project administration by its managers: an extension outside the OpenCDE specifications (OB-41).

A ``manager`` of a project manages its members and their roles, and sets its AI policy (F30 a): ``local``, the
default, or ``cloud``; its name changes through the BCF API's PUT Project, which a manager may already do. Nothing here
deletes a project or touches the server's own roles: that stays with the administrators. The routes need a bearer
token with the ``project`` scope, which a client asks for explicitly, and every request first finds the caller's role
in the project from the caller's own user node. A member is added by exact user name, so that a manager never lists
the server's users, and a member is shown with user name, name and role, not e-mail. A project keeps at least one
manager. Every write leaves an audit event. The project's own page has the members as well (documents/routes_projects.py).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from dataregium import audit
from dataregium.accounts.roles import Role
from dataregium.auth.dependencies import require_scope
from dataregium.deps import AuditLogDep, ProjectsDep, UsersDep, client_ip
from dataregium.errors import CODE_CONFLICT, ApiError
from dataregium.store.accounts.projects import AiPolicy, Project
from dataregium.store.accounts.users import AccountError
from dataregium.store.oauth2.tokens import Principal
from dataregium.store.protocols import AuditLogStore, ProjectStore, UserStore

router = APIRouter(prefix="/manage/1.0", tags=["Project administration (extension)"])

ProjectPrincipal = Annotated[Principal, Depends(require_scope("project"))]
IdPath = Annotated[str, Path(max_length=64)]
# A commenter reads and comments, and a performer reaches only the topics assigned to it in the BCF API (F228 a).
RoleName = Literal["viewer", "commenter", "performer", "contributor", "editor", "manager"]
ROLES: tuple[str, ...] = ("viewer", "commenter", "performer", "contributor", "editor", "manager")


class MemberAdd(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=100, description="The exact user name of the member to add.")
    role: RoleName


class MemberRole(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: RoleName


class ProjectSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    ai_policy: AiPolicy | None = Field(
        None,
        description="Where AI tools may take the project's data: `local` only to the user's own computer, `cloud` to "
        "AI services in the cloud as well (ADR 0028).",
    )
    approval_by_another: bool | None = Field(
        None,
        description="Whether a change set is approved by another person than the one who proposed it, also when an AI "
        "made the proposal in the person's name. On in a new project.",
    )

    @model_validator(mode="after")
    def _something(self) -> ProjectSettings:
        if self.ai_policy is None and self.approval_by_another is None:
            raise ValueError("give ai_policy, approval_by_another or both")
        return self


async def _managed(users: UserStore, principal: Principal, project_id: str) -> None:
    """404 unless the caller is a member of the project, 403 unless a manager of it."""
    role = await users.project_role(principal.user_id, project_id)
    if role is None:
        raise HTTPException(404, "No such project")
    if role is not Role.MANAGER:
        raise HTTPException(403, "Only a manager of the project manages its members")


async def leaves_no_manager(projects: ProjectStore, project_id: str, user_id: str, role: str | None) -> bool:
    """Whether the change, ``role`` None for a removal, would leave the project without a manager."""
    members = await projects.members(project_id)
    managers = [user.id for user, member_role in members if member_role is Role.MANAGER]
    return managers == [user_id] and role != Role.MANAGER.value


async def _keeps_a_manager(projects: ProjectStore, project_id: str, user_id: str, role: str | None) -> None:
    if await leaves_no_manager(projects, project_id, user_id, role):
        raise ApiError(409, "A project keeps at least one manager", code=CODE_CONFLICT)


async def _record(
    request: Request, audit_log: AuditLogStore, principal: Principal, action: str, **details: Any
) -> None:
    await audit.record(
        audit_log,
        f"manage.{action}",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={key: value for key, value in details.items() if value is not None},
    )


def _project(project: Project) -> dict[str, Any]:
    return {
        "project_id": project.project_id,
        "name": project.name,
        "ai_policy": project.ai_policy,
        "approval_by_another": project.approval_by_another,
    }


@router.get("/projects", summary="Project administration (extension): the projects you manage")
async def managed_projects(principal: ProjectPrincipal, projects: ProjectsDep) -> dict[str, Any]:
    managed = [
        _project(project) for project, role in await projects.list_for_user(principal.user_id) if role is Role.MANAGER
    ]
    return {"items": managed, "total": len(managed)}


@router.get("/projects/{project_id}", summary="Project administration (extension): a project you manage")
async def managed_project(
    principal: ProjectPrincipal, project_id: IdPath, projects: ProjectsDep, users: UsersDep
) -> dict[str, Any]:
    await _managed(users, principal, project_id)
    project = await projects.get(project_id)
    if project is None:
        raise HTTPException(404, "No such project")
    return _project(project)


@router.put(
    "/projects/{project_id}", summary="Project administration (extension): set the project's AI policy and approvals"
)
async def set_project(
    request: Request,
    principal: ProjectPrincipal,
    project_id: IdPath,
    body: ProjectSettings,
    projects: ProjectsDep,
    users: UsersDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    await _managed(users, principal, project_id)
    project = await projects.get(project_id)
    try:
        if body.ai_policy is not None:
            project = await projects.set_ai_policy(project_id, body.ai_policy)
            await _record(
                request, audit_log, principal, "project.ai_policy", project_id=project_id, ai_policy=body.ai_policy
            )
        if body.approval_by_another is not None:
            project = await projects.set_approval_by_another(project_id, body.approval_by_another)
            await _record(
                request,
                audit_log,
                principal,
                "project.approval",
                project_id=project_id,
                approval_by_another=body.approval_by_another,
            )
    except AccountError:
        project = None
    if project is None:
        raise HTTPException(404, "No such project")
    return _project(project)


@router.get("/projects/{project_id}/members", summary="Project administration (extension): the members and roles")
async def list_members(
    principal: ProjectPrincipal, project_id: IdPath, projects: ProjectsDep, users: UsersDep
) -> dict[str, Any]:
    await _managed(users, principal, project_id)
    members = [
        {"user_id": user.id, "username": user.username, "name": user.full_name, "role": role.value}
        for user, role in await projects.members(project_id)
    ]
    return {"items": members, "total": len(members)}


@router.post(
    "/projects/{project_id}/members",
    status_code=201,
    summary="Project administration (extension): add a member by user name, or set their role",
    responses={200: {"description": "Already a member; the role was set."}, 404: {"description": "No such user."}},
)
async def add_member(
    request: Request,
    response: Response,
    principal: ProjectPrincipal,
    project_id: IdPath,
    body: MemberAdd,
    projects: ProjectsDep,
    users: UsersDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    await _managed(users, principal, project_id)
    user = await users.get_by_username(body.username.strip())
    if user is None:
        raise HTTPException(404, "No such user")
    current = {member.id: role for member, role in await projects.members(project_id)}
    if user.id in current:
        await _keeps_a_manager(projects, project_id, user.id, body.role)
        response.status_code = 200
    await projects.set_member(project_id, user.id, Role(body.role))
    await _record(
        request, audit_log, principal, "membership.set", project_id=project_id, user_id=user.id, role=body.role
    )
    return {"user_id": user.id, "username": user.username, "name": user.full_name, "role": body.role}


@router.put("/projects/{project_id}/members/{user_id}", summary="Project administration (extension): set a role")
async def set_role(
    request: Request,
    principal: ProjectPrincipal,
    project_id: IdPath,
    user_id: IdPath,
    body: MemberRole,
    projects: ProjectsDep,
    users: UsersDep,
    audit_log: AuditLogDep,
) -> dict[str, Any]:
    await _managed(users, principal, project_id)
    if user_id not in {member.id for member, _ in await projects.members(project_id)}:
        raise HTTPException(404, "No such member")
    await _keeps_a_manager(projects, project_id, user_id, body.role)
    await projects.set_member(project_id, user_id, Role(body.role))
    await _record(
        request, audit_log, principal, "membership.set", project_id=project_id, user_id=user_id, role=body.role
    )
    return {"user_id": user_id, "role": body.role}


@router.delete(
    "/projects/{project_id}/members/{user_id}",
    status_code=204,
    summary="Project administration (extension): remove a member",
)
async def remove_member(
    request: Request,
    principal: ProjectPrincipal,
    project_id: IdPath,
    user_id: IdPath,
    projects: ProjectsDep,
    users: UsersDep,
    audit_log: AuditLogDep,
) -> Response:
    await _managed(users, principal, project_id)
    if user_id not in {member.id for member, _ in await projects.members(project_id)}:
        raise HTTPException(404, "No such member")
    await _keeps_a_manager(projects, project_id, user_id, None)
    await projects.remove_member(project_id, user_id)
    await _record(request, audit_log, principal, "membership.remove", project_id=project_id, user_id=user_id)
    return Response(status_code=204)
