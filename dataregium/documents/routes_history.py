# This file was generated with the assistance of an AI coding tool.
"""A document's history in its project's repository: an extension of the Documents API (ADR 0030, UL-48, fas 5.5).

``GET /documents/1.0/documents/{id}/history`` lists the commits that change the document's file, on any of the
server's branches, newest first: the versions on ``main``, an upload as it came beside the merge it became
(``upload``), the trials of change sets (``proposal``) and the uploads that did not merge, kept a day (``conflict``,
F96 b). ``GET …/versions/{index}/commit`` gives a version's commit with its parents and whole message, and
``GET …/commits/{commit}/file`` the document's file as it was at a commit of the history. All are for a member of the document's project, with the same bearer token as the Documents API, and 404 on a server without the
repositories. A commit's author and message are data: names and texts the clients wrote, cleaned of control
characters when they were committed.
"""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from pathlib import Path as FilePath
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.bcf.binary import CHUNK, attachment_header
from dataregium.deps import SettingsDep
from dataregium.ids import is_uuid, normalize_guid
from dataregium.repos.deps import GitDep
from dataregium.repos.git import Git, Logged
from dataregium.repos.writer import trailers, tree_path
from dataregium.store.documents.versions import DocumentsDep, VersionRecord
from dataregium.timeutil import canonical_iso

TAG = "Document history (extension)"
router = APIRouter(prefix="/documents/1.0", tags=[TAG])

DocumentId = Annotated[str, Path(alias="document_id", max_length=64)]
VersionIndex = Annotated[int, Path(alias="version_index", ge=1, le=1_000_000_000)]
Commit = Annotated[str, Path(min_length=40, max_length=40, pattern=r"^[0-9a-f]{40}$")]
MAX_PAGE = 500
Kind = Literal["version", "upload", "proposal", "conflict"]


class HistoryEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    commit: str = Field(description="The commit's 40 hexadecimal characters, for `ifc-diff?a=` and `?b=`.")
    parents: list[str]
    kind: Kind = Field(
        description="`version` for a version of the document; `upload` for an upload as it came, beside the merge it "
        "became; `proposal` for the trial of a change set, open or approved; `conflict` for an upload that did not "
        "merge, kept until `expires_at`."
    )
    version_index: int | None = Field(
        None, description="The version: the commit's own for `version`, the one it became part of for `upload`."
    )
    base_version_index: int | None = Field(None, description="The version it was built on.")
    merged_with_version_index: int | None = Field(None, description="The latest version a merge took in.")
    resolves_conflict: bool | None = Field(
        None, description="True for a version whose upload settled a conflict, which is among its commit's parents."
    )
    proposal_url: str | None = Field(None, description="For `proposal`: the trial's address.")
    expires_at: str | None = Field(
        None, description="For `conflict`: when the server takes it away; none for one a version settled, which stays."
    )
    author: str
    date: str = Field(description="When it was made, ISO 8601 in UTC.")
    subject: str = Field(description="The first line of its message.")
    message: str = Field(
        description="The whole message, the uploader's own in it, with the server's `Dataregium-` trailers last."
    )


class VersionCommit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    commit: str
    parents: list[str]
    author: str
    committer: str = Field(description="Who approved a change set, else the server.")
    date: str
    message: str = Field(description="The whole message, with its `Dataregium-` trailers.")
    base_version_index: int | None = None
    merged_with_version_index: int | None = None
    side_commit: str | None = Field(
        None, description="The upload as it came, when the version merged one, or the conflict it settled."
    )
    resolves_conflict: bool | None = None
    proposal_commit: str | None = Field(None, description="The trial of the change set the version was approved from.")


async def _document(
    documents: DocumentsDep, git: Git | None, user_id: str, document_id: str
) -> tuple[Git, VersionRecord, str]:
    """The document's latest version for a member of its project, the repository's git, and the file's path in
    its tree; 404 otherwise, and on a server without the repositories."""
    if git is None:
        raise HTTPException(404, "This server keeps no repositories")
    if not is_uuid(document_id):
        raise HTTPException(404, "Document not found")
    latest = await documents.latest(user_id=user_id, document_id=normalize_guid(document_id))
    if latest is None:
        raise HTTPException(404, "Document not found")
    where = tree_path(latest.document_id, latest.file_name)
    if where is None or not git.repository(latest.project_id).is_dir():
        raise HTTPException(404, "The document has no history in a repository")
    return git, latest, where


