# This file was generated with the assistance of an AI coding tool.
"""The trial of a topic's change set: an extension of the BCF API (ADR 0021).

When a topic's ``bim_snippet`` of the type ``DataregiumIfcChangeSet`` is uploaded and the IFC-DB module is on, the
server applies the changes to the base version's file in a worker process (Dataspatium's write tools first, with the
app's own code, where the change set carries them as ``ops``: ``ifcgraph/ops.py``), runs the checks an upload gets on
the result and compares the findings with the base version's: the proposal is ``clean`` when every change and
operation applied and no finding is new, else ``issues``; the rooms of the applied file, where the server finds them,
are shown beside and never change that (F38 a). ``GET /bcf/3.0/projects/{id}/topics/{guid}/ifc-proposal``
gives the trial to every member of the project, with the same bearer token as the topic.
``POST …/ifc-proposal/approve`` lets a ``manager``,
or a team's responsible (below), make a clean trial the next version of the base document: the applied file becomes
the version, with the base, the change set and who proposed and approved it in its metadata; the topic gets a comment
with the version's address and the status ``Closed`` where the project has it. An AI only proposes: approval is a
person's.

Where the project has teams (``accounts/teams.py``), the trial also finds the teams whose part of the model the
change set touches. A change to the part of one team is approved by that team's responsible alone (F20 a); one that
touches the parts of several teams, or of none, by a ``manager`` (F21 b), and so is one whose parts could not be
found. The responsible is the team's at the time of the approval, so a manager who sets another one lets them
approve.

Where the project has a repository (ADR 0030), the trial's file is a commit on the proposal's branch, on the base
version's commit, and the approval a merge commit of main and it, with the one who approved it as the committer.
When the document has moved on since the base, IFC Three-Way Merge merges the trial's file with the versions since, as it
merges an upload (``documents/three_way.py``): the merged file is checked against the latest version's findings and
its teams found again, and it becomes the version; the ids the merge moved are in the trial's ``renumbered`` and the
version's ``ifc_renumbered``. A collision is 412 with the merge's conflicts, and a server that does not merge answers
412 with ``["*"]``, for the client to propose again on the latest version.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path
from typing import Annotated, Any, Literal

import anyio
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from ifc_db.validation import pack_report
from pydantic import BaseModel, ConfigDict, Field

from dataregium.accounts.roles import Role, at_least
from dataregium.bcf.binary import file_response
from dataregium.bcf.schemas import CommentPOST, Component, Components, TopicPUT, ViewpointPOST, Visibility
from dataregium.bcf.topic_access import TopicContext, TopicCtx, TopicsDep
from dataregium.deps import ProjectsDep, SettingsDep, StorageDep, UsersDep
from dataregium.documents import three_way
from dataregium.documents.changes import MAX_REJECT_COMMENT, REJECT_REASONS, Maker
from dataregium.documents.links import api_base
from dataregium.documents.locks import not_locked
from dataregium.documents.routes_clash import camera_looking_at
from dataregium.documents.schemas import DocumentMetadataEntry, DocumentVersion
from dataregium.documents.step import MAX_LISTED, is_step, protect_stored, stored_history
from dataregium.documents.validation import IfcRooms, IfcValidationCheck, IfcValidationIssue, rooms_of
from dataregium.errors import CODE_CONFLICT, CODE_OWN_PROPOSAL, CODE_VALIDATION, CODE_VERSION_CONFLICT, ApiError
from dataregium.ids import new_id
from dataregium.ifcgraph.service import (
    KIND_FILE,
    STATE_APPROVED,
    STATE_CLEAN,
    STATE_FAILED,
    STATE_ISSUES,
    STATE_REJECTED,
    IfcGraphDep,
    IfcGraphService,
)
from dataregium.ifcgraph.worker_errors import logged
from dataregium.logging import get_logger
from dataregium.repos.deps import GitDep
from dataregium.repos.git import Git, GitError, proposal_ref
from dataregium.repos.writer import prepare, propose
from dataregium.storage import LocalStorage, make_key
from dataregium.store.accounts.teams import TeamsDep
from dataregium.store.bcf.comments import CommentsDep
from dataregium.store.bcf.viewpoints import ViewpointsDep
from dataregium.store.documents.versions import DocumentsDep, VersionRecord, default_metadata
from dataregium.store.protocols import ProjectStore, TeamStore
from dataregium.timeutil import now_iso

TAG = "IFC change sets (extension)"

router = APIRouter(prefix="/projects/{project_id}/topics/{topic_id}", tags=[TAG])
log = get_logger(__name__)

CLOSED = "Closed"  # the topic's status after the approval, where the project's values have it


class IfcProposalBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    version_index: int


class IfcProposalTeam(BaseModel):
    team_id: str
    name: str


class IfcProposalApprovers(BaseModel):
    role: Literal["manager", "team_responsible"] = Field(
        description="`manager` when a manager of the project approves, `team_responsible` when the change set touches "
        "the part of one team, whose responsible alone approves it. In a project with `approval_by_another` a manager "
        "approves what the responsible proposed, and never the one who proposed it."
    )
    team: str | None = Field(None, description="The team's name, for `team_responsible`.")
    available: bool = Field(
        True,
        description="False when nobody in the project may approve it now: the one who proposed it is its only manager and "
        "`approval_by_another` is on. Another manager has to be added, or the setting turned off.",
    )
    username: str | None = Field(
        None, description="The responsible, for a manager, who sees the teams' members, and for the responsible."
    )


class IfcProposalRejection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str = Field(
        max_length=64, description="The `proposal_id` that was read: 409 when another trial has taken its place."
    )
    reason: str = Field(
        max_length=64,
        description="Why: `wrong_solution`, `incomplete`, `conflicts` (with other work), `out_of_scope` or `other`.",
    )
    comment: str | None = Field(
        None,
        max_length=MAX_REJECT_COMMENT,
        description="What to do instead, in the person's own words; a comment on the topic too.",
    )


class IfcProposalIssue(IfcValidationIssue):
    op: int | None = Field(None, description="For `op`: the operation that failed, by its index in `ops` from 0.")
    tool: str | None = Field(None, description="For `op`: the tool of the operation that failed.")


class IfcQuickFinding(BaseModel):
    check: Literal["schema", "rule", "unique"] = Field(
        description="The schema's own check, a WHERE rule or a UNIQUE rule."
    )
    level: str
    ifc_class: str | None = None
    id: int | None = Field(None, description="The STEP id in the changed file.")
    attribute: str | None = None
    message: str = Field(description="In the words of the check, which may quote the file.")


class IfcQuickCheck(BaseModel):
    ok: bool | None = Field(
        None, description="Whether the instances the change reaches are without new errors; absent when it cannot say."
    )
    errors: int
    findings: list[IfcQuickFinding] = Field(description="At most 50, those the base has left out.")
    checked: int = Field(description="How many instances were tried, of `instances` in the file.")
    instances: int
    why: str | None = Field(None, description="Why nothing was tried, such as `many`: the whole check says it all.")


class IfcProposalReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: str = Field(
        description="`queued` or `running` until the trial is over; then `clean` when every change applied and no "
        "finding is new compared with the base version, `issues` otherwise, or `failed` when the trial could not run. "
        "`approved` once it became a version, and `rejected` once someone who approves it said no."
    )
    proposal_id: str | None = Field(
        None,
        description="The trial's id. Send it as `proposal_id` with the approval, so that what is approved is the "
        "trial that was read: proposed again, the topic has another.",
    )
    kind: Literal["change_set", "file"] = Field(
        "change_set",
        description="`change_set` for a `DataregiumIfcChangeSet`, applied to the base; `file` for a whole IFC file "
        "proposed on the base (`DataregiumIfcFile`, F204 a), which is checked as it is, and which "
        "`…/ifc-proposal/file` gives back.",
    )
    commit: str | None = Field(
        None,
        description="The trial's commit on its proposal's branch, where the project has a repository: the client "
        "compares it with the base through `ifc-diff?a={base}&b={commit}`.",
    )
    created_at: str = Field(description="When the change set was received, ISO 8601 in UTC.")
    checked_at: str | None = Field(None, description="When the trial ended.")
    base: IfcProposalBase | None = Field(None, description="The document version the changes were applied to.")
    change_count: int | None = Field(None, description="How many changes and operations the set holds.")
    applied: int | None = Field(
        None, description="How many of them applied; the rest are issues of kind `proposal` or `op`."
    )
    issue_count: int | None = Field(None, description="The new findings and the changes that did not apply.")
    error_count: int | None = Field(None, description="How many of the issues are errors.")
    truncated: bool = Field(False, description="True when the checks found more issues than are listed.")
    ruleset: str | None = Field(None, description="What the result was checked with.")
    checks: list[IfcValidationCheck] = Field(default_factory=list)
    issues: list[IfcProposalIssue] = Field(
        default_factory=list,
        description="The findings the base version lacks, as in a version's report, a `proposal` issue per change or "
        "`keep_theirs` key that could not be applied, which says why without quoting the file, and an `op` issue for "
        "the operation that failed, in the words of Dataspatium's code, which may quote its arguments and the file.",
    )
    quick: IfcQuickCheck | None = Field(
        None,
        description="While the trial is `running`, or when it `failed`: what a check of the change alone found against "
        "the IFC schema. It is there in seconds also for a large model, and clears nothing: only the whole check does.",
    )
    created: dict[str, str] | None = Field(
        None,
        description="For a change set with `ops`: the GlobalId of each element the operations created, by its ref "
        "(`new-1`, `new-2` …).",
    )
    steps: list[str] | None = Field(
        None,
        description="For a change set, once it is tried: the server's own line about each operation, in their order "
        "and with the values it gives, and then about each edit in `changes`, some of which only describe what the "
        "operations do. A long value is cut with a mark, fields and lines that have no room are counted. Of the bytes that were applied, "
        "whatever the topic's text says. Texts of the client stand in quotation marks: show them as text.",
    )
    made_by: list[Maker] | None = Field(
        None,
        description="For a change set with `ops` whose client said it: who made each operation, in their order, a "
        "person's `hand`, `code` or an `ai`. The client's word, which the server has not checked.",
    )
    notes: list[str] | None = Field(
        None,
        description="For a change set with `ops`: what an operation could not do in the file's schema, or left out "
        "and why.",
    )
    error: str | None = Field(None, description="Why the trial could not run, when it `failed`.")
    approved_by: str | None = Field(None, description="Who approved it, when it is `approved`.")
    rejected_by: str | None = Field(None, description="Who rejected it, when it is `rejected`.")
    rejected_at: str | None = Field(None, description="When it was rejected, ISO 8601 in UTC.")
    reason: str | None = Field(
        None, description="Why it was rejected, one of `reject_reasons` in the capabilities (`ifc_changes`)."
    )
    comment: str | None = Field(None, description="What the one who rejected it wrote, when they did.")
    version_index: int | None = Field(None, description="The version it became, when it is `approved`.")
    merged_with_version_index: int | None = Field(
        None,
        description="The latest version that the approval merged the change set with, by IFC Three-Way Merge, when the document "
        "had moved on since the base: the state, the issues and the teams are then those of the merged file against "
        "that version.",
    )
    renamed: list[dict[str, Any]] | None = Field(
        None,
        description="For a change set whose operations gave objects other GlobalIds: `step_id`, `old` and `new` of each, "
        "so that a client moves what goes by the old one, as issues do.",
    )
    renamed_count: int | None = Field(None, description="How many objects got another GlobalId, listed or not.")
    renumbered: dict[str, int] | None = Field(
        None,
        description="When it is `approved` and the merge moved ids of the trial's file: each such STEP id, as a "
        f"string, and the id it has in the version, the first {MAX_LISTED} in order. The GlobalIds in `created` "
        "stay as they are.",
    )
    renumbered_count: int | None = Field(None, description="How many ids moved, when more than `renumbered` lists.")
    teams: list[IfcProposalTeam] = Field(
        default_factory=list, description="The teams whose part of the model the change set touches."
    )
    may_approve: bool | None = Field(
        None,
        description="In the topic's `GET …/ifc-proposal`, once the trial is over: whether the caller is one who approves "
        "this change set, as the teams are set up now. Whether it can be approved, `state` says.",
    )
    may_approve_reason: Literal["own_proposal"] | None = Field(
        None,
        description="Why `may_approve` is false for one who proposed the change set: `own_proposal` in a project where "
        "another person approves it (`approval_by_another`).",
    )
    may_reject: bool | None = Field(
        None, description="Whether the caller may reject it now: those who approve it, also when it cannot be approved."
    )
    approvers: IfcProposalApprovers | None = Field(None, description="Who approves it, beside `may_approve`.")
    teams_error: str | None = Field(None, description="Why the teams' parts could not be found, when they could not.")
    rooms: IfcRooms | None = Field(
        None,
        description="The rooms of each storey of the applied file, as in a version's report, when the server finds "
        "them: they only inform, and neither `state` nor the approval depends on them (F38 a). Left out when it is off "
        "or the rooms could not be found.",
    )


def _told(node: dict[str, Any]) -> dict[str, Any]:
    """What the trial read in the change set it applied: a line for each operation and edit, and who made each
    operation; empty until the trial is over, for a whole file, and for a trial from before they were kept."""
    return json.loads(node["told"]) if node.get("told") else {}


def proposal_report(node: dict[str, Any]) -> IfcProposalReport:
    """The trial as ``GET …/ifc-proposal`` gives it, from the service's node; the MCP endpoint's too."""
    base = None
    if node.get("base_document_id"):
        base = IfcProposalBase(document_id=str(node["base_document_id"]), version_index=int(node["base_version_index"]))
    return IfcProposalReport(
        state=str(node["state"]),
        proposal_id=node.get("id"),
        kind="file" if node.get("kind") == KIND_FILE else "change_set",
        commit=node.get("commit"),
        created_at=str(node["created_at"]),
        checked_at=node.get("checked_at"),
        base=base,
        change_count=None if node.get("change_count") is None else int(node["change_count"]),
        applied=None if node.get("applied") is None else int(node["applied"]),
        issue_count=None if node.get("issue_count") is None else int(node["issue_count"]),
        error_count=None if node.get("error_count") is None else int(node["error_count"]),
        truncated=bool(node.get("truncated")),
        ruleset=node.get("ruleset"),
        checks=[IfcValidationCheck.model_validate(check) for check in node["checks"]],
        issues=[IfcProposalIssue.model_validate(issue) for issue in node["issues"]],
        quick=node.get("quick") if node["state"] in ("running", "failed") else None,
        created=node.get("created"),
        steps=_told(node).get("steps"),
        made_by=_told(node).get("made_by"),
        notes=node.get("notes"),
        error=node.get("error"),
        approved_by=node.get("approved_by"),
        rejected_by=node.get("rejected_by"),
        rejected_at=node.get("rejected_at"),
        reason=node.get("reason"),
        comment=node.get("comment"),
        version_index=None if node.get("version_index") is None else int(node["version_index"]),
        merged_with_version_index=(
            None if node.get("merged_with_version_index") is None else int(node["merged_with_version_index"])
        ),
        renamed=node.get("renamed"),
        renamed_count=node.get("renamed_count"),
        renumbered=node.get("renumbered"),
        renumbered_count=None if node.get("renumbered_count") is None else int(node["renumbered_count"]),
        teams=[
            IfcProposalTeam(team_id=str(team["team_id"]), name=str(team["name"])) for team in node.get("teams") or []
        ],
        teams_error=node.get("teams_error"),
        rooms=rooms_of(node.get("rooms")),
    )


async def _touched(topic: TopicCtx, teams: TeamStore, node: dict[str, Any]) -> list[dict[str, Any]]:
    """The teams whose part the change set touches, as they are set up now."""
    current = {team["team_id"]: team for team in await teams.of_project(topic.project_id)}
    return [current[team["team_id"]] for team in node.get("teams") or [] if team.get("team_id") in current]


async def _decides(topic: TopicCtx, teams: TeamStore, node: dict[str, Any], another: bool) -> dict[str, Any] | None:
    """The one team whose responsible decides on the change set, or None when a ``manager`` does (F20 a, F21 b): it
    touches the parts of several teams, or of none, its parts are unknown, or, when ``another`` person than the
    proposer approves (F337 b), the responsible proposed it."""
    touched = await _touched(topic, teams, node)
    if len(touched) != 1 or node.get("teams_error") or (another and touched[0]["responsible"] == node["author"]):
        return None
    return touched[0]


def _is_decider(topic: TopicCtx, team: dict[str, Any] | None) -> bool:
    return at_least(topic.role, Role.MANAGER) if team is None else topic.user_id == team["responsible_user_id"]


async def _tell(topic: TopicCtx, teams: TeamStore, projects: ProjectStore, node: dict[str, Any]) -> dict[str, Any]:
    """What the trial says of the caller and of who approves, by the rules of :func:`_may_approve`. Who is
    responsible is told a manager, who reads the teams' members, and the responsible (F289 a)."""
    another = await _by_another(topic, projects)
    team = await _decides(topic, teams, node, another)
    mine = _is_decider(topic, team)
    own = another and node["author"] == topic.username
    told: dict[str, Any] = {
        "may_approve": mine and not own,
        "may_reject": mine or _is_decider(topic, await _decides(topic, teams, node, False)),
        "approvers": IfcProposalApprovers(role="manager"),
    }
    if team is None and another:
        told["approvers"].available = any(
            role is Role.MANAGER and not user.disabled and user.username != node["author"]
            for user, role in await projects.members(topic.project_id)
        )
    if own:
        told["may_approve_reason"] = CODE_OWN_PROPOSAL
    if team is not None:
        seen = mine or at_least(topic.role, Role.MANAGER)
        told["approvers"] = IfcProposalApprovers(
            role="team_responsible", team=str(team["name"]), username=team["responsible"] if seen else None
        )
    return told


