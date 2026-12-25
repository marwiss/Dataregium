# This file was generated with the assistance of an AI coding tool.
"""The modelling operations over REST: an extension of the server's own, ``/model-ops/1.0`` (ADR 0036 step 2, SA-233).

A client opens a change set on a version of an IFC document, adds steps to it, tries it and proposes it, as the MCP
endpoint's change sets do (ADR 0028) and on the same drafts (``store/jobs/drafts.py``): the server gives each change set
its id, from which the GlobalIds its operations make are derived (ifc-model-ops's ``derived_global_id``), so that the
client's preview and the server's trial agree. The steps are operations of ifc-model-ops's catalogue in the form a
change set carries them (``operation``, the refs ``new-n`` counted by the server), each checked as the write tools
check a call (``changes.take_ops``); nothing is applied until ``try`` asks for it, which runs the operations on the base
version in the apply worker and keeps what they did on the change set until its steps change. ``proposals`` puts it on
a BCF topic as its snippet and queues the trial a person approves in Dataspatium; ``mode: "commit"`` is always 403
(F246 a). The steps are counted in the ETag, and ``If-Match`` on it keeps two windows from writing past each other.

For whoever may add the project's documents (an editor or a manager); every change set is its user's alone, reached
from the user through ``MEMBER_OF``, open 24 hours after its last use, at most ``MAX_OPEN`` per user and ``MAX_STEPS``
steps. The audit log records ``model_ops.opened`` and ``model_ops.proposed`` with identifiers and counts only.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Annotated, Any, Literal

import structlog
from fastapi import APIRouter, Header, HTTPException, Path, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from dataregium import audit
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.bcf.schemas import TEXT_MAX
from dataregium.deps import AuditLogDep, GraphDep, PostgresDep, SettingsDep, StorageDep, UsersDep, client_ip
from dataregium.documents import type_libraries
from dataregium.documents.changes import OPS_FORM, OpRefused, take_ops
from dataregium.documents.draft_proposal import ProposalRefused, propose_draft
from dataregium.documents.routes_api import _may_upload
from dataregium.errors import CODE_CONFLICT, CODE_VALIDATION, CODE_VERSION_CONFLICT, ApiError
from dataregium.ids import is_uuid, new_id, normalize_guid
from dataregium.ifcgraph.service import IfcGraphDep, IfcGraphService
from dataregium.mcp import write_tools
from dataregium.ratelimit import RATE_UPLOAD, limiter
from dataregium.store.cde import ChangeSetDraftStore
from dataregium.store.documents.postgres import document_store
from dataregium.store.jobs.drafts import MAX_OPEN, MAX_STEPS, ChangeSetDraft, DraftRefused
from dataregium.store.jobs.postgres import change_set_draft_store
from dataregium.timeutil import now_iso

log = structlog.get_logger(__name__)

TAG = "Modelling operations (extension)"
PREFIX = "/model-ops/1.0"
router = APIRouter(prefix=PREFIX, tags=[TAG])

ChangesetId = Annotated[str, Path(alias="changeset_id", max_length=64)]
IfMatch = Annotated[str | None, Header(alias="If-Match", max_length=40)]
UNKNOWN = "No open change set with this id: it is unknown, someone else's, or it closed 24 hours after its last use"
TOOL_CALL = "model-ops:"  # the provenance's tool_call, the steps' tools after it


class OpenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    document_id: str = Field(max_length=64, description="The IFC document to change.")
    version_index: int | None = Field(
        None, ge=1, le=1_000_000_000, description="The version the steps build on; null for the latest."
    )


class StepsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ops: list[dict[str, Any]] = Field(
        min_length=1,
        max_length=MAX_STEPS,
        description="Operations of ifc-model-ops's catalogue, in the form a change set carries them (`tool` and the "
        "operation's fields, refs `new-n` for what earlier steps created): appended in order, or none of them.",
    )


class ProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["propose", "commit"] = Field(
        "propose", description="`propose`; `commit` is always refused with 403 (F246 a): a person approves."
    )
    title: str = Field(min_length=1, max_length=200, description="The topic's title: what the change set changes.")
    description: str | None = Field(
        None, max_length=TEXT_MAX, description="The topic's description; null for the steps' own lines."
    )


class Base(BaseModel):
    document_id: str
    version_index: int


class Step(BaseModel):
    index: int = Field(description="The step's place in the change set, from 1.")
    tool: str
    description: str = Field(description="The step in English words, for logs; a client shows its own.")
    refs: list[str] = Field(description="The refs (`new-n`) of what the step creates, in order.")


class ChangeSetModel(BaseModel):
    changeset_id: str = Field(description="The change set's id, from which its new GlobalIds are derived.")
    base: Base
    created_at: str
    expires_at: str = Field(description="When it closes: 24 hours after its last use.")
    catalogue: str = Field(description="The version of ifc-model-ops's catalogue the server takes.")
    max_steps: int
    count: int = Field(description="How many steps it holds, as its ETag says.")
    steps: list[Step]
    topic_guid: str | None = Field(None, description="The topic it was proposed on, once it was.")
    trial_url: str


class StepsAdded(BaseModel):
    count: int
    steps: list[Step] = Field(description="The steps this call added.")
    expires_at: str


class StepRemoved(BaseModel):
    count: int
    removed: Step | None = Field(description="The step taken off; null when there was none.")


class TrialModel(BaseModel):
    state: Literal["none", "running", "done", "failed"] = Field(
        description="`none` until one is asked for and again when the steps change; `failed` when it could not run."
    )
    steps: int | None = Field(None, description="How many steps it tries: the ETag it was asked with.")
    started_at: str | None = None
    finished_at: str | None = None
    result: dict[str, Any] | None = Field(
        None,
        description="What the operations did to the base: `count`, `applied`, `created` (a GlobalId per ref), "
        "`objects`, `removed`, `notes`, `failed` (null, or the operation that stopped them: `op` from 0, `tool`, `error`, and `global_id` for a derived "
        "GlobalId the base holds already) and the changes' `problems`.",
    )
    status_url: str


class ProposalModel(BaseModel):
    topic_guid: str
    state: Literal["queued"] = "queued"
    ops: int
    changes: int
    proposal_url: str = Field(description="The trial a person approves: `GET …/topics/{topic_guid}/ifc-proposal`.")


class OpenDraft(BaseModel):
    changeset_id: str
    document_id: str
    version_index: int
    count: int
    expires_at: str


def _drafts(graph: Any, postgres: Any) -> ChangeSetDraftStore:
    return change_set_draft_store(graph, postgres)


def _etag(count: int) -> str:
    return f'"{count}"'


class _Stale(Exception):
    def __init__(self, count: int) -> None:
        self.count = count


def _check_match(if_match: str | None, count: int) -> None:
    """``If-Match`` on the steps' count: absent or ``*`` takes any; otherwise :class:`_Stale` unless it names it."""
    if if_match is None or if_match.strip() == "*":
        return
    given = {tag.strip().removeprefix("W/") for tag in if_match.split(",")}
    if _etag(count) not in given:
        raise _Stale(count)


