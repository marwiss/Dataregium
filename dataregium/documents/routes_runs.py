# This file was generated with the assistance of an AI coding tool.
"""Heavy work on a model as runs: an extension of the Documents API (ADR 0043).

``POST /documents/1.0/projects/{project_id}/ifc-runs`` orders what a browser cannot do with a large model: a change set
tried on its base, or proposed on a topic, or a version's check made again, against the project's IDS too. The answer is 202 with the run, whose
``Location`` tells its state and its place in the server's one queue; ``DELETE`` cancels it. ``GET …/ifc-runs`` says
first whether the caller may order one, and why not, with the limits, so that a client can say no by itself.

For whoever may add the project's documents (an editor or a manager). A run is seen by the one who ordered it and by
the project's managers; what a tried change set found is in the run alone. A run is gone after seven days. Off until
``DATAREGIUM_IFC_RUNS_ENABLED``, and in a project where an administrator turned it off. The same bearer token as the
Documents API; the audit log records ``ifc_run.ordered`` and ``ifc_run.cancelled`` with identifiers only.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from dataregium import audit
from dataregium.accounts.roles import Role, may_upload
from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.bcf.routes_proposals import IfcProposalReport, proposal_report
from dataregium.bcf.schemas import TEXT_MAX
from dataregium.deps import AuditLogDep, GraphDep, PostgresDep, SettingsDep, StorageDep, UsersDep, client_ip
from dataregium.documents import type_libraries
from dataregium.documents.changes import problems_at
from dataregium.documents.draft_proposal import REFERENCE, topics_of
from dataregium.documents.proposing import MAX_TITLE, Proposing
from dataregium.errors import CODE_CONFLICT, CODE_FORBIDDEN, CODE_VALIDATION, ApiError
from dataregium.ids import is_uuid, new_id, normalize_guid
from dataregium.ifcgraph import runs as work
from dataregium.ifcgraph.service import IfcGraphDep, IfcGraphService, unpacked
from dataregium.postgres.database import Postgres
from dataregium.ratelimit import RATE_UPLOAD, limiter
from dataregium.repos.deps import GitDep
from dataregium.repos.reading import restore_record
from dataregium.settings import Settings
from dataregium.storage import make_key
from dataregium.store.accounts.postgres import ifc_runs_off, project_store
from dataregium.store.bcf.postgres import PostgresTopicLinkRepository
from dataregium.store.documents.versions import DocumentsDep, VersionRecord
from dataregium.store.jobs import runs

TAG = "IFC runs (extension)"
router = APIRouter(prefix="/documents/1.0", tags=[TAG])

ProjectId = Annotated[str, Path(alias="project_id", max_length=64)]
RunId = Annotated[str, Path(alias="run_id", max_length=64)]
RETRY_SECONDS = 5  # how soon a client asks again about a run that is not over
WHY = {
    "tier": "This server has no BIM functions on the files, or keeps its own data elsewhere than in PostgreSQL",
    "off": "Heavy work on models is off on this server or in this project",
    "role": "You may not add documents to this project",
}


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ChangeOrder(_Body):
    kind: Literal["change"]
    change_set: dict[str, Any] = Field(
        description="The change set as a topic's `bim_snippet` carries it (`GET /documents/1.0/ifc-changes/schema`). The "
        "same one sent again gives the run there is; `provenance` is not compared."
    )
    propose: bool = Field(
        description="`false` tries it: what it would do and find is in the run's `trial`, and nobody else sees it. `true` "
        "makes a topic with it, whose trial a person approves."
    )
    title: str | None = Field(
        None, min_length=1, max_length=MAX_TITLE, description="The topic's title; required with `propose`."
    )
    description: str | None = Field(None, max_length=TEXT_MAX, description="The topic's description.")


class CheckOrder(_Body):
    kind: Literal["check"]
    document_id: str = Field(max_length=64)
    version_index: int = Field(ge=1, le=1_000_000_000)


Order = Annotated[ChangeOrder | CheckOrder, Field(discriminator="kind")]


class IfcRunResult(BaseModel):
    topic_guid: str | None = Field(None, description="For a proposed change: the topic that carries it.")
    proposal_url: str | None = Field(None, description="For a proposed change: its trial, which is approved there.")
    validation_url: str | None = Field(None, description="For a check: the version's report.")


class IfcRunTrial(IfcProposalReport):
    objects: list[str] | None = Field(
        None, description="The GlobalIds of what the operations made or changed, the first 1000."
    )
    removed: list[str] | None = Field(None, description="The GlobalIds of what they removed, the first 1000.")


class IfcRun(BaseModel):
    run_id: str
    kind: Literal["change", "check"]
    state: Literal["queued", "running", "done", "failed", "cancelled", "timed_out"] = Field(
        description="`done` says that the work is over, not that it found nothing: the result does."
    )
    position: int | None = Field(
        None, description="While `queued`: how many jobs of the whole server are before it, the one that runs included."
    )
    document_id: str
    version_index: int
    propose: bool | None = Field(None, description="For a change: whether it was proposed, or only tried.")
    author: str
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    expires_at: str = Field(description="When the run and what it holds are deleted: seven days after `created_at`.")
    error: str | None = Field(None, description="Why it `failed`, or that it was over its time.")
    result: IfcRunResult | None = Field(None, description="Where the result is, from when the work is ordered.")
    trial: IfcRunTrial | None = Field(
        None, description="For a change that is only tried, once it is `done`: as `GET …/ifc-proposal` gives a trial."
    )
    url: str


class IfcRunLimits(BaseModel):
    max_file_bytes: int = Field(description="The largest file of a version that is worked on, by the server's memory.")
    max_seconds: int = Field(description="How long one worker process may take; a run is several.")


class IfcRuns(BaseModel):
    allowed: bool = Field(description="Whether the caller may order a run in this project.")
    reason: Literal["off", "tier", "role"] | None = Field(
        None,
        description="Why not: `off` on the server or in the project, `tier` when the server lacks what runs need, `role` "
        "when the caller may not add documents.",
    )
    limits: dict[Literal["change", "check"], IfcRunLimits]
    max_unfinished: int = Field(description="How many runs a person may have in the project that are not over.")
    max_order_bytes: int = Field(description="The largest order: a larger change set goes as a topic's snippet.")
    runs: list[IfcRun] = Field(description="The newest hundred: the caller's own, and everyone's for a manager.")


def limits(settings: Settings) -> dict[str, dict[str, int]]:
    """The limits of each kind, as the capabilities document and the list give them."""
    one = {
        "max_file_bytes": work.max_file_bytes(settings.ifcgraph_memory_mb),
        "max_seconds": settings.ifcgraph_timeout_seconds,
    }
    return {kind: dict(one) for kind in (runs.CHANGE, runs.CHECK)}


async def _reason(settings: Settings, postgres: Postgres | None, role: Role, project_id: str) -> str | None:
    if not settings.bim_on or postgres is None:
        return "tier"
    if not settings.ifc_runs_enabled or await ifc_runs_off(postgres, project_id):
        return "off"
    return None if may_upload(role) else "role"


async def _member(users: Any, user_id: str, project_id: str) -> tuple[str, Role]:
    """The project's id and the caller's role in it; 404 for who is no member."""
    pid = normalize_guid(project_id) if is_uuid(project_id) else None
    role = await users.project_role(user_id, pid) if pid else None
    if pid is None or role is None:
        raise HTTPException(404, "Project not found")
    return pid, role


def _url(settings: Settings, project_id: str, run_id: str) -> str:
    return f"{settings.public_url}/documents/1.0/projects/{project_id}/ifc-runs/{run_id}"


def _run(settings: Settings, service: IfcGraphService | None, row: dict[str, Any], *, whole: bool = True) -> IfcRun:
    project_id, topic = str(row["project_id"]), row["topic_guid"]
    is_change = row["kind"] == runs.CHANGE
    result = trial = None
    if row["job_id"] is not None and row["state"] != runs.CANCELLED:
        where = f"documents/{row['document_id']}/versions/{row['version_index']}/ifc-validation"
        result = (
            IfcRunResult(
                topic_guid=topic,
                proposal_url=f"{settings.public_url}/bcf/3.0/projects/{project_id}/topics/{topic}/ifc-proposal",
            )
            if is_change
            else IfcRunResult(validation_url=f"{settings.public_url}/documents/1.0/{where}")
        )
    if whole and row["state"] == runs.DONE and row["result"]:
        node = unpacked({**row["result"], "created_at": row["created_at"]})
        trial = IfcRunTrial(
            **proposal_report(node).model_dump(), objects=node["ops_objects"], removed=node["ops_removed"]
        )
    return IfcRun(
        run_id=str(row["run_id"]),
        kind=row["kind"],
        state=row["state"],
        position=service.ahead(work.task_name(row)) if service is not None and row["state"] == runs.QUEUED else None,
        document_id=str(row["document_id"]),
        version_index=int(row["version_index"]),
        propose=bool(row["propose"]) if is_change else None,
        author=str(row["author"]),
        created_at=str(row["created_at"]),
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        expires_at=str(row["expires_at"]),
        error=row["error"],
        result=result,
        trial=trial,
        url=_url(settings, project_id, str(row["run_id"])),
    )


def _wrong(message: str, field: str | None) -> ApiError:
    return ApiError(400, message, code=CODE_VALIDATION, details={"field": field} if field else None)


async def _version(
    documents: Any, settings: Settings, user_id: str, project_id: str, document_id: str, index: int, field: str
) -> VersionRecord:
    """An IFC version of the project that the caller sees and the server's memory takes."""
    record = None
    if is_uuid(document_id):
        record = await documents.version(user_id=user_id, document_id=normalize_guid(document_id), version_index=index)
    if record is None or record.project_id != project_id or not IfcGraphService.wants(record.file_name):
        raise _wrong("This is no version of an IFC document of the project", field)
    most = work.max_file_bytes(settings.ifcgraph_memory_mb)
    if record.size_in_bytes > most:
        raise ApiError(
            422,
            f"The version's file is larger than the {most} bytes this server works on",
            code=CODE_VALIDATION,
            details={"reason": "too_large", "max_file_bytes": most},
        )
    return record


