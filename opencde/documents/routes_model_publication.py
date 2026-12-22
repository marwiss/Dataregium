# This file was generated with the assistance of an AI coding tool.
"""The publication of an information model's containers in one call: an extension of the Documents API (SA-297).

``POST …/information-models/{model_id}/publication`` moves the shared revisions of the containers it names to
``published``, all of them or none. Each is named with the ETag the manager read, and is held to what
``…/containers/{document_id}/transitions`` holds one container to: the role, the lock, the revision's state. The
containers are locked in one order and read again under their locks, so that what is published is what was read. With
``dry_run`` everything is done and taken back, so that the answer is the one the publication would give.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from opencde import audit
from opencde.accounts.roles import Role
from opencde.auth.dependencies import DocumentsPrincipal
from opencde.deps import AuditLogDep, PostgresDep, SettingsDep, UsersDep, client_ip
from opencde.documents import containers, revisions
from opencde.documents.routes_containers import (
    REASON,
    ProjectId,
    _base,
    _database,
    _etag,
    _invalid,
    _one,
    _role,
    _template,
)
from opencde.documents.routes_models import TAG, ModelId, _id, _view
from opencde.errors import CODE_CONFLICT, ApiError
from opencde.ids import is_uuid, normalize_guid
from opencde.postgres.database import Tx
from opencde.repos.deps import GitDep

router = APIRouter(prefix="/documents/1.0", tags=[TAG])

MAX_CONTAINERS = 200
#: The named containers of the project, locked in the order of their ids, so that two publications at once wait for
#: each other instead of locking each other out.
LOCKED = """
SELECT document_id FROM documents WHERE project_id = $1 AND document_id = ANY($2::text[])
ORDER BY document_id COLLATE "C" FOR UPDATE
"""


class ContainerNamed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(min_length=1, max_length=64, description="A container of the model.")
    etag: str = Field(min_length=1, max_length=100, description="Its ETag, as `GET …/containers/{document_id}` gave.")
    status: str | None = Field(
        None, pattern=containers.CODE, description="A status code of the template; left out, it keeps its own."
    )


class PublicationPOST(BaseModel):
    model_config = ConfigDict(extra="forbid")

    containers: list[ContainerNamed] = Field(min_length=1, max_length=MAX_CONTAINERS)
    reason: str | None = Field(None, max_length=REASON, description="Why, for each container's journal.")
    dry_run: bool = Field(False, description="Answer what would be published, and publish nothing.")


class _Tried(Exception):
    """A dry run that went through: raised in the transaction, so that everything it did is taken back."""

    def __init__(self, published: list[dict[str, Any]]) -> None:
        super().__init__("tried")
        self.published = published


def _left_out(member: dict[str, Any]) -> dict[str, Any]:
    """A container of the model that the call did not name, with why it is not published by it."""
    state = (member["revision"] or {}).get("state")
    code = {revisions.PUBLISHED: "already_published", revisions.SHARED: "not_named"}.get(state, "not_shared")
    return {"document_id": member["document_id"], "title": member["title"], "state": state, "code": code}


@router.post(
    "/projects/{project_id}/information-models/{model_id}/publication",
    summary="Information models (extension): publish its containers together",
)
async def model_publication(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    model_id: ModelId,
    body: PublicationPOST,
    users: UsersDep,
    postgres: PostgresDep,
    settings: SettingsDep,
    audit_log: AuditLogDep,
    git: GitDep,
) -> dict[str, Any]:
    """A manager publishes the named containers' shared revisions, all or none. 409 with ``containers``, each with
    why it cannot be published (``not_in_model``, ``changed``, ``locked`` or ``not_shared``), and then nothing is.
    ``left_out`` lists the model's other containers. ``dry_run`` answers the same and publishes nothing."""
    database = _database(postgres)
    pid, role = await _role(users, principal, project_id)
    mid = _id(model_id, "Information model")
    model = await _view(database, principal.user_id, pid, mid, role)
    if role is not Role.MANAGER:
        raise HTTPException(403, "Only a manager publishes an information model's containers")
    named = {normalize_guid(item.document_id): item for item in body.containers if is_uuid(item.document_id)}
    if len(named) != len(body.containers):
        raise _invalid("containers names each container once, by its document_id", "containers")
    if any(item.status is not None for item in body.containers):
        template, _ = await _template(database, pid)
        known = {entry.code for entry in template.status_codes}
        if any(item.status is not None and item.status not in known for item in body.containers):
            raise _invalid("a status is not one of the template's status_codes", "containers")
    base = _base(settings)

    async def work(tx: Tx) -> tuple[list[dict[str, Any]], list[revisions.Tagging]]:
        members = {m["document_id"] for m in (await _view(tx, principal.user_id, pid, mid, role))["members"]}
        await tx.run(LOCKED, pid, sorted(named))
        refused = []
        for did, item in named.items():
            why = await _refusal(tx, did, item.etag) if did in members else ("not_in_model", "It is not in the model")
            if why is not None:
                refused.append({"document_id": did, "code": why[0], "message": why[1]})
        if refused:
            raise ApiError(
                409,
                f"{len(refused)} of the {len(named)} containers cannot be published, so none is",
                code=CODE_CONFLICT,
                details={"field": "containers", "containers": refused},
            )
        published, taggings = [], []
        for did in sorted(named):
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
        for did in named:  # read when all are moved, in the order they were named
            now = await _one(tx, principal, pid, did, role, base)
            published.append({"document_id": did, "revision": now["revision"], "etag": _etag(now)})
        if body.dry_run:
            raise _Tried(published)
        return published, taggings

    async def _refusal(tx: Tx, did: str, etag: str) -> tuple[str, str] | None:
        """Why the locked container is not published, or None; the same reasons as for one container."""
        current = await _one(tx, principal, pid, did, role, base)
        if current["lock"] is not None and not current["lock"]["mine"]:
            return "locked", "Someone else holds the container's lock"
        if _etag(current) != etag:
            return "changed", "The container has changed since it was read"
        if "publish" not in current["actions"] or current["latest_version"] is None:
            return "not_shared", "Only a shared revision with a version is published"
        return None

    try:
        published, taggings = await database.write(work)
    except _Tried as tried:
        published, taggings = tried.published, []
    else:
        await revisions.tag(git, database, taggings, principal.username, principal.user_id)
        await audit.record(
            audit_log,
            "information_models.publish",
            actor=principal.user_id,
            client_id=principal.client_id,
            ip=client_ip(request),
            details={"project_id": pid, "model_id": mid, "document_ids": sorted(named)},
        )
    left_out = [_left_out(member) for member in model["members"] if member["document_id"] not in named]
    return {"dry_run": body.dry_run, "published": published, "left_out": left_out}