def _stale(count: int) -> ApiError:
    return ApiError(
        412,
        f"The change set holds {count} steps, not the ones If-Match names: read it again",
        code=CODE_VERSION_CONFLICT,
        details={"steps": count},
    )


def _steps(draft: ChangeSetDraft, first: int = 0) -> list[Step]:
    return [
        Step(
            index=index,
            tool=str(step["tool"]),
            description=write_tools.describe(step),
            refs=[str(step["ref"])] if step.get("ref") else [str(ref) for ref in step.get("refs") or []],
        )
        for index, step in enumerate(draft.steps[first:], first + 1)
    ]


def _model(draft: ChangeSetDraft) -> ChangeSetModel:
    return ChangeSetModel(
        changeset_id=draft.changeset_id,
        base=Base(**draft.base),
        created_at=draft.created_at,
        expires_at=draft.expires_at,
        catalogue=str(write_tools.CATALOGUE["catalogue"]),
        max_steps=MAX_STEPS,
        count=len(draft.steps),
        steps=_steps(draft),
        topic_guid=draft.topic_guid,
        trial_url=f"{PREFIX}/change-sets/{draft.changeset_id}/try",
    )


async def _owned(drafts: ChangeSetDraftStore, users: Any, user_id: str, changeset_id: str) -> ChangeSetDraft:
    """The caller's open change set, in a project where the caller may still add documents; 404 otherwise."""
    found = None
    if is_uuid(changeset_id):
        found = await drafts.get(user_id=user_id, changeset_id=normalize_guid(changeset_id))
    if found is None:
        raise HTTPException(404, UNKNOWN)
    await _may_upload(users, user_id, found.project_id)
    return found


