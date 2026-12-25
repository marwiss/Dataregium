# This file was generated with the assistance of an AI coding tool.
"""The publication of an information model's containers in one call: an extension of the Documents API (SA-297).

``POST …/information-models/{model_id}/publication`` moves the shared revisions of the containers it names to
``published``, all of them or none. Each is named with the ETag the manager read, and is held to what
``…/containers/{document_id}/transitions`` holds one container to: the role, the lock, the revision's state. The
project is held open and the model and its containers are locked first, in one order, and everything is read under
those locks: the caller's role, the model's containers and each container, so that what is published is what was read.
With ``dry_run`` everything is done and taken back, so that the answer is the one the publication would give, but for
the ETags, which only a publication makes. A container from before the revisions, which has none yet, is not shared
here; its own transition makes it one.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from dataregium import audit
from dataregium.accounts.roles import Role
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import AuditLogDep, PostgresDep, SettingsDep, StorageDep, UsersDep, client_ip
from dataregium.documents import containers, delivery, revisions
from dataregium.documents.routes_containers import (
    REASON,
    ProjectId,
    _base,
    _database,
    _etag,
    _invalid,
    _role,
    _several,
    _template,
)
from dataregium.documents.routes_models import MODEL_LOCK, TAG, ModelId, _id, _view
from dataregium.errors import CODE_CONFLICT, ApiError
from dataregium.ids import is_uuid, normalize_guid
from dataregium.ifcgraph.service import IfcGraphDep
from dataregium.postgres.database import Tx
from dataregium.ratelimit import RATE_UPLOAD, limiter
from dataregium.repos.deps import GitDep
from dataregium.store.documents.versions import DocumentsDep

router = APIRouter(prefix="/documents/1.0", tags=[TAG])

MAX_CONTAINERS = 200
#: The project held open while its containers are published: its closing (K17) locks the row for update and waits.
PROJECT_OPEN = "SELECT project_id FROM projects WHERE project_id = $1 FOR KEY SHARE"
ROLE = "SELECT member_role(project_id, role) AS role FROM memberships WHERE user_id = $1 AND project_id = $2"
#: The named containers of the project, locked in the order of their ids, so that two publications at once wait for
#: each other instead of locking each other out.
LOCKED = """
SELECT document_id FROM documents WHERE project_id = $1 AND document_id = ANY($2::text[])
ORDER BY document_id COLLATE "C" FOR UPDATE
"""


REFUSED = "Only a manager publishes an information model's containers"


class ContainerNamed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(min_length=1, max_length=64, description="A container of the model.")
    etag: str = Field(min_length=1, max_length=100, description="Its ETag, as `GET …/containers/{document_id}` gave.")
    status: str | None = Field(
        None, pattern=containers.CODE, description="A status code of the template; left out, it keeps its own."
    )


class PublicationPOST(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    containers: list[ContainerNamed] = Field(min_length=1, max_length=MAX_CONTAINERS)
    reason: str | None = Field(None, max_length=REASON, description="Why, for each container's journal.")
    dry_run: bool = Field(False, description="Answer what would be published, and publish nothing.")


class _Tried(Exception):
    """A dry run that went through: raised in the transaction, so that everything it did is taken back."""

    def __init__(self, published: list[dict[str, Any]], left_out: list[dict[str, Any]]) -> None:
        super().__init__("tried")
        self.published, self.left_out = published, left_out


def _left_out(member: dict[str, Any]) -> dict[str, Any]:
    """A container of the model that the call did not name, with why it is not published by it."""
    state = (member["revision"] or {}).get("state")
    code = {revisions.PUBLISHED: "already_published", revisions.SHARED: "not_named"}.get(state, "not_shared")
    return {"document_id": member["document_id"], "title": member["title"], "state": state, "code": code}


@router.post(
    "/projects/{project_id}/information-models/{model_id}/publication",
    summary="Information models (extension): publish its containers together",
)
@limiter.limit(RATE_UPLOAD)
async def model_publication(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    model_id: ModelId,
    body: PublicationPOST,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    git: GitDep,
    storage: StorageDep,
    documents: DocumentsDep,
    ifcgraph: IfcGraphDep,
) -> dict[str, Any]:
    """A manager publishes the named containers' shared revisions, all or none. 409 with ``containers``, each with
    why it cannot be published (``not_in_model``, ``changed``, ``locked`` or ``not_shared``), and then nothing is;
    409 with ``reason`` ``checking`` and ``Retry-After`` while a version is tried against the project's IDS documents.
    ``left_out`` lists the model's other containers. ``dry_run`` answers the same, but without ETags, and publishes
    nothing."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    mid = _id(model_id, "Information model")
    model = await _view(database, principal.user_id, pid, mid, role)  # 404 for one the project lacks
    if role is not Role.MANAGER:
        raise HTTPException(403, REFUSED)
    named = {normalize_guid(item.document_id): item for item in body.containers if is_uuid(item.document_id)}
    if len(named) != len(body.containers):
        raise _invalid("containers names each container once, by its document_id", "containers")
    if any(item.status is not None for item in body.containers):
        template, _ = await _template(database, pid)
        known = {entry.code for entry in template.status_codes}
        if any(item.status is not None and item.status not in known for item in body.containers):
            raise _invalid("a status is not one of the template's status_codes", "containers")
    base = _base(settings)
    dids = sorted(named)
    if not body.dry_run:
        inside_now = {member["document_id"] for member in model["members"]}
        read_now = await _several(database, principal, pid, dids, role, base)
        held = [read_now.get(did) if did in inside_now else None for did in dids]
        if all(_refusal(one, named[did].etag) is None for did, one in zip(dids, held, strict=True)):
            tried_ = [one for one in held if one is not None]
            await delivery.ready(ifcgraph, git, storage, documents, user_id=principal.user_id, containers=tried_)

    async def work(tx: Tx) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[revisions.Tagging]]:
        await tx.one(PROJECT_OPEN, pid)
        acting = await tx.one(ROLE, principal.user_id, pid)
        if acting is None:  # no member any longer
            raise HTTPException(404, "Project not found")
        if acting["role"] != Role.MANAGER.value:  # demoted, or the project closed, since the read
            raise HTTPException(403, REFUSED)
        if await tx.one(MODEL_LOCK, mid, pid) is None:
            raise HTTPException(404, "Information model not found")
        await tx.run(LOCKED, pid, dids)
        members = (await _view(tx, principal.user_id, pid, mid, role))["members"]
        inside = {member["document_id"] for member in members}
        read = await _several(tx, principal, pid, dids, role, base)
        refused = []
        for did, item in named.items():
            why = _refusal(read.get(did) if did in inside else None, item.etag)
            if why is not None:
                refused.append({"document_id": did, "code": why[0], "message": why[1]})
        if refused:
            raise ApiError(
                409,
                f"{len(refused)} of the {len(named)} containers cannot be published, so none is",
                code=CODE_CONFLICT,
                details={"field": "containers", "containers": refused},
            )
        taggings = []
        for did in dids:
            tagging = await revisions.move(
                tx,
                project_id=pid,
                document_id=did,
                to=revisions.PUBLISHED,
                username=principal.username,
                reason=body.reason,
                status=named[did].status,
                git_on=git is not None,
            )
            taggings += [tagging] if tagging else []
        now = await _several(tx, principal, pid, dids, role, base)
        published = [{"document_id": did, "revision": now[did]["revision"], "etag": _etag(now[did])} for did in named]
        left_out = [_left_out(member) for member in members if member["document_id"] not in named]
        if body.dry_run:
            raise _Tried([{**one, "etag": None} for one in published], left_out)
        return published, left_out, taggings

    try:
        published, left_out, taggings = await database.write(work)
    except _Tried as tried:
        return {"dry_run": True, "published": tried.published, "left_out": tried.left_out}
    await audit.record(  # before the tags, which take a while for many containers
        audit_log,
        "information_models.publish",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={
            "project_id": pid,
            "model_id": mid,
            "containers": {one["document_id"]: one["revision"]["code"] for one in published},
        },
    )
    await revisions.tag(git, database, taggings, principal.username, principal.user_id)
    return {"dry_run": False, "published": published, "left_out": left_out}


def _refusal(current: dict[str, Any] | None, etag: str) -> tuple[str, str] | None:
    """Why the locked container is not published, or None; the same reasons as for one container. One that is not in
    the model, not in the project or not there at all is said alike."""
    if current is None:
        return "not_in_model", "It is not in the model"
    if current["lock"] is not None and not current["lock"]["mine"]:
        return "locked", "Someone else holds the container's lock"
    if _etag(current) != etag:
        return "changed", "The container has changed since it was read"
    if "publish" not in current["actions"] or current["latest_version"] is None:
        return "not_shared", "Only a shared revision with a version is published"
    return None