async def _by_another(topic: TopicCtx, projects: ProjectStore) -> bool:
    project = await projects.get(topic.project_id)
    return project is not None and project.approval_by_another


async def _may_approve(topic: TopicCtx, teams: TeamStore, projects: ProjectStore, node: dict[str, Any]) -> None:
    """The responsible of the one team whose part the change set touches approves it, as that team has it set up now;
    any other change set a ``manager``. In a project where another person approves, never the proposer, also when an
    AI made the proposal in the person's name."""
    another = await _by_another(topic, projects)
    if another and node["author"] == topic.username:
        raise ApiError(
            403,
            "Another person than the one who proposed the change approves it in this project",
            code=CODE_OWN_PROPOSAL,
        )
    await _decider(topic, teams, node, another)


async def _decider(topic: TopicCtx, teams: TeamStore, node: dict[str, Any], another: bool) -> None:
    team = await _decides(topic, teams, node, another)
    if _is_decider(topic, team):
        return
    if team is not None:
        raise HTTPException(403, f"Only the responsible of the team {team['name']} approves a change to its part")
    several = len(await _touched(topic, teams, node)) > 1
    raise HTTPException(
        403, "Only a manager approves a change set" + (" that touches the parts of several teams" if several else "")
    )


@router.get(
    "/ifc-proposal",
    summary="Get the trial of the topic's change set against its base version",
    response_model=IfcProposalReport,
    response_model_exclude_none=True,
)
async def proposal_get(
    topic: TopicCtx, ifcgraph: IfcGraphDep, teams: TeamsDep, projects: ProjectsDep
) -> IfcProposalReport:
    """The state of the trial and its findings. 404 when the topic's snippet is not a change set that was tried, or
    the BIM functions are off."""
    if ifcgraph is None:
        raise HTTPException(404, "Change sets are not tried on this server: the BIM functions are off")
    node = await ifcgraph.proposal(user_id=topic.user_id, project_id=topic.project_id, topic_guid=topic.guid)
    if node is None:
        raise HTTPException(404, "This topic has no change set that was tried")
    report = proposal_report(node)
    if report.state in ("clean", "issues"):  # the parts it touches are known once the trial is over
        return report.model_copy(update=await _tell(topic, teams, projects, node))
    if report.state == STATE_FAILED:
        report.may_reject = (await _tell(topic, teams, projects, node))["may_reject"]
    return report