async def _update(drafts: ChangeSetDraftStore, user_id: str, draft: ChangeSetDraft, change: Any) -> ChangeSetDraft:
    try:
        changed = await drafts.update(user_id=user_id, changeset_id=draft.changeset_id, change=change)
    except _Stale as stale:
        raise _stale(stale.count) from None
    except DraftRefused as refused:
        raise ApiError(400, str(refused), code=CODE_VALIDATION, details={"field": "ops"}) from None
    if changed is None:
        raise HTTPException(404, UNKNOWN)
    return changed


def _module(ifcgraph: IfcGraphService | None) -> IfcGraphService:
    if ifcgraph is None:
        raise HTTPException(404, "The modelling operations are off on this server: the BIM functions are off")
    return ifcgraph


@router.post(
    "/change-sets",
    summary="Open a change set on a version of an IFC document",
    response_model=ChangeSetModel,
    status_code=201,
    responses={409: {"description": "The caller has the most open change sets one user may have; `open` lists them."}},
)
@limiter.limit(RATE_UPLOAD)
async def open_change_set(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    body: OpenRequest,
    graph: GraphDep,
    postgres: PostgresDep,
    users: UsersDep,
    audit_log: AuditLogDep,
    ifcgraph: IfcGraphDep,
) -> ChangeSetModel:
    """For whoever may add the project's documents (403 otherwise); 404 for a document or version the caller cannot
    see; 422 `validation_error` on `document_id` for a version that is no IFC model."""
    _module(ifcgraph)
    user_id = principal.user_id
    documents = document_store(graph, postgres)
    document_id = normalize_guid(body.document_id) if is_uuid(body.document_id) else None
    latest = await documents.latest(user_id=user_id, document_id=document_id) if document_id else None
    if latest is None or document_id is None:
        raise HTTPException(404, "Document not found")
    await _may_upload(users, user_id, latest.project_id)
    version = latest
    if body.version_index is not None and body.version_index != latest.version_index:
        version = await documents.version(user_id=user_id, document_id=document_id, version_index=body.version_index)
    if version is None:
        raise HTTPException(404, "Document version not found")
    if not IfcGraphService.wants(version.file_name):
        raise ApiError(
            422, "The version is no IFC model (.ifc or .ifczip)", code=CODE_VALIDATION, details={"field": "document_id"}
        )
    drafts = _drafts(graph, postgres)
    draft = await drafts.open(
        user_id=user_id, project_id=latest.project_id, document_id=document_id, version_index=version.version_index
    )
    if draft is None:
        listed = [
            OpenDraft(
                changeset_id=found.changeset_id,
                document_id=found.document_id,
                version_index=found.version_index,
                count=len(found.steps),
                expires_at=found.expires_at,
            ).model_dump()
            for found in await drafts.listing(user_id=user_id)
        ]
        raise ApiError(
            409,
            f"You have {MAX_OPEN} open change sets, the most one user has: propose or close one of them",
            code=CODE_CONFLICT,
            details={"open": listed},
        )
    await audit.record(
        audit_log,
        "model_ops.opened",
        actor=user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={
            "project_id": draft.project_id,
            "document_id": draft.document_id,
            "version_index": draft.version_index,
            "changeset_id": draft.changeset_id,
        },
    )
    response.headers["ETag"] = _etag(0)
    response.headers["Location"] = f"{PREFIX}/change-sets/{draft.changeset_id}"
    return _model(draft)


