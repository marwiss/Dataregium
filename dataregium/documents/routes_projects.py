# This file was generated with the assistance of an AI coding tool.
"""The signed-in user's projects and their documents (F304 b): where the browser comes after sign-in, and the way to the
pages of each document's versions, and for a project's managers its members, by the rules of
``accounts/routes_manage.py``, and its trash (F312 a). The work on the models is a client's."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import RedirectResponse, Response

from dataregium import audit
from dataregium.accounts.roles import Role, may_upload
from dataregium.accounts.routes_manage import ROLES, leaves_no_manager
from dataregium.admin.access import NOTICES, AdminForm, notice_kind, redirect_with_notice, text
from dataregium.deps import AuditLogDep, PostgresDep, ProjectsDep, SettingsDep, StorageDep, UsersDep, client_ip
from dataregium.documents import trash
from dataregium.documents.listing import MAX_QUERY, listed
from dataregium.documents.routes_ui import add_from_form
from dataregium.ids import is_uuid
from dataregium.ifcgraph.service import IfcGraphDep
from dataregium.repos.deps import GitDep
from dataregium.settings import Settings
from dataregium.store.accounts.projects import Project
from dataregium.store.accounts.sessions import WebUser
from dataregium.store.documents.versions import DocumentsDep, VersionRecord
from dataregium.ui.i18n import tr
from dataregium.ui.links import dataspatium_link
from dataregium.ui.templating import render
from dataregium.web.dependencies import (
    NO_STORE,
    WebUserDep,
    first_on_account,
    page_context,
    require_same_origin,
    signin_redirect,
)

router = APIRouter(tags=["Web UI"], include_in_schema=False)

PAGE = "/projects"
MEMBERS_PURPOSE = "project-members"
TRASH_PURPOSE = "project-trash"
UPLOAD_PURPOSE = "project-upload"
LATEST = 5  # the documents of each project on the page of them all


def _row(
    project: Project, role: Role, documents: list[VersionRecord], settings: Settings, query: str = "", page: int = 1
) -> dict[str, Any]:
    found = listed(documents, query, page)
    return {
        "project": project,
        "role": role.value,
        "count": len(documents),
        "documents": [
            {
                "version": version,
                "url": f"/documents/1.0/documents/{version.document_id}/versions/{version.version_index}/details",
            }
            for version in found.records
        ],
        "listed": found,
        "upload_url": f"{PAGE}/{project.project_id}/upload" if may_upload(role) else None,
        "dataspatium_link": dataspatium_link(settings, project_id=project.project_id),
    }


@router.get("/projects", summary="The signed-in user's projects")
async def my_projects(
    request: Request, web_user: WebUserDep, projects: ProjectsDep, documents: DocumentsDep, settings: SettingsDep
) -> Response:
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    latest = await documents.latest_in_projects(user_id=web_user.user.id)
    rows = [
        _row(project, role, [version for version in latest if version.project_id == project.project_id], settings)
        for project, role in await projects.list_for_user(web_user.user.id)
    ]
    context = page_context(
        request, web_user, rows=rows, shown=LATEST, one=False, dataspatium=dataspatium_link(settings)
    )
    return render(request, "documents/projects.html", context, headers=NO_STORE)


@router.get("/projects/{project_id}", summary="A project of the signed-in user, with its documents")
async def my_project(
    request: Request,
    project_id: str,
    web_user: WebUserDep,
    projects: ProjectsDep,
    documents: DocumentsDep,
    settings: SettingsDep,
    postgres: PostgresDep,
    q: Annotated[str, Query(max_length=MAX_QUERY)] = "",
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
) -> Response:
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    mine = await projects.list_for_user(web_user.user.id) if is_uuid(project_id) else []
    found = next(((project, role) for project, role in mine if project.project_id == project_id), None)
    if found is None:
        raise HTTPException(404, "Project not found")
    latest = await documents.latest_in_projects(user_id=web_user.user.id)
    row = _row(*found, [version for version in latest if version.project_id == project_id], settings, q, page)
    notice = request.query_params.get("notice")
    context = page_context(request, web_user, rows=[row], shown=None, one=True, dataspatium=dataspatium_link(settings))
    context |= {"q": q.strip(), "added": NOTICES["document_added"] if notice == "document_added" else None}
    if found[1] is Role.MANAGER:
        context |= {
            "members": await projects.members(project_id),
            "roles": ROLES,
            "form_token": AdminForm(request, web_user, MEMBERS_PURPOSE, project_id).token(),
            "notice": NOTICES.get(notice or "") if notice != "document_added" else None,
            "notice_kind": notice_kind(notice),
        }
        if postgres is not None:
            context |= {
                "trash": await trash.listed(postgres, project_id),
                "kept": await trash.kept(
                    postgres,
                    project_id,
                    [document["version"].document_id for document in row["documents"]],
                    web_user.user.id,
                ),
                "trash_token": AdminForm(request, web_user, TRASH_PURPOSE, project_id).token(),
            }
    return render(request, "documents/projects.html", context, headers=NO_STORE)


async def _may_add(request: Request, web_user: WebUser, projects: ProjectsDep, project_id: str) -> Project:
    mine = await projects.list_for_user(web_user.user.id) if is_uuid(project_id) else []
    found = next(((project, role) for project, role in mine if project.project_id == project_id), None)
    if found is None:
        raise HTTPException(404, "Project not found")
    if not may_upload(found[1]):
        raise HTTPException(403, "You may not add documents to this project")
    return found[0]


@router.get("/projects/{project_id}/upload", summary="The page that adds a document to a project")
async def my_project_upload_page(
    request: Request,
    project_id: str,
    web_user: WebUserDep,
    projects: ProjectsDep,
    settings: SettingsDep,
    error: str | None = None,
) -> Response:
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    project = await _may_add(request, web_user, projects, project_id)
    context = page_context(
        request,
        web_user,
        project=project,
        largest=settings.max_upload_bytes,
        form_token=AdminForm(request, web_user, UPLOAD_PURPOSE, project_id).token(),
        error=tr(request, "notice.form_expired") if error == "form_expired" else None,
    )
    return render(request, "documents/new.html", context, headers=NO_STORE)


@router.post("/projects/{project_id}/upload", summary="Add a document to a project from its page")
async def my_project_upload(
    request: Request,
    project_id: str,
    web_user: WebUserDep,
    projects: ProjectsDep,
    documents: DocumentsDep,
    storage: StorageDep,
    settings: SettingsDep,
    ifcgraph: IfcGraphDep,
    git: GitDep,
) -> Response:
    """F339 a. The file is checked and kept as one from the selection page is."""
    require_same_origin(request)
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    await _may_add(request, web_user, projects, project_id)  # before the body is read
    async with request.form(max_files=1, max_fields=5) as form:
        if not AdminForm(request, web_user, UPLOAD_PURPOSE, project_id).check(form.get("form_token")):
            return RedirectResponse(f"{request.url.path}?error=form_expired", status_code=303, headers=NO_STORE)
        added = await add_from_form(
            request,
            web_user,
            form,
            project_id=project_id,
            again_url=request.url.path,
            documents=documents,
            projects=projects,
            storage=storage,
            settings=settings,
            ifcgraph=ifcgraph,
            git=git,
        )
    if isinstance(added, Response):
        return added
    return redirect_with_notice(f"{PAGE}/{project_id}", "document_added")


@router.post("/projects/{project_id}/members", summary="A manager's change of the project's members")
async def my_project_members(
    request: Request,
    project_id: str,
    web_user: WebUserDep,
    projects: ProjectsDep,
    users: UsersDep,
    audit_log: AuditLogDep,
) -> Response:
    """Add a member by exact user name, set a role or remove a member. A manager never lists the server's users."""
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    held = await users.project_role(web_user.user.id, project_id) if is_uuid(project_id) else None
    if held is None:
        raise HTTPException(404, "Project not found")
    if held is not Role.MANAGER:
        raise HTTPException(403, "Only a manager of the project manages its members")
    page = f"{PAGE}/{project_id}"
    data = await request.form()
    if not AdminForm(request, web_user, MEMBERS_PURPOSE, project_id).check(data.get("form_token")):
        return redirect_with_notice(page, "form_expired")
    action, role = text(data, "action", max_length=32), text(data, "role", max_length=32)
    if action not in ("add", "role", "remove") or (action != "remove" and role not in ROLES):
        return redirect_with_notice(page, "invalid")
    member_ids = {user.id for user, _ in await projects.members(project_id)}
    if action == "add":
        user = await users.get_by_username(text(data, "username", max_length=100))
        if user is None:
            return redirect_with_notice(page, "no_such_user")
        user_id = user.id
    else:
        user_id = text(data, "user_id", max_length=64)
        if user_id not in member_ids:
            return redirect_with_notice(page, "invalid")
    given = None if action == "remove" else role
    if await leaves_no_manager(projects, project_id, user_id, given):
        return redirect_with_notice(page, "last_manager")
    if given is None:
        await projects.remove_member(project_id, user_id)
    else:
        await projects.set_member(project_id, user_id, Role(given))
    details = {"project_id": project_id, "user_id": user_id} | ({"role": given} if given else {})
    done = "membership.remove" if given is None else "membership.set"
    await audit.record(audit_log, f"manage.{done}", actor=web_user.user.id, ip=client_ip(request), details=details)
    # Who left or stepped down no longer sees the members, and who left no longer the project.
    own = user_id == web_user.user.id and given is None
    return redirect_with_notice(PAGE if own else page, "member_removed" if given is None else "member_saved")