async def held_commit(
    documents: DocumentsDep, git: Git | None, user_id: str, latest: VersionRecord, commit: str
) -> tuple[Git, FilePath, str, int | None]:
    """The git, the repository, the path of the document's file in the tree of ``commit``, and the version the commit
    is, if it is one; 404 for a commit no branch of the project reaches, or that does not hold the document, or that
    the caller may not see."""
    missing = HTTPException(404, "No such commit of the document")
    where = tree_path(latest.document_id, latest.file_name)
    repository = git.repository(latest.project_id) if git is not None else None
    if git is None or repository is None or where is None or not repository.is_dir():
        raise missing
    if not await git.holds(repository, commit, where):
        raise missing
    seen = await documents.versions(user_id=user_id, document_id=latest.document_id)
    versions = {record.commit: record.version_index for record in seen if record.commit}
    # Outside the container's team a commit is one of a version seen (K9), as in the history.
    if commit not in versions and not await documents.may_change(user_id=user_id, document_id=latest.document_id):
        raise missing
    return git, repository, where, versions.get(commit)


def _number(value: str | None) -> int | None:
    return int(value) if value is not None and value.isdecimal() else None


def _entry(
    found: Logged, versions: dict[str, int], bcf: str, project_id: str, open_conflicts: set[str]
) -> HistoryEntry:
    named = trailers(found.message)
    kind: Kind = "upload"
    version_index = _number(named.get("Version"))
    proposal_url = None
    if found.commit in versions:
        kind, version_index = "version", versions[found.commit]
    elif "Proposal" in named:
        kind, version_index = "proposal", None
        if is_uuid(named.get("Topic", "")):
            proposal_url = f"{bcf}/projects/{project_id}/topics/{normalize_guid(named['Topic'])}/ifc-proposal"
    elif "Conflict-With" in named:
        kind, version_index = "conflict", None
    return HistoryEntry(
        commit=found.commit,
        parents=list(found.parents),
        kind=kind,
        version_index=version_index,
        base_version_index=_number(named.get("Base")),
        merged_with_version_index=_number(named.get("Merged-With") or named.get("Conflict-With")),
        resolves_conflict=True if kind == "version" and "Resolves-Conflict" in named else None,
        proposal_url=proposal_url,
        expires_at=named.get("Expires-At") if kind == "conflict" and found.commit in open_conflicts else None,
        author=found.author,
        date=canonical_iso(found.date),
        subject=found.message.split("\n", 1)[0],
        message=found.message.strip("\n") + "\n",
    )


@router.get(
    "/documents/{document_id}/history",
    summary="List the commits of a document's file in its project's repository",
    response_model=list[HistoryEntry],
    response_model_exclude_none=True,
)
async def document_history(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    documents: DocumentsDep,
    git: GitDep,
    settings: SettingsDep,
    top: Annotated[int, Query(alias="$top", ge=1, le=MAX_PAGE)] = 100,
    skip: Annotated[int, Query(alias="$skip", ge=0, le=1_000_000)] = 0,
) -> list[HistoryEntry]:
    """The commits that change the document's file, newest first, on `main`, beside it and on the proposals' and
    conflicts' branches; `$top` (at most 500) and `$skip` page through them. 404 for a document that is not yours, one
    whose file is not text, and on a server without the repositories. A page that is not the whole list carries
    `X-Total-Count` and `Link: <…>; rel="next"`, as the other lists do."""
    found_git, latest, where = await _document(documents, git, principal.user_id, document_id)
    repository = found_git.repository(latest.project_id)
    seen = await documents.versions(user_id=principal.user_id, document_id=latest.document_id)
    versions = {record.commit: record.version_index for record in seen if record.commit}
    if await documents.may_change(user_id=principal.user_id, document_id=latest.document_id):
        commits = await found_git.log(repository, where, skip=skip, limit=top)
        total = await found_git.count(repository, where) if len(commits) == top else 0
    else:
        # Outside the container's team only the versions seen, newest first: the branches beside them may hold the
        # team's work in progress (K9).
        mine = sorted((r for r in seen if r.commit), key=lambda r: r.version_index, reverse=True)
        shown = [await found_git.show(repository, str(r.commit)) for r in mine[skip : skip + top]]
        commits = [found for found in shown if found is not None]
        total = len(mine)
    if total > skip + top:
        following = request.url.include_query_params(**{"$skip": str(skip + top)})
        response.headers["X-Total-Count"] = str(total)
        response.headers["Link"] = f'<{following}>; rel="next"'
    bcf = f"{settings.public_url}/bcf/3.0"
    open_conflicts = set((await found_git.conflicts(repository)).values())
    return [_entry(found, versions, bcf, latest.project_id, open_conflicts) for found in commits]