@router.get(
    "/projects/{project_id}/ifc-runs",
    summary="Whether heavy work on models may be ordered here, its limits, and the runs",
    response_model=IfcRuns,
    response_model_exclude_none=True,
)
async def list_runs(
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    settings: SettingsDep,
    users: UsersDep,
    postgres: PostgresDep,
    ifcgraph: IfcGraphDep,
    mine: Annotated[bool, Query(description="For a manager: the caller's own runs alone.")] = False,
) -> IfcRuns:
    """Any member may ask. The runs are listed without their trials."""
    pid, role = await _member(users, principal.user_id, project_id)
    reason = await _reason(settings, postgres, role, pid)
    found = []
    if postgres is not None:
        found = await runs.listed(postgres, user_id=principal.user_id, project_id=pid, mine=mine)
    return IfcRuns.model_validate(
        {
            "allowed": reason is None,
            "reason": reason,
            "limits": limits(settings),
            "max_unfinished": runs.MAX_UNFINISHED,
            "max_order_bytes": settings.max_json_body_bytes,
            "runs": [_run(settings, ifcgraph, row, whole=False) for row in found],
        }
    )


@router.post(
    "/projects/{project_id}/ifc-runs",
    summary="Order heavy work on a model",
    response_model=IfcRun,
    response_model_exclude_none=True,
    status_code=202,
)
@limiter.limit(RATE_UPLOAD)
async def order_run(
    request: Request,
    response: Response,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    body: Order,
    settings: SettingsDep,
    users: UsersDep,
    documents: DocumentsDep,
    graph: GraphDep,
    postgres: PostgresDep,
    storage: StorageDep,
    ifcgraph: IfcGraphDep,
    audit_log: AuditLogDep,
    git: GitDep,
) -> IfcRun:
    """202 with the run; ask its `Location` until its state is neither `queued` nor `running`. 403 with `reason` when
    `GET` says that the caller may not, 400 with `field` for an order that is not one, 409 `conflict` with
    `max_unfinished` when the caller has as many runs as that, and 422 with `reason` `too_large` for a version over
    `max_file_bytes`."""
    pid, role = await _member(users, principal.user_id, project_id)
    reason = await _reason(settings, postgres, role, pid)
    if reason is not None or postgres is None or ifcgraph is None:
        reason = reason or "tier"
        raise ApiError(403, WHY[reason], code=CODE_FORBIDDEN, details={"reason": reason})
    try:
        if isinstance(body, ChangeOrder):
            run_id, new = await _order_change(
                body, principal, pid, settings, documents, graph, postgres, storage, ifcgraph
            )
        else:
            run_id, new = await _order_check(
                body, principal, pid, settings, documents, postgres, storage, git, ifcgraph
            )
    except runs.TooMany:
        raise ApiError(
            409,
            f"You have {runs.MAX_UNFINISHED} runs in this project that are not over: wait for one, or cancel it",
            code=CODE_CONFLICT,
            details={"max_unfinished": runs.MAX_UNFINISHED},
        ) from None
    except LookupError:
        raise HTTPException(404, "Project not found") from None
    row = await runs.get(postgres, user_id=principal.user_id, project_id=pid, run_id=run_id)
    if row is None:  # the project or the version vanished under us
        raise HTTPException(404, "Project not found")
    if new:
        await _record(audit_log, request, principal, "ifc_run.ordered", row)
    answer = _run(settings, ifcgraph, row)
    response.headers["Location"] = answer.url
    response.headers["Retry-After"] = str(RETRY_SECONDS)
    return answer