@router.post("/projects/{project_id}/approval", summary="A manager's choice of who approves the project's changes")
async def my_project_approval(
    request: Request,
    project_id: str,
    web_user: WebUserDep,
    projects: ProjectsDep,
    users: UsersDep,
    audit_log: AuditLogDep,
) -> Response:
    """Whether another person than the proposer approves a change set (F337 b)."""
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    held = await users.project_role(web_user.user.id, project_id) if is_uuid(project_id) else None
    if held is None:
        raise HTTPException(404, "Project not found")
    if held is not Role.MANAGER:
        raise HTTPException(403, "Only a manager of the project decides who approves its changes")
    page = f"{PAGE}/{project_id}"
    data = await request.form()
    if not AdminForm(request, web_user, MEMBERS_PURPOSE, project_id).check(data.get("form_token")):
        return redirect_with_notice(page, "form_expired")
    another = data.get("approval_by_another") == "on"
    await projects.set_approval_by_another(project_id, another)
    await audit.record(
        audit_log,
        "manage.project.approval",
        actor=web_user.user.id,
        ip=client_ip(request),
        details={"project_id": project_id, "approval_by_another": another},
    )
    return redirect_with_notice(page, "saved")


@router.post("/projects/{project_id}/trash", summary="A manager's trash: put a document there or take it back")
async def my_project_trash(
    request: Request,
    project_id: str,
    web_user: WebUserDep,
    users: UsersDep,
    postgres: PostgresDep,
    audit_log: AuditLogDep,
) -> Response:
    """What ``documents/routes_trash.py`` does over the API (F312 a)."""
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    held = await users.project_role(web_user.user.id, project_id) if is_uuid(project_id) else None
    if held is None or postgres is None:
        raise HTTPException(404, "Project not found")
    if held is not Role.MANAGER:
        raise HTTPException(403, "Only a manager of the project uses its trash")
    page = f"{PAGE}/{project_id}"
    data = await request.form()
    if not AdminForm(request, web_user, TRASH_PURPOSE, project_id).check(data.get("form_token")):
        return redirect_with_notice(page, "form_expired")
    action, document_id = text(data, "action", max_length=32), text(data, "document_id", max_length=64)
    if action not in ("put", "back") or not is_uuid(document_id):
        return redirect_with_notice(page, "invalid")
    username = web_user.user.username
    try:
        if action == "put":
            done = await trash.put(
                postgres, project_id, document_id, user_id=web_user.user.id, username=username, reason=None
            )
        else:
            done = await trash.take_back(postgres, project_id, document_id, username)
    except trash.Kept as exc:
        return redirect_with_notice(page, "trash_locked" if exc.reason == "locked" else "trash_kept")
    except trash.Taken:
        return redirect_with_notice(page, "trash_taken")
    if not done:
        return redirect_with_notice(page, "invalid")
    await audit.record(
        audit_log,
        "documents.trash" if action == "put" else "documents.restore",
        actor=web_user.user.id,
        ip=client_ip(request),
        details={"project_id": project_id, "document_id": document_id},
    )
    return redirect_with_notice(page, "trashed" if action == "put" else "taken_back")