@router.get(
    "/ifc-proposal/file",
    summary="Download the file of the topic's trial",
    response_class=StreamingResponse,
)
async def proposal_file(topic: TopicCtx, ifcgraph: IfcGraphDep, storage: StorageDep) -> StreamingResponse:
    """The IFC file the trial checked: a whole file proposed on the base (`kind` `file`), or the change set applied
    to it, for every member of the project. 404 before the trial has a file, or when the BIM functions are off."""
    if ifcgraph is None:
        raise HTTPException(404, "Change sets are not tried on this server: the BIM functions are off")
    node = await ifcgraph.proposal(user_id=topic.user_id, project_id=topic.project_id, topic_guid=topic.guid)
    if node is None or not node.get("storage_key"):
        raise HTTPException(404, "This topic's trial has no file")
    return file_response(
        storage, str(node["storage_key"]), media_type="application/octet-stream", filename="proposal.ifc"
    )


def _copy_hashed(storage: LocalStorage, source: Path, key: str) -> tuple[int, str]:
    """The applied file copied into the documents, with its size and SHA-256 as an upload has them."""
    digest = hashlib.sha256()
    with source.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return storage.copy_in(source, key), digest.hexdigest()


def _another_trial() -> ApiError:
    return ApiError(
        409,
        "The change has been proposed again since it was read; read the new trial",
        code=CODE_CONFLICT,
        details={"field": "proposal_id"},
    )