async def _record(audit_log: Any, request: Request, principal: Any, event: str, row: dict[str, Any]) -> None:
    await audit.record(
        audit_log,
        event,
        actor=principal.user_id,
        client_id=principal.client_id,
        ip=client_ip(request),
        details={name: row[name] for name in ("project_id", "run_id", "kind", "document_id", "version_index")},
    )


async def _order_check(
    body: CheckOrder,
    principal: Any,
    project_id: str,
    settings: Settings,
    documents: Any,
    postgres: Postgres,
    storage: Any,
    git: Any,
    service: IfcGraphService,
) -> tuple[str, bool]:
    if not settings.ifcgraph_validate_uploads:
        raise ApiError(403, "Checking IFC files is off on this server", code=CODE_FORBIDDEN, details={"reason": "off"})
    record = await _version(
        documents, settings, principal.user_id, project_id, body.document_id, body.version_index, "document_id"
    )
    run_id, new = await runs.order(
        postgres,
        user_id=principal.user_id,
        project_id=project_id,
        author=principal.username,
        kind=runs.CHECK,
        key=runs.order_key(runs.CHECK, [record.document_id, record.version_index]),
        document_id=record.document_id,
        version_index=record.version_index,
    )
    if new:
        try:
            await restore_record(git, storage, record)  # an old version's file, read back out of git (F94 c)
            job_id = await service.check_again(record, before=lambda job: runs.ordered(postgres, run_id, job))
        except BaseException:
            await runs.drop(postgres, run_id)
            raise
        if job_id is None:
            await runs.drop(postgres, run_id)
            raise LookupError("the version is gone")
    return run_id, new


