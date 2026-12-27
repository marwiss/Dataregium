# This file was generated with the assistance of an AI coding tool.
"""The browser side of the Documents API: metadata entry, document selection, details.

The client opens ``upload_ui_url`` or ``select_documents_url`` in the user's
browser. The URL carries an unguessable, short-lived token; the page also
requires the browser to be signed in as the user who started the flow, so a
leaked link alone is not enough. When the user finishes or cancels, the
browser is redirected to the client's callback with the query parameters the
specification names.
"""

from __future__ import annotations

import re
from typing import Annotated, Any

import anyio
from fastapi import APIRouter, Form, HTTPException, Path, Query, Request
from fastapi.responses import RedirectResponse, Response
from starlette.datastructures import FormData

from dataregium.accounts.roles import Role, may_upload
from dataregium.admin.access import text
from dataregium.auth.forms import FormTokenError
from dataregium.bcf.binary import file_response, sanitize_filename
from dataregium.deps import ProjectsDep, SettingsDep, StorageDep, UsersDep
from dataregium.documents import dangling
from dataregium.documents.assembly import store_stream
from dataregium.documents.findings import grouped
from dataregium.documents.links import api_base, with_query
from dataregium.documents.listing import MAX_QUERY, listed
from dataregium.documents.routes_diff import GUID
from dataregium.documents.routes_revert import reverted
from dataregium.documents.schemas import MAX_TITLE, MAX_VERSION_NUMBER
from dataregium.documents.step import is_step, stored_history
from dataregium.documents.validation import report as validation_report
from dataregium.errors import CODE_UPLOAD_TOO_LARGE, ApiError
from dataregium.ids import is_uuid, new_id, normalize_guid
from dataregium.ifcgraph import histories
from dataregium.ifcgraph.service import IfcGraphDep
from dataregium.repos.deps import GitDep
from dataregium.repos.reading import restore_record
from dataregium.repos.writer import prepare
from dataregium.storage import TooLargeError, make_key
from dataregium.store.accounts.sessions import WebUser
from dataregium.store.documents.sessions import (
    STATE_CANCELLED,
    STATE_METADATA,
    STATE_NEW,
    STATE_SELECTED,
    SelectionSession,
    SelectionSessionsDep,
    UploadSession,
    UploadSessionsDep,
)
from dataregium.store.documents.versions import DocumentsDep, VersionRecord, default_metadata
from dataregium.timeutil import now_iso
from dataregium.ui.i18n import tr
from dataregium.ui.links import dataspatium_link
from dataregium.ui.templating import origin_of, render
from dataregium.web.dependencies import (
    NO_STORE,
    WebUserDep,
    first_on_account,
    form_tokens,
    page_context,
    require_same_origin,
    signin_redirect,
)

router = APIRouter(prefix="/documents/1.0", include_in_schema=False)
REVERT_PURPOSE = "docs.revert"

Token = Annotated[str, Path(alias="token", max_length=128)]
DocumentId = Annotated[str, Path(alias="document_id", max_length=64)]
VersionIndex = Annotated[int, Path(alias="version_index", ge=1, le=1_000_000_000)]

#: How long a page waits for a comparison before it says that it is being worked out.
PAGE_WAITS_SECONDS = 2
UPLOAD_PURPOSE = "documents-upload"
SELECT_PURPOSE = "documents-select"
BROWSER_UPLOAD_PURPOSE = "documents-browser-upload"

# Browser uploads from the selection page and a project's own page are multipart bodies, streamed by the form parser.
BROWSER_UPLOAD_PATHS = (r"^/documents/1\.0/select-ui/[^/]+/upload$", r"^/projects/[^/]+/upload$")
# The HTML pages of this module, which share the API's prefix but are never shared cross-origin (no CORS).
PAGE_PATHS = (
    r"^/documents/1\.0/upload-ui/",
    r"^/documents/1\.0/select-ui/",
    r"^/documents/1\.0/documents/[^/]+/versions/[^/]+/details(/|$)",
)


# ---------------------------------------------------------------------------- helpers


