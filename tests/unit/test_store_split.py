# This file was generated with the assistance of an AI coding tool.
"""The server's own records on the store and IFC-DB's models on the IFC graph (ADR 0027): the IFC-DB service and
the merge with two stand-in graphs, each of which keeps every statement, so that a statement that lands on the wrong
one shows by the labels it names."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from ifc_db.graph import UNIQUE as LIBRARY_UNIQUE
from ifc_db.validation import pack_report

from dataregium.graph.schema import EXPIRING_LABELS, UNIQUE
from dataregium.ids import new_id
from dataregium.ifcgraph import maintenance, merging
from dataregium.ifcgraph import service as service_module
from dataregium.ifcgraph.maintenance import prune_models
from dataregium.ifcgraph.service import IfcGraphService
from dataregium.modules import delete_project
from dataregium.storage import LocalStorage, delete_geometry, make_key
from dataregium.store.accounts.postgres import PostgresProjectRepository
from dataregium.store.accounts.projects import ProjectRepository
from dataregium.timeutil import later_iso
from tests.conftest import test_settings as make_settings

LIBRARY_LABELS = {label for label, _ in LIBRARY_UNIQUE}  # Model, Entity, StepBlock, Object
SERVER_LABELS = {label for label, _ in UNIQUE} | {"Precheck", "Proposal", "Clash", "Merge", "Team", "Component"}
_LABEL = re.compile(r":([A-Z][a-z][A-Za-z]*)\b")  # a node label; a relationship type is upper case throughout
GUID = "0KhR8hr7H8eewFRKm6V1bJ"


class Recording:
    """A graph that keeps every statement and answers with the rows of the first fragment the statement contains."""

    def __init__(self, name: str, answers: list[tuple[str, list[dict[str, Any]]]] | None = None) -> None:
        self.name = name
        self.answers = answers or []
        self.statements: list[str] = []

    async def run(self, query: str, /, **params: Any) -> list[dict[str, Any]]:
        self.statements.append(query)
        for fragment, rows in self.answers:
            if fragment in query:
                return [dict(row) for row in rows]
        return []

    async def one(self, query: str, /, **params: Any) -> dict[str, Any] | None:
        rows = await self.run(query, **params)
        return rows[0] if rows else None

    async def write(self, work: Any) -> Any:
        return await work(self)  # the transaction is the graph itself

    async def counters(self, query: str, /, **params: Any) -> SimpleNamespace:
        self.statements.append(query)
        return SimpleNamespace(nodes_deleted=1)

    def labels(self) -> set[str]:
        return {label for statement in self.statements for label in _LABEL.findall(statement)}


def assert_apart(ifc: Recording, store: Recording) -> None:
    """Every statement over the server's own nodes ran on the store, and the IFC graph had only the library's."""
    assert store.statements, "the store was asked"
    assert not store.labels() & LIBRARY_LABELS, f"the store was asked about the models: {store.labels()}"
    foreign = {label for label in ifc.labels() if label not in LIBRARY_LABELS and not label.startswith("Ifc")}
    assert not foreign, f"the IFC graph was asked about the server's own nodes: {foreign}"
    assert not ifc.labels() & SERVER_LABELS


async def answer(command: list[str], what: str, answers: tuple[int, ...] = (0,)) -> str:
    """The workers, without IfcOpenShell: a clean check, a conversion's header, an applied change set and a clash
    check that finds nothing."""
    module = command[2]
    if module == "ifc_db.worker":
        return json.dumps({"schema": "IFC4", "entities": 1})
    if module == "dataregium.ifcgraph.apply":
        await asyncio.to_thread(Path(command[5]).write_bytes, b"ISO-10303-21;")  # the changed file
        return json.dumps({"count": 1, "applied": 1, "problems": []})
    if module == "dataregium.ifcgraph.clash":
        report = {
            "clashes": [],
            "count": 0,
            "set_a": 1,
            "set_b": 1,
            "missing": 0,
            "demolished": 0,
            "seconds": 0.1,
            "truncated": False,
        }
        return json.dumps(report)
    return json.dumps({"ruleset": "IfcOpenShell x", "issue_count": 0, "truncated": False, "issues": []})


def _latest(document_id: str, project_id: str, index: int) -> dict[str, Any]:
    """A document's latest version as the store's documents read it (``DocumentRepository.head``)."""
    version = {"id": f"version-{index}", "version_index": index, "version_number": str(index), "title": "A"}
    version |= {"creation_date": "2026-11-01T00:00:00.000Z", "file_name": "a.ifc", "size_in_bytes": 1}
    version |= {"sha256": "0" * 64, "storage_key": "documents/a.ifc", "author": "anna"}
    return {"document_id": document_id, "project_id": project_id, "project_name": "Building permit", "version": version}


def service_with(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    store_answers: list[tuple[str, list[dict[str, Any]]]],
    **settings: Any,
) -> tuple[IfcGraphService, Recording, Recording]:
    ifc, store = Recording("ifc"), Recording("store", store_answers)
    service = IfcGraphService(
        ifc,  # type: ignore[arg-type]
        LocalStorage(tmp_path / "storage"),
        make_settings(tmp_path, ifcgraph_enabled=True, ifcgraph_spatial=False, **settings),
        store=store,  # type: ignore[arg-type]
    )
    monkeypatch.setattr(service, "_in_a_process", answer)
    monkeypatch.setattr(service, "_prepare_input", lambda key, name, workdir: tmp_path / "model.ifc")
    monkeypatch.setattr(service, "_prepare_clash_input", lambda key, name, workdir: tmp_path / "model.ifc")
    return service, ifc, store


async def test_a_conversion_imports_into_the_ifc_graph_and_records_on_the_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, ifc, store = service_with(
        tmp_path,
        monkeypatch,
        [
            ("CREATE (v)-[:HAS_VALIDATION]", [{"id": "check-1"}]),
            ("SET r.state = $running", [{"id": "check-1"}]),
            ("RETURN p.project_id AS of_version", [{"of_version": "project-1", "of_precheck": None}]),
            ("SET c.state = $running", [{"id": "claimed"}]),
            ("RETURN properties(c) AS c", [{"c": {"project_id": "project-1", "document_id": "doc-1"}}]),
            ("RETURN DISTINCT c.ifc_guid AS guid", [{"guid": GUID}]),
        ],
    )
    given: list[tuple[str, Any]] = []

    async def importing(graph: Any, model_id: str, records: Path) -> dict[str, int]:
        given.append(("import_records", graph))
        return {"nodes": 1, "relationships": 0}

    async def values(reading: Any, model_id: str, **_: Any) -> list[dict[str, Any]]:
        given.append(("property_values", reading.graph))
        return [{"global_id": GUID, "value": "7310000000000"}]

    monkeypatch.setattr(service_module, "import_records", importing)
    monkeypatch.setattr(service_module, "property_values", values)
    model_id = await service.schedule(
        project_id="project-1",
        storage_key="documents/model.ifc",
        file_name="model.ifc",
        document_id="doc-1",
        version_index=1,
        version_id="version-1",
    )
    await service.wait_idle()

    assert model_id is not None
    assert given == [("import_records", ifc), ("property_values", ifc)], "the library's calls go to the IFC graph"
    assert any("unreachable" in s or ":Entity" in s for s in ifc.statements), "the graph check reads the model"
    written = "\n".join(store.statements)
    for made in ("HAS_CONVERSION", "HAS_VALIDATION", "SET c.state = $state", "SET c.gtin = gtin.gtin"):
        assert made in written, made
    assert_apart(ifc, store)


async def test_a_failed_conversion_tidies_the_ifc_graph_and_says_so_on_the_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, ifc, store = service_with(
        tmp_path,
        monkeypatch,
        [("SET c.state = $running", [{"id": "claimed"}]), ("RETURN properties(c) AS c", [{"c": {"id": "m"}}])],
        ifcgraph_validate_uploads=False,
    )

    async def broken(graph: Any, model_id: str, records: Path) -> dict[str, int]:
        raise RuntimeError("the import broke off")

    monkeypatch.setattr(service_module, "import_records", broken)
    await service.schedule(project_id="project-1", storage_key="documents/model.ifc", file_name="model.ifc")
    await service.wait_idle()

    assert any(":Entity" in s for s in ifc.statements), "what came in is taken out of the IFC graph"
    assert any("SET c.state = $state" in s for s in store.statements), "the record says failed"
    assert_apart(ifc, store)


@pytest.mark.parametrize("when", ["before the import", "during the import"])
async def test_a_conversion_whose_project_went_meanwhile_leaves_no_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, when: str
) -> None:
    """Deleting a project takes its models out first, so a model a running job imports after that would be left with
    nothing naming it: the job imports nothing once its conversion is gone, and takes out what it imported when the
    conversion went during the import."""
    service, ifc, _ = service_with(
        tmp_path, monkeypatch, [("SET c.state = $running", [{"id": "claimed"}])], ifcgraph_validate_uploads=False
    )
    imported: list[str] = []
    dropped: list[str] = []

    async def importing(graph: Any, model_id: str, records: Path) -> dict[str, int]:
        imported.append(model_id)
        return {"nodes": 1}

    answers = iter([False, True] if when == "during the import" else [True])

    async def gone(model_id: str) -> bool:
        return next(answers)

    monkeypatch.setattr(service_module, "import_records", importing)
    monkeypatch.setattr(service_module, "delete_geometry", lambda storage, model_id: dropped.append(model_id))
    monkeypatch.setattr(service, "_gone", gone)
    model_id = await service.schedule(project_id="project-1", storage_key="documents/model.ifc", file_name="model.ifc")
    await service.wait_idle()

    if when == "before the import":
        assert imported == [] and dropped == [] and not any(":Entity" in s for s in ifc.statements)
    else:
        assert imported == [model_id] and dropped == [model_id], "its geometry goes too"
        assert any(":Entity" in s for s in ifc.statements), "what came in is taken out of the IFC graph"


async def test_a_precheck_and_its_report_live_on_the_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service, ifc, store = service_with(
        tmp_path,
        monkeypatch,
        [
            ("CREATE (p)-[:HAS_PRECHECK]", [{"id": "precheck-1"}]),
            ("SET r.state = $running", [{"id": "precheck-1"}]),
            ("RETURN p.project_id AS of_version", [{"of_version": None, "of_precheck": "project-1"}]),
            ("RETURN properties(r) AS node", [{"node": {"id": "precheck-1", "state": "done"}}]),
        ],
    )
    await service.schedule_precheck(
        precheck_id="precheck-1", project_id="project-1", storage_key="prechecks/x", file_name="x.ifc", author="anna"
    )
    await service.wait_idle()
    kept = await service.keep_as_precheck(
        project_id="project-1", storage_key="prechecks/y", file_name="y.ifc", author="anna", checked={"state": "done"}
    )
    found = await service.precheck(user_id="user-1", project_id="project-1", precheck_id="precheck-1")

    assert kept and found is not None and found["issues"] == []
    assert ifc.statements == [], "a check of a file never touches the IFC graph"
    assert_apart(ifc, store)


async def test_a_trial_and_its_approval_run_on_the_store_alone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    snippet = make_key("snippets", new_id(), "json")
    change_set = json.dumps({"base": {"document_id": "doc-1", "version_index": 1}, "changes": []}).encode("utf-8")
    checked = hashlib.sha256(change_set).hexdigest()
    service, ifc, store = service_with(
        tmp_path,
        monkeypatch,
        [
            ("CREATE (t)-[:HAS_PROPOSAL]", [{"id": "proposal-1"}]),
            (
                "p.topic_guid AS topic_guid, p.snippet_key",
                [{"project_id": "p1", "snippet_key": snippet, "author": "a", "snippet_sha256": checked}],
            ),
            (
                "r.report AS report",
                [{"storage_key": "k", "file_name": "base.ifc", "report": pack_report([]), "checks": None}],
            ),
            ("RETURN properties(p) AS node", [{"node": {"id": "proposal-1", "state": "clean"}}]),
            ("RETURN properties(c) AS c", [{"c": {"id": "model-1"}}]),
        ],
    )
    service.storage.write_bytes(snippet, change_set)

    with pytest.raises(ValueError, match="SHA-256"):
        await service.schedule_proposal(project_id="p1", topic_guid="topic-1", snippet_key=snippet, author="anna")
    await service.schedule_proposal(
        project_id="p1",
        topic_guid="topic-1",
        snippet_key=snippet,
        author="anna",
        sha256=checked,
    )
    await service.wait_idle()
    proposal_id = new_id()
    await service.approve(proposal_id=proposal_id, approved_by="manager", version_index=2, renumbered={"9": 12})
    assert await service.proposal(user_id="u", project_id="p1", topic_guid="topic-1") is not None
    assert await service.values_in(user_id="u", document_id="doc-1", version_index=1, changes=[]) is None
    assert not ifc.statements, "a trial and its approval read files and the server's own nodes alone (ADR 0030)"
    written = "\n".join(store.statements)
    for made in ("HAS_PROPOSAL", "HAS_TEAM", "SET p.state = $state", "DETACH DELETE p"):
        assert made in written, made
    assert_apart(ifc, store)


async def test_a_clash_check_runs_on_the_store_alone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    request = {
        "a": {"document_id": "doc-a", "version_index": 1},
        "b": {"document_id": "doc-b", "version_index": 1},
        "mode": "intersection",
        "tolerance": 0.0,
        "clearance": 0.0,
    }
    service, ifc, store = service_with(
        tmp_path,
        monkeypatch,
        [
            ("MATCH (c:Clash {id: $id, state: $queued})", [{"project_id": "p1", "request": json.dumps(request)}]),
            ("RETURN v.storage_key AS storage_key", [{"storage_key": "documents/a.ifc", "file_name": "a.ifc"}]),
            ("RETURN properties(c) AS clash", [{"clash": {"id": "clash-1", "request": json.dumps(request)}}]),
        ],
    )
    await service.schedule_clash(project_id="p1", author="anna", request=request)
    await service.wait_idle()
    listed = await service.clash_reports(user_id="u", project_id="p1")
    one = await service.clash_report(user_id="u", project_id="p1", clash_id="clash-1", with_clashes=False)

    assert len(listed) == 1 and one is not None
    assert any("c.done_at = $now" in s for s in store.statements), "the report is kept on the store"
    assert ifc.statements == []
    assert_apart(ifc, store)


async def test_a_merge_runs_its_job_on_the_store_and_its_model_on_the_ifc_graph(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = {
        "base": {"model_id": "model-a", "document_id": "doc-a", "version_index": 1},
        "other": {"model_id": "model-b", "project_id": "p2", "document_id": "doc-b", "version_index": 1},
        "building": GUID,
    }
    service, ifc, store = service_with(
        tmp_path,
        monkeypatch,
        [
            (
                "MATCH (j:Merge {id: $id, state: $queued})",
                [{"project_id": "p1", "request": json.dumps(request), "author": "anna", "kind": "merge"}],
            ),
            ("ORDER BY v.version_index DESC LIMIT 1", [_latest("doc-a", "p1", 1)]),
            ("RETURN p.name AS name", [{"name": "Building permit"}]),
            ("WHERE j.expires_at <= $now", [{"id": "prepare-1", "model_id": "prepared-1"}]),
            ("RETURN properties(j) AS merge", [{"merge": {"id": "merge-1", "state": "done"}}]),
        ],
    )
    given: list[tuple[str, Any]] = []

    async def merge_building(graph: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
        given.append(("merge_building", graph))
        return {"model": args[3], "summary": {}}

    async def merge_report(graph: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
        given.append(("merge_report", graph))
        return {}

    async def export(model_id: str, target: Path) -> int:
        await asyncio.to_thread(target.write_bytes, b"ISO-10303-21;")
        return 1

    class Documents:
        """The store's documents, which give the latest version, with the merged version made as they would."""

        def __init__(self, kept: Any) -> None:
            self.kept = kept

        async def head(self, **where: Any) -> Any:
            return await self.kept.head(**where)

        async def create_version(self, **fields: Any) -> SimpleNamespace:
            given.append(("create_version", self.kept.graph))
            return SimpleNamespace(
                storage_key=fields["storage_key"],
                file_name=fields["file_name"],
                document_id=fields["document_id"],
                version_index=2,
                version_id="version-2",
            )

    async def schedule(**fields: Any) -> str:
        given.append(("schedule", fields["version_index"]))
        return "model-c"

    monkeypatch.setattr(merging, "merge_building", merge_building)
    monkeypatch.setattr(merging, "merge_report", merge_report)
    monkeypatch.setattr(service, "documents", Documents(service.documents))
    monkeypatch.setattr(service, "export", export)
    monkeypatch.setattr(service, "schedule", schedule)

    await merging.report(service, request)
    await merging.schedule(service, project_id="p1", author="anna", request=request)
    await service.wait_idle()
    await merging.resume(service, later_iso(-60))
    assert await merging.job(service, user_id="u", project_id="p1", merge_id="merge-1") is not None

    assert given == [
        ("merge_report", ifc),
        ("merge_building", ifc),
        ("create_version", store),
        ("schedule", 2),
    ], "the library merges on the IFC graph; the version is the store's"
    dropped = [s for s in ifc.statements if s.startswith("MATCH (m:Model") and "DETACH DELETE m" in s]
    assert len(dropped) == 2, "the merged model and the expired preparation leave the IFC graph"
    written = "\n".join(store.statements)
    for made in ("HAS_MERGE", "SET j.state = $state", "WHERE j.expires_at <= $now"):
        assert made in written, made
    assert_apart(ifc, store)