@router.get("/change-sets/{changeset_id}", summary="A change set and its steps", response_model=ChangeSetModel)
async def get_change_set(
    response: Response,
    principal: DocumentsPrincipal,
    changeset_id: ChangesetId,
    graph: GraphDep,
    postgres: PostgresDep,
    users: UsersDep,
) -> ChangeSetModel:
    """The ETag counts its steps, for `If-Match` on the calls that change them."""
    draft = await _owned(_drafts(graph, postgres), users, principal.user_id, changeset_id)
    response.headers["ETag"] = _etag(len(draft.steps))
    return _model(draft)


@router.post("/change-sets/{changeset_id}/steps", summary="Add steps to a change set", response_model=StepsAdded)
@limiter.limit(RATE_UPLOAD)
async def add_steps(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    changeset_id: ChangesetId,
    body: StepsRequest,
    graph: GraphDep,
    postgres: PostgresDep,
    users: UsersDep,
    if_match: IfMatch = None,
) -> StepsAdded:
    """Each operation is checked as the write tools check a call, in order after the steps the change set holds:
    400 `validation_error` with `field` `ops[i]` for the first that is not one they make, and then none is added, and
    with `field` `library` for a type library the change set's container does not reach (ADR 0038). 412
    `version_conflict` with `steps` when `If-Match` names another count. Nothing is applied: `try` does that."""
    drafts = _drafts(graph, postgres)
    draft = await _owned(drafts, users, principal.user_id, changeset_id)
    try:  # a type library the container does not reach is refused before a step is kept (ADR 0038)
        await type_libraries.check(postgres, principal.user_id, draft.project_id, draft.document_id, body.ops)
    except type_libraries.LibraryRefused as refused:
        raise ApiError(400, str(refused), code=CODE_VALIDATION, details={"field": "library"}) from None
    before: list[int] = []

    def add(found: ChangeSetDraft) -> ChangeSetDraft:
        _check_match(if_match, len(found.steps))
        before[:] = [len(found.steps)]
        cs = {"ops": list(found.steps), "refs": found.refs}
        take_ops(cs, body.ops)
        return replace(found, steps=cs["ops"], refs=cs["refs"])

    try:
        changed = await _update(drafts, principal.user_id, draft, add)
    except OpRefused as refused:
        raise ApiError(
            400, f"ops[{refused.index}]: {refused}", code=CODE_VALIDATION, details={"field": f"ops[{refused.index}]"}
        ) from None
    response.headers["ETag"] = _etag(len(changed.steps))
    return StepsAdded(count=len(changed.steps), steps=_steps(changed, before[0]), expires_at=changed.expires_at)


@router.delete(
    "/change-sets/{changeset_id}/steps/last", summary="Take the last step off a change set", response_model=StepRemoved
)
async def remove_last_step(
    response: Response,
    principal: DocumentsPrincipal,
    changeset_id: ChangesetId,
    graph: GraphDep,
    postgres: PostgresDep,
    users: UsersDep,
    if_match: IfMatch = None,
) -> StepRemoved:
    """The refs the step gave out are given out again by the next step that creates something. 412
    `version_conflict` with `steps` when `If-Match` names another count."""
    drafts = _drafts(graph, postgres)
    draft = await _owned(drafts, users, principal.user_id, changeset_id)
    taken: list[Step] = []

    def remove(found: ChangeSetDraft) -> ChangeSetDraft:
        _check_match(if_match, len(found.steps))
        taken.clear()
        if not found.steps:
            return found
        taken.extend(_steps(found, len(found.steps) - 1))
        last = found.steps[-1]
        refs = 1 if last.get("ref") else len(last.get("refs") or [])
        return replace(found, steps=found.steps[:-1], refs=found.refs - refs)

    changed = await _update(drafts, principal.user_id, draft, remove)
    response.headers["ETag"] = _etag(len(changed.steps))
    return StepRemoved(count=len(changed.steps), removed=taken[0] if taken else None)