async def _order_change(
    body: ChangeOrder,
    principal: Any,
    project_id: str,
    settings: Settings,
    documents: Any,
    graph: Any,
    postgres: Postgres,
    storage: Any,
    service: IfcGraphService,
) -> tuple[str, bool]:
    change_set = body.change_set
    found = problems_at(change_set)
    if found:
        raise _wrong("The change set is not one: " + "; ".join(problem for _field, problem in found), "change_set")
    if body.propose and not (body.title or "").strip():
        raise _wrong("A proposed change set needs a title", "title")
    base = change_set["base"]
    record = await _version(
        documents,
        settings,
        principal.user_id,
        project_id,
        str(base["document_id"]),
        int(base["version_index"]),
        "change_set",
    )
    if change_set.get("keep_theirs"):  # it is tried on the latest version, which the caller must see too (K9)
        seen = await documents.latest(user_id=principal.user_id, document_id=record.document_id)
        head = await documents.head(project_id=project_id, document_id=record.document_id)
        if seen is None or head is None or seen.version_index != head.version_index:
            raise _wrong("This is no version of an IFC document of the project", "change_set")
        await _version(
            documents, settings, principal.user_id, project_id, record.document_id, head.version_index, "change_set"
        )
    try:
        await type_libraries.check(postgres, principal.user_id, project_id, record.document_id, change_set.get("ops"))
    except type_libraries.LibraryRefused as refused:
        raise _wrong(str(refused), "library") from None
    same = {name: value for name, value in change_set.items() if name not in ("provenance", "schema")}
    run_id = new_id()
    run_id, new = await runs.order(
        postgres,
        run_id=run_id,
        user_id=principal.user_id,
        project_id=project_id,
        author=principal.username,
        kind=runs.CHANGE,
        key=runs.order_key(runs.CHANGE, [body.propose, same]),
        document_id=record.document_id,
        version_index=record.version_index,
        propose=body.propose,
        change_set=None if body.propose else json.dumps(change_set, separators=(",", ":"), ensure_ascii=False),
        storage_key=None if body.propose else make_key("runs", run_id, "ifc"),
    )
    if not new:
        return run_id, new
    if not body.propose:
        work.start(service, run_id)
        return run_id, new
    topics = topics_of(graph, postgres, settings)
    proposing = Proposing(
        topics=topics,
        links=PostgresTopicLinkRepository(postgres),
        projects=project_store(graph, postgres),
        storage=storage,
        ifcgraph=service,
        public_url=settings.public_url,
    )
    try:
        topic = await proposing.topic(
            project_id=project_id,
            author=principal.username,
            title=str(body.title),
            description=body.description,
            change_set=change_set,
            reference=REFERENCE,
        )
        node = await service.proposals.of_topic(user_id=principal.user_id, project_id=project_id, topic_guid=topic.guid)
        if node is None:
            raise LookupError("the topic is gone")
        await runs.ordered(postgres, run_id, str(node["id"]), topic.guid)
    except BaseException:
        await runs.drop(postgres, run_id)
        raise
    return run_id, new