async def test_the_resumption_after_a_stop_reads_the_store_and_tidies_the_ifc_graph(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, ifc, store = service_with(
        tmp_path,
        monkeypatch,
        [
            (
                "RETURN properties(c) AS c",
                [{"c": {"id": "model-9", "state": "running", "storage_key": "k", "file_name": "m.ifc"}}],
            ),
            ("RETURN p.id AS id, p.state AS state", [{"id": "proposal-9", "state": "running"}]),
            (
                "RETURN r.id AS id, r.storage_key",
                [{"id": "check-9", "state": "running", "storage_key": "k", "file_name": "m.ifc"}],
            ),
        ],
    )
    monkeypatch.setattr(service, "_start", lambda *args: None)
    monkeypatch.setattr(service, "_start_proposal", lambda *args: None)
    monkeypatch.setattr(service, "_start_validation", lambda *args, **asked: None)
    await service.resume_interrupted()

    assert any(":Entity" in s for s in ifc.statements), "the half-imported model leaves the IFC graph"
    written = "\n".join(store.statements)
    for asked in ("MATCH (p:Proposal)", "MATCH (r:Validation)", "MATCH (j:Merge)", "MATCH (c:Conversion)"):
        assert asked in written, asked
    assert_apart(ifc, store)


@pytest.mark.parametrize("stops", [True, False])
async def test_a_check_and_a_trial_under_way_go_back_to_the_queue_when_the_server_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stops: bool
) -> None:
    """The next start takes them up at once, where a job left as running is given up only after twice the time
    limit. A job someone cancels is not put back."""
    service, _, _ = service_with(tmp_path, monkeypatch, [])
    begun, trial = asyncio.Semaphore(0), new_id()
    states: list[tuple[str, str]] = []

    async def forever(*args: Any, **kwargs: Any) -> Any:
        begun.release()
        await asyncio.Event().wait()

    async def set_state(job: str, state: str, **fields: Any) -> None:
        states.append((job, state))

    async def claim(job: str) -> Any:
        return {"snippet_key": "k", "snippet_sha256": "0" * 64, "project_id": "p", "author": "a"}

    monkeypatch.setattr(service.validations, "claim", claim)
    monkeypatch.setattr(service.proposals, "claim", claim)
    monkeypatch.setattr(service, "_project_of", forever)
    monkeypatch.setattr(service, "_try_proposal", forever)
    monkeypatch.setattr(service, "_is_file", lambda key: False)
    monkeypatch.setattr(service, "_set_validation", set_state)
    monkeypatch.setattr(service, "_set_proposal", set_state)
    for start, name in (
        (lambda: service._start_validation("check-1", "k", "m.ifc"), "ifcvalidation-check-1"),
        (lambda: service._start_proposal(trial), f"ifcproposal-{trial}"),
    ):
        service._stopping = False
        start()
        await asyncio.wait_for(begun.acquire(), 5)
        if stops:
            await service.shutdown()
        else:
            assert await service.stop(name)
    assert states == ([("check-1", "queued"), (trial, "queued")] if stops else [])