@router.delete("/change-sets/{changeset_id}", summary="Close a change set", status_code=204)
async def close_change_set(
    principal: DocumentsPrincipal,
    changeset_id: ChangesetId,
    graph: GraphDep,
    postgres: PostgresDep,
    users: UsersDep,
) -> Response:
    """The change set and its steps go; a topic it was proposed on stays."""
    drafts = _drafts(graph, postgres)
    draft = await _owned(drafts, users, principal.user_id, changeset_id)
    if not await drafts.close(user_id=principal.user_id, changeset_id=draft.changeset_id):
        raise HTTPException(404, UNKNOWN)
    return Response(status_code=204)


def _trial(draft: ChangeSetDraft) -> TrialModel:
    trial = draft.trial or {}
    return TrialModel(
        state=trial.get("state", "none"),
        steps=trial.get("steps"),
        started_at=trial.get("started_at"),
        finished_at=trial.get("finished_at"),
        result=trial.get("result"),
        status_url=f"{PREFIX}/change-sets/{draft.changeset_id}/try",
    )


@router.post(
    "/change-sets/{changeset_id}/try",
    summary="Try a change set's operations on its base",
    response_model=TrialModel,
    status_code=202,
)
@limiter.limit(RATE_UPLOAD)
async def start_trial(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    changeset_id: ChangesetId,
    graph: GraphDep,
    postgres: PostgresDep,
    users: UsersDep,
    ifcgraph: IfcGraphDep,
    if_match: IfMatch = None,
) -> TrialModel:
    """The operations run on the base version in the apply worker, with the GlobalIds derived from the change set's
    id; nothing is kept but what they did, on the change set, until its steps change. 202 with `status_url`, which
    answers `running` until it is `done` or `failed`; asking again starts it anew. 400 for an empty change set, 412
    when `If-Match` names another count."""
    service = _module(ifcgraph)
    drafts = _drafts(graph, postgres)
    draft = await _owned(drafts, users, principal.user_id, changeset_id)
    trial_id = new_id()

    def start(found: ChangeSetDraft) -> ChangeSetDraft:
        _check_match(if_match, len(found.steps))
        if not write_tools.to_wheel(found.steps):
            raise DraftRefused("The change set has no operation to try: add a step first")
        trial = {"id": trial_id, "state": "running", "steps": len(found.steps), "started_at": now_iso()}
        return replace(found, trial=trial)

    started = await _update(drafts, principal.user_id, draft, start)
    service.background(
        _run_trial(drafts, service, started, principal.user_id, principal.username, trial_id),
        name=f"model-ops-trial-{started.changeset_id}",
    )
    response.headers["ETag"] = _etag(len(started.steps))
    response.headers["Location"] = f"{PREFIX}/change-sets/{started.changeset_id}/try"
    return _trial(started)