def _message(
    request: Request,
    web_user: WebUser | None,
    title: str,
    message: str,
    *,
    status_code: int,
    hint: str = "",
    signout_next: str | None = None,
    link_url: str = "",
    findings: list[Any] | None = None,
) -> Response:
    return render(
        request,
        "web/message.html",
        page_context(
            request,
            web_user,
            title=title,
            message=message,
            hint=hint,
            signout_next=signout_next,
            link_url=link_url,
            link_text=tr(request, "docs.message.other_file"),
            findings=grouped(findings or []),
        ),
        status_code=status_code,
    )


def _expired(request: Request, web_user: WebUser | None) -> Response:
    return _message(
        request,
        web_user,
        tr(request, "docs.message.link_expired"),
        tr(request, "docs.message.link_expired_text"),
        status_code=404,
        hint=tr(request, "docs.message.start_again"),
    )


def _wrong_user(request: Request, web_user: WebUser | None) -> Response:
    return _message(
        request,
        web_user,
        tr(request, "docs.message.other_account"),
        tr(request, "docs.message.other_account_text"),
        status_code=403,
        hint=tr(request, "docs.message.other_account_hint"),
        signout_next=request.url.path,  # signing in as the right user continues the flow in this window
    )


def _callback(
    request: Request, web_user: WebUser | None, url: str, expires_at: str, params: dict[str, str]
) -> Response:
    if expires_at <= now_iso():
        return _message(
            request,
            web_user,
            tr(request, "docs.message.callback_expired"),
            tr(request, "docs.message.callback_expired_text"),
            status_code=410,
            hint=tr(request, "docs.message.start_again"),
        )
    return RedirectResponse(with_query(url, params), status_code=302, headers=NO_STORE)


async def _upload_projects(users: UsersDep, projects: ProjectsDep, user_id: str) -> list[Any]:
    """Projects where the user may add documents."""
    return [project for project, role in await projects.list_for_user(user_id) if may_upload(role)]


def _read_form_token(request: Request, token: str | None, purpose: str, session_id: str) -> bool:
    try:
        data = form_tokens(request).load(token, purpose)
    except FormTokenError:
        return False
    return data.get("session") == session_id


# ---------------------------------------------------------------------------- upload metadata page


async def _upload_page(
    request: Request,
    web_user: WebUser,
    session: UploadSession,
    projects: list[Any],
    error: str | None,
    status_code: int = 200,
) -> Response:
    selected = session.project_id or next((f.get("project_id") for f in session.files if f.get("project_id")), None)
    if selected is None and session.server_context and is_uuid(session.server_context):
        selected = normalize_guid(session.server_context)
    if selected not in {p.project_id for p in projects}:
        selected = projects[0].project_id if projects else None
    token = form_tokens(request).sign(UPLOAD_PURPOSE, {"session": session.id})
    return render(
        request,
        "documents/upload.html",
        page_context(
            request,
            web_user,
            files=session.files,
            projects=projects,
            selected_project=selected,
            form_token=token,
            action=request.url.path,
            error=error,
        ),
        form_action=origin_of(session.callback_url),  # saving or cancelling redirects to the client
        status_code=status_code,
    )


@router.get("/upload-ui/{token}")
async def upload_ui(
    request: Request,
    token: Token,
    web_user: WebUserDep,
    sessions: UploadSessionsDep,
    users: UsersDep,
    projects: ProjectsDep,
) -> Response:
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    session = await sessions.by_token(token)
    if session is None or session.state not in (STATE_NEW, STATE_METADATA):
        return _expired(request, web_user)
    if session.user_id != web_user.user.id:
        return _wrong_user(request, web_user)
    return await _upload_page(
        request, web_user, session, await _upload_projects(users, projects, web_user.user.id), None
    )


