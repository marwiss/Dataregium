# This file was generated with the assistance of an AI coding tool.
"""What a merge left that does not follow the forms: the worker's answer, the task that fills it in, and the metadata.
That a merged version gets it is proved against a database in ``tests/integration/test_stale_values.py``."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from dataregium.ifcgraph import leftovers
from dataregium.ifcgraph.worker_errors import TimedOut, WorkerFailed
from dataregium.store.jobs import stale_values
from tests.measured_wall_support import models

pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")


def test_the_worker_names_the_elements_and_nothing_else_of_them(tmp_path: Path) -> None:
    wall, plain, measured, raised, both = models()
    paths = {name: tmp_path / f"{name}.ifc" for name in ("plain", "measured", "raised", "both")}
    for path, data in zip(paths.values(), (plain, measured, raised, both), strict=True):
        path.write_bytes(data)

    def said(before: str, merged: str) -> Any:
        command = [sys.executable, "-m", "dataregium.ifcgraph.stale", str(paths[before]), str(paths[merged])]
        return json.loads(subprocess.run(command, capture_output=True, timeout=120, check=True).stdout)  # noqa: S603

    assert said("measured", "both") == {"count": 1, "elements": [wall], "untried": None, "untried_count": 0}
    assert said("plain", "measured") == {"count": 0, "elements": [], "untried": None, "untried_count": 0}
    lost = [sys.executable, "-m", "dataregium.ifcgraph.stale", str(paths["plain"]), str(tmp_path / "none.ifc")]
    assert subprocess.run(lost, capture_output=True, timeout=120, check=False).returncode == 2  # noqa: S603


def test_no_answer_is_told_with_why(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from dataregium.ifcgraph import stale

    answers: list[Any] = [{"ok": None, "why": "many", "untried": 2100}, MemoryError()]

    def core(*_: Any, **__: Any) -> Any:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr("ifc_model_ops.stale_values", core)
    assert stale.stale(tmp_path, tmp_path) == {
        "count": None,
        "elements": [],
        "untried": "many",
        "untried_count": 2100,
    }
    assert stale.main([str(tmp_path), str(tmp_path)]) == 0, "out of memory is an answer"


async def test_each_merged_version_is_read_once_whatever_comes_of_it(monkeypatch: pytest.MonkeyPatch) -> None:
    side = {"project_id": "p", "document_id": "d", "commit": None, "file_name": "m.ifc", "storage_key": "k"}
    waiting = [
        {**side, "id": name, "from_key": "k1", "from_name": "m.ifc", "from_commit": None}
        for name in ("slow", "ended", "broken", "whole")
    ]
    found = {"count": 2, "elements": ["A"], "untried": None, "untried_count": 0}
    answers: list[Any] = [
        TimedOut("over its time"),
        WorkerFailed("what the merge left behind failed (exit code -9)"),
        WorkerFailed("RuntimeError"),
        found,
    ]
    kept: dict[str, Any] = {}

    async def missing(_: Any) -> dict[str, Any] | None:
        return waiting[len(kept)] if len(kept) < len(waiting) else None

    async def keep(_: Any, version_id: str, **values: Any) -> None:
        kept[version_id] = values

    async def read(**_: Any) -> Any:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def restored(*_: Any) -> None:
        return None

    monkeypatch.setattr(stale_values, "missing", missing)
    monkeypatch.setattr(stale_values, "keep", keep)
    monkeypatch.setattr(leftovers, "restore_record", restored)
    tasks: set[asyncio.Task[None]] = set()
    service: Any = SimpleNamespace(
        settings=SimpleNamespace(merge_on=True),
        postgres=object(),
        git=None,
        storage=None,
        stale=read,
        _tasks=tasks,
        _spawn=lambda work, name: tasks.add(asyncio.create_task(work, name=name)),
    )
    leftovers.start(service)
    leftovers.start(service)
    assert len(tasks) == 1, "one task of the process reads them all"
    await asyncio.gather(*tasks)
    assert [kept[name]["untried"] for name in ("slow", "ended", "broken")] == ["limits", "limits", "unread"]
    assert kept["whole"] == found


async def test_the_metadata_says_it_only_when_it_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    rows: dict[str, Any] = {
        "whole": {"count": 0, "elements": [], "untried": None, "untried_count": 3},
        "stale": {"count": 2, "elements": ["A", "B"], "untried": None, "untried_count": 0},
        "untold": {"count": None, "elements": [], "untried": "limits", "untried_count": 0},
    }

    async def find(_: Any, version_id: str) -> Any:
        return rows.get(version_id)

    monkeypatch.setattr(stale_values, "find", find)
    service: Any = SimpleNamespace(postgres=object())

    async def named(version_id: str) -> dict[str, list[str]]:
        return {entry.name: entry.value for entry in await leftovers.metadata(service, version_id)}

    assert await named("whole") == {"ifc_stale_values": ["0"], "ifc_stale_untried_count": ["3"]}
    assert await named("stale") == {"ifc_stale_values": ["2"], "ifc_stale_elements": ["A", "B"]}
    assert await named("untold") == {"ifc_stale_untried": ["limits"]}
    assert await named("waiting") == {} and await leftovers.metadata(None, "whole") == []