async def _owned(
    postgres: Postgres | None, users: Any, user_id: str, project_id: str, run_id: str
) -> tuple[Postgres, dict[str, Any]]:
    pid, _role = await _member(users, user_id, project_id)
    row = None
    if postgres is not None and is_uuid(run_id):
        row = await runs.get(postgres, user_id=user_id, project_id=pid, run_id=normalize_guid(run_id))
    if postgres is None or row is None:
        raise HTTPException(404, "Run not found")
    return postgres, row


@router.get(
    "/projects/{project_id}/ifc-runs/{run_id}",
    summary="A run and its result",
    response_model=IfcRun,
    response_model_exclude_none=True,
)
async def get_run(
    response: Response,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    run_id: RunId,
    settings: SettingsDep,
    users: UsersDep,
    postgres: PostgresDep,
    ifcgraph: IfcGraphDep,
) -> IfcRun:
    """For the one who ordered it and the project's managers; 404 for others and once it has expired. `Retry-After`
    while it is not over."""
    _, row = await _owned(postgres, users, principal.user_id, project_id, run_id)
    if row["state"] in runs.UNFINISHED:
        response.headers["Retry-After"] = str(RETRY_SECONDS)
    return _run(settings, ifcgraph, row)


@router.delete(
    "/projects/{project_id}/ifc-runs/{run_id}",
    summary="Cancel a run",
    status_code=204,
)
async def cancel_run(
    request: Request,
    principal: DocumentsPrincipal,
    project_id: ProjectId,
    run_id: RunId,
    users: UsersDep,
    postgres: PostgresDep,
    ifcgraph: IfcGraphDep,
    audit_log: AuditLogDep,
) -> Response:
    """Also while it runs: its worker is ended. A proposed change's topic stays, with a trial that says it was
    cancelled. A run that is over stays as it is. 409 `conflict` when it runs in another process of the server."""
    _, row = await _owned(postgres, users, principal.user_id, project_id, run_id)
    if row["state"] in runs.UNFINISHED:
        if ifcgraph is None or not await work.cancel(ifcgraph, {**row, "reader": principal.user_id}):
            raise ApiError(409, "The run is being done by another process of the server", code=CODE_CONFLICT)
        await _record(audit_log, request, principal, "ifc_run.cancelled", row)
    return Response(status_code=204)