@router.post("/upload-ui/{token}")
async def upload_ui_submit(
    request: Request,
    token: Token,
    web_user: WebUserDep,
    sessions: UploadSessionsDep,
    users: UsersDep,
    projects: ProjectsDep,
) -> Response:
    require_same_origin(request)
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    session = await sessions.by_token(token)
    if session is None or session.state not in (STATE_NEW, STATE_METADATA):
        return _expired(request, web_user)
    if session.user_id != web_user.user.id:
        return _wrong_user(request, web_user)
    form = await request.form()
    allowed = await _upload_projects(users, projects, web_user.user.id)
    form_token = form.get("form_token")
    if not _read_form_token(request, form_token if isinstance(form_token, str) else None, UPLOAD_PURPOSE, session.id):
        return await _upload_page(request, web_user, session, allowed, "The form has expired. Please try again.", 400)

    if form.get("action") == "cancel":
        await sessions.update(session.id, state=STATE_CANCELLED)
        return _callback(
            request, web_user, session.callback_url, session.callback_expires_at, {"user_cancelled_upload": "true"}
        )

    project_id = form.get("project_id")
    if not isinstance(project_id, str) or project_id not in {p.project_id for p in allowed}:
        return await _upload_page(
            request, web_user, session, allowed, "Choose a project you may add documents to.", 400
        )
    files = list(session.files)
    for index, item in enumerate(files):
        title = form.get(f"title_{index}")
        version = form.get(f"version_{index}")
        title = title.strip() if isinstance(title, str) else ""
        version = version.strip() if isinstance(version, str) else ""
        if item.get("document_id"):
            title = item["existing_title"] or item["title"]
            if item.get("project_id") and item["project_id"] != project_id:
                return await _upload_page(
                    request, web_user, session, allowed, "A new version must go to the document's own project.", 400
                )
        if not title or len(title) > MAX_TITLE or not version or len(version) > MAX_VERSION_NUMBER:
            return await _upload_page(
                request, web_user, session, allowed, "Every file needs a title and a version number.", 400
            )
        item.update(title=title, version_number=version, project_id=project_id)
    await sessions.update(session.id, state=STATE_METADATA, project_id=project_id, files=files)
    upload_url = f"{api_base(request.app.state.settings)}/upload-sessions/{session.id}/instructions"
    return _callback(
        request, web_user, session.callback_url, session.callback_expires_at, {"upload_documents_url": upload_url}
    )


# ---------------------------------------------------------------------------- selection page


def _filter(records: list[VersionRecord], extensions: list[str], show_all: bool) -> tuple[list[VersionRecord], int]:
    if not extensions or show_all:
        return records, 0
    kept = [record for record in records if record.extension in extensions]
    return kept, len(records) - len(kept)


async def _select_page(
    request: Request,
    web_user: WebUser,
    session: SelectionSession,
    *,
    documents: DocumentsDep,
    users: UsersDep,
    projects: ProjectsDep,
    show_all: bool,
    error: str | None = None,
    status_code: int = 200,
    uploaded: str | None = None,
    ifcgraph: IfcGraphDep = None,
    query: str = "",
    page: int = 1,
    ticked: list[str] | None = None,
) -> Response:
    """``ticked`` are the documents ticked before a search or a turned page: they stay ticked, also out of sight."""
    records = await documents.latest_in_projects(user_id=web_user.user.id)
    kept, hidden = _filter(records, session.extensions, show_all)
    shown = listed(kept, query, page)
    mine = [project for project, _role in await projects.list_for_user(web_user.user.id)]
    grouped: dict[str, dict[str, Any]] = {
        project.project_id: {"project_id": project.project_id, "name": project.name, "documents": []}
        for project in mine
    }
    for record in shown.records:
        grouped.setdefault(
            record.project_id, {"project_id": record.project_id, "name": record.project_name, "documents": []}
        )
        grouped[record.project_id]["documents"].append(record)
    ticks = {uploaded or ""} if ticked is None else set(ticked)
    ticks &= {record.document_id for record in records}
    seen = {record.document_id for record in shown.records}
    upload_projects = await _upload_projects(users, projects, web_user.user.id)
    new = next((record for record in records if record.document_id == uploaded), None)
    token = form_tokens(request).sign(SELECT_PURPOSE, {"session": session.id})
    return render(
        request,
        "documents/select.html",
        page_context(
            request,
            web_user,
            # A project without a document here is named only when the list is whole.
            projects=[row for row in grouped.values() if row["documents"] or not (query or shown.pages > 1)],
            member=bool(mine),
            listed=shown,
            q=query,
            show_all=show_all,
            ticks=ticks,
            unseen=sorted(ticks - seen),
            extensions=session.extensions,
            hidden_count=hidden,
            show_all_url=with_query(request.url.path, {"all": "1"}),
            form_token=token,
            action=request.url.path,
            upload_projects=upload_projects,
            upload_action=f"{request.url.path}/upload",
            uploaded=new,
            checking=new is not None and ifcgraph is not None and ifcgraph.wants(new.file_name),
            error=error,
        ),
        status_code=status_code,
        form_action=origin_of(session.callback_url),  # selecting or cancelling redirects to the client
    )


