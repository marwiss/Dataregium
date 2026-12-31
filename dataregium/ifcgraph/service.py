# This file was generated with the assistance of an AI coding tool.
"""Scheduling conversions and checks of uploads, and linking BCF components to model elements.

``IfcGraphService.schedule`` records a ``Conversion`` (state ``queued``),
then converts in the background: the file is handed to the worker process
(``.ifczip`` is unpacked first, with a size cap), the worker's records are
imported, and the record ends in state ``done`` or ``failed`` with counts or an
error. A file uploaded as a document version is also checked against the IFC
schema (``validation.py``), with the result on a ``Validation`` node below
the version, which the Documents API shows (ADR 0011), against buildingSMART's
rules where they are installed (ADR 0012), each finding with the element it is
in (``elements.py``), against the IDS documents of its
project (ADR 0015), and against buildingSMART's Data Dictionary when enabled
(OB-42, ``bsdd.py``); when enabled, the report also gets the rooms of each
storey as a section of its own, which warns and stops nothing (F36 a and F38 a,
``topology.py``). Two versions are compared for clashes on request, in the
same worker pattern (ADR 0019, ``clash.py``). One job runs at a time, the check
of a file before its conversion.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import importlib.metadata
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from collections.abc import Awaitable, Callable, Coroutine, Iterable, Iterator
from pathlib import Path
from typing import IO, Annotated, Any

from fastapi import Depends, Request
from ifc_db.exporter import NotExportable, export_records
from ifc_db.files import worker_environment
from ifc_db.gherkin_install import MANIFEST
from ifc_db.graph import rebuild_point_indexes
from ifc_db.importer import delete_model, import_records, model_facts, models
from ifc_db.paths import unreachable
from ifc_db.queries import MAX_GLOBAL_IDS, property_values
from ifc_db.spatial import geometry_issues, import_spatial
from ifc_db.validation import MAX_REPORTED, pack_report, unpack_report

from dataregium import __version__
from dataregium.admin.graph_query import ReadingGraph
from dataregium.documents import requirements, step_lines, type_libraries
from dataregium.documents.step import protect_stored
from dataregium.documents.validation import IfcRooms
from dataregium.graph.graph import Graph
from dataregium.graph.schema import SchemaGraph, library_dialect
from dataregium.ids import new_id
from dataregium.ifcgraph import extracts, facts, histories, leftovers, merging, runs
from dataregium.ifcgraph.bsdd import BsddClient, BsddUnavailable
from dataregium.ifcgraph.bsdd import check as check_bsdd
from dataregium.ifcgraph.bsdd import ruleset as bsdd_ruleset
from dataregium.ifcgraph.confined import File, Tree, wrap
from dataregium.ifcgraph.gltf import LODS, build_glb
from dataregium.ifcgraph.halves import SHARES, joined
from dataregium.ifcgraph.maintenance import drop_partial
from dataregium.ifcgraph.residents import Residents, replace_with
from dataregium.ifcgraph.room import at_once
from dataregium.ifcgraph.soon import Soon
from dataregium.ifcgraph.turns import FairTurns, Turns
from dataregium.ifcgraph.worker_errors import Refused, TimedOut, WorkerFailed, error_class, from_stderr, logged, said
from dataregium.logging import get_logger
from dataregium.postgres.database import Postgres
from dataregium.repos.git import Git, GitError
from dataregium.repos.reading import restore, restore_record
from dataregium.repos.writer import propose
from dataregium.settings import Settings
from dataregium.storage import LocalStorage, delete_geometry, make_key
from dataregium.store.accounts.postgres import team_store, user_store
from dataregium.store.bcf.postgres import topic_store, viewpoint_store
from dataregium.store.cde import (
    ClashStore,
    ConversionStore,
    DocumentStore,
    MergeStore,
    ProposalStore,
    ValidationStore,
    ViewpointStore,
)
from dataregium.store.documents.postgres import document_store
from dataregium.store.documents.versions import VersionRecord
from dataregium.store.jobs import check_results
from dataregium.store.jobs.conversions import (
    FACTS,
    SPATIAL_FACTS,
    STATE_DONE,
    STATE_FAILED,
    STATE_QUEUED,
    STATE_RUNNING,
)
from dataregium.store.jobs.postgres import (
    clash_store,
    conversion_store,
    merge_store,
    proposal_store,
    validation_store,
)
from dataregium.store.jobs.runs import KEPT_SECONDS as RUN_SECONDS
from dataregium.store.jobs.validations import PRECHECK_SECONDS
from dataregium.timeutil import later_iso, now_iso
from dataregium.visible import line

log = get_logger(__name__)

#: Why a trial is not run on a snippet that another upload took the place of (see ``schedule_proposal``).
REPLACED = "the topic's snippet was replaced after it was proposed; propose the change again"
UNPINNED = "the proposal is from before the server kept what it had checked; propose the change again"

STATE_NOT_RUN = "not_run"  # the check `ids` of a version not tried against the project's documents (F301 a)
STATE_CLEAN = "clean"  # a proposal whose every change applied, with no finding the base lacks
STATE_ISSUES = "issues"
STATE_APPROVED = "approved"  # a clean proposal that became a version
STATE_REJECTED = "rejected"  # a proposal someone who approves it said no to
KIND_FILE = "file"  # a proposal whose snippet is a whole IFC file (F204 a), not a change set
KIND_CHANGE_SET = "change_set"
IFC_SUFFIXES = (".ifc", ".ifczip", ".ifcxml")
IDS_SUFFIX = ".ids"
# The IDS documents of one project an upload is checked against, and the specifications its report keeps (ADR 0015).
MAX_IDS_DOCUMENTS = 50
#: The workers give way to the server's answers and to the database when the processors are all taken.
WORKER_NICENESS = 5
BELOW_NORMAL = 0x4000 if sys.platform == "win32" else 0  # subprocess.BELOW_NORMAL_PRIORITY_CLASS
SHARED_FROM_BYTES = 1_000_000  # a smaller file is checked by one worker at a time
MAX_SPECIFICATIONS = 1_000
MCP_READING_SECONDS = 300  # a reading tool of an AI, since one runs at a time and the others wait for it (F343 a)
ROOMS_SECONDS = 120  # the rooms only inform, so they never hold an upload or the jobs behind it longer
MAX_IDS_READ = 1_000  # IDS versions whose bSDD URIs a server process keeps, each read once (OB-42)


def _beside(source: Path, most: int) -> int:
    """How many workers may read the file at once: one for a small file, whose check costs less than another start."""
    try:
        return at_once(source, most) if source.stat().st_size >= SHARED_FROM_BYTES else 1
    except OSError:
        return 1


async def _together(*work: Coroutine[Any, Any, Any]) -> list[Any]:
    """What each of them returns, all at once. Every one has ended when this does, also when one fails, whose own
    exception is raised then: none writes to a trial that is over."""
    done = await asyncio.gather(*work, return_exceptions=True)
    for one in done:
        if isinstance(one, BaseException):
            raise one
    return done


def _failure(exc: Exception) -> dict[str, Any]:
    """The fields of a check that could not run, in the words an answer may give (``worker_errors``)."""
    return {"checked_at": now_iso(), "error": said(exc)}


def _begins_as_step(path: Path) -> bool:
    """Whether a file begins as one in STEP: past a byte order mark and comments before it (ISO 10303-21). What a file
    that cannot be opened is, the worker says."""
    try:
        with path.open("rb") as handle:
            return b"ISO-10303-21" in handle.read(4096)
    except OSError:
        return True


def _issue_key(issue: dict[str, Any]) -> tuple[Any, ...]:
    """What makes a finding the same one in the base and in the proposal: the GlobalId where there is one, and the
    attribute, which tells apart the properties of one set that bSDD does not list (OB-42)."""
    return (
        issue.get("kind"),
        issue.get("rule"),
        issue.get("attribute"),
        issue.get("global_id") or str(issue.get("message", ""))[:200],
    )


def _made(checks: Any, name: str) -> bool:
    """Whether the stored checks of a report include the check ``name``, made."""
    try:
        made = json.loads(checks) if isinstance(checks, str) else []
        return any(check.get("name") == name and check.get("state") == STATE_DONE for check in made)
    except (ValueError, AttributeError):
        return False


def _version_of(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _ids_asked(storage_key: str, ordered: Any) -> bool:
    """Whether a check a stopped server left behind is made against the IDS documents too (F301 a)."""
    return bool(ordered) or storage_key.startswith("prechecks/")


def _ids_ruleset() -> str:
    """What checks against IDS, also when the check could not be run."""
    try:
        return f"IfcTester {importlib.metadata.version('ifctester')}: IDS 1.0"
    except importlib.metadata.PackageNotFoundError:
        return "IfcTester: IDS 1.0"


def _ruleset_of(env: Path) -> str:
    """The name the installer gave the rules in ``env``, also when the rules could not be run there."""
    try:
        return str(json.loads((env / MANIFEST).read_text(encoding="utf-8"))["ruleset"])
    except (OSError, ValueError, KeyError, TypeError):
        return "ifc-gherkin-rules"


GRAPH_RULESET = "IFC-DB: the instances no GlobalId reaches, and the shapes of the geometry pass"
MAX_OPS_OBJECTS = 1_000  # what the operations created or changed that the approval's viewpoint may select


def _problem_issue(problem: dict[str, Any]) -> dict[str, Any]:
    """A change, or a key of ``keep_theirs``, that the apply worker could not apply, as an issue of the trial."""
    if "keep" in problem:
        return {
            "kind": "proposal",
            "severity": "error",
            "message": f"keep_theirs {problem['keep']}: {line(str(problem['error']))}",
        }
    if "said" in problem:  # of the change set as a whole
        return {"kind": "proposal", "severity": "error", "message": line(str(problem["said"]))}
    return {
        "kind": "proposal",
        "severity": "error",
        "message": f"change {problem['change']}: {line(str(problem['error']))}",
    }


def _judged(
    checked: dict[str, Any], issues: list[dict[str, Any]], teams: list[dict[str, Any]], teams_error: str | None
) -> dict[str, Any]:
    """The fields of a trial's result: clean without an issue, the checks, the issues and the teams; the rooms of the
    file, which the state never depends on (F38 a), where the checks found them."""
    fields: dict[str, Any] = {
        "state": STATE_CLEAN if not issues else STATE_ISSUES,
        "checked_at": now_iso(),
        "issue_count": len(issues),
        "error_count": sum(1 for issue in issues if issue.get("severity") == "error"),
        "truncated": bool(checked["truncated"]),
        "ruleset": checked["ruleset"],
        "checks": checked["checks"],
        "report": pack_report(issues),
        "teams": json.dumps(teams, separators=(",", ":")),
        "teams_error": teams_error,
    }
    if "rooms" in checked:
        fields["rooms"] = checked["rooms"]
    return fields


def _op_issue(failed: dict[str, Any]) -> dict[str, Any]:
    """The operation that failed, as an issue of kind ``op``: its index and tool, and why in the app's code's words."""
    if failed.get("op") is None:
        return {"kind": "op", "severity": "error", "message": f"ops: {line(str(failed['error']))}"}
    return {
        "kind": "op",
        "severity": "error",
        "message": f"op {failed['op']} ({failed['tool']}): {line(str(failed['error']))}",
        "op": int(failed["op"]),
        "tool": failed["tool"],
    }


#: The app's guard of the STEP ids (F70 d), as ``_ifc_is_guard`` in ``ops.py`` knows it: a loose
#: IfcDocumentReference named StepIdGuard whose identification is a whole number, loose by design.
_GUARD = re.compile(
    rb"^\s*#([0-9]+)\s*=\s*IFCDOCUMENTREFERENCE\s*\(\s*(?:\$|'[^']*')\s*,\s*'([0-9]+)'\s*,\s*'StepIdGuard'"
)


def guard_steps(lines: Iterable[bytes]) -> set[int]:
    """The STEP ids of the app's guards among the lines of a file, which IfcOpenShell writes one instance a line."""
    return {int(found.group(1)) for line in lines if (found := _GUARD.match(line))}


def _lines(stream: IO[bytes], limit: int) -> Iterator[bytes]:
    """A file's lines up to ``limit`` bytes in all, none longer than a megabyte."""
    read = 0
    while read < limit and (line := stream.readline(1 << 20)):
        read += len(line)
        yield line


def _unreached_issue(node: dict[str, Any]) -> dict[str, Any]:
    """An instance that no GlobalId reaches, as a warning of the report: only its STEP id names it, so that a change
    set can address it by that number alone, and removing it changes nothing that a GlobalId names."""
    return {
        "kind": "reachability",
        "severity": "warning",
        "message": f"No GlobalId reaches this {node.get('ifc_class') or 'instance'}, forward or backward; only its "
        "STEP id names it.",
        "step_id": int(node["step"]),
    }


def _ids_source(document: dict[str, Any]) -> dict[str, Any]:
    """How the IDS check names a source: a project's IDS document by id and version, an organisation's requirement by
    id, level and the SHA-256 of its file (SA-261)."""
    if "requirement_id" in document:
        return {
            "requirement_id": str(document["requirement_id"]),
            "level": str(document["level"]),
            "sha256": str(document["sha256"]),
        }
    return {"document_id": str(document["document_id"]), "version_index": int(document["version_index"])}


def unpacked(node: dict[str, Any]) -> dict[str, Any]:
    """A trial's stored fields as ``proposal_report`` reads them."""
    node["issues"] = unpack_report(node.pop("report", None))
    node["checks"] = json.loads(node["checks"]) if node.get("checks") else []
    node["teams"] = json.loads(node["teams"]) if node.get("teams") else []
    for name in ("created", "notes", "ops_objects", "ops_removed", "quick", "rooms", "renumbered", "renamed"):
        node[name] = json.loads(node[name]) if node.get(name) else None  # some trials have them
    return node


#: What the reading of a merge's leftovers may take, at most: it is a word on the version, not a check of it.
STALE_MEMORY_MB = 2048
STALE_SECONDS = 180.0


