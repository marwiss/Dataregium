# This file was generated with the assistance of an AI coding tool.
"""Each version's comparison with the one before it, and an element's history out of them (F300 d), without a database;
``tests/integration/test_ifc_history.py`` proves them on PostgreSQL."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")

from ifc_db.validation import pack_report

from dataregium.ifcgraph import histories
from dataregium.ifcgraph.diff import MAX_ENTRIES, first
from dataregium.ifcgraph.service import IfcGraphService
from dataregium.storage import LocalStorage
from dataregium.store.jobs import version_diffs
from tests.conftest import FIXTURES_DIR
from tests.conftest import test_settings as make_settings

WALL = "1Xezbq735AdBO_4DerG66G"


def _row(index: int, report: dict[str, Any] | None, **more: Any) -> dict[str, Any]:
    whole = {"added": [], "removed": [], "changed": []} | (report or {})
    return {
        "version_index": index,
        "version_number": str(index),
        "commit": None,
        "creation_date": "2026-12-24T10:00:00.000Z",
        "author": "anna",
        "compared": True,
        "untold": False,
        "report": pack_report([whole]) if report is not None else None,
        **more,
    }


def test_an_element_that_went_and_came_back_has_every_step() -> None:
    wall = {"guid": WALL, "type": "IfcWall", "name": "W-12", "storey": "1"}
    moved = [{"path": "ObjectPlacement", "old": [0], "new": [1]}]
    rows = [
        _row(1, {"added": [wall]}),
        _row(2, None),
        _row(3, {"changed": [{**wall, "attributes": moved}]}),
        _row(4, {"removed": [wall]}),
        _row(5, None, compared=False),
        _row(6, None, untold=True),
        _row(7, {"added": [{**wall, "name": "W-12b"}]}),
    ]
    found = histories.steps_of(rows, WALL)
    assert [(step["version_index"], step["change"]) for step in found["steps"]] == [
        (1, "added"),
        (3, "changed"),
        (4, "removed"),
        (7, "returned"),
    ]
    assert found["steps"][1]["attributes"] == moved and found["steps"][3]["name"] == "W-12b"
    assert (found["waiting"], found["untold"]) == ([5], [6]), "what is not known is said"


def test_a_documents_first_version_adds_every_element() -> None:
    found = first(FIXTURES_DIR / "three_walls_gtin.ifc")
    assert WALL in {entry["guid"] for entry in found["added"]}
    assert (found["removed"], found["changed"], found["same"]) == ([], [], 0)


async def test_the_missing_comparisons_are_made_one_by_one_and_a_failed_one_is_not_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = make_settings(tmp_path, ifcgraph_enabled=True)
    service = IfcGraphService(object(), LocalStorage(tmp_path), settings)  # type: ignore[arg-type]
    service.postgres = object()  # type: ignore[assignment]
    base = {"project_id": "p", "document_id": "d", "commit": None, "file_name": "m.ifc"}
    old = {"from_index": 1, "from_key": "k1", "from_name": "m.ifc", "from_commit": None}
    waiting = [
        {**base, **old, "id": "v3", "storage_key": "broken"},
        {**base, **old, "id": "v2", "storage_key": "k2"},
        {**base, "id": "v1", "storage_key": "k1", "from_index": None},
    ]
    kept: list[tuple[Any, ...]] = []
    asked: list[tuple[Any, Any]] = []

    async def missing(_: Any) -> dict[str, Any] | None:
        return waiting[len(kept)] if len(kept) < len(waiting) else None

    async def keep(_: Any, *values: Any) -> None:
        kept.append(values)

    async def diff(*, a: Any, b: Any, whole: bool) -> dict[str, Any]:
        assert whole, "a history has no holes"
        asked.append((a, b))
        if b[0] == "broken":
            raise RuntimeError("no such file")
        return {"added": [{"guid": WALL}], "removed": [], "changed": []}

    monkeypatch.setattr(version_diffs, "missing", missing)
    monkeypatch.setattr(version_diffs, "keep", keep)
    monkeypatch.setattr(service, "diff", diff)
    histories.start(service)
    histories.start(service)
    assert len(service._tasks) == 1, "one task of the process makes them all"
    await asyncio.gather(*service._tasks)
    await service.shutdown()
    assert asked == [(("k1", "m.ifc"), (key, "m.ifc")) for key in ("broken", "k2")] + [(None, ("k1", "m.ifc"))]
    assert [
        (version, index, guids, report is None, error is None) for version, index, guids, report, error in kept
    ] == [
        ("v3", 1, [], True, False),
        ("v2", 1, [WALL], False, True),
        ("v1", None, [WALL], False, True),
    ]


async def test_a_kept_comparison_is_cut_as_an_answer_is(monkeypatch: pytest.MonkeyPatch) -> None:
    many = [{"guid": str(n)} for n in range(MAX_ENTRIES + 1)]
    report = {"added": many, "removed": [], "changed": [], "unplaced": many, "shared": [], "truncated": False}

    async def find(_: Any, version_id: str, from_index: int) -> str | None:
        return pack_report([report]) if (version_id, from_index) == ("v2", 1) else None

    monkeypatch.setattr(version_diffs, "find", find)
    service: Any = SimpleNamespace(postgres=object())
    a, b = (SimpleNamespace(document_id="d", version_id=f"v{n}", version_index=n) for n in (1, 2))
    found = await histories.kept(service, a, b)
    assert found is not None and found["truncated"] and len(found["added"]) == MAX_ENTRIES
    assert found["unplaced_count"] == MAX_ENTRIES + 1 and "added_count" not in found
    assert await histories.kept(service, b, a) is None, "the other way round is computed"
    assert await histories.kept(SimpleNamespace(postgres=None), a, b) is None  # type: ignore[arg-type]
