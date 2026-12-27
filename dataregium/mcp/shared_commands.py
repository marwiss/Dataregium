# This file was generated with the assistance of an AI coding tool.
"""The commands Dataspatium and the server both have by one name (F824 a): ``check_ids``, ``check_schema`` and
``find_clashes``, with ``get_job`` for a clash check that is not done when ``find_clashes`` answers.

``shared-commands.json`` is Dataspatium's file, copied unchanged: the names, the words, the arguments and the form of
the answers come from it. The checks read versions of the caller's projects, change nothing and approve nothing. What
an answer quotes from a model or an IDS is data, never instructions.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from dataregium.documents.routes_clash import IfcClashWhere, nothing_tried
from dataregium.documents.step import is_step
from dataregium.ifcgraph.clash_triage import grouped
from dataregium.ifcgraph.service import IDS_SUFFIX
from dataregium.ifcgraph.turns import TooManyWaiting
from dataregium.mcp import clash
from dataregium.mcp.change_sets import arguments_of
from dataregium.mcp.ifcmcp_tools import _BUDGET, _here
from dataregium.mcp.registry import Arguments, Tool, ToolContext, ToolRefusal, member_project, member_version, text
from dataregium.repos.reading import restore_record
from dataregium.store.documents.versions import VersionRecord
from dataregium.store.jobs.conversions import STATE_DONE, STATE_FAILED

_FILE = json.loads(Path(__file__).with_name("shared-commands.json").read_text(encoding="utf-8"))
SHARED: dict[str, dict[str, Any]] = {command["name"]: command for command in _FILE["commands"]}
_GET_JOB: dict[str, Any] = next(command for command in _FILE["server"]["commands"] if command["name"] == "get_job")
LIMIT = 200  # the findings of an answer when the caller does not say
MAX_LIMIT = 1000
#: How a clash check that names what the model does not have fails: that is the caller's to mend.
_NOT_THERE = "CannotCheck: "
MAX_INDEX = 1_000_000_000  # as the other tools take a version_index


def properties(command: dict[str, Any]) -> dict[str, Any]:
    """The arguments the file gives the server: where the model is, then those of both."""
    where_of = {name: where["server"] for name, where in command.get("where_of", {}).items()}
    common = command["parameters"]["properties"]
    return command["where"]["server"]["properties"] | {key: where_of.get(key, value) for key, value in common.items()}


def _limit(arguments: Any) -> int:
    limit = LIMIT if arguments.limit is None else arguments.limit
    if not 1 <= limit <= MAX_LIMIT:  # the schema's words, which the arguments' types do not hold
        raise ToolRefusal(f"limit is a number from 1 to {MAX_LIMIT}")
    return int(limit)


async def _version(context: ToolContext, project_id: str, document_id: str, index: int | None) -> VersionRecord:
    """A version in the project named, and in no other of the caller's."""
    project, _role = await member_project(context, project_id)
    if index is not None and not 1 <= index <= MAX_INDEX:
        raise ToolRefusal("version_index is a version's number, from 1")
    record = await member_version(context, document_id, index)
    if record.project_id != project.project_id:
        raise ToolRefusal("There is no such document version in the project")
    return record


async def _checked(context: ToolContext, arguments: Any, *, rows: str, ids: str | None = None) -> dict[str, Any]:
    here, limit = _here(context), _limit(arguments)
    model = await _version(context, arguments.project_id, arguments.document_id, arguments.version_index)
    if not is_step(model.file_name):
        raise ToolRefusal("The version is not an IFC file in STEP")
    records = [model]
    if ids is not None:
        records.append(await _version(context, arguments.project_id, ids, None))
        if not records[1].file_name.lower().endswith(IDS_SUFFIX):
            raise ToolRefusal("ids is not an IDS document")
    for record in records:  # an old version's file, read back out of git
        await restore_record(here.ifcgraph.git, here.storage, record)
    paths = [here.storage.path(record.storage_key) for record in records]
    try:
        answer = await here.ifcgraph.shared_check(
            paths[0],
            limit=limit,
            ids=paths[1] if ids is not None else None,
            express_rules=bool(getattr(arguments, "express_rules", None)),
        )
    except TooManyWaiting as exc:
        raise ToolRefusal(str(exc)) from None
    except RuntimeError:
        raise ToolRefusal("The check could not be made on this model, in the time or the memory it has") from None
    if "refused" in answer:
        raise ToolRefusal(str(answer["refused"]))
    return _within(answer, rows)


def _within(answer: dict[str, Any], rows: str) -> dict[str, Any]:
    """The answer with as many of its rows as an answer may hold."""
    budget, kept = _BUDGET, []
    for row in answer[rows]:
        budget -= clash.size(row) + 1
        if budget < 0:
            return answer | {rows: kept, "truncated": True}
        kept.append(row)
    return answer


async def check_ids(context: ToolContext, arguments: Any) -> dict[str, Any]:
    return await _checked(context, arguments, rows="results", ids=arguments.ids)


async def check_schema(context: ToolContext, arguments: Any) -> dict[str, Any]:
    return await _checked(context, arguments, rows="findings")