@router.get("/select-ui/{token}")
async def select_ui(
    request: Request,
    token: Token,
    web_user: WebUserDep,
    sessions: SelectionSessionsDep,
    documents: DocumentsDep,
    users: UsersDep,
    projects: ProjectsDep,
    ifcgraph: IfcGraphDep,
    all: str | None = None,
    uploaded: Annotated[str | None, Query(max_length=64)] = None,
) -> Response:
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    session = await sessions.by_token(token)
    if session is None or session.state != STATE_NEW:
        return _expired(request, web_user)
    if session.user_id != web_user.user.id:
        return _wrong_user(request, web_user)
    return await _select_page(
        request,
        web_user,
        session,
        documents=documents,
        users=users,
        projects=projects,
        show_all=all == "1",
        uploaded=uploaded,
        ifcgraph=ifcgraph,
    )


@router.post("/select-ui/{token}")
async def select_ui_submit(
    request: Request,
    token: Token,
    web_user: WebUserDep,
    sessions: SelectionSessionsDep,
    documents: DocumentsDep,
    users: UsersDep,
    projects: ProjectsDep,
) -> Response:
    require_same_origin(request)
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    session = await sessions.by_token(token)
    if session is None or session.state != STATE_NEW:
        return _expired(request, web_user)
    if session.user_id != web_user.user.id:
        return _wrong_user(request, web_user)
    form = await request.form()
    form_token = form.get("form_token")
    if not _read_form_token(request, form_token if isinstance(form_token, str) else None, SELECT_PURPOSE, session.id):
        return await _select_page(
            request,
            web_user,
            session,
            documents=documents,
            users=users,
            projects=projects,
            show_all=False,
            error=tr(request, "docs.select.error.expired"),
            status_code=400,
        )
    if form.get("action") == "cancel":
        await sessions.finish(session.id, state=STATE_CANCELLED, selected=[])
        return _callback(
            request, web_user, session.callback_url, session.callback_expires_at, {"user_cancelled_selection": "true"}
        )
    chosen = [value for value in form.getlist("selected") if isinstance(value, str) and is_uuid(value)]
    query = text(form, "q", max_length=MAX_QUERY)
    turned = text(form, "page", max_length=9)  # the button of another page; the search begins at the first
    if form.get("action") == "search" or turned:
        return await _select_page(
            request,
            web_user,
            session,
            documents=documents,
            users=users,
            projects=projects,
            show_all=form.get("all") == "1",
            query=query,
            page=int(turned) if turned.isdecimal() else 1,
            ticked=[normalize_guid(value) for value in chosen],
        )
    if not chosen:
        return await _select_page(
            request,
            web_user,
            session,
            documents=documents,
            users=users,
            projects=projects,
            show_all=False,
            error=tr(request, "docs.select.error.none"),
            status_code=400,
        )
    records = await documents.latest_many(user_id=web_user.user.id, document_ids=[normalize_guid(c) for c in chosen])
    selected = [f"{record.document_id}:{record.version_index}" for record in records]
    await sessions.finish(session.id, state=STATE_SELECTED, selected=selected)
    url = f"{api_base(request.app.state.settings)}/selection-sessions/{session.id}/documents"
    return _callback(
        request, web_user, session.callback_url, session.callback_expires_at, {"selected_documents_url": url}
    )