def _decided(node: dict[str, Any]) -> None:
    """409 with ``reason`` for a trial someone has approved or rejected already."""
    if node["state"] in (STATE_APPROVED, STATE_REJECTED):
        raise ApiError(
            409,
            f"The change set is {node['state']} already",
            code=CODE_CONFLICT,
            details={"reason": f"already_{node['state']}"},
        )


def _change_set(storage: LocalStorage, node: dict[str, Any]) -> dict[str, Any]:
    """The change set that was tried; 409 when the topic's snippet has been replaced since, by an upload that was no
    proposal: what is approved is what was checked, tried and read."""
    with storage.open_read(str(node["snippet_key"])) as handle:
        data = handle.read()
    if hashlib.sha256(data).hexdigest() != node.get("snippet_sha256"):
        raise ApiError(
            409, "The topic's snippet is not the one that was tried; propose the change set again", code=CODE_CONFLICT
        )
    return dict(json.loads(data.decode("utf-8")))


@router.post(
    "/ifc-proposal/approve",
    summary="Approve the topic's change set: its applied file becomes the next version of the base document",
    response_model=DocumentVersion,
    response_model_exclude_none=True,
    status_code=201,
)
async def proposal_approve(
    topic: TopicCtx,
    ifcgraph: IfcGraphDep,
    documents: DocumentsDep,
    comments: CommentsDep,
    topics: TopicsDep,
    viewpoints: ViewpointsDep,
    projects: ProjectsDep,
    storage: StorageDep,
    settings: SettingsDep,
    teams: TeamsDep,
    users: UsersDep,
    git: GitDep,
    proposal_id: Annotated[
        str | None,
        Query(
            max_length=64,
            description="The `proposal_id` that was read, required: 409 without it, and when another trial has taken "
            "its place.",
        ),
    ] = None,
) -> DocumentVersion:
    """A `manager`, or the responsible of the one team whose part the change set touches, approves a `clean` trial:
    the answer is the new version as the Documents API gives it, with
    `base_version_index`, `change_set_id`, `proposed_by`, `approved_by` and, where an AI proposed it, `ai_model` and
    `tool_call` in its metadata, and the topic gets a viewpoint that selects the changed elements (OB-32). When the
    document has moved on since the base, IFC Three-Way Merge merges the trial's file with the latest version (ADR 0030): the
    merged file is tried against the latest's findings and becomes the version, with `merged_with_version_index` and
    the ids the merge moved in `ifc_renumbered`. 412 `version_conflict` with `conflicts`, `conflict_details` and `merge`
    when the two collide, or with `["*"]` when the files cannot be merged or the server does not merge; 409 when the
    trial is not clean, was approved or rejected already (`reason` `already_approved` or `already_rejected`), or has a
    new finding once merged, and when `proposal_id` is missing or not the trial there is. 403 for other roles, and
    `own_proposal` for the one who proposed it in a project with `approval_by_another`; 423 while someone else holds the
    container's lock."""
    if ifcgraph is None:
        raise HTTPException(404, "Change sets are not tried on this server: the BIM functions are off")
    node = await ifcgraph.proposal(user_id=topic.user_id, project_id=topic.project_id, topic_guid=topic.guid)
    if node is None:
        raise HTTPException(404, "This topic has no change set that was tried")
    if proposal_id is None:  # F338 a: what is approved is what the person has read
        raise ApiError(
            409,
            "Name the trial that was read: proposal_id, from the topic's ifc-proposal",
            code=CODE_CONFLICT,
            details={"field": "proposal_id"},
        )
    if proposal_id != node["id"]:
        raise _another_trial()
    await _may_approve(topic, teams, projects, node)
    _decided(node)
    if node["state"] != STATE_CLEAN:
        raise HTTPException(409, f"The trial is {node['state']}; only a clean one is approved")
    document_id, base_index = str(node["base_document_id"]), int(node["base_version_index"])
    latest = await documents.latest(user_id=topic.user_id, document_id=document_id)
    if latest is None:
        raise HTTPException(404, "The base document is gone")
    if not await documents.may_change(user_id=topic.user_id, document_id=document_id):
        raise HTTPException(403, "Only the container's team and the project's managers add its versions")
    await not_locked(documents, topic.user_id, document_id)
    based = latest
    if latest.version_index != base_index:
        found = await documents.version(user_id=topic.user_id, document_id=document_id, version_index=base_index)
        if found is None:
            raise HTTPException(404, "The base version is gone")
        based = found
    if node.get("kind") == KIND_FILE:  # a whole file (F204 a): no change set, its provenance on the trial
        change_set: dict[str, Any] = {"provenance": json.loads(node["provenance"]) if node.get("provenance") else {}}
    else:
        change_set = await anyio.to_thread.run_sync(_change_set, storage, node)
    provenance = dict(change_set.get("provenance") or {})
    proposer = str(node["author"])
    proposing = await users.get_by_username(proposer)
    branch = node.get("commit") or await _branch_now(git, storage, topic, node, based, proposing)
    key = make_key("documents", new_id())
    renumbered: list[tuple[int, int]] = []
    renumbered_count = 0
    merge_entries: list[DocumentMetadataEntry] = []
    merged_with = None
    try:
        if latest.version_index != base_index:
            size, sha256, renumbered, renumbered_count, merge_entries = await _merged(
                ifcgraph, storage, topic.project_id, node, change_set, (based, latest), key
            )
            merged_with = latest.version_index
            read = node["id"]
            node = await ifcgraph.proposal(user_id=topic.user_id, project_id=topic.project_id, topic_guid=topic.guid)
            if node is None:
                raise HTTPException(404, "This topic has no change set that was tried")
            if node["id"] != read:  # proposed again while the files were merged
                raise _another_trial()
            await _may_approve(topic, teams, projects, node)  # merged with the latest, it may touch other parts
        else:
            size, sha256 = await anyio.to_thread.run_sync(
                _copy_hashed, storage, storage.path(str(node["storage_key"])), key
            )
        metadata = default_metadata(
            file_name=latest.file_name,
            size_in_bytes=size,
            sha256=sha256,
            author=proposer,
            project_name=latest.project_name,
        )
        metadata += [
            DocumentMetadataEntry(name="base_version_index", value=[str(base_index)], data_type="integer32"),
            DocumentMetadataEntry(name="change_set_id", value=[topic.guid], data_type="string"),
            DocumentMetadataEntry(name="proposed_by", value=[proposer], data_type="string"),
            DocumentMetadataEntry(name="approved_by", value=[topic.username], data_type="string"),
        ]
        for name in ("ai_model", "tool_call"):
            if provenance.get(name):
                metadata.append(DocumentMetadataEntry(name=name, value=[str(provenance[name])], data_type="string"))
        if merged_with is not None:
            metadata.append(
                DocumentMetadataEntry(name="merged_with_version_index", value=[str(merged_with)], data_type="integer32")
            )
        metadata += three_way.renumbered_metadata(renumbered, renumbered_count) + merge_entries
        commit = await prepare(
            git,
            project_id=topic.project_id,
            path=storage.path(key),
            file_name=latest.file_name,
            title=latest.title,
            author=proposer,
            author_id=proposing.id if proposing else None,
            message=None,
            base=base_index,
        )
        if commit is not None:
            commit.proposal_commit, commit.proposal_id = branch, str(node["id"])
            commit.topic, commit.approver, commit.approver_id = topic.guid, topic.username, topic.user_id
            commit.heading, commit.description = topic.topic.title, topic.topic.description
            commit.merged_with = merged_with
        record = await documents.create_version(
            project_id=topic.project_id,
            document_id=document_id,
            title=latest.title,
            version_number=str(latest.version_index + 1),
            file_name=latest.file_name,
            size_in_bytes=size,
            sha256=sha256,
            storage_key=key,
            author=proposer,
            metadata=metadata,
            parent_version_index=base_index,
            approved_by=topic.username,
            change_set_id=topic.guid,
            change_set=pack_report(list(change_set.get("changes") or [])),
            on_latest=latest.version_index,  # a version made meanwhile is 412, as for an upload
            max_step_id=await anyio.to_thread.run_sync(stored_history, storage, key, latest.file_name),
            commit=commit,
        )
    except BaseException:
        storage.delete(key)
        raise
    await ifcgraph.approve(
        proposal_id=str(node["id"]),
        approved_by=topic.username,
        version_index=record.version_index,
        renumbered={str(old): new for old, new in renumbered} or None,
        renumbered_count=renumbered_count if renumbered_count > len(renumbered) else None,
    )
    await _drop_branch(git, topic.project_id, str(node["id"]), branch)
    await _schedule(ifcgraph, topic.project_id, record.storage_key, record.file_name, record)
    version = record.to_model(api_base(settings))
    await comments.create(
        project_id=topic.project_id,
        topic_guid=topic.guid,
        author=topic.username,
        body=CommentPOST(
            comment=f"Approved as version {record.version_index} of {latest.title}: {version.links.document_version.url}"
        ),
    )
    touched = [*(change_set.get("changes") or []), *({"guid": guid} for guid in node.get("ops_objects") or [])]
    try:
        guids, centre, extent = await ifcgraph.selection(storage.path(str(node["storage_key"])), touched)
    except RuntimeError as exc:  # the version is made: it only lacks the viewpoint
        log.warning("ifc_proposal_viewpoint_failed", proposal_id=str(node["id"]), error=logged(exc))
        guids, centre, extent = [], [0.0, 0.0, 0.0], None
    if guids:
        await viewpoints.create(
            project_id=topic.project_id,
            topic_guid=topic.guid,
            author=topic.username,
            body=ViewpointPOST(
                perspective_camera=camera_looking_at(centre, extent),
                components=Components(
                    selection=[Component(ifc_guid=guid) for guid in guids],
                    visibility=Visibility(default_visibility=True),
                ),
            ),
        )
    statuses = (await projects.extensions(topic.project_id) or {}).get("topic_status") or []
    if CLOSED in statuses and topic.topic.topic_status != CLOSED:
        fields = topic.topic.model_dump(include=set(TopicPUT.model_fields))
        body = TopicPUT.model_validate({**fields, "topic_status": CLOSED})
        await topics.update(project_id=topic.project_id, guid=topic.guid, author=topic.username, body=body)
    return version