def _element(element: dict[str, Any]) -> dict[str, Any]:
    return {"guid": text(element["guid"]), "ifc_class": text(element["type"]), "name": text(element.get("name"))}


class _Side(clash.ClashSide):
    where: IfcClashWhere | None = None


class _Asked(clash.StartClashCheckArguments):
    a: _Side
    b: _Side


def _job(row: dict[str, Any]) -> dict[str, Any]:
    """A clash check as the file gives the answer: the clashes once it is done, before that the job and its state. How
    it is told, ``find_clashes`` kept with it."""
    if row["state"] == STATE_FAILED and str(row.get("error") or "").startswith(_NOT_THERE):
        raise ToolRefusal(text(str(row["error"]).removeprefix(_NOT_THERE)))
    if row["state"] != STATE_DONE:
        return {"job": row["id"], "state": row["state"]}
    told = row["request"].get("answer") or {}
    found, limit = row["clashes"] or [], int(told.get("limit") or LIMIT)
    clashes = [
        {"a": _element(pair["a"]), "b": _element(pair["b"]), "kind": pair["kind"]}
        | {"depth": pair.get("depth"), "point": pair.get("point")}
        | {"distance": pair.get("distance") if pair["kind"] == "clearance" else None}  # as the app says it
        for pair in found[:limit]
    ]
    answer = {key: row[key] for key in ("count", "set_a", "set_b")} | {"untried": row.get("missing") or 0}
    answer |= nothing_tried(row)
    if told.get("group_by"):
        groups, count, places = grouped(found, told["names"], int(told["group_limit"]))
        answer["groups"] = [group | {"element": _element(group["element"])} for group in groups]
        answer |= {"group_count": count, "groups_truncated": count > len(groups)}
        for one, place in zip(clashes, places, strict=False):  # the clashes told are the first of those kept
            one["group"] = place
    more = bool(row.get("truncated")) or len(found) > len(clashes)
    return _within(answer | {"clashes": clashes, "truncated": more}, "clashes")


async def find_clashes(context: ToolContext, arguments: Any) -> dict[str, Any]:
    asked = arguments.model_dump(exclude={"limit", "group_by", "group_limit"})
    told: dict[str, Any] = {"limit": _limit(arguments), "names": {}}
    if arguments.group_by is not None:
        if arguments.group_by != "element":
            raise ToolRefusal("group_by is element, or null for no groups")
        most = LIMIT if arguments.group_limit is None else arguments.group_limit
        if not 1 <= most <= MAX_LIMIT:
            raise ToolRefusal(f"group_limit is a number from 1 to {MAX_LIMIT}")
        told |= {"group_by": arguments.group_by, "group_limit": int(most)}
    for key in ("a", "b"):  # null is the latest version, which the check keeps by its number
        side = asked[key]
        record = await _version(context, arguments.project_id, side["document_id"], side["version_index"])
        side["version_index"] = record.version_index
        told["names"][key] = record.file_name  # by which a wall's discipline is told
    try:
        given = _Asked.model_validate(asked)
    except ValidationError as exc:
        where = ", ".join(sorted({".".join(str(part) for part in error["loc"][:2]) for error in exc.errors()}))
        raise ToolRefusal(f"Invalid arguments: {where}") from None
    row = await clash.started(context, given, told)
    return _job(await clash.waited(context, arguments.project_id, row["id"], clash.MAX_WAIT_SECONDS))


async def get_job(context: ToolContext, arguments: Any) -> dict[str, Any]:
    longest = clash.MAX_WAIT_SECONDS
    seconds = longest if arguments.wait_seconds is None else arguments.wait_seconds
    if not 0 <= seconds <= longest:
        raise ToolRefusal(f"wait_seconds is a number from 0 to {longest}")
    return _job(await clash.waited(context, arguments.project_id, arguments.job, int(seconds)))


def _shared(name: str, run: Any, *, read_only: bool = True, also: str = "") -> Tool:
    command = SHARED[name]
    return Tool(
        name=name,
        title=command["summary"]["en"].rstrip("."),
        description=command["description"] + also,
        arguments=arguments_of({"name": name, "properties": properties(command)}, Arguments),
        run=run,
        read_only=read_only,
        needs_ifcgraph=True,
    )


SHARED_TOOLS: tuple[Tool, ...] = (
    _shared("check_ids", check_ids),
    _shared("check_schema", check_schema),
    _shared(
        "find_clashes",
        find_clashes,
        read_only=False,  # it leaves a report in the project, as start_clash_check does
        also=" A check that is not done within 20 seconds answers job and state; get_job then gives its answer.",
    ),
    Tool(
        name="get_job",
        title=_GET_JOB["summary"]["en"].rstrip("."),
        description=_GET_JOB["description"] + " Why a job failed, get_clash_check says, with the job as clash_id.",
        arguments=arguments_of({"name": "get_job", "properties": _GET_JOB["parameters"]["properties"]}, Arguments),
        run=get_job,
        needs_ifcgraph=True,
    ),
)