async def add_from_form(
    request: Request,
    web_user: WebUser,
    form: FormData,
    *,
    project_id: str,
    again_url: str,
    documents: DocumentsDep,
    projects: ProjectsDep,
    storage: StorageDep,
    settings: SettingsDep,
    ifcgraph: IfcGraphDep,
    git: GitDep,
) -> VersionRecord | Response:
    """The new document of a form's ``file`` and ``title``, in a project the caller has made sure the user may add
    to; or the page that says why the file is refused, with the way back to ``again_url``."""
    upload = form.get("file")
    if upload is None or isinstance(upload, str) or not upload.filename:
        raise HTTPException(400, "Choose a file to upload")
    file_name = sanitize_filename(upload.filename) or "document"
    title = form.get("title")
    title = title.strip()[:MAX_TITLE] if isinstance(title, str) and title.strip() else file_name
    version_id = new_id()
    key = make_key("documents", version_id)
    try:
        size, sha256 = await anyio.to_thread.run_sync(
            store_stream, storage, upload.file, key, settings.max_upload_bytes
        )
    except TooLargeError:
        raise ApiError(413, f"The file exceeds {settings.max_upload_bytes} bytes", code=CODE_UPLOAD_TOO_LARGE) from None
    if size == 0:
        storage.delete(key)
        return _message(
            request,
            web_user,
            tr(request, "docs.message.refused"),
            tr(request, "docs.message.empty_text"),
            status_code=400,
            link_url=again_url,
        )
    count = 0
    if is_step(file_name):  # F287 a: refused in every project, as the API's upload is
        try:
            _, count = await anyio.to_thread.run_sync(dangling.checked, storage.path(key))
        except BaseException:
            storage.delete(key)
            raise
    if count:
        storage.delete(key)
        return _message(
            request,
            web_user,
            tr(request, "docs.message.refused"),
            tr(request, "docs.message.dangling_text", count=count),
            status_code=422,
            link_url=again_url,
            hint=tr(request, "docs.message.refused_hint"),
        )
    project = next((p for p, _ in await projects.list_for_user(web_user.user.id) if p.project_id == project_id), None)
    checked = None
    if ifcgraph is not None and project is not None and project.block_on_validation_errors:
        checked = await ifcgraph.check_now(project_id=project_id, storage_key=key, file_name=file_name)
        if checked is not None and checked.get("error_count"):
            storage.delete(key)  # the project refuses a file with errors (ADR 0021)
            return _message(
                request,
                web_user,
                tr(request, "docs.message.refused"),
                tr(request, "docs.message.refused_text", errors=int(checked["error_count"])),
                status_code=422,
                link_url=again_url,
                findings=[i for i in checked.get("issues") or [] if i.get("severity") != "warning"],
                hint=tr(request, "docs.message.refused_hint"),
            )
    try:
        commit = await prepare(
            git,
            project_id=project_id,
            path=storage.path(key),
            file_name=file_name,
            title=title,
            author=web_user.user.username,
            author_id=web_user.user.id,
        )
        record = await documents.create_version(
            project_id=project_id,
            document_id=None,
            title=title,
            version_number="1",
            file_name=file_name,
            size_in_bytes=size,
            sha256=sha256,
            storage_key=key,
            author=web_user.user.username,
            metadata=default_metadata(
                file_name=file_name,
                size_in_bytes=size,
                sha256=sha256,
                author=web_user.user.username,
                project_name=project.name if project else "",
            ),
            max_step_id=await anyio.to_thread.run_sync(stored_history, storage, key, file_name),
            commit=commit,
        )
    except BaseException:
        storage.delete(key)
        raise
    if ifcgraph is not None:
        await ifcgraph.schedule(
            project_id=project_id,
            storage_key=key,
            file_name=file_name,
            document_id=record.document_id,
            version_index=record.version_index,
            version_id=record.version_id,
            checked=checked,
        )
    return record