@router.post(
    "/ifc-proposal/reject",
    summary="Reject the topic's change set, with a reason",
    response_model=IfcProposalReport,
    response_model_exclude_none=True,
)
async def proposal_reject(
    topic: TopicCtx,
    body: IfcProposalRejection,
    ifcgraph: IfcGraphDep,
    teams: TeamsDep,
    projects: ProjectsDep,
    comments: CommentsDep,
) -> IfcProposalReport:
    """Those who approve a change set may reject it once its trial is over, whether it is `clean`, `issues` or
    `failed`: the answer is the trial, now `rejected` with `rejected_by`, `rejected_at`, `reason` and `comment`, and
    the topic gets the reason and the comment as a comment. The topic stays open: a new snippet is a new proposal, tried
    from the start. 400 with `field` `reason` and the `reasons` there are for another one; 409 when the trial is not
    over (`reason` `not_ready`), was approved or rejected already (`already_approved`, `already_rejected`) or has been
    replaced since it was read (`field` `proposal_id`); 403 for others. The one who proposed it may take it back this way
    where they would have approved it, also in a project with `approval_by_another`."""
    if ifcgraph is None:
        raise HTTPException(404, "Change sets are not tried on this server: the BIM functions are off")
    node = await ifcgraph.proposal(user_id=topic.user_id, project_id=topic.project_id, topic_guid=topic.guid)
    if node is None:
        raise HTTPException(404, "This topic has no change set that was tried")
    if body.reason not in REJECT_REASONS:
        raise ApiError(
            400,
            "The reason is none of those there are",
            code=CODE_VALIDATION,
            details={"field": "reason", "reasons": list(REJECT_REASONS)},
        )
    if body.proposal_id != node["id"]:
        raise _another_trial()
    if not (await _tell(topic, teams, projects, node))["may_reject"]:
        await _decider(topic, teams, node, False)
    _decided(node)
    if node["state"] not in (STATE_CLEAN, STATE_ISSUES, STATE_FAILED):
        raise ApiError(409, "The trial is not over yet", code=CODE_CONFLICT, details={"reason": "not_ready"})
    said = (body.comment or "").strip() or None
    await ifcgraph.reject(proposal_id=str(node["id"]), rejected_by=topic.username, reason=body.reason, comment=said)
    after = await ifcgraph.proposal(user_id=topic.user_id, project_id=topic.project_id, topic_guid=topic.guid)
    if after is None or after["id"] != node["id"]:
        raise _another_trial()
    if after["state"] != STATE_REJECTED:  # approved in the meantime, which stands
        _decided(after)
    await comments.create(
        project_id=topic.project_id,
        topic_guid=topic.guid,
        author=topic.username,
        body=CommentPOST(comment=f"Rejected ({body.reason.replace('_', ' ')})" + (f": {said}" if said else "")),
    )
    return proposal_report(after)


