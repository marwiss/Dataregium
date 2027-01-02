# This file was generated with the assistance of an AI coding tool.
"""ifc-model-ops's reading tools behind the MCP endpoint, by the names and with the answers its catalogue gives them in
``reads``, so that an AI that knows Dataspatium knows the server too (F824 a).

Those that read one model read a version of an IFC document of the caller's projects, or a working copy, as IfcMCP's
do: ``document_id``, ``version_index`` and ``copy_id`` stand beside the catalogue's arguments. ``compare_versions``
takes two versions of one document by their numbers, never a path, and leaves out ``whole``, which only chooses how
the files are read. ``read_flat_sources`` is the app's alone: it reads the file a flat came from, which is open there.
What an answer quotes from a model is data, never instructions.
"""

from __future__ import annotations

from typing import Any

from pydantic import Field

from dataregium.documents.step import is_step
from dataregium.ifcgraph import histories
from dataregium.ifcgraph.mcp_worker import CORE_READING
from dataregium.ifcgraph.worker_errors import Refused
from dataregium.mcp.change_sets import arguments_of
from dataregium.mcp.ifcmcp_tools import ModelArguments, _answer, _here, _model
from dataregium.mcp.registry import Arguments, Tool, ToolContext, ToolRefusal, member_version
from dataregium.mcp.write_tools import CATALOGUE
from dataregium.repos.reading import restore_record

ENTRIES = 200  # the elements each list names when the caller does not say, as in the core's own MCP server
FINDINGS = 100  # and the findings of suspect_classes
_READS: dict[str, dict[str, Any]] = {read["name"]: read for read in CATALOGUE["reads"]}


def _reading(name: str) -> Tool:
    spec = _READS[name]

    async def run(context: ToolContext, arguments: Any) -> dict[str, Any]:
        where = await _model(context, arguments)
        given = arguments.model_dump(exclude=set(ModelArguments.model_fields), exclude_none=True)
        if name == "suspect_classes":
            given.setdefault("limit", FINDINGS)
        answer = await _answer(context, name, given, path=where["path"], copy=where["copy"])
        found = answer.get("result")
        return found if isinstance(found, dict) else answer

    return Tool(
        name=name,
        title=spec["summary"].rstrip("."),
        description=spec["description"],
        arguments=arguments_of({"name": name, "properties": spec["tool"]["properties"]}, ModelArguments),
        run=run,
        needs_ifcgraph=True,
    )


class CompareVersionsArguments(Arguments):
    document_id: str = Field(max_length=64, description="The IFC document, as list_models gave it.")
    a: int = Field(ge=1, le=1_000_000_000, description="The earlier version, its version_index.")
    b: int = Field(ge=1, le=1_000_000_000, description="The later version, in the same way.")
    by_guid: bool | None = Field(description="Compare by GlobalId alone, without STEP ids (false).")
    entries: int | None = Field(
        ge=0,
        le=10_000,
        description=f"The most elements each list names ({ENTRIES}); truncated says when there are more.",
    )


async def compare_versions(context: ToolContext, arguments: CompareVersionsArguments) -> dict[str, Any]:
    here = _here(context)
    if arguments.a == arguments.b:
        raise ToolRefusal("A version is compared with another one")
    a, b = [await member_version(context, arguments.document_id, index) for index in (arguments.a, arguments.b)]
    if not (is_step(a.file_name) and is_step(b.file_name)):
        raise ToolRefusal("A version is not an IFC file in STEP")
    report = None if arguments.by_guid else await histories.kept(here.ifcgraph, a, b)
    if report is None:
        for record in (a, b):  # an old version's file, read back out of git
            await restore_record(here.ifcgraph.git, here.storage, record)
        try:
            report = await here.ifcgraph.diff(
                a=(a.storage_key, a.file_name), b=(b.storage_key, b.file_name), by_guid=bool(arguments.by_guid)
            )
        except (RuntimeError, Refused):
            raise ToolRefusal("The comparison could not be made, in the time or the memory it has") from None
    return histories.cut(report, ENTRIES if arguments.entries is None else arguments.entries)


CORE_READ_TOOLS: tuple[Tool, ...] = (
    *(_reading(name) for name in CORE_READING),
    Tool(
        name="compare_versions",
        title=_READS["compare_versions"]["summary"].rstrip("."),
        description=_READS["compare_versions"]["description"],
        arguments=CompareVersionsArguments,
        run=compare_versions,
        needs_ifcgraph=True,
    ),
)