async def test_a_project_goes_with_its_models_from_the_ifc_graph_and_the_rest_from_the_store(tmp_path: Path) -> None:
    ifc = Recording("ifc")
    store = Recording("store", [("RETURN c.model_id AS id", [{"id": "model-1"}, {"id": "model-2"}])])
    projects = ProjectRepository(store)  # type: ignore[arg-type]

    state = SimpleNamespace(settings=make_settings(tmp_path), graph=ifc, storage=LocalStorage(tmp_path))
    assert await delete_project(state, projects, "project-1")

    removed = [s for s in ifc.statements if s.startswith("MATCH (m:Model") and "DETACH DELETE m" in s]
    assert len(removed) == 4, "both models leave the IFC graph, and again after the project for what a job made"
    assert any("DETACH DELETE p" in s for s in store.statements), "the project leaves the store"
    assert_apart(ifc, store)


async def test_a_preparation_whose_project_went_meanwhile_takes_its_copy_out(monkeypatch: pytest.MonkeyPatch) -> None:
    """The copy stays a day only for a job that is still there: when its record went with the project while the copy
    was made, nothing names the copy any more, and the job takes it out."""
    dropped: list[str] = []

    class Merges:
        async def set_state(self, merge_id: str, state: str, **fields: Any) -> bool:
            return False

    async def prepare_other(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return {"model": args[2], "new_count": 0}

    async def drop(service: Any, model_id: str) -> None:
        dropped.append(model_id)

    monkeypatch.setattr(merging, "prepare_other", prepare_other)
    monkeypatch.setattr(merging, "limits_of", lambda service: None)
    monkeypatch.setattr(merging, "_drop", drop)
    request = {"base": {"model_id": "a"}, "other": {"model_id": "b"}}
    await merging._prepare(SimpleNamespace(merges=Merges(), models=None), "prepare-1", request, "copy-1")  # type: ignore[arg-type]
    assert dropped == ["copy-1"]


async def test_the_project_repository_never_asks_the_ifc_graph(tmp_path: Path) -> None:
    store = Recording("store", [("RETURN c.model_id AS id", [{"id": "model-1"}])])
    projects = ProjectRepository(store)  # type: ignore[arg-type]
    assert await projects.model_ids("project-1") == ["model-1"]
    assert await projects.delete("project-1")
    assert not store.labels() & LIBRARY_LABELS, "the models are the caller's, in the other graph"


async def test_pruning_deletes_the_models_on_the_ifc_graph_and_their_records_on_the_store() -> None:
    ifc = Recording("ifc")
    store = Recording("store", [("RETURN properties(c) AS c", [{"c": {"id": "model-1", "project_id": "p1"}}])])

    done = await prune_models(ifc, store=store, project_id="p1", everything=True)  # type: ignore[arg-type]

    assert done == {"models": 1, "entities": 0}
    assert any(s.startswith("MATCH (m:Model") for s in ifc.statements)
    assert any("Conversion" in s and "DELETE" in s for s in store.statements), "the record goes from the store"
    assert_apart(ifc, store)


def test_nothing_that_expires_lives_on_the_ifc_graph() -> None:
    """The expiry cleaner runs on the store alone; the library's nodes carry no ``expires_at``, and a prepared model
    leaves the IFC graph through its ``Merge`` job, which is the store's (``merging.resume``)."""
    assert not set(EXPIRING_LABELS) & LIBRARY_LABELS


def _answering(value: Any) -> Any:
    async def answer(*_: Any) -> Any:
        return value

    return answer


class _Log:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def warning(self, event: str, **fields: Any) -> None:
        self.events.append((event, fields))


def _holding(storage: LocalStorage, held: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """``held`` cannot be removed, as when another process holds it open on Windows (WinError 32)."""
    removing = storage.delete

    def delete(key: str) -> None:
        if key == held:
            raise PermissionError(13, "The process cannot access the file because it is being used by another process")
        removing(key)

    monkeypatch.setattr(storage, "delete", delete)


@pytest.mark.parametrize("repository", [ProjectRepository, PostgresProjectRepository])
async def test_a_file_held_open_stays_and_the_projects_other_files_go(
    repository: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On Windows a worker's memory map keeps its file from being removed (WinError 32), as IFC-DB's lossless
    conversion maps the version file (since its 0ab3d4b): the project goes, with every other file, and the held one
    stays, named in the log."""
    storage = LocalStorage(tmp_path)
    held, other = make_key("documents", new_id(), "ifc"), make_key("documents", new_id(), "ifc")
    for key in (held, other):
        storage.write_bytes(key, b"ISO-10303-21;")
    projects = repository(None)
    monkeypatch.setattr(projects, "storage_keys", _answering([held, other]))
    monkeypatch.setattr(projects, "model_ids", _answering([]))
    monkeypatch.setattr(projects, "delete", _answering(True))
    log = _Log()
    monkeypatch.setattr(maintenance, "log", log)  # the OpenCDE module's part of the deletion (ADR 0033)
    _holding(storage, held, monkeypatch)
    state = SimpleNamespace(settings=make_settings(tmp_path), graph=None, storage=storage)
    assert await delete_project(state, projects, "project-1")
    assert storage.exists(held) and not storage.exists(other)
    assert log.events == [
        ("project_file_left", {"project_id": "project-1", "storage_key": held, "error_type": "PermissionError"})
    ]


def test_a_geometry_file_held_open_stays_and_the_models_other_files_go(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A download holds one of a model's glTF files open (Windows): the model's records and its other files still
    go, though they come after it, and the log names the one that stays."""
    storage = LocalStorage(tmp_path)
    model = new_id()
    held, records = make_key("geometry", model, "g1a2b3c4"), make_key("geometry", model, "jsonl")
    another = make_key("geometry", new_id(), "jsonl")
    for key in (held, records, another):
        storage.write_bytes(key, b"{}")
    log = _Log()
    monkeypatch.setattr("dataregium.storage.log", log)
    _holding(storage, held, monkeypatch)
    assert delete_geometry(storage, model) == 1
    assert storage.exists(held) and not storage.exists(records), "the records come after it and go all the same"
    assert storage.exists(another), "another model's files stay"
    assert log.events == [
        ("geometry_file_left", {"model_id": model, "storage_key": held, "error_type": "PermissionError"})
    ]