async def _merged(
    ifcgraph: IfcGraphService,
    storage: LocalStorage,
    project_id: str,
    node: dict[str, Any],
    change_set: dict[str, Any],
    versions: tuple[VersionRecord, VersionRecord],
    key: str,
) -> tuple[int, str, list[tuple[int, int]], int, list[DocumentMetadataEntry]]:
    """The trial's file merged by IFC Three-Way Merge with the versions since its base (ADR 0030), stored at ``key`` with the
    safety net on it, and tried on the latest version: its size and SHA-256, and the ids of the trial's file that are
    not where they were (``three_way.renumbering``). 412 when the server cannot merge or the two collide, 409 when the
    merged file has a finding the latest version lacks."""
    based, latest = versions
    if not ifcgraph.settings.merge_on or not (is_step(based.file_name) and is_step(latest.file_name)):
        raise ApiError(
            412,
            f"The change set builds on version {based.version_index}, but the document's latest version is "
            f"{latest.version_index}, and this server does not merge it: propose it again on the latest",
            code=CODE_VERSION_CONFLICT,
            details={
                "conflicts": [three_way.EVERYTHING],
                "conflict_details": [],
                "merge": {"base_version_index": based.version_index, "latest_version_index": latest.version_index},
            },
        )
    ours = storage.path(str(node["storage_key"]))
    with tempfile.TemporaryDirectory(prefix="ifcmerge-") as folder:
        try:
            done = await three_way.merged(
                ifcgraph=ifcgraph,
                storage=storage,
                what="The change set",
                project_id=project_id,
                based=based,
                latest=latest,
                ours=(str(node["storage_key"]), "proposal.ifc"),
                folder=Path(folder),
            )
        except ApiError as exc:
            await _pair(ifcgraph, based, change_set, exc)
            raise
        size, sha256 = await anyio.to_thread.run_sync(_copy_hashed, storage, done.path, key)
    after = await anyio.to_thread.run_sync(
        protect_stored, storage, key, latest.storage_key, latest.file_name, latest.max_step_id
    )
    if after.size is not None and after.sha256 is not None:
        size, sha256 = after.size, after.sha256
    pairs, count = await anyio.to_thread.run_sync(three_way.renumbering, ours, done, after)
    touching = [*(change_set.get("changes") or []), *({"guid": guid} for guid in node.get("ops_objects") or [])]
    state = await ifcgraph.merged_trial(
        proposal_id=str(node["id"]), project_id=project_id, latest=latest, key=key, touching=touching
    )
    if state != STATE_CLEAN:
        raise HTTPException(409, f"Merged with version {latest.version_index}, the trial is {state}; see the trial")
    return size, sha256, pairs, count, three_way.encodings_metadata(done)