@router.post("/select-ui/{token}/upload")
async def select_ui_upload(
    request: Request,
    token: Token,
    web_user: WebUserDep,
    sessions: SelectionSessionsDep,
    documents: DocumentsDep,
    users: UsersDep,
    projects: ProjectsDep,
    storage: StorageDep,
    settings: SettingsDep,
    ifcgraph: IfcGraphDep,
    git: GitDep,
) -> Response:
    """Upload a file from the selection page so it can be selected right away (not part of the specification)."""
    require_same_origin(request)
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    session = await sessions.by_token(token)
    if session is None or session.state != STATE_NEW:
        return _expired(request, web_user)
    if session.user_id != web_user.user.id:
        return _wrong_user(request, web_user)
    # The form's files are closed when this is over, also when the upload is refused: a refused file left open
    # keeps its temporary copy until the process ends.
    async with request.form(max_files=2, max_fields=10) as form:
        form_token = form.get("form_token")
        if not _read_form_token(
            request, form_token if isinstance(form_token, str) else None, SELECT_PURPOSE, session.id
        ):
            raise HTTPException(400, "The form has expired. Please try again.")
        project_id = form.get("project_id")
        role = await users.project_role(web_user.user.id, project_id) if isinstance(project_id, str) else None
        if not may_upload(role) or not isinstance(project_id, str):
            raise HTTPException(403, "You may not add documents to this project")
        record = await add_from_form(
            request,
            web_user,
            form,
            project_id=project_id,
            again_url=request.url.path.removesuffix("/upload"),
            documents=documents,
            projects=projects,
            storage=storage,
            settings=settings,
            ifcgraph=ifcgraph,
            git=git,
        )
        if isinstance(record, Response):
            return record
        page = with_query(request.url.path.removesuffix("/upload"), {"uploaded": record.document_id})
        return RedirectResponse(page, status_code=303, headers=NO_STORE)


# ---------------------------------------------------------------------------- details page


@router.get("/documents/{document_id}/versions/{version_index}/details")
async def document_details(
    request: Request,
    document_id: DocumentId,
    version_index: VersionIndex,
    web_user: WebUserDep,
    documents: DocumentsDep,
    settings: SettingsDep,
    ifcgraph: IfcGraphDep,
    users: UsersDep,
) -> Response:
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    record = (
        await documents.version(
            user_id=web_user.user.id, document_id=normalize_guid(document_id), version_index=version_index
        )
        if is_uuid(document_id)
        else None
    )
    if record is None:
        return _message(
            request,
            web_user,
            tr(request, "page.not_found.title"),
            tr(request, "docs.details.not_found"),
            status_code=404,
        )
    versions = await documents.versions(user_id=web_user.user.id, document_id=record.document_id)
    latest = max((v.version_index for v in versions), default=record.version_index)
    revert_token = await _revert_token(request, web_user, record, latest, documents, users)
    validation = await documents.validation(
        user_id=web_user.user.id,
        document_id=record.document_id,
        version_index=record.version_index,
        with_issues=True,
    )
    return render(
        request,
        "documents/details.html",
        page_context(
            request,
            web_user,
            record=record,
            versions=sorted(versions, key=lambda version: version.version_index, reverse=True),
            validation=validation,
            validation_findings=grouped(validation.issues) if validation else [],
            validation_url=f"{request.url.path}/ifc-validation",
            download_url=f"{request.url.path}/download",
            diff_url=f"{request.url.path}/ifc-diff"
            if ifcgraph is not None and ifcgraph.wants(record.file_name)
            else None,
            history_url=_history_url(request, ifcgraph)
            if ifcgraph is not None and ifcgraph.wants(record.file_name)
            else None,
            other_versions=[
                v
                for v in versions
                if v.version_index != record.version_index and ifcgraph is not None and ifcgraph.wants(v.file_name)
            ],
            dataspatium_link=dataspatium_link(
                settings,
                project_id=record.project_id,
                document_id=record.document_id,
                version_index=record.version_index,
            ),
            version_links={
                version.version_index: dataspatium_link(
                    settings,
                    project_id=record.project_id,
                    document_id=record.document_id,
                    version_index=version.version_index,
                )
                for version in versions
            },
            open_url=f"{request.url.path}/open"
            if settings.open_files_on and await users.project_role(web_user.user.id, record.project_id) is Role.MANAGER
            else None,
            revert_url=f"{request.url.path}/revert" if revert_token else None,
            revert_token=revert_token,
        ),
    )