@router.get(
    "/documents/{document_id}/versions/{version_index}/commit",
    summary="Get a version's commit in its project's repository",
    response_model=VersionCommit,
    response_model_exclude_none=True,
)
async def version_commit(
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    version_index: VersionIndex,
    documents: DocumentsDep,
    git: GitDep,
) -> VersionCommit:
    """The version's commit: its parents, who made and who committed it, its whole message, and the upload as it came
    or the trial of the change set when the version is a merge of one. 404 for a version that is not yours or has no
    commit, and on a server without the repositories."""
    found_git, latest, _ = await _document(documents, git, principal.user_id, document_id)
    record = await documents.version(
        user_id=principal.user_id, document_id=latest.document_id, version_index=version_index
    )
    if record is None or not record.commit:
        raise HTTPException(404, "The version has no commit")
    repository = found_git.repository(latest.project_id)
    found = await found_git.show(repository, record.commit)
    if found is None:
        raise HTTPException(404, "The version's commit is not in the repository")
    named = trailers(found.message)
    side = proposal = None
    if len(found.parents) > 1:
        other = await found_git.show(repository, found.parents[1])
        if other is not None and "Proposal" in trailers(other.message):
            proposal = other.commit
        else:
            side = found.parents[1]
    return VersionCommit(
        commit=found.commit,
        parents=list(found.parents),
        author=found.author,
        committer=found.committer,
        date=canonical_iso(found.date),
        message=found.message.strip("\n") + "\n",
        base_version_index=_number(named.get("Base")),
        merged_with_version_index=_number(named.get("Merged-With")),
        side_commit=side,
        resolves_conflict=True if "Resolves-Conflict" in named else None,
        proposal_commit=proposal,
    )


@router.get(
    "/documents/{document_id}/commits/{commit}/file",
    summary="Download a document's file as it was at a commit of its history",
    response_class=StreamingResponse,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
async def commit_file(
    principal: DocumentsPrincipal, document_id: DocumentId, commit: Commit, documents: DocumentsDep, git: GitDep
) -> StreamingResponse:
    """The file's bytes at a commit of `GET …/history`: a version, an upload as it came, a change set's trial or an
    upload that did not merge. 404 for a document that is not yours, a commit that does not hold it or that you may
    not see, and on a server without the repositories."""
    found_git, latest, _ = await _document(documents, git, principal.user_id, document_id)
    _, repository, where, _ = await held_commit(documents, found_git, principal.user_id, latest, commit)
    folder = tempfile.TemporaryDirectory(prefix="commit-file-")
    try:
        target = FilePath(folder.name) / "file"
        await found_git.blob_to(repository, commit, where, target)
        size = target.stat().st_size
    except BaseException:
        folder.cleanup()
        raise
    return StreamingResponse(
        _sent(folder, target),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": attachment_header(latest.file_name),
            "Content-Length": str(size),
            "X-Content-Type-Options": "nosniff",
        },
    )


def _sent(folder: tempfile.TemporaryDirectory[str], path: FilePath) -> Iterator[bytes]:
    """The file in chunks; its folder goes with the last one, or with the answer when the client leaves."""
    with folder, path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            yield chunk