async def _pair(ifcgraph: IfcGraphService, based: VersionRecord, change_set: dict[str, Any], exc: ApiError) -> None:
    """Each conflict of a 412 with ``change_index``, the place in the change set's ``changes`` of the change to the
    same instance and attribute, read in the base the change set was made on, for the client to pair them; null for
    a conflict no change names (one the operations made)."""
    listed = (exc.details or {}).get("conflict_details") or []
    changes = [dict(change) for change in change_set.get("changes") or []]
    if not listed or not changes:
        return
    try:
        reached = await ifcgraph.values_of(based.storage_key, based.file_name, changes)
    except RuntimeError:
        reached = []
    places: dict[tuple[int, str | None], int] = {}
    for index, (change, found) in enumerate(zip(changes, reached, strict=False)):
        if found.get("step_id") is not None:
            places.setdefault((int(found["step_id"]), change.get("attribute")), index)
            places.setdefault((int(found["step_id"]), None), index)
    for detail in listed:
        at = (int(detail["step_id"]), detail.get("attribute")) if detail.get("step_id") is not None else None
        detail["change_index"] = places.get(at) if at is not None else None


async def _branch_now(
    git: Git | None,
    storage: LocalStorage,
    topic: TopicContext,
    node: dict[str, Any],
    based: VersionRecord,
    proposing: Any,
) -> str | None:
    """The proposal's branch for a trial that has none, as one from before the branches (UL-48): made now, or None.
    A failure is logged and stops nothing: the version is then a commit on main alone."""
    try:
        return await propose(
            git,
            project_id=topic.project_id,
            proposal_id=str(node["id"]),
            path=storage.path(str(node["storage_key"])),
            document_id=based.document_id,
            file_name=based.file_name,
            title=based.title,
            base=based.version_index,
            base_commit=based.commit,
            author=str(node["author"] or ""),
            author_id=proposing.id if proposing else None,
            created=now_iso(),
            topic=str(node.get("topic_guid") or "") or None,
            heading=topic.topic.title,
            description=topic.topic.description,
        )
    except (GitError, OSError, ValueError) as exc:
        log.warning("ifc_proposal_branch_failed", proposal_id=str(node["id"]), error=str(exc)[:200])
        return None


async def _drop_branch(git: Git | None, project_id: str, proposal_id: str, commit: str | None) -> None:
    """The proposal's branch goes once it is approved: its commit is the version's second parent. One left behind is
    taken by the repositories' upkeep."""
    if git is None or commit is None:
        return
    try:
        await git.delete_ref(git.repository(project_id), proposal_ref(proposal_id), commit)
    except (GitError, ValueError) as exc:
        log.warning("ifc_proposal_branch_left", proposal_id=proposal_id, error=str(exc)[:200])


async def _schedule(ifcgraph: IfcGraphService, project_id: str, key: str, file_name: str, record: Any) -> None:
    """The new version is converted and checked as an upload is."""
    await ifcgraph.schedule(
        project_id=project_id,
        storage_key=key,
        file_name=file_name,
        document_id=record.document_id,
        version_index=record.version_index,
        version_id=record.version_id,
    )