async def _revert_token(
    request: Request, web_user: WebUser, record: VersionRecord, latest: int, documents: Any, users: Any
) -> str | None:
    """The form token of going back to this version (ADR 0037), for whoever may add the document's versions, on a
    version that is not the latest: bound to the user, the version and the latest it was shown with."""
    if record.version_index == latest:
        return None
    role = await users.project_role(web_user.user.id, record.project_id)
    if not may_upload(role) or not await documents.may_change(user_id=web_user.user.id, document_id=record.document_id):
        return None
    payload = {"user": web_user.user.id, "document": record.document_id, "version": record.version_index}
    return form_tokens(request).sign(REVERT_PURPOSE, {**payload, "base": latest})


@router.post("/documents/{document_id}/versions/{version_index}/details/revert")
async def document_revert(
    request: Request,
    document_id: DocumentId,
    version_index: VersionIndex,
    web_user: WebUserDep,
    documents: DocumentsDep,
    projects: ProjectsDep,
    users: UsersDep,
    storage: StorageDep,
    ifcgraph: IfcGraphDep,
    git: GitDep,
    form_token: Annotated[str | None, Form(max_length=4096)] = None,
) -> Response:
    """Going back to this version from its page (ADR 0037): the same as the API's revert, then the new version's page."""
    if web_user is None:
        return signin_redirect(request)
    require_same_origin(request)
    try:
        data = form_tokens(request).load(form_token, REVERT_PURPOSE)
    except FormTokenError:
        data = {}
    if not is_uuid(document_id) or data.get("user") != web_user.user.id or data.get("version") != version_index:
        raise HTTPException(403, "The form has expired; open the page again")
    if data.get("document") != normalize_guid(document_id):
        raise HTTPException(403, "The form has expired; open the page again")
    try:
        record = await reverted(
            user_id=web_user.user.id,
            username=web_user.user.username,
            document_id=normalize_guid(document_id),
            version_index=version_index,
            base_version_index=int(data["base"]),
            message=None,
            documents=documents,
            projects=projects,
            users=users,
            storage=storage,
            ifcgraph=ifcgraph,
            git=git,
        )
    except HTTPException as exc:
        said = {412: "docs.revert.conflict", 423: "docs.revert.locked"}
        key = said.get(exc.status_code, "docs.revert.failed")
        return _message(
            request, web_user, tr(request, "docs.revert.title"), tr(request, key), status_code=exc.status_code
        )
    return RedirectResponse(
        f"/documents/1.0/documents/{record.document_id}/versions/{record.version_index}/details", status_code=303
    )


@router.get("/documents/{document_id}/versions/{version_index}/details/ifc-diff")
async def document_details_diff(
    request: Request,
    document_id: DocumentId,
    version_index: VersionIndex,
    web_user: WebUserDep,
    documents: DocumentsDep,
    ifcgraph: IfcGraphDep,
    git: GitDep,
    other: Annotated[int, Query(ge=1, le=1_000_000_000)],
) -> Response:
    """The difference between this version and another of the same document, as lists (ADR 0021)."""
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    if not is_uuid(document_id) or ifcgraph is None:
        raise HTTPException(404, "Document version not found")
    a = await documents.version(
        user_id=web_user.user.id, document_id=normalize_guid(document_id), version_index=version_index
    )
    b = await documents.version(user_id=web_user.user.id, document_id=normalize_guid(document_id), version_index=other)
    if a is None or b is None or a.version_index == b.version_index:
        raise HTTPException(404, "Document version not found")
    if not ifcgraph.wants(a.file_name) or not ifcgraph.wants(b.file_name):
        raise HTTPException(400, "Only IFC files are compared")
    record = a
    a, b = sorted((a, b), key=lambda version: version.version_index)  # before is always the older one
    try:
        report = await histories.kept(ifcgraph, a, b)
        if report is None:
            for version in (a, b):  # an old version's file, read back out of git (F94 c)
                await restore_record(git, ifcgraph.storage, version)
            before, after = (a.storage_key, a.file_name), (b.storage_key, b.file_name)
            name = f"ifcdiff-{a.storage_key}-{b.storage_key}"
            report = await ifcgraph.soon.get(name, lambda: ifcgraph.diff(a=before, b=after), seconds=PAGE_WAITS_SECONDS)
            if report is None:
                context = page_context(
                    request,
                    web_user,
                    a=a,
                    b=b,
                    ahead=ifcgraph.ahead(name),
                    back_url=request.url.path[: -len("/ifc-diff")],
                )
                return render(request, "documents/comparing.html", context)
    except RuntimeError:
        return _message(
            request, web_user, tr(request, "docs.diff.failed_title"), tr(request, "docs.diff.failed"), status_code=400
        )
    return render(
        request,
        "documents/diff.html",
        page_context(
            request,
            web_user,
            a=a,
            b=b,
            record=record,
            report=report,
            back_url=request.url.path.removesuffix("/ifc-diff"),
            history_url=_history_url(request, ifcgraph),
        ),
    )