class IfcGraphService:
    def __init__(
        self,
        graph: Graph | None,
        storage: LocalStorage,
        settings: Settings,
        *,
        workcopy: Graph | None = None,
        store: Graph | None = None,
        postgres: Postgres | None = None,
        git: Git | None = None,
    ) -> None:
        self.git = git  # the projects' repositories (ADR 0030), for the versions the service writes
        self.workcopy = workcopy  # the second graph that holds the head model of every document (ADR 0024)
        # IFC-DB's models: the library's calls alone run here (ADR 0027). None without IFC-DB, where the BIM functions
        # run on the versions' files alone (tier 2, F59) and nothing is converted into a graph.
        self.graph = graph
        own = store if store is not None else graph
        if own is None:
            raise ValueError("the service needs the store of the server's own data when it has no graph")
        self.store = own  # the server's own records, apart from the IFC graph (F24 a): every statement
        self.postgres = postgres  # the areas of the server's own data that have followed to PostgreSQL (ADR 0029)
        self.conversions: ConversionStore = conversion_store(self.store, postgres)
        self.validations: ValidationStore = validation_store(self.store, postgres)
        self.proposals: ProposalStore = proposal_store(self.store, postgres)
        self.clashes: ClashStore = clash_store(self.store, postgres)
        self.merges: MergeStore = merge_store(self.store, postgres)
        self.documents: DocumentStore = document_store(self.store, postgres)  # the versions the jobs read and make
        topics = topic_store(self.store, postgres, id_prefix=settings.server_assigned_id_prefix)
        self.viewpoints: ViewpointStore = viewpoint_store(  # the components the GTIN is copied onto
            self.store, postgres, storage, topics, max_image_bytes=settings.max_image_bytes
        )
        self.storage = storage
        self.settings = settings
        self.bsdd: BsddClient | None = None  # made on the first check against bSDD; its cache lives on (OB-42)
        self._ids_bsdd: dict[str, dict[str, Any]] = {}  # the bSDD URIs of an IDS version, by its storage key
        self._tasks: set[asyncio.Task[None]] = set()
        self._since = now_iso()  # when this process began: what ran before it is another's
        self._stopping = False  # what runs goes back to the queue rather than waits to be given up
        self._lock = Turns()
        self._saving = asyncio.Semaphore(1)  # a merge's last steps, which a save waits for: never behind the checks
        self.soon = Soon()  # what a page asked for and asks for again until it is there
        # IfcMCP's tools for an AI (ADR 0031): one at a time beside the queue above, so that they never hold it up.
        self._ifcmcp = FairTurns()
        self.residents = Residents(  # the large working copies' models, held between the calls (F210 c)
            most=settings.ifcmcp_residents,
            least_bytes=settings.ifcmcp_resident_mb * 1024 * 1024,
            memory_mb=settings.ifcgraph_memory_mb,
            timeout=settings.ifcgraph_timeout_seconds,
        )

    # -- scheduling ------------------------------------------------------------------------------

    @property
    def models(self) -> Graph:
        """IFC-DB's graph of the models, for what only it can answer (tier 3)."""
        if self.graph is None:
            raise RuntimeError("this server keeps no models in a graph: IFC-DB is off (tier 3)")
        return self.graph

    @staticmethod
    def wants(file_name: str) -> bool:
        return file_name.lower().endswith(IFC_SUFFIXES[:2])

    async def schedule(
        self,
        *,
        project_id: str,
        storage_key: str,
        file_name: str,
        document_id: str | None = None,
        version_index: int | None = None,
        bcf_document_guid: str | None = None,
        version_id: str | None = None,
        checked: dict[str, Any] | None = None,
    ) -> str | None:
        """Queue a conversion for an uploaded IFC file; returns the model id, or None for other files.

        A document version (``version_id``) is checked against the IFC schema too, before it is converted, unless
        ``checked`` brings the result of a check made before the version existed (``check_now``).
        """
        if not self.wants(file_name):
            return None
        if version_id is not None and self.postgres is not None:
            self._spawn(self._sign_version(project_id, version_id, storage_key, file_name), f"kplversion-{version_id}")
        if version_id is not None:
            histories.start(self)  # what it changed since the version before it (F300 d)
            leftovers.start(self)  # what a merge left that does not follow the forms
            if document_id is not None and version_index is not None and extracts.serves(self):
                await extracts.replaced(
                    self, project_id=project_id, document_id=document_id, version_index=version_index
                )
        if version_id is not None and self.settings.ifcgraph_validate_uploads:
            if checked is None:
                await self._queue_validation(version_id, storage_key, file_name)
            else:
                await self._record_validation(version_id, storage_key, file_name, checked)
        if self.graph is None:  # the BIM functions on the file alone (tier 2): no model in a graph
            return None
        model_id = new_id()
        await self.conversions.create(
            project_id=project_id,
            model_id=model_id,
            file_name=file_name,
            storage_key=storage_key,
            document_id=document_id,
            version_index=version_index,
            bcf_document_guid=bcf_document_guid,
        )
        self._start(model_id, storage_key, file_name)
        return model_id

    def _spawn(self, work: Coroutine[Any, Any, None], name: str) -> None:
        task = asyncio.create_task(work, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _sign_version(self, project_id: str, version_id: str, storage_key: str, file_name: str) -> None:
        """Sign a version that holds a control plan whose topic has the label (F266 d, F268 a). The file is read only
        when the project has a topic with the label, and then by a worker that answers with the plans' GlobalIds
        alone; a failure is logged by its type and leaves the version unsigned."""
        from dataregium.kpl import versions
        from dataregium.kpl.arrival import LABEL
        from dataregium.store.bcf.postgres import bcf_document_store, link_store

        database = self.postgres
        if database is None:
            return
        try:
            if await database.one(versions.LABELLED, project_id, LABEL) is None:
                return
            with tempfile.TemporaryDirectory(prefix="ifcplans-") as tmp:
                source = await asyncio.to_thread(self._prepare_input, storage_key, file_name, Path(tmp))
                command = [
                    sys.executable,
                    "-m",
                    "dataregium.ifcgraph.work_plans",
                    File(source),
                    "--memory-mb",
                    str(self.settings.ifcgraph_memory_mb),
                ]
                answer = json.loads((await self._in_a_process(command, "reading the control plans")).splitlines()[-1])
            plans = [str(guid) for guid in answer.get("work_plans", []) if isinstance(guid, str)]
            if not plans:
                return
            topics = topic_store(self.store, database, id_prefix=self.settings.server_assigned_id_prefix)
            signed = await versions.sign_version(
                database,
                self.storage,
                self.settings,
                bcf_document_store(self.store, database),
                link_store(self.store, database, topics),
                version_id,
                plans,
            )
            log.info("version_signed", version_id=version_id, signatures=signed)
        except Exception as exc:  # the version stands unsigned; nothing of the file goes to the log
            log.warning("version_signing_failed", version_id=version_id, error=type(exc).__name__)

    def _start(self, model_id: str, storage_key: str, file_name: str) -> None:
        task = asyncio.create_task(self._run(model_id, storage_key, file_name), name=f"ifcgraph-{model_id}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def resume_interrupted(self) -> None:
        """Start over the conversions a stopped server left behind, and tidy the working copy (ADR 0024).

        A queued model belongs to whichever server process takes it first (``_claim``). A running one may be
        running in another process, so it is given up only when twice the time limit has passed since it started; or
        at once, when it is from before this process and PostgreSQL says that no other is here.
        """
        await self.tidy_workcopy()
        histories.start(self)
        leftovers.start(self)
        given_up = later_iso(-2 * self.settings.ifcgraph_timeout_seconds)
        if self.postgres is not None and await self.postgres.alone():
            given_up = max(given_up, self._since)
        rows: list[dict[str, Any]] = []
        # The conversions and the merges are the graph's (tier 3); without it they wait for IFC-DB to come back.
        if self.graph is not None:
            await merging.resume(self, given_up)
            await self.conversions.spatial_interrupted(given_up=given_up)
            rows = await self.conversions.interrupted(given_up=given_up)
        waiting_here = {task.get_name() for task in self._tasks}
        for row in rows:
            if f"ifcgraph-{row['id']}" in waiting_here:
                continue
            if row["state"] == STATE_RUNNING:
                await drop_partial(self.models, row["id"], keep_model=True)
                await self._set_state(row["id"], STATE_QUEUED)
            log.info("ifcgraph_resumed", model_id=row["id"])
            self._start(row["id"], row["storage_key"], row["file_name"])
        for row in await self.proposals.interrupted(given_up=given_up):
            if f"ifcproposal-{row['id']}" in waiting_here:
                continue
            if row["state"] == STATE_RUNNING:
                await self._set_proposal(row["id"], STATE_QUEUED)
            log.info("ifc_proposal_resumed", proposal_id=row["id"])
            self._start_proposal(row["id"])
        await runs.resume(self, waiting_here, given_up)
        if not self.settings.ifcgraph_validate_uploads:
            return
        for row in await self.validations.interrupted(given_up=given_up):
            if f"ifcvalidation-{row['id']}" in waiting_here:
                continue
            if row["state"] == STATE_RUNNING:
                await self._set_validation(row["id"], STATE_QUEUED)
            log.info("ifc_validation_resumed", validation_id=row["id"])
            self._start_validation(
                row["id"],
                row["storage_key"],
                row["file_name"],
                with_ids=_ids_asked(row["storage_key"], row.get("with_ids")),
            )

    async def shutdown(self) -> None:
        self._stopping = True
        await self.residents.close()
        await self.soon.stop()
        for task in list(self._tasks):
            task.cancel()
        for task in list(self._tasks):
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        if self.bsdd is not None:
            await self.bsdd.aclose()

    def background(self, work: Coroutine[Any, Any, None], *, name: str) -> None:
        """Run ``work`` beside the requests, as the service's own jobs run: cancelled at shutdown, awaited by
        :meth:`wait_idle`."""
        task = asyncio.create_task(work, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def ahead(self, name: str) -> int | None:
        """How many jobs are before the task ``name`` in the server's queue; None when it does not wait here."""
        return self._lock.ahead(name)

    async def stop(self, name: str) -> bool:
        """Cancel the task ``name`` with its worker process; False when no such task runs in this server process."""
        found = [task for task in self._tasks if task.get_name() == name]
        for task in found:
            task.cancel()
        await asyncio.gather(*found, return_exceptions=True)
        return bool(found)

    async def wait_idle(self) -> None:
        """For tests: wait until every scheduled conversion has finished."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    # -- the conversion ----------------------------------------------------------------------------

    async def _set_state(self, model_id: str, state: str, **fields: Any) -> None:
        await self.conversions.set_state(model_id, state, **fields)

    async def _claim(self, model_id: str) -> bool:
        return await self.conversions.claim(model_id)

    async def _run(self, model_id: str, storage_key: str, file_name: str) -> None:
        async with self._lock.later():
            if not await self._claim(model_id):
                return
            with tempfile.TemporaryDirectory(prefix="ifcgraph-") as tmp:
                workdir = Path(tmp)
                try:
                    source = await asyncio.to_thread(self._prepare_input, storage_key, file_name, workdir)
                    records = workdir / "records.jsonl"
                    header = await self._convert(source, records)
                    if await self._gone(model_id):  # the project went while the worker ran: nothing to import
                        return
                    counts = await import_records(self.models, model_id, records)
                    if self.workcopy is not None:
                        await self._copy_to_workcopy(model_id, header, records)
                except Exception as exc:
                    log.warning("ifcgraph_failed", model_id=model_id, error=logged(exc)[:500])
                    await drop_partial(self.models, model_id, keep_model=True)
                    await self._set_state(model_id, STATE_FAILED, error=said(exc)[:500])
                    return
                facts = {name: counts.get(name, header.get(name)) for name in FACTS}
                await self._set_state(
                    model_id,
                    STATE_DONE,
                    **facts,
                    **({"spatial_pending": True} if self.settings.ifcgraph_spatial else {}),
                )
                geometry = await self._add_spatial(model_id, source, workdir)
                await self._graph_findings(model_id, geometry)
            if await self._gone(model_id):  # the project went during the import, after it had taken its models out
                await drop_partial(self.models, model_id)
                with contextlib.suppress(OSError):
                    delete_geometry(self.storage, model_id)
                return
            # Viewpoints created before the model finished (or before it was uploaded) get their links now.
            try:
                linked = await self._link_model(model_id)
            except Exception as exc:  # the import itself succeeded; linking can be repeated by a new viewpoint
                log.warning("ifcgraph_link_failed", model_id=model_id, error=logged(exc)[:200])
                linked = 0
            log.info("ifcgraph_imported", model_id=model_id, linked=linked, **counts)

    async def _gone(self, model_id: str) -> bool:
        """Whether the model's conversion has gone with its project while the job ran. Deleting a project takes its
        models out of the IFC graph and their geometry from the storage first, so a model imported after that has
        nothing left that names it, and the job takes it out again."""
        try:
            if await self.conversions.get(model_id) is not None:
                return False
        except Exception as exc:  # the store did not answer: the model stays, as before the check
            log.warning("ifcgraph_gone_unknown", model_id=model_id, error=type(exc).__name__)
            return False
        log.info("ifcgraph_project_gone", model_id=model_id)
        return True

    # -- where the products are, and the geometry (OB-37) ---------------------------------------------

    async def _add_spatial(self, model_id: str, source: Path, workdir: Path) -> list[dict[str, Any]]:
        """Run IFC-DB's geometry worker once: a box per product into the archive (and the working copy), and the
        records kept in the storage for the glTF. A failure here is logged on the model and never fails the
        conversion: the graph is complete without the boxes. Returns the products whose shape could not be built, as
        issues of a report (IFC-DB F24 a)."""
        if not self.settings.ifcgraph_spatial:
            return []
        failed: list[dict[str, Any]] = []
        records = workdir / "geometry.jsonl"
        command = [
            sys.executable,
            "-m",
            "ifc_db.spatial",
            File(source),
            File(records),
            "--memory-mb",
            str(self.settings.ifcgraph_memory_mb),
            "--threads",
            str(self.settings.ifcgraph_geometry_threads),
            "--max-entities",
            str(self.settings.ifcgraph_max_entities),
        ]
        try:
            await self._in_a_process(command, "the geometry")
            counts = await import_spatial(self.models, model_id, records)
            failed = await asyncio.to_thread(geometry_issues, records)
            passed = await model_facts(self.models, model_id) or {}
            await self.conversions.set_fields(model_id, **{name: passed.get(name) for name in SPATIAL_FACTS})
            await rebuild_point_indexes(SchemaGraph(self.models), library_dialect(self.models))
            key = make_key("geometry", model_id, "jsonl")
            await asyncio.to_thread(self.storage.copy_in, records, key)
            await self.conversions.set_fields(model_id, geometry_key=key)
            if self.workcopy is not None and await self.in_workcopy(model_id):
                try:
                    await import_spatial(self.workcopy, model_id, records)
                    await rebuild_point_indexes(SchemaGraph(self.workcopy), library_dialect(self.workcopy))
                except Exception as exc:  # the archive has the boxes; the copy can be made again
                    log.warning("ifcgraph_workcopy_spatial_failed", model_id=model_id, error=type(exc).__name__)
            log.info("ifcgraph_spatial", model_id=model_id, **counts)
        except Exception as exc:
            log.warning("ifcgraph_spatial_failed", model_id=model_id, error=logged(exc)[:300])
            with contextlib.suppress(Exception):
                await self.conversions.set_fields(model_id, spatial_error=said(exc)[:300])
        finally:
            with contextlib.suppress(Exception):
                await self.conversions.remove_field(model_id, "spatial_pending")
        return failed

    async def _graph_findings(self, model_id: str, geometry: list[dict[str, Any]]) -> None:
        """What the graph shows of a converted model, for the report of its version: the instances that no GlobalId
        reaches, forward or backward, as warnings (IFC-DB F13 a and OB-10.1: a check warns of them and refuses
        nothing), and the products whose shape could not be built. A failure here is logged and leaves the report as
        the checks of the file made it."""
        try:
            unreached = await self._unreached(model_id)
            issues = [_unreached_issue(node) for node in unreached] + list(geometry)
            await self.conversions.set_fields(
                model_id,
                graph_report=pack_report(issues[:MAX_REPORTED]),
                graph_issue_count=len(issues),
                graph_error_count=sum(1 for issue in issues if issue.get("severity") == "error"),
                graph_ruleset=GRAPH_RULESET,
                graph_checked_at=now_iso(),
            )
            log.info("ifcgraph_findings", model_id=model_id, unreached=len(unreached), geometry=len(geometry))
        except Exception as exc:
            log.warning("ifcgraph_findings_failed", model_id=model_id, error=type(exc).__name__)

    async def model_of_version(
        self, *, user_id: str, project_id: str, document_id: str, version_index: int
    ) -> dict[str, Any] | None:
        """The converted model of a document version in a project the user is a member of, the latest when there are
        several; its ``id`` and ``file_name``, or None."""
        found = await self.conversions.for_member(
            user_id=user_id, project_id=project_id, document_id=document_id, version_index=version_index, done_only=True
        )
        return {"id": found["id"], "file_name": found.get("file_name")} if found else None

    async def unreached(self, model_id: str) -> list[dict[str, Any]]:
        """The instances of a converted model that no GlobalId reaches, forward or backward, as ``{"step",
        "ifc_class"}`` (IFC-DB F13 a)."""
        return await self._unreached(model_id)

    async def _unreached(self, model_id: str) -> list[dict[str, Any]]:
        """What no GlobalId reaches in a converted model but the app's guards of the STEP ids, which are loose by
        design (F70 d): IFC-DB answers what no GlobalId reaches as it is (its B-119), so the server leaves them
        out, finding them in the version's file rather than asking the library's nodes (SA-112). The file is read
        only when an IfcDocumentReference is among what is out of reach."""
        found = await unreachable(self.models, model_id)
        if not any(node.get("ifc_class") == "IfcDocumentReference" for node in found):
            return found
        conversion = await self.conversions.get(model_id) or {}
        key, file_name = str(conversion.get("storage_key") or ""), str(conversion.get("file_name") or "")
        if not key:
            return found
        guards = await asyncio.to_thread(self._guards_in, key, file_name)
        return [node for node in found if int(node["step"]) not in guards]

    def _guards_in(self, storage_key: str, file_name: str) -> set[int]:
        """The STEP ids of the app's guards in a version's file, read as text up to the upload limit; an ``.ifczip``
        is read from its one IFC file as it is unpacked."""
        path = self.storage.path(storage_key)
        limit = self.settings.max_upload_bytes
        with contextlib.ExitStack() as stack:
            if file_name.lower().endswith(".ifczip"):
                archive = stack.enter_context(zipfile.ZipFile(path))
                members = [m for m in archive.infolist() if not m.is_dir() and m.filename.lower().endswith(".ifc")]
                if len(members) != 1:
                    return set()
                stream: IO[bytes] = stack.enter_context(archive.open(members[0]))
            else:
                stream = stack.enter_context(path.open("rb"))
            return guard_steps(_lines(stream, limit))

    async def geometry(
        self, *, model_id: str, lod: str = "full", classes: tuple[str, ...] = (), storey: str | None = None
    ) -> tuple[Path, str] | None:
        """The ``.glb`` of a model for the filters, built from its geometry records the first time and kept in the
        storage under a key that names the model and a tag of the filters. Returns the file and the tag, or None
        when the model has no geometry records."""
        conversion = await self.conversions.get(model_id)
        records_key = str(conversion.get("geometry_key") or "") if conversion else ""
        if not records_key or not self.storage.exists(records_key):
            return None
        return await self.glb(model_id, records_key, lod=lod, classes=classes, storey=storey)

    async def glb(
        self,
        owner_id: str,
        records_key: str,
        *,
        lod: str,
        classes: tuple[str, ...],
        storey: str | None,
        names: Path | None = None,
    ) -> tuple[Path, str]:
        """The ``.glb`` of geometry records for the filters, kept beside them under ``owner_id``, the model's or the
        extract's, and its tag; ``names`` is the file of facts that has the products' names (tier 2)."""
        if lod not in LODS:
            raise ValueError(f"lod is one of {', '.join(LODS)}")
        chosen = ",".join(sorted(set(classes)))
        tag = "g" + hashlib.sha256(f"{lod}|{chosen}|{storey or ''}".encode()).hexdigest()[:7]
        key = make_key("geometry", owner_id, tag)
        if not self.storage.exists(key):
            known = await asyncio.to_thread(facts.names, names) if names is not None else None
            glb, summary = await asyncio.to_thread(
                build_glb,
                self.storage.path(records_key),
                lod=lod,
                classes=set(classes) or None,
                storey=storey,
                names=known,
            )
            await asyncio.to_thread(self.storage.write_bytes, key, glb)
            log.info("ifcgraph_geometry_built", model_id=owner_id, lod=lod, bytes=len(glb), **summary)
        return self.storage.path(key), tag

    # -- the working copy (ADR 0024) ------------------------------------------------------------------

    async def _copy_to_workcopy(self, model_id: str, header: dict[str, Any], records: Path) -> None:
        """Import the same records into the working copy, as the head model of its document, replacing the model
        of the version before. A failure here is logged and never fails the conversion: the archive is the truth."""
        workcopy = self.workcopy
        if workcopy is None:
            return
        try:
            conversion = await self.conversions.get(model_id)
            if conversion is None or not conversion.get("document_id"):
                return  # a BCF project document has no head to keep
            for old in await self.conversions.model_ids_of_document(str(conversion["document_id"])):
                if old != model_id:
                    await delete_model(workcopy, old)
            await delete_model(workcopy, model_id)
            counts = await import_records(workcopy, model_id, records)
            log.info(
                "ifcgraph_workcopy_updated",
                model_id=model_id,
                nodes=counts["nodes"],
                relationships=counts["relationships"],
            )
        except Exception as exc:
            log.warning("ifcgraph_workcopy_failed", model_id=model_id, error=logged(exc)[:300])
            await drop_partial(workcopy, model_id)  # the archive is untouched; the copy can be made again

    async def in_workcopy(self, model_id: str) -> bool:
        """Whether a version's model is in the working copy, so that a query can run there."""
        if self.workcopy is None:
            return False
        try:
            facts = await model_facts(self.workcopy, model_id)
        except Exception as exc:
            log.warning("ifcgraph_workcopy_unavailable", error=type(exc).__name__)
            return False
        return bool(facts and facts.get("whole"))

    async def tidy_workcopy(self) -> int:
        """Drop models the archive no longer has (a deleted project, a pruned model). Returns how many went."""
        if self.workcopy is None:
            return 0
        try:
            gone = 0
            for model in await models(self.workcopy):
                kept = await self.conversions.get(str(model["id"]))
                if kept is None:
                    await delete_model(self.workcopy, model["id"])
                    gone += 1
            return gone
        except Exception as exc:
            log.warning("ifcgraph_workcopy_unavailable", error=type(exc).__name__)
            return 0

    # -- checking an upload against the IFC schema ------------------------------------------------

    async def _queue_validation(self, version_id: str, storage_key: str, file_name: str) -> None:
        validation_id = new_id()
        if await self.validations.queue(
            validation_id=validation_id, version_id=version_id, storage_key=storage_key, file_name=file_name
        ):
            self._start_validation(validation_id, storage_key, file_name)

    async def check_again(
        self, version: VersionRecord, before: Callable[[str], Awaitable[None]] | None = None
    ) -> str | None:
        """Check a version anew, against the project's IDS documents too (F301 a), as a run or the version's delivery
        orders it; ``before`` is told the check's id before it starts. None when the version is gone."""
        validation_id = new_id()
        if not await self.validations.queue(
            validation_id=validation_id,
            version_id=version.version_id,
            storage_key=version.storage_key,
            file_name=version.file_name,
            with_ids=True,
        ):
            return None
        if before is not None:
            await before(validation_id)
        self._start_validation(validation_id, version.storage_key, version.file_name, with_ids=True)
        return validation_id

    async def tried_against_ids(self, project_id: str, checks: list[dict[str, Any]]) -> bool:
        """Whether a version's ``checks`` tried it against the IDS documents that reach the project as they are now;
        True when there are none, or when the server checks no files."""
        if not self.settings.ifcgraph_validate_uploads:
            return True
        now = [_ids_source(document) for document in await self._ids_documents(project_id)]
        made = next((check for check in checks if check.get("name") == "ids"), None)
        if not now:
            return True
        if made is None or made.get("state") == STATE_NOT_RUN:
            return False
        then = [{key: value for key, value in held.items() if key != "title"} for held in made.get("documents", [])]
        return sorted(map(str, then)) == sorted(map(str, now))

    def _start_validation(
        self, validation_id: str, storage_key: str, file_name: str, *, with_ids: bool = False
    ) -> None:
        task = asyncio.create_task(
            self._validate(validation_id, storage_key, file_name, with_ids=with_ids),
            name=f"ifcvalidation-{validation_id}",
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _set_validation(self, validation_id: str, state: str, **fields: Any) -> None:
        await self.validations.set_state(validation_id, state, **fields)

    async def _validate(self, validation_id: str, storage_key: str, file_name: str, *, with_ids: bool = False) -> None:
        """Check one upload; the issues may quote the file, so only their number is logged. A check that a person or an
        app asked for has ``with_ids``, and goes before those of the uploads (F349 a)."""
        async with self._lock if with_ids else self._lock.later():
            if not await self.validations.claim(validation_id):
                return
            try:
                project_id = await self._project_of(validation_id)
                fields = await self._run_checks(storage_key, file_name, project_id, with_ids=with_ids)
            except asyncio.CancelledError:
                if self._stopping:  # the next start takes it up at once
                    await self._set_validation(validation_id, STATE_QUEUED)
                raise
            except Exception as exc:
                log.warning("ifc_validation_failed", validation_id=validation_id, error=type(exc).__name__)
                await self._set_validation(validation_id, STATE_FAILED, **_failure(exc))
                return
            await self._set_validation(validation_id, STATE_DONE, **fields)
            log.info("ifc_validation_done", validation_id=validation_id, issues=fields["issue_count"])

    async def _project_of(self, validation_id: str) -> str | None:
        """The project of a check: through the version for an upload, straight from the project for a precheck."""
        return await self.validations.project_of(validation_id)

    async def _run_checks(
        self,
        storage_key: str,
        file_name: str,
        project_id: str | None,
        *,
        rooms: bool = True,
        with_ids: bool = False,
    ) -> dict[str, Any]:
        """The IFC schema, buildingSMART's rules and bSDD on one file, and its rooms; ``with_ids`` the project's IDS
        documents too, for a delivery, a precheck and an ordered check (F301 a). Without it the check ``ids`` says
        ``not_run`` where the project has any.

        The fields of an ``Validation`` node in state ``done``; an exception when the file could not be checked. The
        rooms (``_rooms``) are a section of their own, never issues; ``rooms`` False leaves them out, for a base that
        a trial checks only for its findings. The same content, checked the same way in the same project, is not
        checked again (F293 a): the approval of a trial takes the trial's result.
        """
        with tempfile.TemporaryDirectory(prefix="ifcvalidation-") as tmp:
            source = await asyncio.to_thread(self._prepare_input, storage_key, file_name, Path(tmp))
            if not file_name.lower().endswith(".ifcxml") and not await asyncio.to_thread(_begins_as_step, source):
                raise Refused("the file does not begin as an IFC file in STEP, with ISO-10303-21")
            documents = await self._ids_documents(project_id) if project_id else []
            fields = await self._ifc_checks(source, storage_key, project_id, rooms=rooms)
            if not documents:
                return fields
            if with_ids:
                return await self._and_ids(fields, source, documents)
        not_run = {"name": "ids", "state": STATE_NOT_RUN, "ruleset": _ids_ruleset(), "issue_count": 0}
        listed = [_ids_source(document) | {"title": document["title"]} for document in documents]
        return {**fields, "checks": json.dumps([*json.loads(fields["checks"]), {**not_run, "documents": listed}])}

    async def _and_ids(self, fields: dict[str, Any], source: Path, documents: list[dict[str, Any]]) -> dict[str, Any]:
        """The result of ``_ifc_checks`` with the IDS documents' added: the file against each of them, and what bSDD
        says of the URIs they name (OB-42)."""
        checks, issues = json.loads(fields["checks"]), unpack_report(fields["report"])
        total, errors, truncated = fields["issue_count"], fields["error_count"], fields["truncated"]
        dictionary = await self._bsdd(source, documents) if self.settings.bsdd_enabled else None
        if dictionary is not None:  # in place of what it said of the file alone
            old = next((check for check in checks if check["name"] == "bsdd"), None)
            if old is not None:
                checks.remove(old)
                total -= int(old["issue_count"])
                errors -= sum(issue["kind"] == "bsdd" and issue["severity"] == "error" for issue in issues)
                issues = [issue for issue in issues if issue["kind"] != "bsdd"]
        for other in (await self._ids(source, documents), dictionary):
            if other is None:
                continue
            checks.append(other["check"])
            issues += other["issues"]
            total += int(other["check"]["issue_count"])
            errors += int(other["error_count"])
            truncated = truncated or bool(other["truncated"])
        return {
            **fields,
            "checked_at": now_iso(),
            "issue_count": total,
            "error_count": errors,
            "truncated": truncated or len(issues) > MAX_REPORTED,
            "ruleset": "; ".join(check["ruleset"] for check in checks if check["state"] == STATE_DONE),
            "checks": json.dumps(checks),
            "report": pack_report(issues[:MAX_REPORTED]),
        }

    async def _ifc_checks(
        self, source: Path, storage_key: str, project_id: str | None, *, rooms: bool
    ) -> dict[str, Any]:
        """The checks of the file by itself, from the results the server keeps when it has them (F293 a)."""
        key = await self._check_key(project_id, source) if project_id and self.postgres is not None else None
        if key is not None and self.postgres is not None and project_id:
            kept = await check_results.find(self.postgres, project_id, key)
            if kept is not None:
                return kept
        beside = rooms and await asyncio.to_thread(_beside, source, 3) >= 3
        if beside:
            report, found = await _together(self._validation(source), self._rooms(source))
        else:
            report = await self._validation(source)
        gherkin = await self._gherkin(source)
        dictionary = await self._bsdd(source)
        if not beside:
            found = await self._rooms(source) if rooms else None
        checks: list[dict[str, Any]] = [
            {
                "name": "schema",
                "state": STATE_DONE,
                "ruleset": str(report["ruleset"]),
                "issue_count": int(report["issue_count"]),
            }
        ]
        issues = list(report["issues"])
        total = int(report["issue_count"])
        errors = int(report.get("error_count", total))
        truncated = bool(report["truncated"])
        for other in (gherkin, dictionary):
            if other is None:
                continue
            checks.append(other["check"])
            issues += other["issues"]
            total += int(other["check"]["issue_count"])
            errors += int(other["error_count"])
            truncated = truncated or bool(other["truncated"])
        if len(issues) > MAX_REPORTED:
            issues, truncated = issues[:MAX_REPORTED], True
        fields: dict[str, Any] = {
            "checked_at": now_iso(),
            "issue_count": total,
            "error_count": errors,
            "truncated": truncated,
            "ruleset": "; ".join(check["ruleset"] for check in checks if check["state"] == STATE_DONE),
            "checks": json.dumps(checks),
            "report": pack_report(issues),
        }
        if rooms and self.settings.rooms_enabled:  # None when they could not be found, so that none are kept
            fields["rooms"] = None if found is None else json.dumps(found, separators=(",", ":"))
        whole = all(check["state"] == STATE_DONE for check in checks) and (rooms or not self.settings.rooms_enabled)
        if (
            key is not None
            and self.postgres is not None
            and project_id
            and whole
            and fields.get("rooms", "") is not None
        ):
            seconds = check_results.ASKED_SECONDS if self.settings.bsdd_enabled else check_results.KEPT_SECONDS
            if storage_key.startswith("prechecks/"):  # a precheck and all it found are gone after a day (ADR 0021)
                seconds = min(seconds, PRECHECK_SECONDS)
            elif storage_key.startswith("runs/"):  # nor is what a run found kept longer than the run (ADR 0043)
                seconds = min(seconds, RUN_SECONDS)
            await check_results.keep(self.postgres, project_id, key, fields, seconds)
        return fields

    async def _validation(self, source: Path) -> dict[str, Any]:
        """The schema and its rules: the two shares side by side where there is room, or else in one process."""
        memory = ("--memory-mb", str(self.settings.ifcgraph_memory_mb))

        async def answer(*command: str) -> dict[str, Any]:
            return json.loads(
                await self._in_a_process([sys.executable, "-m", *command, *memory], "the validation", answers=(0, 1))
            )

        if await asyncio.to_thread(_beside, source, 2) >= 2:
            module = "dataregium.ifcgraph.halves"
            return joined(*await _together(*(answer(module, File(source), share) for share in SHARES)))
        return await answer("ifc_db.validation", File(source), "--report")

    async def _check_key(self, project_id: str, source: Path) -> str | None:
        """What the result of ``_ifc_checks`` on ``source`` depends on: its bytes, and what checks it. None when it
        cannot be read: the check that wants it says so, and nothing is kept."""

        def own_sum() -> str:
            with source.open("rb") as handle:
                return hashlib.file_digest(handle, "sha256").hexdigest()

        try:
            own = await asyncio.to_thread(own_sum)
        except OSError:
            return None
        env = self._gherkin_env()
        settings = self.settings
        return check_results.content_key(
            project_id,
            {
                "file": own,
                "versions": [__version__, *(_version_of(name) for name in ("ifc-db", "ifcopenshell"))],
                "gherkin": _ruleset_of(env) if env is not None else None,
                "bsdd": settings.bsdd_api_url if settings.bsdd_enabled else None,
                "rooms": settings.rooms_enabled,
            },
        )

    async def check_now(self, *, project_id: str, storage_key: str, file_name: str) -> dict[str, Any] | None:
        """Check a file before it becomes a version, for a project that refuses uploads with errors (ADR 0021).

        The fields of an ``Validation`` node with its ``state``, ``done`` or ``failed``; None for a file that is
        not IFC, or when checking is off. A check that cannot run refuses nothing: the file is as unknown as any
        other, and ``schedule`` records that with the version.
        """
        if not self.wants(file_name) or not self.settings.ifcgraph_validate_uploads:
            return None
        async with self._lock:
            try:
                return {"state": STATE_DONE, **await self._run_checks(storage_key, file_name, project_id)}
            except Exception as exc:
                log.warning("ifc_validation_failed", project_id=project_id, error=type(exc).__name__)
                return {"state": STATE_FAILED, **_failure(exc)}

    async def change_is_clear(self, before: Any, *, storage_key: str, file_name: str) -> bool:
        """Whether the quick check says that a stored file broke nothing in the version ``before`` it, a
        ``VersionRecord`` (F802 a). Only a plain yes counts: what it could not try is for the whole check."""
        if not self.settings.ifcgraph_validate_uploads or not (self.wants(file_name) and self.wants(before.file_name)):
            return False
        async with self._lock:
            try:
                await restore_record(self.git, self.storage, before)
                with tempfile.TemporaryDirectory(prefix="ifcquick-") as folder:
                    paths = []
                    for name, key, called in (
                        ("before", before.storage_key, before.file_name),
                        ("after", storage_key, file_name),
                    ):
                        (Path(folder) / name).mkdir()
                        paths.append(await asyncio.to_thread(self._prepare_input, key, called, Path(folder) / name))
                    said = await self._quick(*paths)
            except Exception as exc:
                log.warning("ifc_quick_check_failed", document_id=before.document_id, error=type(exc).__name__)
                return False
        return said["ok"] is True and not said["errors"]

    async def _record_validation(
        self, version_id: str, storage_key: str, file_name: str, checked: dict[str, Any]
    ) -> None:
        """A check made before the version existed (``check_now``) becomes the version's ``Validation`` node."""
        await self.validations.record(
            version_id=version_id, storage_key=storage_key, file_name=file_name, checked=checked
        )

    # -- a file checked without becoming a version (ADR 0021) -----------------------------------------

    async def schedule_precheck(
        self, *, precheck_id: str, project_id: str, storage_key: str, file_name: str, author: str
    ) -> None:
        """Queue the checks on a file a member sent to try; the record and the file live a day
        (``store/jobs/validations.py``, ``PRECHECK_SECONDS``)."""
        if not await self.validations.open_precheck(
            precheck_id=precheck_id, project_id=project_id, storage_key=storage_key, file_name=file_name, author=author
        ):
            raise ValueError("no such project")
        self._start_validation(precheck_id, storage_key, file_name, with_ids=True)

    async def keep_as_precheck(
        self, *, project_id: str, storage_key: str, file_name: str, author: str, checked: dict[str, Any]
    ) -> str:
        """A refused upload stays as a precheck, so that its report can be read; returns the precheck's id."""
        precheck_id = new_id()
        await self.validations.keep_precheck(
            precheck_id=precheck_id,
            project_id=project_id,
            storage_key=storage_key,
            file_name=file_name,
            author=author,
            checked=checked,
        )
        return precheck_id

    async def precheck(self, *, user_id: str, project_id: str, precheck_id: str) -> dict[str, Any] | None:
        """A precheck of a project the user is a member of, its issues unpacked; None when there is none."""
        node = await self.validations.precheck(user_id=user_id, project_id=project_id, precheck_id=precheck_id)
        if node is None:
            return None
        node["issues"] = unpack_report(node.pop("report", None))
        node["checks"] = json.loads(node["checks"]) if node.get("checks") else []
        node["rooms"] = json.loads(node["rooms"]) if node.get("rooms") else None
        return node

    # -- a change set tried on its base version (ADR 0021) --------------------------------------------

    async def schedule_proposal(
        self,
        *,
        project_id: str,
        topic_guid: str,
        snippet_key: str,
        author: str,
        base: dict[str, Any] | None = None,
        fields: dict[str, Any] | None = None,
        file_key: str | None = None,
        sha256: str | None = None,
    ) -> str:
        """Queue the trial of a topic's change set, or of a whole IFC file proposed on ``base`` (F204 a), with
        ``fields`` such as its provenance kept on the trial; an earlier trial of the topic goes, with its file.

        ``file_key`` is a whole file the server made from the topic's snippet (a STEP patch, F282 a): it becomes the
        trial's file at once, which the trial checks in place of the snippet and which goes with the trial.

        ``sha256`` is of the snippet as it was checked, before it took its place: a topic's snippet can be replaced
        in that place while its trial waits, by an upload that is no proposal and is checked as none, so the trial and
        the approval read only the bytes with that sum. It is required unless ``file_key`` gives the trial's own file."""
        if file_key is None and not sha256:
            raise ValueError("a proposed snippet is queued with the SHA-256 of what was checked")
        proposal_id = new_id()
        if base is None:
            base = await asyncio.to_thread(self._base_of, snippet_key)
        stored = None
        if file_key is not None:
            stored = make_key("proposals", proposal_id, "ifc")
            self.storage.replace(file_key, stored)
        try:
            made, gone = await self.proposals.create(
                proposal_id=proposal_id,
                project_id=project_id,
                topic_guid=topic_guid,
                snippet_key=stored or snippet_key,
                author=author,
                base_document_id=base.get("document_id"),
                base_version_index=base.get("version_index"),
                storage_key=stored,
                snippet_sha256=sha256 if file_key is None else None,
            )
        except BaseException:
            if stored is not None:
                self.storage.delete(stored)
            raise
        for key in gone:
            with contextlib.suppress(ValueError, OSError):
                self.storage.delete(key)
        if not made:
            if stored is not None:
                self.storage.delete(stored)
            raise ValueError("no such topic")
        if fields:
            await self._set_proposal(proposal_id, STATE_QUEUED, **fields)
        self._start_proposal(proposal_id)
        return proposal_id

    def _base_of(self, snippet_key: str) -> dict[str, Any]:
        """The base version a stored change set names, put on the proposal when it is queued, so that the Documents
        API lists the proposal against its document before the trial and when the trial failed; empty when the
        snippet cannot be read, which the trial then says."""
        try:
            with self.storage.open_read(snippet_key) as handle:
                base = json.loads(handle.read().decode("utf-8"))["base"]
            return {"document_id": str(base["document_id"]), "version_index": int(base["version_index"])}
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    def _start_proposal(self, proposal_id: str) -> None:
        task = asyncio.create_task(self._run_proposal(proposal_id), name=f"ifcproposal-{proposal_id}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _set_proposal(self, proposal_id: str, state: str, **fields: Any) -> None:
        await self.proposals.set_state(proposal_id, state, **fields)

    async def _run_proposal(self, proposal_id: str) -> None:
        """Try one change set; the findings may quote the file, so only their number is logged."""
        async with self._lock:
            row = await self.proposals.claim(proposal_id)
            if row is None:
                return
            try:
                own = str(row["snippet_key"]) == make_key("proposals", proposal_id, "ifc")  # a STEP patch's file
                if not own and not row.get("snippet_sha256"):
                    raise Refused(UNPINNED)
                if await asyncio.to_thread(self._is_file, str(row["snippet_key"])):
                    fields = await self._try_file_proposal(proposal_id, row)
                else:
                    fields = await self._try_proposal(
                        proposal_id,
                        str(row["project_id"]),
                        str(row["snippet_key"]),
                        author=str(row["author"] or ""),
                        sha256=row.get("snippet_sha256"),
                        topic=row.get("topic_guid"),
                        words=(row.get("topic_title"), row.get("topic_description")),
                    )
            except asyncio.CancelledError:
                if self._stopping:
                    await self._set_proposal(proposal_id, STATE_QUEUED)
                raise
            except Exception as exc:
                log.warning("ifc_proposal_failed", proposal_id=proposal_id, error=type(exc).__name__)
                await self._set_proposal(proposal_id, STATE_FAILED, **_failure(exc))
                return
            state = fields.pop("state")
            await self._set_proposal(proposal_id, state, **fields)
            log.info("ifc_proposal_done", proposal_id=proposal_id, state=state, issues=fields["issue_count"])

    async def _try_proposal(
        self,
        proposal_id: str,
        project_id: str,
        snippet_key: str,
        *,
        author: str = "",
        sha256: str | None = None,
        topic: str | None = None,
        words: tuple[str | None, str | None] = (None, None),
    ) -> dict[str, Any]:
        """Apply the operations and the changes to the base version's file, check the result, and keep what the base
        lacks.

        A change set with ``keep_theirs`` is tried on the latest version, where its proposer resolved the
        conflicts. ``author`` proposed it, and the owner histories the operations make name them. Where the project
        has a repository, the applied file is a commit on the proposal's branch (``propose``, ADR 0030).
        """
        with self.storage.open_read(snippet_key) as handle:
            data = handle.read()
        if sha256 and hashlib.sha256(data).hexdigest() != sha256:
            raise Refused(REPLACED)
        return await self._try_change_set(
            proposal_id,
            project_id,
            json.loads(data.decode("utf-8")),
            make_key("proposals", proposal_id, "ifc"),
            author=author,
            topic=topic,
            words=words,
        )

    async def _try_change_set(
        self,
        proposal_id: str,
        project_id: str,
        change_set: dict[str, Any],
        key: str,
        *,
        author: str,
        topic: str | None = None,
        words: tuple[str | None, str | None] = (None, None),
        branch: bool = True,
    ) -> dict[str, Any]:
        """The trial itself, with the applied file stored at ``key``; without ``branch`` nothing of it reaches the
        project's repository (a run that only tries, ADR 0043)."""
        # What the one who approves reads is of the very bytes that are applied, whatever the topic's text says.
        told = {"steps": await asyncio.to_thread(step_lines.told, change_set), "made_by": change_set.get("made_by")}
        base = dict(change_set["base"])
        if change_set.get("keep_theirs"):
            latest = await self.documents.head(project_id=project_id, document_id=str(base["document_id"]))
            if latest is not None:
                base["version_index"] = latest.version_index
        version = await self.documents.version_file(
            project_id=project_id, document_id=str(base["document_id"]), version_index=int(base["version_index"])
        )
        if version is None:
            raise RuntimeError("the base version is not in this project")
        if not self.wants(str(version["file_name"])):
            raise RuntimeError("the base version is not an IFC file")
        await self._restore(project_id, str(base["document_id"]), version)
        head = await self.documents.head(project_id=project_id, document_id=str(base["document_id"]))
        known = head.max_step_id if head is not None and head.max_step_id is not None else 0
        with tempfile.TemporaryDirectory(prefix="ifcproposal-") as tmp:
            workdir = Path(tmp)
            source = await asyncio.to_thread(
                self._prepare_input, str(version["storage_key"]), str(version["file_name"]), workdir
            )
            changes = workdir / "changes.json"
            changes.write_text(json.dumps(change_set), encoding="utf-8")
            out = workdir / "proposal.ifc"
            command = [
                sys.executable,
                "-m",
                "dataregium.ifcgraph.apply",
                File(source),
                File(changes),
                File(out),
                "--memory-mb",
                str(self.settings.ifcgraph_memory_mb),
                f"--proposer={author}",
                f"--max-step-id={known}",
                *await self._libraries(project_id, str(base["document_id"]), author, change_set, workdir),
            ]
            answer = await self._in_a_process(command, "applying the change set")
            summary = json.loads(answer.strip().splitlines()[-1])
            await asyncio.to_thread(self.storage.copy_in, out, key)

            async def told_and_kept() -> str | None:
                """The quick word and the proposal's branch, which nothing of the whole check waits for."""
                if not branch:
                    return None
                await self._say_quickly(proposal_id, source, out)
                document_id, index = str(base["document_id"]), int(base["version_index"])
                return await self._branch(
                    proposal_id, project_id, document_id, index, version, head, key, author, topic, words
                )

            made = summary.get("ops")
            touching = changes
            if made is not None:  # what the operations touched is in a team's part as a change's instance is
                touching = workdir / "touching.json"
                named = [
                    {"guid": guid}
                    for guid in [
                        *made["objects"],
                        *made["reached"],
                        *made["removed"],
                        *(one["old"] for one in made["renamed"]),
                    ]
                ]
                touching.write_text(json.dumps({"changes": [*change_set["changes"], *named]}), encoding="utf-8")

            async def checks() -> tuple[Any, ...]:
                parts = await self._parts_touched(project_id, source, out, touching)
                return *parts, *await self._new_findings(project_id, version, source, key)

            commit, (teams, teams_error, checked, new) = await self._one_or_both(source, told_and_kept(), checks())
        problems = [_problem_issue(problem) for problem in summary["problems"]]
        if made is not None and made["failed"] is not None:
            problems.insert(0, _op_issue(made["failed"]))
        fields: dict[str, Any] = {
            **_judged(checked, problems + new, teams, teams_error),
            "storage_key": key,
            "file_name": "proposal.ifc",
            "base_document_id": str(base["document_id"]),
            "base_version_index": int(base["version_index"]),
            "change_count": int(summary["count"]) + (int(made["count"]) if made is not None else 0),
            "applied": int(summary["applied"]) + (int(made["applied"]) if made is not None else 0),
            "commit": commit,
            "told": json.dumps(told, separators=(",", ":"), ensure_ascii=False),
        }
        if made is not None:  # what the client maps its refs and its preview by, and what the approval shows
            fields["created"] = json.dumps(made["created"], separators=(",", ":"))
            fields["notes"] = json.dumps(made["notes"], separators=(",", ":"))
            if made["renamed"]:
                fields["renamed"] = json.dumps(made["renamed"][:MAX_OPS_OBJECTS], separators=(",", ":"))
                fields["renamed_count"] = len(made["renamed"])
            fields["ops_objects"] = json.dumps(made["objects"][:MAX_OPS_OBJECTS], separators=(",", ":"))
            if not branch:  # what a run that only tries answers with, since nobody else can look
                fields["ops_removed"] = json.dumps(made["removed"][:MAX_OPS_OBJECTS], separators=(",", ":"))
        return fields

    async def try_ops(
        self, *, project_id: str, document_id: str, version_index: int, change_set: dict[str, Any], author: str
    ) -> dict[str, Any]:
        """What a change set's operations do to a version of a document of the project, without a topic, a file or a
        branch kept (``/model-ops/1.0``'s ``try``, ADR 0036): the apply worker's answer for them (``count``,
        ``applied``, ``created`` by ref, ``objects``, ``removed``, ``notes``, ``failed``) and the changes' problems.
        The findings of the checks come with the proposal's trial. Raises when the version is not an IFC model of the
        project or the worker fails."""
        async with self._lock:
            version = await self.documents.version_file(
                project_id=project_id, document_id=document_id, version_index=version_index
            )
            if version is None or not self.wants(str(version["file_name"])):
                raise RuntimeError("the base version is no IFC model of this project")
            await self._restore(project_id, document_id, version)
            head = await self.documents.head(project_id=project_id, document_id=document_id)
            known = head.max_step_id if head is not None and head.max_step_id is not None else 0
            with tempfile.TemporaryDirectory(prefix="ifctrial-") as tmp:
                workdir = Path(tmp)
                source = await asyncio.to_thread(
                    self._prepare_input, str(version["storage_key"]), str(version["file_name"]), workdir
                )
                changes = workdir / "changes.json"
                changes.write_text(json.dumps(change_set), encoding="utf-8")
                command = [
                    sys.executable,
                    "-m",
                    "dataregium.ifcgraph.apply",
                    File(source),
                    File(changes),
                    File(workdir / "trial.ifc"),
                    "--memory-mb",
                    str(self.settings.ifcgraph_memory_mb),
                    f"--proposer={author}",
                    f"--max-step-id={known}",
                    *await self._libraries(project_id, document_id, author, change_set, workdir),
                ]
                answer = await self._in_a_process(command, "trying the change set")
        summary = json.loads(answer.strip().splitlines()[-1])
        made = summary.get("ops") or {}
        return {
            "count": int(made.get("count") or 0),
            "applied": int(made.get("applied") or 0),
            "created": made.get("created") or {},
            "objects": (made.get("objects") or [])[:MAX_OPS_OBJECTS],
            "removed": (made.get("removed") or [])[:MAX_OPS_OBJECTS],
            "notes": made.get("notes") or [],
            "failed": made.get("failed"),
            "problems": summary.get("problems") or [],
        }

    def _is_file(self, snippet_key: str) -> bool:
        """Whether a stored snippet is an IFC file in STEP rather than a change set."""
        with self.storage.open_read(snippet_key) as handle:
            return handle.read(64).lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"ISO-10303-21;")

    async def _try_file_proposal(self, proposal_id: str, row: dict[str, Any]) -> dict[str, Any]:
        """Check a whole IFC file proposed on its base version (F204 a, F124 a), as a change set's applied file is
        checked: the safety net of the STEP ids against the base, the findings the base lacks, the teams whose parts
        what differs from the base touches, and the proposal's branch. Nothing is applied."""
        project_id, author = str(row["project_id"]), str(row["author"] or "")
        document_id, version_index = str(row.get("base_document_id") or ""), row.get("base_version_index")
        if not document_id or version_index is None:
            raise RuntimeError("the proposal names no base version")
        version = await self.documents.version_file(
            project_id=project_id, document_id=document_id, version_index=int(version_index)
        )
        if version is None:
            raise RuntimeError("the base version is not in this project")
        if not self.wants(str(version["file_name"])):
            raise RuntimeError("the base version is not an IFC file")
        await self._restore(project_id, document_id, version)
        head = await self.documents.head(project_id=project_id, document_id=document_id)
        known = head.max_step_id if head is not None else None
        key = make_key("proposals", proposal_id, "ifc")
        if str(row["snippet_key"]) != key:  # a STEP patch's file is the trial's already (F282 a)
            await asyncio.to_thread(self.storage.copy_in, self.storage.path(str(row["snippet_key"])), key)
            pinned = row.get("snippet_sha256")
            if pinned and await asyncio.to_thread(self.storage.sha256, key) != pinned:
                await asyncio.to_thread(self.storage.delete, key)
                raise Refused(REPLACED)
        await asyncio.to_thread(
            protect_stored, self.storage, key, str(version["storage_key"]), str(version["file_name"]), known
        )
        with tempfile.TemporaryDirectory(prefix="ifcproposal-") as tmp:
            workdir = Path(tmp)
            source = await asyncio.to_thread(
                self._prepare_input, str(version["storage_key"]), str(version["file_name"]), workdir
            )

            async def checks() -> tuple[Any, ...]:
                touched = await self._differing(source, self.storage.path(key))
                listed = workdir / "touching.json"
                listed.write_text(json.dumps({"changes": [{"guid": guid} for guid in touched]}), encoding="utf-8")
                parts = await self._parts_touched(project_id, source, self.storage.path(key), listed)
                return touched, *parts, *await self._new_findings(project_id, version, source, key)

            _said, (touched, teams, teams_error, checked, new) = await self._one_or_both(
                source, self._say_quickly(proposal_id, source, self.storage.path(key)), checks()
            )
            commit = await self._branch(
                proposal_id,
                project_id,
                document_id,
                int(version_index),
                version,
                head,
                key,
                author,
                row.get("topic_guid"),
                (row.get("topic_title"), row.get("topic_description")),
            )
        return {
            **_judged(checked, new, teams, teams_error),
            "storage_key": key,
            "file_name": "proposal.ifc",
            "base_document_id": document_id,
            "base_version_index": int(version_index),
            "kind": KIND_FILE,
            "commit": commit,
            "ops_objects": json.dumps(touched[:MAX_OPS_OBJECTS], separators=(",", ":")),
        }

    @staticmethod
    async def _one_or_both(source: Path, first: Coroutine[Any, Any, Any], then: Coroutine[Any, Any, Any]) -> list[Any]:
        """Both at once where the computer has room for the workers of both, or else the one after the other."""
        if await asyncio.to_thread(_beside, source, 4) >= 4:
            return await _together(first, then)
        try:
            done = await first
        except BaseException:
            then.close()
            raise
        return [done, await then]

    async def _say_quickly(self, proposal_id: str, base: Path, changed: Path) -> None:
        """What the change itself did, by the quick worker (F802 a), kept with the running trial for those who wait
        for the whole check. It clears nothing, and one that cannot run is only left out."""
        try:
            said = await self._quick(base, changed)
        except Exception as exc:
            log.warning("ifc_quick_check_failed", proposal_id=proposal_id, error=type(exc).__name__)
            return
        await self._set_proposal(proposal_id, STATE_RUNNING, quick=json.dumps(said, separators=(",", ":")))

    async def _quick(self, base: Path, changed: Path) -> dict[str, Any]:
        """What the quick worker says of ``changed`` as a change of ``base``."""
        command = [
            sys.executable,
            "-m",
            "dataregium.ifcgraph.quick",
            File(base),
            File(changed),
            "--memory-mb",
            str(self.settings.ifcgraph_memory_mb),
        ]
        return json.loads((await self._in_a_process(command, "the quick check")).strip().splitlines()[-1])

    async def _differing(self, base: Path, changed: Path) -> list[str]:
        """The GlobalIds of what was added, removed or changed between two files, by the diff worker; the caller
        holds the queue's lock."""
        command = [
            sys.executable,
            "-m",
            "dataregium.ifcgraph.diff",
            File(base),
            File(changed),
            "--memory-mb",
            str(self.settings.ifcgraph_memory_mb),
        ]
        report = json.loads((await self._in_a_process(command, "the comparison")).strip().splitlines()[-1])
        found: list[str] = []
        for name in ("added", "changed", "removed"):
            found += [str(element["guid"]) for element in report.get(name) or [] if element.get("guid")]
        return list(dict.fromkeys(found))

    async def _branch(
        self,
        proposal_id: str,
        project_id: str,
        document_id: str,
        version_index: int,
        version: dict[str, Any],
        head: Any,
        key: str,
        author: str,
        topic: str | None = None,
        words: tuple[str | None, str | None] = (None, None),
    ) -> str | None:
        """The trial's file as a commit on the proposal's branch, on the base version's commit (ADR 0030, fas 5.4);
        None without one. A failure is logged and stops nothing: the approval makes the commit then."""
        if self.git is None or head is None:
            return None
        try:
            user = await user_store(self.store, self.postgres).get_by_username(author) if author else None
            return await propose(
                self.git,
                project_id=project_id,
                proposal_id=proposal_id,
                path=self.storage.path(key),
                document_id=document_id,
                file_name=str(version["file_name"]),
                title=str(head.title),
                base=version_index,
                base_commit=version.get("commit"),
                author=author,
                author_id=user.id if user else None,
                created=now_iso(),
                topic=str(topic) if topic else None,
                heading=words[0],
                description=words[1],
            )
        except (GitError, OSError, ValueError) as exc:
            log.warning("ifc_proposal_branch_failed", proposal_id=proposal_id, error=str(exc)[:200])
            return None

    async def _new_findings(
        self, project_id: str, version: dict[str, Any], source: Path, key: str
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """The checks of the file at ``key`` and the findings among them that ``version``, prepared at ``source``,
        lacks. A version checked before bSDD was asked, or while it was out of reach, is asked about now, so that a
        trial keeps only the findings the change set brings (OB-42)."""
        base_bsdd = None
        if version["report"] is not None and not _made(version["checks"], "bsdd"):
            base_bsdd = await self._bsdd(source)
        checked = await self._run_checks(key, "proposal.ifc", project_id)
        if version["report"] is None:
            checked_base = await self._run_checks(
                str(version["storage_key"]), str(version["file_name"]), project_id, rooms=False
            )
            base_issues = unpack_report(checked_base["report"])
        else:
            base_issues = unpack_report(version["report"]) + (base_bsdd["issues"] if base_bsdd else [])
        known = {_issue_key(issue) for issue in base_issues}
        new = [issue for issue in unpack_report(checked["report"]) if _issue_key(issue) not in known]
        return checked, new

    async def merged_trial(
        self, *, proposal_id: str, project_id: str, latest: Any, key: str, touching: list[dict[str, Any]]
    ) -> str:
        """The trial of a change set merged with the versions since its base (ADR 0030, fas 5.4): the merged file at
        ``key`` checked against the findings of ``latest``, the document's latest version, and the teams of what it
        changes from there. The proposal takes the result and the version it was merged with; the new state is
        returned. The request waits for it."""
        async with self._lock:
            await self._set_proposal(proposal_id, STATE_RUNNING)
            try:
                version = await self.documents.version_file(
                    project_id=project_id, document_id=str(latest.document_id), version_index=int(latest.version_index)
                )
                if version is None:
                    raise RuntimeError("the latest version is not in this project")
                await self._restore(project_id, str(latest.document_id), version)
                with tempfile.TemporaryDirectory(prefix="ifcproposal-") as tmp:
                    workdir = Path(tmp)
                    source = await asyncio.to_thread(
                        self._prepare_input, str(version["storage_key"]), str(version["file_name"]), workdir
                    )
                    listed = workdir / "touching.json"
                    listed.write_text(json.dumps({"changes": touching}), encoding="utf-8")
                    teams, teams_error = await self._parts_touched(project_id, source, self.storage.path(key), listed)
                    checked, new = await self._new_findings(project_id, version, source, key)
            except Exception as exc:
                log.warning("ifc_proposal_failed", proposal_id=proposal_id, error=type(exc).__name__)
                await self._set_proposal(proposal_id, STATE_FAILED, **_failure(exc))
                return STATE_FAILED
            fields = {
                **_judged(checked, new, teams, teams_error),
                "merged_with_version_index": int(latest.version_index),
            }
            state = str(fields.pop("state"))
            await self._set_proposal(proposal_id, state, **fields)
            return state

    async def _libraries(
        self, project_id: str, document_id: str, author: str, change_set: dict[str, Any], workdir: Path
    ) -> list[str]:
        """The apply worker's arguments for the type libraries the operations name (ADR 0038): each one the proposer
        reaches from the container, now, at the latest version they see, copied in under a name the server gives,
        with the address and the version written as the origin of the types taken from it. One the proposer does
        not reach is left out, and the operation naming it fails in the core's words."""
        names = type_libraries.named(change_set.get("ops"))
        if not names or self.postgres is None or not author:
            return []
        user = await user_store(self.store, self.postgres).get_by_username(author)
        if user is None:
            return []
        try:
            found = await type_libraries.reach(self.postgres, user.id, project_id, document_id, names)
        except type_libraries.LibraryRefused:
            return []
        base = f"{self.settings.public_url.rstrip('/')}/documents/1.0/projects/{project_id}"
        listed: dict[str, dict[str, Any]] = {}
        arguments: list[str] = []
        for index, (name, row) in enumerate(found.items()):
            version = await self._library_file(project_id, row)
            if version is None:
                continue
            folder = workdir / f"library-{index + 1}"
            folder.mkdir()
            path = await asyncio.to_thread(
                self._prepare_input, str(version["storage_key"]), str(version["file_name"]), folder
            )
            listed[name] = {
                "file": len(arguments) // 2,
                "uri": type_libraries.address(base, row),
                "name": str(row["name"]),
                "version": str(row["version_index"]),
                "date": str(row["updated_at"])[:10],
            }
            arguments += ["--library-file", File(path)]
        if not listed:
            return []
        libraries = workdir / "libraries.json"
        libraries.write_text(json.dumps(listed), encoding="utf-8")
        return ["--libraries", File(libraries), *arguments]

    async def _library_file(self, project_id: str, row: dict[str, Any]) -> dict[str, Any] | None:
        """The file of a reached library's version (``type_libraries.REACHED``'s row): a container's version of the
        project, read back out of git when the round took it, or an uploaded library's file as it was kept."""
        if not row["document_id"]:
            return {"storage_key": row["storage_key"], "file_name": row["file_name"]}
        version = await self.documents.version_file(
            project_id=project_id, document_id=str(row["document_id"]), version_index=int(row["version_index"])
        )
        if version is not None:
            await self._restore(project_id, str(row["document_id"]), version)
        return version

    async def library_types(self, project_id: str, row: dict[str, Any]) -> list[dict[str, Any]]:
        """The types of a reached library's version (ADR 0038), read by a worker; the caller checked that the
        member reaches it. Raises when the version is no IFC file or the worker fails."""
        version = await self._library_file(project_id, row)
        if version is None or not self.wants(str(version["file_name"])):
            raise RuntimeError("the library's version is no IFC file")
        with tempfile.TemporaryDirectory(prefix="ifclibrary-") as tmp:
            source = await asyncio.to_thread(
                self._prepare_input, str(version["storage_key"]), str(version["file_name"]), Path(tmp)
            )
            command = [
                sys.executable,
                "-m",
                "dataregium.ifcgraph.library_types",
                File(source),
                "--memory-mb",
                str(self.settings.ifcgraph_memory_mb),
            ]
            answer = await self._in_a_process(command, "reading the library's types")
        return type_libraries.types_of(json.loads(answer.strip().splitlines()[-1]).get("types"))

    async def type_preview(self, project_id: str, row: dict[str, Any], guid: str) -> bytes | None:
        """A type's shape in a reached library's version as binary glTF (Dataspatium's F521 a), drawn by a worker;
        None for a type without a shape. The caller checked that the member reaches the library and that ``guid`` is
        one of its types. Raises when the version is no IFC file or the worker fails."""
        version = await self._library_file(project_id, row)
        if version is None or not self.wants(str(version["file_name"])):
            raise RuntimeError("the library's version is no IFC file")
        with tempfile.TemporaryDirectory(prefix="ifcpreview-") as tmp:
            source = await asyncio.to_thread(
                self._prepare_input, str(version["storage_key"]), str(version["file_name"]), Path(tmp)
            )
            out = Path(tmp) / "preview.glb"
            command = [
                sys.executable,
                "-m",
                "dataregium.ifcgraph.type_preview",
                File(source),
                "--guid",
                guid,
                "--out",
                File(out),
                "--memory-mb",
                str(self.settings.ifcgraph_memory_mb),
            ]
            answer = json.loads((await self._in_a_process(command, "drawing a type")).strip().splitlines()[-1])
            return await asyncio.to_thread(out.read_bytes) if answer.get("shape") else None

    async def _restore(self, project_id: str, document_id: str, version: dict[str, Any]) -> None:
        """A version's file (``version_file``'s answer), read back out of git when the round took it (F94 c)."""
        await restore(
            self.git,
            self.storage,
            storage_key=str(version["storage_key"]),
            project_id=project_id,
            document_id=document_id,
            file_name=str(version["file_name"]),
            commit=version.get("commit"),
        )

    async def _parts_touched(
        self, project_id: str, base: Path, changed: Path, changes: Path
    ) -> tuple[list[dict[str, Any]], str | None]:
        """The teams whose part of the model the change set touches (F11 b, F19 a), and why that is unknown when it
        is: then a ``manager`` approves."""
        parts = [part for part in await team_store(self.store, self.postgres).parts(project_id) if part["storage_key"]]
        if not parts:
            return [], None
        command = [
            sys.executable,
            "-m",
            "dataregium.ifcgraph.parts",
            "--memory-mb",
            str(self.settings.ifcgraph_memory_mb),
        ]
        command += ["--", File(base), File(changed), File(changes)]
        command += [File(self.storage.path(str(part["storage_key"]))) for part in parts]
        try:
            answer = json.loads(
                (await self._in_a_process(command, "finding the teams' parts")).strip().splitlines()[-1]
            )
        except Exception as exc:
            log.warning("ifc_proposal_parts_failed", error=type(exc).__name__)
            return [], f"the teams' parts could not be found: {type(exc).__name__}"
        touched = [
            {"team_id": parts[index]["team_id"], "name": parts[index]["name"]} for index in sorted(set(answer["teams"]))
        ]
        unread = [str(parts[int(error["ids"])]["name"]) for error in answer.get("errors") or []]
        return touched, (f"the IDS of these teams could not be read: {', '.join(unread)}" if unread else None)

    async def approve(
        self,
        *,
        proposal_id: str,
        approved_by: str,
        version_index: int,
        renumbered: dict[str, int] | None = None,
        renumbered_count: int | None = None,
    ) -> None:
        """The trial became a version (ADR 0021): who approved it and which version it is, and the ids of the
        proposal's file that the merge moved, by their id in it (ADR 0030)."""
        fields: dict[str, Any] = {"approved_by": approved_by, "version_index": version_index}
        if renumbered:
            fields["renumbered"] = json.dumps(renumbered, separators=(",", ":"))
        if renumbered_count:
            fields["renumbered_count"] = renumbered_count
        await self._set_proposal(proposal_id, STATE_APPROVED, **fields)

    async def reject(self, *, proposal_id: str, rejected_by: str, reason: str, comment: str | None) -> None:
        """Someone who approves the change set said no, and why (F304 c); one approved meanwhile stays approved."""
        said = {"comment": comment} if comment else {}
        await self._set_proposal(proposal_id, STATE_REJECTED, rejected_by=rejected_by, reason=reason, **said)

    async def values_in(
        self, *, user_id: str, document_id: str, version_index: int, changes: list[dict[str, Any]]
    ) -> list[dict[str, Any]] | None:
        """What each change's attribute holds in a stored version of a document of one of the user's projects, read
        by the apply worker; each entry ``{"value"}`` or ``{"error"}``. None when the user has no such version."""
        record = await self.documents.version(user_id=user_id, document_id=document_id, version_index=version_index)
        if record is None or not changes:
            return None
        await restore_record(self.git, self.storage, record)
        return await self.values_of(record.storage_key, record.file_name, changes)

    async def values_of(self, storage_key: str, file_name: str, changes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """What each change's attribute holds in a stored file, read by the apply worker, as ``values_in`` reads a
        version's; for a file that is not a version yet, such as an upload being merged (ADR 0030)."""
        async with self._saving:
            with tempfile.TemporaryDirectory(prefix="ifcvalues-") as tmp:
                workdir = Path(tmp)
                source = await asyncio.to_thread(self._prepare_input, storage_key, file_name, workdir)
                listed = workdir / "changes.json"
                listed.write_text(json.dumps({"changes": changes}), encoding="utf-8")
                command = [
                    sys.executable,
                    "-m",
                    "dataregium.ifcgraph.apply",
                    File(source),
                    File(listed),
                    "--read",
                    "--memory-mb",
                    str(self.settings.ifcgraph_memory_mb),
                ]
                answer = await self._in_a_process(command, "reading the values")
        return list(json.loads(answer.strip().splitlines()[-1])["values"])

    async def selection(
        self, applied: Path, changes: list[dict[str, Any]]
    ) -> tuple[list[str], list[float], float | None]:
        """The objects ``changes`` touched in a stored file, the middle of them and how far they spread (``selection.py``)."""
        async with self._saving:
            with tempfile.TemporaryDirectory(prefix="ifcselection-") as tmp:
                listed = Path(tmp) / "changes.json"
                listed.write_text(json.dumps(changes), encoding="utf-8")
                command = [
                    sys.executable,
                    "-m",
                    "dataregium.ifcgraph.selection",
                    File(applied),
                    File(listed),
                    "--memory-mb",
                    str(self.settings.ifcgraph_memory_mb),
                ]
                answer = json.loads((await self._in_a_process(command, "the selection")).strip().splitlines()[-1])
        return answer["guids"], answer["centre"], answer["extent"]

    async def ties(self, merged: Path, latest: Path, ours: Path) -> list[dict[str, Any]]:
        """The rules over several instances that a merged file breaks and neither side did (F288 a, SA-284), by the
        ties worker, as the 412's conflicts. It does not stand in the queue of the heavy work: it takes a second where
        the check of the version before may take minutes, and the one who saves waits for it."""
        command = [
            sys.executable,
            "-m",
            "dataregium.ifcgraph.ties",
            File(merged),
            File(latest),
            File(ours),
            "--memory-mb",
            str(self.settings.ifcgraph_memory_mb),
        ]
        async with self._saving:
            answer = await self._in_a_process(command, "checking the merge's ties")
        return list(json.loads(answer.strip().splitlines()[-1])["ties"])

    async def ifcmcp(
        self,
        tool: str,
        arguments: dict[str, Any],
        *,
        path: Path | None,
        write: bool = False,
        known: int | None = None,
        proposer: str = "",
        budget: int = 200_000,
        copy: bool = False,
    ) -> dict[str, Any]:
        """One of IfcMCP's tools on the file at ``path`` (``mcp_worker``): a reading one on a version's file or a
        working copy, an editing one on a working copy with ``write``, which the worker writes back; ``path`` is the
        server's own, never a client's. A working copy (``copy``) of a large model is held by a worker between the
        calls (``residents``, F210 c). The answer is ``{"result"}``, perhaps with ``truncated``, or ``{"error"}``,
        whose text may quote the model and is data."""
        if copy and path is not None and (self.residents.holds(path) or self.residents.wants(path)):
            request = {
                "tool": tool,
                "arguments": arguments,
                "write": write,
                "max_step_id": int(known or 0),
                "proposer": proposer,
                "budget": int(budget),
            }
            held = await self.residents.call(path, request, self._ifcmcp)
            if held is not None:
                return held
        async with self._ifcmcp.turn():
            with tempfile.TemporaryDirectory(prefix="ifcmcp-") as tmp:
                listed = Path(tmp) / "arguments.json"
                listed.write_text(json.dumps(arguments), encoding="utf-8")
                written = Path(tmp) / "written.ifc"  # the edited file, in the job's folder, which is moved in
                command = [
                    sys.executable,
                    "-m",
                    "dataregium.ifcgraph.mcp_worker",
                    File(path if path is not None else listed),
                    tool,
                    File(listed),
                    "--memory-mb",
                    str(self.settings.ifcgraph_memory_mb),
                    "--max-step-id",
                    str(int(known or 0)),
                    f"--proposer={proposer}",
                    f"--budget={int(budget)}",
                    *(["--write", "--written", File(written)] if write else []),
                    *(["--no-model"] if path is None else []),
                ]
                answer = await self._in_a_process(
                    command, f"the tool {tool}", seconds=None if write else self._reading_seconds
                )
                if write and path is not None and written.is_file():
                    await asyncio.to_thread(replace_with, written, path)
        return dict(json.loads(answer.strip().splitlines()[-1]))

    @property
    def _reading_seconds(self) -> int:
        return min(MCP_READING_SECONDS, self.settings.ifcgraph_timeout_seconds)

    async def shared_check(self, path: Path, *, limit: int, ids: Path | None, express_rules: bool) -> dict[str, Any]:
        """A file against an IDS, or without one against its IFC schema (``shared_checks.py``): both paths are the
        server's own. ``{"refused"}`` says why an IDS could not be tried; one such check or tool runs at a time."""
        memory = str(self.settings.ifcgraph_memory_mb)
        command = [sys.executable, "-m", "dataregium.ifcgraph.shared_checks", File(path)]
        command += [f"--limit={int(limit)}", "--memory-mb", memory]
        command += ["--ids", File(ids)] if ids is not None else []
        command += ["--express-rules"] if express_rules else []
        async with self._ifcmcp.turn():
            answer = await self._in_a_process(command, "the check", seconds=self._reading_seconds)
        return dict(json.loads(answer))

    async def diff(
        self,
        *,
        a: tuple[str, str] | Path | None,
        b: tuple[str, str] | Path,
        by_guid: bool = False,
        whole: bool = False,
    ) -> dict[str, Any]:
        """The difference between two IFC files, element by element (``diff.py``), computed now; without ``a`` every
        element of ``b`` is added, and ``whole`` cuts no list.

        Each side is a storage key and a file name, or a file read out of a repository; ``by_guid`` compares by
        GlobalId alone, as for two documents, whose STEP ids do not belong together. The worker runs behind the
        conversion queue's lock, as the checks do. ``histories.py`` keeps each version's with the one before it, whole,
        which nobody waits for.
        """
        async with self._lock.later() if whole else self._lock:
            with tempfile.TemporaryDirectory(prefix="ifcdiff-") as tmp:
                workdir = Path(tmp)
                (workdir / "a").mkdir()
                (workdir / "b").mkdir()
                source_a: str | Path = (
                    "-"
                    if a is None
                    else a
                    if isinstance(a, Path)
                    else await asyncio.to_thread(self._prepare_input, a[0], a[1], workdir / "a")
                )
                source_b = (
                    b
                    if isinstance(b, Path)
                    else await asyncio.to_thread(self._prepare_input, b[0], b[1], workdir / "b")
                )
                command = [
                    sys.executable,
                    "-m",
                    "dataregium.ifcgraph.diff",
                    "-" if a is None else File(source_a),
                    File(source_b),
                    "--memory-mb",
                    str(self.settings.ifcgraph_memory_mb),
                    *(["--max-entries", str(10**9)] if whole else []),
                    *(["--by-guid"] if by_guid else []),
                ]
                answer = await self._in_a_process(command, "the comparison")
            return dict(json.loads(answer.strip().splitlines()[-1]))

    async def stale(self, *, before: tuple[str, str], merged: tuple[str, str]) -> dict[str, Any]:
        """The quantities and room boundaries of a merged file that do not follow its forms (``stale.py``), each side a
        storage key and a file name. It waits behind the checks, with less memory and time than they have: 100 MB took
        half a minute and 1.6 GB."""
        async with self._lock.later():
            with tempfile.TemporaryDirectory(prefix="ifcstale-") as folder:
                paths = []
                for name, (key, called) in (("before", before), ("merged", merged)):
                    (Path(folder) / name).mkdir()
                    paths.append(await asyncio.to_thread(self._prepare_input, key, called, Path(folder) / name))
                command = [
                    sys.executable,
                    "-m",
                    "dataregium.ifcgraph.stale",
                    *(File(path) for path in paths),
                    "--memory-mb",
                    str(min(STALE_MEMORY_MB, self.settings.ifcgraph_memory_mb)),
                ]
                seconds = min(STALE_SECONDS, self.settings.ifcgraph_timeout_seconds)
                answer = await self._in_a_process(command, "what the merge left behind", seconds=seconds)
        return dict(json.loads(answer.strip().splitlines()[-1]))

    async def proposal(self, *, user_id: str, project_id: str, topic_guid: str) -> dict[str, Any] | None:
        """The trial of a topic's change set, for a member of the project, its issues unpacked; None without one."""
        node = await self.proposals.of_topic(user_id=user_id, project_id=project_id, topic_guid=topic_guid)
        return None if node is None else unpacked(node)

    def _gherkin_env(self) -> Path | None:
        """The environment ifc-gherkin-rules run in, if one is configured and installed (ADR 0012)."""
        configured = self.settings.ifcgraph_gherkin_env
        if not configured:
            return None
        env = Path(configured)
        return env if (env / MANIFEST).is_file() else None

    async def _gherkin(self, source: Path) -> dict[str, Any] | None:
        """buildingSMART's ifc-gherkin-rules on the file. If they cannot be run, the schema's check stands alone."""
        env = self._gherkin_env()
        if env is None:
            return None
        timeout = self.settings.ifcgraph_timeout_seconds
        command = [
            sys.executable,
            "-m",
            "dataregium.ifcgraph.rules",
            File(source),
            "--env",
            Tree(env),
            "--memory-mb",
            str(self.settings.ifcgraph_memory_mb),
            "--timeout-seconds",
            str(max(timeout - 30, timeout // 2)),  # the rules' own limit comes first, so behave is stopped too
            "--parts",
            str(at_once(source)),
        ]
        try:
            report = json.loads(await self._in_a_process(command, "the gherkin rules", answers=(0, 1)))
        except Exception as exc:
            log.warning("ifc_gherkin_failed", error=type(exc).__name__)
            return {
                "check": {"name": "gherkin", "state": STATE_FAILED, "ruleset": _ruleset_of(env), "issue_count": 0},
                "issues": [],
                "error_count": 0,
                "truncated": False,
            }
        await self._elements(source, report["issues"])
        return {
            "check": {
                "name": "gherkin",
                "state": STATE_DONE,
                "ruleset": str(report["ruleset"]),
                "issue_count": int(report["issue_count"]),
                "error_count": int(report["error_count"]),
                "rules_not_run": report["rules_not_run"],
            },
            "issues": report["issues"],
            "error_count": int(report["error_count"]),
            "truncated": bool(report["truncated"]),
        }

    async def _elements(self, source: Path, issues: list[dict[str, Any]]) -> None:
        """Each finding that names an instance gets its class and the GlobalId of the nearest rooted entity that
        reaches it, read from the file by a worker (``elements.py``). Where they cannot be read, the findings stay as
        the rules gave them."""
        steps = sorted({issue["step_id"] for issue in issues if isinstance(issue.get("step_id"), int)})
        if not steps:
            return
        with tempfile.TemporaryDirectory(prefix="ifcelements-") as tmp:
            wanted = Path(tmp) / "steps.json"
            wanted.write_text(json.dumps(steps), encoding="utf-8")
            memory = str(self.settings.ifcgraph_memory_mb)
            command = [
                sys.executable,
                "-m",
                "dataregium.ifcgraph.elements",
                File(source),
                File(wanted),
                "--memory-mb",
                memory,
            ]
            try:
                answer = await self._in_a_process(command, "finding the elements")
                found = dict(json.loads(answer.strip().splitlines()[-1])["elements"])
            except Exception as exc:
                log.warning("ifc_elements_failed", error=type(exc).__name__)
                return
        for issue in issues:
            element = found.get(str(issue.get("step_id"))) or {}
            for name in ("ifc_class", "root_global_id"):
                if isinstance(element.get(name), str):
                    issue[name] = element[name]

    async def _ids_documents(self, project_id: str) -> list[dict[str, Any]]:
        """The latest version of every IDS document in the project of the file being checked (ADR 0015); a
        document's title is its latest version's. Then the IDS files of the organisation's OIR and the asset's AIR
        that reach the project (SA-261), each named by its requirement's id instead of a document's."""
        heads = await self.documents.project_heads(
            project_id=project_id, suffixes=[IDS_SUFFIX], limit=MAX_IDS_DOCUMENTS
        )
        found: list[dict[str, Any]] = [
            {
                "document_id": head.document_id,
                "version_index": head.version_index,
                "title": head.title,
                "storage_key": head.storage_key,
            }
            for head in heads
        ]
        if self.postgres is not None:
            found += await requirements.organisation_ids(self.postgres, project_id, MAX_IDS_DOCUMENTS)
        return found

    async def _ids(self, source: Path, documents: list[dict[str, Any]]) -> dict[str, Any] | None:
        """The file against the project's IDS documents, with IFC-DB's check (ADR 0015). None when there are none.

        The worker gets the documents' files by their storage paths, which the server made; each finding is tied back
        to its document by the position the worker reports.
        """
        if not documents:
            return None
        listed = [_ids_source(d) | {"title": d["title"]} for d in documents]
        paths = [File(self.storage.path(document["storage_key"])) for document in documents]
        memory = str(self.settings.ifcgraph_memory_mb)
        command = [sys.executable, "-m", "ifc_db.ids", "--memory-mb", memory, "--", File(source), *paths]
        try:
            report = json.loads(await self._in_a_process(command, "the IDS check", answers=(0, 1)))
        except Exception as exc:
            log.warning("ifc_ids_failed", error=type(exc).__name__)
            check = {"name": "ids", "state": STATE_FAILED, "ruleset": _ids_ruleset(), "issue_count": 0}
            return {"check": {**check, "documents": listed}, "issues": [], "error_count": 0, "truncated": False}

        def source_of(entry: dict[str, Any]) -> dict[str, str]:
            """The document, or the organisation's requirement, a finding comes from."""
            held = listed[int(entry["ids"])]
            key = "document_id" if "document_id" in held else "requirement_id"
            return {key: str(held[key])}

        def without(entry: dict[str, Any], *keys: str) -> dict[str, Any]:
            return {key: value for key, value in entry.items() if key not in keys}

        not_run = [
            {
                "rule": str(listed[int(entry["ids"])]["title"] or next(iter(source_of(entry).values()))),
                "error": line(str(entry["error"])),
                **source_of(entry),
            }
            for entry in report["rules_not_run"]
        ]
        specifications = [
            {**without(spec, "ids", "title"), **source_of(spec)}
            for spec in report["specifications"][:MAX_SPECIFICATIONS]
        ]
        return {
            "check": {
                "name": "ids",
                "state": STATE_DONE,
                "ruleset": str(report["ruleset"]),
                "issue_count": int(report["issue_count"]),
                "rules_not_run": not_run,
                "documents": listed,
                "specifications": specifications,
            },
            "issues": [{**without(issue, "ids"), **source_of(issue)} for issue in report["issues"]],
            "error_count": int(report["error_count"]),
            "truncated": bool(report["truncated"]),
        }

    def _bsdd_client(self) -> BsddClient:
        """The client that asks buildingSMART's Data Dictionary, made once per server process for its cache."""
        if self.bsdd is None:
            self.bsdd = BsddClient(
                self.settings.bsdd_api_url,
                timeout_seconds=self.settings.bsdd_timeout_seconds,
                cache_seconds=self.settings.bsdd_cache_seconds,
            )
        return self.bsdd

    async def _bsdd_of_ids(self, documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The bSDD URIs of the IDS documents a file is checked against (OB-42): a worker reads each version once, and
        what it found is kept by the version's storage key. A document that cannot be read is left to the IDS check,
        which reports it; when the worker itself fails, the documents it was to read are left out this once, with
        the reason's class logged."""
        read: dict[str, dict[str, Any]] = {}
        for document in documents:
            key = str(document["storage_key"])
            if key in self._ids_bsdd:
                read[key] = self._ids_bsdd[key]
        unread = [document for document in documents if str(document["storage_key"]) not in read]
        if unread:
            paths = [File(self.storage.path(str(document["storage_key"]))) for document in unread]
            memory = str(self.settings.ifcgraph_memory_mb)
            command = [
                sys.executable,
                "-m",
                "dataregium.ifcgraph.bsdd_refs",
                "--ids",
                "--memory-mb",
                memory,
                "--",
                *paths,
            ]
            try:
                answer = await self._in_a_process(command, "reading the bSDD URIs of the IDS documents")
                entries = json.loads(answer.strip().splitlines()[-1])["ids"]
                fresh = {str(d["storage_key"]): dict(e) for d, e in zip(unread, entries, strict=True)}
            except Exception as exc:
                log.warning("ifc_bsdd_ids_failed", error=type(exc).__name__)
                fresh = {}
            if len(self._ids_bsdd) + len(fresh) > MAX_IDS_READ:
                self._ids_bsdd.clear()
            self._ids_bsdd.update(fresh)
            read.update(fresh)
        listed = []
        for document in documents:
            entry = read.get(str(document["storage_key"]))
            if entry is None or "error" in entry:
                continue
            listed.append(
                {
                    **{key: str(document[key]) for key in ("document_id", "requirement_id") if key in document},
                    "title": document.get("title") or entry.get("title"),
                    "uris": list(entry.get("uris") or []),
                    "cut": bool(entry.get("cut")),
                }
            )
        return listed

    async def _bsdd(self, source: Path, documents: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
        """The file's references to buildingSMART's Data Dictionary, its properties that name one and its Pset_ and
        Qto_ sets against bSDD, and the bSDD URIs of the IDS ``documents`` it is checked against, when enabled
        (OB-42): workers read them out of the file and the documents, and the client asks bSDD about each URI. None
        when the check is off. bSDD out of reach, or the lookups outrunning the time limit, fails this check and
        nothing else; what the file says stays out of the log."""
        if not self.settings.bsdd_enabled:
            return None
        client = self._bsdd_client()
        timeout = self.settings.ifcgraph_timeout_seconds
        memory = str(self.settings.ifcgraph_memory_mb)
        command = [sys.executable, "-m", "dataregium.ifcgraph.bsdd_refs", File(source), "--memory-mb", memory]
        try:
            answer = await self._in_a_process(command, "reading the bSDD references")
            found = json.loads(answer.strip().splitlines()[-1])
            ids = await self._bsdd_of_ids(list(documents or []))
            async with asyncio.timeout(timeout):
                return await check_bsdd(found, client, ids)
        except Exception as exc:
            if isinstance(exc, TimeoutError):
                error = f"the lookups at bSDD exceeded {timeout} s"
            else:
                error = str(exc) if isinstance(exc, BsddUnavailable) else said(exc)
            log.warning("ifc_bsdd_failed", error=type(exc).__name__)
        check = {"name": "bsdd", "state": STATE_FAILED, "ruleset": bsdd_ruleset(client.host), "issue_count": 0}
        return {"check": {**check, "error": error[:300]}, "issues": [], "error_count": 0, "truncated": False}

    async def _rooms(self, source: Path) -> dict[str, Any] | None:
        """The rooms of each storey, found from its walls by a copy of Dataspatium's code in a worker (F36 a: the
        server makes the client's room check), when enabled: the report's own section, which never stops anything
        (F38 a: the rooms only warn). None when off, or when they could not be found, with the reason logged: the
        worker's own words, or the class of what stopped it, never what the file says."""
        if not self.settings.rooms_enabled:
            return None
        memory = str(self.settings.ifcgraph_memory_mb)
        command = [sys.executable, "-m", "dataregium.ifcgraph.topology", File(source), "--memory-mb", memory]
        seconds = min(ROOMS_SECONDS, self.settings.ifcgraph_timeout_seconds)  # also inside an upload's own check
        try:
            answer = await self._in_a_process(command, "finding the rooms", seconds=seconds)
            found = json.loads(answer.strip().splitlines()[-1])
            if isinstance(found, dict) and "error" in found:
                log.warning("ifc_rooms_failed", error=str(found["error"])[:300])
                return None
            return IfcRooms.model_validate(found).model_dump()  # kept as the reports give it
        except Exception as exc:  # the time limit, or a worker that stopped: what it said may quote the file
            log.warning("ifc_rooms_failed", error=type(exc).__name__)
            return None

    def _prepare_input(self, storage_key: str, file_name: str, workdir: Path) -> Path:
        """The IFC file to convert; an ``.ifczip`` is unpacked with a cap on the unpacked size."""
        path = self.storage.path(storage_key)
        if not file_name.lower().endswith(".ifczip"):
            return path
        limit = self.settings.max_upload_bytes
        with zipfile.ZipFile(path) as archive:
            members = [m for m in archive.infolist() if not m.is_dir() and m.filename.lower().endswith(".ifc")]
            if len(members) != 1:
                raise Refused("an .ifczip must contain exactly one .ifc file")
            member = members[0]
            if member.flag_bits & 0x1:  # zipfile's own words would quote the member's name
                raise Refused("the .ifczip is encrypted")
            if member.file_size > limit:
                raise Refused(f"the archived model exceeds {limit} bytes")
            target = workdir / "model.ifc"
            written = 0
            with archive.open(member) as source, target.open("wb") as out:
                while chunk := source.read(1024 * 1024):
                    written += len(chunk)
                    if written > limit:
                        raise Refused(f"the archived model exceeds {limit} bytes")
                    out.write(chunk)
            return target

    async def _convert(self, source: Path, records: Path) -> dict[str, Any]:
        command = [
            sys.executable,
            "-m",
            "ifc_db.worker",
            File(source),
            File(records),
            "--memory-mb",
            str(self.settings.ifcgraph_memory_mb),
            "--max-entities",
            str(self.settings.ifcgraph_max_entities),
        ]
        if self.settings.ifcgraph_include_geometry:
            command.append("--include-geometry")
        if self.settings.ifcgraph_lossless:
            command.append("--lossless")
        return json.loads((await self._in_a_process(command, "conversion")).strip().splitlines()[-1])

    async def _in_a_process(
        self, command: list[str], what: str, answers: tuple[int, ...] = (0,), seconds: float | None = None
    ) -> str:
        """Run a worker with the time limit, the module's or a shorter one. Returns what it wrote to stdout, for an
        exit code that is an answer; a code other than 0 is one only with something on stdout, since Python ends
        with 1 on an uncaught error too, such as a MemoryError, as IFC-DB's ``run_worker`` reads it. It runs in
        IFC-DB's worker environment, as the library's own workers do:
        OpenBLAS on one thread and glibc's malloc on two arenas unless set, since every thread and arena reserves
        address space that the worker's memory limit counts. It is shut in with Landlock where the system has it
        (``confined.py``, F225 a): it reads the files given as a :class:`File` and writes only in its job's
        temporary folder."""
        with tempfile.TemporaryDirectory(prefix="ifcworker-") as scratch:
            return await self._run_worker(wrap(command, Path(scratch), self.storage.root), what, answers, seconds)

    async def _run_worker(
        self, command: list[str], what: str, answers: tuple[int, ...] = (0,), seconds: float | None = None
    ) -> str:
        """The worker's process, as it is given; :meth:`_in_a_process` gives it confined."""
        limit = self.settings.ifcgraph_timeout_seconds if seconds is None else seconds
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=worker_environment(),
            creationflags=BELOW_NORMAL,
        )
        if sys.platform != "win32":
            with contextlib.suppress(OSError):  # it may have ended already
                os.setpriority(os.PRIO_PROCESS, process.pid, WORKER_NICENESS)
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=limit)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise TimedOut(f"{what} exceeded {limit} s") from None
        except asyncio.CancelledError:  # a run that was cancelled, or the server stopping: the worker goes with it
            process.kill()
            await process.wait()
            raise
        if process.returncode not in answers or (process.returncode and not stdout.strip()):
            message = stderr.decode("utf-8", "replace").strip().splitlines()
            log.warning("ifc_worker_failed", what=what, code=process.returncode, error_class=error_class(message))
            raise WorkerFailed(from_stderr(message, what, process.returncode))  # its own words alone (SA-282)
        return stdout.decode("utf-8")

    # -- writing a model back ------------------------------------------------------------------------

    async def export(self, model_id: str, target: Path) -> int:
        """Write a model back as an IFC file from what the graph holds. Returns the number of instances.

        A model converted without the lossless form cannot be written back, and the error then names the setting."""
        with tempfile.TemporaryDirectory(prefix="ifcgraph-") as tmp:
            records = Path(tmp) / "records.jsonl"
            written = Path(tmp) / "written.ifc"  # in the job's folder, where the confined writer may write
            try:
                instances = await export_records(self.models, model_id, records)
            except NotExportable as exc:
                facts = await self.conversions.get(model_id) or await model_facts(self.models, model_id) or {}
                if (facts.get("state") == STATE_DONE or facts.get("whole")) and not facts.get("lossless"):
                    raise NotExportable(
                        f"{exc}: it was converted with DATAREGIUM_IFC_DB_LOSSLESS=false or by an early release, and can be "
                        "written back once it is uploaded again"
                    ) from None
                raise
            await self._in_a_process(
                [
                    sys.executable,
                    "-m",
                    "ifc_db.writer",
                    File(records),
                    File(written),
                    "--memory-mb",
                    str(self.settings.ifcgraph_memory_mb),
                ],
                "writing the file",
            )
            await asyncio.to_thread(shutil.move, written, target)
        return instances

    async def compare_with_upload(self, model_id: str, written: Path, *, geometry: bool = False) -> dict[str, Any]:
        """Whether a file holds the same model as the one the model was converted from (``equivalence.py``)."""
        extra = ["--geometry"] if geometry else []
        return await self._with_upload(
            model_id,
            "the comparison",
            lambda source: ["ifc_db.equivalence", File(source), File(written), *extra],
        )

    async def validate_against_upload(self, model_id: str, written: Path) -> dict[str, Any]:
        """What a file breaks of the IFC standard that the one the model was converted from does not (``validation.py``)."""
        return await self._with_upload(
            model_id,
            "the validation",
            lambda source: ["ifc_db.validation", File(written), "--against", File(source)],
        )

    async def _with_upload(self, model_id: str, what: str, command: Callable[[Path], list[str]]) -> dict[str, Any]:
        """Run a module of this package on the uploaded file, unpacked. Exit codes 0 and 1 are both answers."""
        conversion = await self.conversions.get(model_id)
        if conversion is None:
            raise ValueError("there is no such model")
        with tempfile.TemporaryDirectory(prefix="ifcgraph-") as tmp:
            source = await asyncio.to_thread(
                self._prepare_input, str(conversion["storage_key"]), str(conversion["file_name"]), Path(tmp)
            )
            arguments = [sys.executable, "-m", *command(source), "--memory-mb", str(self.settings.ifcgraph_memory_mb)]
            return json.loads(await self._in_a_process(arguments, what, answers=(0, 1)))

    # -- the GTIN of BCF components -----------------------------------------------------------------

    async def link_viewpoint(self, *, project_id: str, viewpoint_guid: str) -> int:
        """The GTIN onto one viewpoint's components from the project's finished models (at viewpoint POST); none
        without a graph, where no model is converted (tier 2)."""
        if self.graph is None:
            return 0
        found = 0
        for model_id in await self.conversions.done_model_ids(project_id):
            found += await self._copy_gtin(model_id, project_id, viewpoint_guid=viewpoint_guid)
        return found

    async def _link_model(self, model_id: str) -> int:
        """The GTIN onto every component of the project from a model that has just finished importing."""
        conversion = await self.conversions.get(model_id)
        if conversion is None or not conversion.get("project_id"):
            return 0
        return await self._copy_gtin(model_id, str(conversion["project_id"]))

    async def _copy_gtin(self, model_id: str, project_id: str, *, viewpoint_guid: str | None = None) -> int:
        """Look the GlobalIds of the components of the project's viewpoints, or of one viewpoint's, up in the model
        (IFC-DB's ``property_values``) and copy the configured property, the GTIN, onto the components that name
        them; a component keeps its GTIN where the model lacks the property. No relationship into the model is made:
        the element is found by its ``GlobalId``. Returns how many of the GlobalIds the model has."""
        named = await self.viewpoints.component_guids(project_id=project_id, viewpoint_guid=viewpoint_guid)
        guids = [guid for guid in named if _GUID.match(guid)]
        found = 0
        for start in range(0, len(guids), MAX_GLOBAL_IDS):
            values = await property_values(
                ReadingGraph(self.models),
                model_id,
                pset=self.settings.ifcgraph_gtin_property_set,
                property=self.settings.ifcgraph_gtin_property,
                global_ids=guids[start : start + MAX_GLOBAL_IDS],
            )
            found += len(values)
            gtins = {str(v["global_id"]): str(v["value"]) for v in values if v["value"] is not None}
            if gtins:
                await self.viewpoints.set_gtins(project_id=project_id, gtins=gtins, viewpoint_guid=viewpoint_guid)
        return found

    async def status(self, project_id: str) -> list[dict[str, Any]]:
        """The project's conversions, newest first."""
        return await self.conversions.of_project(project_id)

    # -- clash checks (ADR 0019) ---------------------------------------------------------------------

    async def schedule_clash(self, *, project_id: str, author: str, request: dict[str, Any]) -> str:
        """Queue a clash check between two document versions of a project; returns the check's id."""
        clash_id = new_id()
        await self.clashes.create(
            clash_id=clash_id, project_id=project_id, author=author, request=json.dumps(request, separators=(",", ":"))
        )
        task = asyncio.create_task(self._run_clash(clash_id), name=f"ifcclash-{clash_id}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return clash_id

    async def _clash_input(self, project_id: str, side: dict[str, Any], workdir: Path) -> Path:
        """The file of one side of a check, from the project's own document versions."""
        version = await self.documents.version_file(
            project_id=project_id, document_id=str(side["document_id"]), version_index=int(side["version_index"])
        )
        if version is None:
            raise Refused(f"document version {side['document_id']}/{side['version_index']} not found")
        if not self.wants(str(version["file_name"])):
            raise Refused(f"document version {side['document_id']}/{side['version_index']} is not an IFC file")
        await self._restore(project_id, str(side["document_id"]), version)
        return await asyncio.to_thread(
            self._prepare_clash_input, str(version["storage_key"]), str(version["file_name"]), workdir
        )

    def _prepare_clash_input(self, storage_key: str, file_name: str, workdir: Path) -> Path:
        workdir.mkdir(exist_ok=True)
        return self._prepare_input(storage_key, file_name, workdir)

    async def _run_clash(self, clash_id: str) -> None:
        """Run one queued check in the worker process and store its report; the file names stay out of the log."""
        async with self._lock:
            claimed = await self.clashes.claim(clash_id)
            if claimed is None:
                return
            project_id, request = str(claimed["project_id"]), json.loads(claimed["request"])
            try:
                with tempfile.TemporaryDirectory(prefix="ifcclash-") as tmp:
                    a = await self._clash_input(project_id, request["a"], Path(tmp) / "a")
                    same = all(request["a"][key] == request["b"][key] for key in ("document_id", "version_index"))
                    b = a if same else await self._clash_input(project_id, request["b"], Path(tmp) / "b")
                    command = [
                        sys.executable,
                        "-m",
                        "dataregium.ifcgraph.clash",
                        File(a),
                        File(b),
                        "--mode",
                        str(request["mode"]),
                        "--tolerance",
                        str(request["tolerance"]),
                        "--clearance",
                        str(request["clearance"]),
                        "--max-clashes",
                        str(self.settings.ifcgraph_clash_max_clashes),
                        "--memory-mb",
                        str(self.settings.ifcgraph_memory_mb),
                    ]
                    if request.get("with_demolished"):
                        command.append("--with-demolished")
                    where = {side: request[side].get("where") for side in ("a", "b")}
                    if any(where.values()):
                        listed = Path(tmp) / "where.json"
                        listed.write_text(json.dumps(where), encoding="utf-8")
                        command += ["--where", File(listed)]
                    for flag, side in (("--types-a", "a"), ("--types-b", "b")):
                        if request[side].get("types"):
                            command += [flag, ",".join(request[side]["types"])]
                    answer = await self._in_a_process(command, "the clash check")
                    report = json.loads(answer.strip().splitlines()[-1])
            except Exception as exc:
                log.warning("ifc_clash_failed", clash_id=clash_id, error=type(exc).__name__)
                await self.clashes.fail(clash_id, error=said(exc)[:300])
                return
            for clash in report["clashes"]:
                for key in ("a", "b"):
                    clash[key] = {
                        "document_id": request[key]["document_id"],
                        "version_index": request[key]["version_index"],
                        **clash[key],
                    }
            await self.clashes.finish(
                clash_id,
                count=int(report["count"]),
                set_a=int(report["set_a"]),
                set_b=int(report["set_b"]),
                missing=int(report["missing"]),
                demolished=int(report["demolished"]),
                seconds=float(report["seconds"]),
                truncated=bool(report["truncated"]),
                report=pack_report(report["clashes"]),
            )
            log.info("ifc_clash_done", clash_id=clash_id, count=report["count"], seconds=report["seconds"])

    async def clash_reports(self, *, user_id: str, project_id: str) -> list[dict[str, Any]]:
        """The checks of a project the user is a member of, newest first, without their clashes."""
        nodes = await self.clashes.of_project(user_id=user_id, project_id=project_id)
        return [self._clash_row(node, with_clashes=False) for node in nodes]

    async def clash_report(
        self, *, user_id: str, project_id: str, clash_id: str, with_clashes: bool
    ) -> dict[str, Any] | None:
        """One check, when the user is a member of its project."""
        node = await self.clashes.get(user_id=user_id, project_id=project_id, clash_id=clash_id)
        return self._clash_row(node, with_clashes=with_clashes) if node else None

    @staticmethod
    def _clash_row(node: dict[str, Any], *, with_clashes: bool) -> dict[str, Any]:
        keys = (
            "id",
            "project_id",
            "state",
            "author",
            "created_at",
            "running_at",
            "done_at",
            "failed_at",
            "error",
            "count",
            "set_a",
            "set_b",
            "missing",
            "demolished",
            "seconds",
            "truncated",
        )
        row = {key: node.get(key) for key in keys}
        row["request"] = json.loads(str(node["request"]))
        row["clashes"] = unpack_report(node.get("report")) if with_clashes and node.get("report") else None
        return row


_GUID = re.compile(r"^[0-9A-Za-z_$]{22}$")  # a component's ifc_guid that is no GlobalId has nothing to look up


def ifcgraph_service(request: Request) -> IfcGraphService | None:
    return getattr(request.app.state, "ifcgraph", None)


IfcGraphDep = Annotated[IfcGraphService | None, Depends(ifcgraph_service)]

__all__ = ["IfcGraphDep", "IfcGraphService", "delete_model", "ifcgraph_service"]