async def _run_trial(
    drafts: ChangeSetDraftStore,
    service: IfcGraphService,
    draft: ChangeSetDraft,
    user_id: str,
    author: str,
    trial_id: str,
) -> None:
    """The trial, kept on the change set when it is still the one asked for and its steps are those it tried."""
    change_set = {
        "base": draft.base,
        "changes": write_tools.changes(draft.steps),
        "ops_form": OPS_FORM,
        "ops": write_tools.to_wheel(draft.steps),
        "changeset_id": draft.changeset_id,
    }
    finished: dict[str, Any]
    try:
        result = await service.try_ops(
            project_id=draft.project_id,
            document_id=draft.document_id,
            version_index=draft.version_index,
            change_set=change_set,
            author=author,
        )
        finished = {"state": "done", "result": result}
    except Exception as exc:  # what the worker said may quote the model: only its kind is logged
        log.warning("model_ops_trial_failed", changeset_id=draft.changeset_id, error=type(exc).__name__)
        finished = {"state": "failed"}

    def keep(found: ChangeSetDraft) -> ChangeSetDraft:
        trial = found.trial or {}
        if trial.get("id") != trial_id or len(found.steps) != len(draft.steps):
            return found
        return replace(found, trial={**trial, **finished, "finished_at": now_iso()})

    try:
        await drafts.update(user_id=user_id, changeset_id=draft.changeset_id, change=keep)
    except Exception as exc:
        log.warning("model_ops_trial_not_kept", changeset_id=draft.changeset_id, error=type(exc).__name__)


@router.get("/change-sets/{changeset_id}/try", summary="The change set's trial", response_model=TrialModel)
async def get_trial(
    response: Response,
    principal: DocumentsPrincipal,
    changeset_id: ChangesetId,
    graph: GraphDep,
    postgres: PostgresDep,
    users: UsersDep,
) -> TrialModel:
    draft = await _owned(_drafts(graph, postgres), users, principal.user_id, changeset_id)
    response.headers["ETag"] = _etag(len(draft.steps))
    return _trial(draft)


@router.post(
    "/change-sets/{changeset_id}/proposals",
    summary="Propose a change set",
    response_model=ProposalModel,
    status_code=201,
)
@limiter.limit(RATE_UPLOAD)
async def propose(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    changeset_id: ChangesetId,
    body: ProposalRequest,
    graph: GraphDep,
    postgres: PostgresDep,
    users: UsersDep,
    settings: SettingsDep,
    storage: StorageDep,
    audit_log: AuditLogDep,
    ifcgraph: IfcGraphDep,
) -> ProposalModel:
    """A BCF topic in the project with the change set as its snippet, its trial queued on the base; again later, the
    change set as it is then on the same topic. `mode: "commit"` is 403: a person approves the proposal (F246 a). 400
    `validation_error` for an empty change set or a project whose topics take no change set."""
    service = _module(ifcgraph)
    if body.mode == "commit":
        raise HTTPException(
            403, "A change set from the modelling operations is always a proposal: a person approves it"
        )
    drafts = _drafts(graph, postgres)
    draft = await _owned(drafts, users, principal.user_id, changeset_id)
    tools = ",".join(str(step["tool"]) for step in draft.steps)
    try:
        proposed = await propose_draft(
            draft,
            user_id=principal.user_id,
            author=principal.username,
            title=body.title,
            description=body.description,
            ai_model=None,
            tool_call=f"{TOOL_CALL}{tools}",
            graph=graph,
            postgres=postgres,
            settings=settings,
            storage=storage,
            ifcgraph=service,
        )
    except ProposalRefused as refused:
        raise ApiError(400, str(refused), code=CODE_VALIDATION) from None
    topic_guid = proposed.topic_guid
    await _update(drafts, principal.user_id, draft, lambda fresh: replace(fresh, topic_guid=topic_guid))
    await audit.record(
        audit_log,
        "model_ops.proposed",
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={
            "project_id": draft.project_id,
            "document_id": draft.document_id,
            "version_index": draft.version_index,
            "changeset_id": draft.changeset_id,
            "topic_guid": topic_guid,
            "ops": proposed.ops,
            "changes": proposed.changes,
        },
    )
    return ProposalModel(
        topic_guid=topic_guid,
        ops=proposed.ops,
        changes=proposed.changes,
        proposal_url=f"/bcf/3.0/projects/{draft.project_id}/topics/{topic_guid}/ifc-proposal",
    )