def _history_url(request: Request, ifcgraph: Any) -> str | None:
    """Where an element's history is, from a version's page or its comparison; None on a server that keeps none."""
    if ifcgraph is None or ifcgraph.postgres is None:
        return None
    return f"{request.url.path.removesuffix('/ifc-diff')}/ifc-history"


@router.get("/documents/{document_id}/versions/{version_index}/details/ifc-history")
async def document_details_history(
    request: Request,
    document_id: DocumentId,
    version_index: VersionIndex,
    web_user: WebUserDep,
    documents: DocumentsDep,
    ifcgraph: IfcGraphDep,
    guid: Annotated[str, Query(max_length=64)] = "",
) -> Response:
    """An element's history through the document's versions, by its GlobalId (F300 d)."""
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    if not is_uuid(document_id) or ifcgraph is None or ifcgraph.postgres is None:
        raise HTTPException(404, "Document version not found")
    named = {"user_id": web_user.user.id, "document_id": normalize_guid(document_id)}
    record = await documents.version(**named, version_index=version_index)
    if record is None:
        raise HTTPException(404, "Document version not found")
    guid = guid.strip()
    known = re.fullmatch(GUID, guid) is not None
    found = await histories.of_element(ifcgraph, **named, guid=guid) if known else None
    return render(
        request,
        "documents/history.html",
        page_context(
            request,
            web_user,
            record=record,
            guid=guid,
            found=found,
            back_url=request.url.path.removesuffix("/ifc-history"),
        ),
    )


@router.get("/documents/{document_id}/versions/{version_index}/details/download")
async def document_details_download(
    request: Request,
    document_id: DocumentId,
    version_index: VersionIndex,
    web_user: WebUserDep,
    documents: DocumentsDep,
    storage: StorageDep,
    git: GitDep,
) -> Response:
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    record = (
        await documents.version(
            user_id=web_user.user.id, document_id=normalize_guid(document_id), version_index=version_index
        )
        if is_uuid(document_id)
        else None
    )
    if record is None:
        raise HTTPException(404, "Document version not found")
    await restore_record(git, storage, record)  # an old version's file, read back out of git (F94 c)
    return file_response(storage, record.storage_key, media_type="application/octet-stream", filename=record.file_name)


@router.get("/documents/{document_id}/versions/{version_index}/details/ifc-validation")
async def document_details_validation(
    request: Request,
    document_id: DocumentId,
    version_index: VersionIndex,
    web_user: WebUserDep,
    documents: DocumentsDep,
) -> Response:
    """The whole report of the check against the IFC schema, as the API gives it, for the signed-in member."""
    if web_user is None:
        return signin_redirect(request)
    if (first := await first_on_account(request, web_user)) is not None:
        return first
    found = (
        await documents.validation(
            user_id=web_user.user.id,
            document_id=normalize_guid(document_id),
            version_index=version_index,
            with_issues=True,
        )
        if is_uuid(document_id)
        else None
    )
    if found is None:
        raise HTTPException(404, "This version has not been checked against the IFC schema")
    return Response(
        validation_report(found).model_dump_json(exclude_none=True),
        media_type="application/json",
        headers={**NO_STORE, "Content-Disposition": 'attachment; filename="ifc-validation.json"'},
    )
