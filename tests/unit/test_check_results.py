# This file was generated with the assistance of an AI coding tool.
"""The checks' results kept by content (F293 a, step 2): what the key depends on, and when a result is kept."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")

from dataregium.ifcgraph import service as service_module
from dataregium.ifcgraph.service import IfcGraphService
from dataregium.storage import LocalStorage
from dataregium.store.jobs import check_results
from dataregium.store.jobs.validations import PRECHECK_SECONDS
from tests.conftest import test_settings as make_settings


class Kept:
    """The table, in memory."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], tuple[dict[str, Any], int]] = {}


def _service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **extra: Any) -> tuple[IfcGraphService, Kept, list[str]]:
    settings = make_settings(tmp_path, ifcgraph_enabled=True, **extra)
    service = IfcGraphService(object(), LocalStorage(tmp_path), settings)  # type: ignore[arg-type]
    service.postgres = object()  # type: ignore[assignment]
    kept, ran = Kept(), []

    async def find(_: Any, project_id: str, key: str) -> dict[str, Any] | None:
        return kept.rows.get((project_id, key), (None, 0))[0]

    async def keep(_: Any, project_id: str, key: str, fields: dict[str, Any], seconds: int) -> None:
        kept.rows[(project_id, key)] = (fields, seconds)

    async def none(*_: Any, **__: Any) -> Any:
        return None

    async def no_ids(_: str) -> list[dict[str, Any]]:
        return []

    async def process(command: list[Any], what: str, **_: Any) -> str:
        ran.append(what)
        return json.dumps({"ruleset": "r", "issue_count": 0, "issues": [], "truncated": False})

    monkeypatch.setattr(check_results, "find", find)
    monkeypatch.setattr(check_results, "keep", keep)
    monkeypatch.setattr(service, "_in_a_process", process)
    monkeypatch.setattr(service, "_ids_documents", no_ids)
    for name in ("_gherkin", "_bsdd"):
        monkeypatch.setattr(service, name, none)
    service.storage.write_bytes("documents/a.ifc", b"ISO-10303-21;")
    service.storage.write_bytes("proposals/b.ifc", b"ISO-10303-21;")
    service.storage.write_bytes("documents/c.ifc", b"ISO-10303-21; ")
    return service, kept, ran


async def test_what_a_precheck_found_is_gone_with_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service, kept, _ = _service(tmp_path, monkeypatch, rooms_enabled=False)
    service.storage.write_bytes("prechecks/d.ifc", b"ISO-10303-21;  ")
    await service._run_checks("prechecks/d.ifc", "d.ifc", "p1")
    assert [seconds for _, seconds in kept.rows.values()] == [PRECHECK_SECONDS]


async def test_the_same_content_is_checked_once_in_a_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service, kept, ran = _service(tmp_path, monkeypatch, rooms_enabled=False)
    first = await service._run_checks("proposals/b.ifc", "proposal.ifc", "p1")
    assert await service._run_checks("documents/a.ifc", "a.ifc", "p1") == first and len(ran) == 1
    await service._run_checks("documents/c.ifc", "c.ifc", "p1")
    assert len(ran) == 2, "another content"
    await service._run_checks("documents/a.ifc", "a.ifc", "p2")
    assert len(ran) == 3, "another project never gets the result"
    await service._run_checks("documents/a.ifc", "a.ifc", None)
    assert len(ran) == 4 and len(kept.rows) == 3
    assert {seconds for _, seconds in kept.rows.values()} == {check_results.KEPT_SECONDS}


async def test_the_key_follows_what_checks_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service, _, _ = _service(tmp_path, monkeypatch, rooms_enabled=False)
    path = service.storage.path("documents/a.ifc")
    keys = [await service._check_key("p1", path), await service._check_key("p2", path)]
    monkeypatch.setattr(service_module, "__version__", "0.0.0")
    keys.append(await service._check_key("p1", path))
    service.storage.write_bytes("documents/a.ifc", b"another")
    keys.append(await service._check_key("p1", path))
    assert len(set(keys)) == len(keys) and None not in keys
    assert await service._check_key("p1", path.with_name("gone.ifc")) is None, "nothing is kept"


async def test_a_check_that_could_not_run_is_not_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service, kept, ran = _service(tmp_path, monkeypatch, bsdd_enabled=True, rooms_enabled=True)

    async def down(*_: Any) -> dict[str, Any]:
        check = {"name": "bsdd", "state": "failed", "ruleset": "b", "issue_count": 0}
        return {"check": check, "issues": [], "error_count": 0, "truncated": False}

    async def no_rooms(_: Path) -> None:
        return None

    async def rooms(_: Path) -> dict[str, Any]:
        return {"storeys": []}

    async def answered(*_: Any) -> dict[str, Any]:
        return await down() | {"check": {"name": "bsdd", "state": "done", "ruleset": "b", "issue_count": 0}}

    monkeypatch.setattr(service, "_rooms", rooms)
    monkeypatch.setattr(service, "_bsdd", down)
    await service._run_checks("documents/a.ifc", "a.ifc", "p1")
    monkeypatch.setattr(service, "_bsdd", answered)
    monkeypatch.setattr(service, "_rooms", no_rooms)
    await service._run_checks("documents/a.ifc", "a.ifc", "p1")
    monkeypatch.setattr(service, "_rooms", rooms)
    await service._run_checks("documents/a.ifc", "a.ifc", "p1", rooms=False)
    assert kept.rows == {} and len(ran) == 3, "bSDD was out of reach, the rooms failed, or were not asked for"
    await service._run_checks("documents/a.ifc", "a.ifc", "p1")
    assert [seconds for _, seconds in kept.rows.values()] == [check_results.ASKED_SECONDS]
