# This file was generated with the assistance of an AI coding tool.
"""A working copy's model held by a worker between an AI's calls (F210 c): read once, the edits written when the calls
pause, before a proposal and when the copy is let go, none beyond the most, and a worker that ends started again from
the file with an answer that says what may be lost."""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

ifcopenshell = pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
pytest.importorskip("ifcmcp", reason="IfcMCP is not installed")

from dataregium.ifcgraph import mcp_worker, residents  # noqa: E402
from dataregium.ifcgraph.residents import CopyLost, Residents  # noqa: E402
from dataregium.ifcgraph.turns import FairTurns  # noqa: E402
from tests.conftest import FIXTURES_DIR  # noqa: E402

MODEL = FIXTURES_DIR / "three_walls_gtin.ifc"
WALL = ifcopenshell.open(str(MODEL)).by_type("IfcWall")[0].id()


def _copy(tmp_path: Path, name: str = "copy.ifc") -> Path:
    copy = tmp_path / name
    shutil.copyfile(MODEL, copy)
    return copy


def _asked(tool: str, arguments: dict[str, Any], *, write: bool = False) -> dict[str, Any]:
    return {"tool": tool, "arguments": arguments, "write": write, "max_step_id": 5000, "proposer": "anna",
            "budget": 200_000}  # fmt: skip


def _rename(name: str, product: int = WALL) -> dict[str, Any]:
    return {"function_path": "attribute.edit_attributes", "params": {"product": product, "attributes": {"Name": name}}}


def _name(path: Path) -> str:
    return str(ifcopenshell.open(str(path)).by_id(WALL).Name)


def test_the_held_model_writes_an_edit_after_its_answer_and_forgets_one_that_failed(tmp_path: Path) -> None:
    copy = _copy(tmp_path)
    held = mcp_worker.Held(copy)
    mcp_worker.run(copy, "ifc_edit", _rename("Held"), write=True, max_step_id=5000, proposer="anna", held=held)
    assert held.unwritten and _name(copy) != "Held", "written after the answer, not before"
    held.write_back()
    assert not held.unwritten and _name(copy) == "Held"
    model = held.model
    info = mcp_worker.run(copy, "ifc_info", {"element_id": WALL}, write=False, max_step_id=0, proposer="", held=held)
    assert "Held" in json.dumps(info, default=str) and held.model is model, "read from the model held"
    failed = mcp_worker.run(copy, "ifc_edit", _rename("Lost", 999_999), write=True, max_step_id=5000,
                            proposer="anna", held=held)  # fmt: skip
    assert isinstance(failed, dict) and failed.get("ok") is False, failed
    assert held.model is None and not held.unwritten, "the next call opens the file again"


def _held_with_an_edit(copy: Path) -> tuple[mcp_worker.Held, str]:
    """A held copy with an edit the AI has been told is made, not yet on the file, and the model as text."""
    held = mcp_worker.Held(copy)
    mcp_worker.run(copy, "ifc_edit", _rename("Kept"), write=True, max_step_id=5000, proposer="anna", held=held)
    assert held.unwritten
    return held, held.model.to_string()


def _without_the_header(text: str) -> str:
    return text.split("DATA;", 1)[1]


def test_an_edit_that_fails_leaves_the_edits_before_it(tmp_path: Path) -> None:
    copy = _copy(tmp_path)
    held, before = _held_with_an_edit(copy)
    failed = mcp_worker.run(copy, "ifc_edit", _rename("Lost", 999_999), write=True, max_step_id=5000,
                            proposer="anna", held=held)  # fmt: skip
    assert isinstance(failed, dict) and failed.get("ok") is False, failed
    assert held.model is not None and _without_the_header(held.model.to_string()) == _without_the_header(before)
    held.write_back()
    assert _name(copy) == "Kept", "the edit the AI was told is made"


def test_an_edit_that_fails_half_way_is_taken_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import ifcopenshell.api.root
    from ifcmcp.core import IfcSession

    copy = _copy(tmp_path)
    held, before = _held_with_an_edit(copy)

    def half(self: Any, **_: Any) -> dict[str, Any]:
        wall = self.model.by_type("IfcWall")[0]
        wall.Name = "Half"
        self.model.by_type("IfcProject")[0].Description = "Half"
        ifcopenshell.api.root.create_entity(self.model, ifc_class="IfcDoor", name="Half")
        ifcopenshell.api.root.remove_product(self.model, product=self.model.by_type("IfcWall")[1])
        return {"ok": False, "error": "half way"}

    monkeypatch.setattr(IfcSession, "ifc_edit", half)
    mcp_worker.run(copy, "ifc_edit", _rename("Half"), write=True, max_step_id=5000, proposer="anna", held=held)
    assert _without_the_header(held.model.to_string()) == _without_the_header(before)
    held.write_back()
    assert _name(copy) == "Kept"


async def test_a_worker_keeps_the_edit_before_one_that_fails(tmp_path: Path) -> None:
    copy, starting = _copy(tmp_path), FairTurns(1)
    held = Residents(most=1, least_bytes=0, memory_mb=4096, timeout=60)
    try:
        for name, product in (("Kept", WALL), ("Lost", 999_999)):
            assert await held.call(copy, _asked("ifc_edit", _rename(name, product), write=True), starting) is not None
        async with held.settled(copy):
            assert _name(copy) == "Kept", "what a proposal of the copy reads"
    finally:
        await held.close()


def test_edits_that_cannot_be_kept_are_said_to_be_lost(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from ifcmcp.core import IfcSession

    copy = _copy(tmp_path)
    held, _ = _held_with_an_edit(copy)

    def past_the_record(self: Any, **_: Any) -> dict[str, Any]:
        transaction, self.model.transaction = self.model.transaction, None  # below what is recorded
        self.model.create_entity("IfcCartesianPoint", (0.0, 0.0, 0.0))
        self.model.transaction = transaction
        return {"ok": False, "error": "half way"}

    monkeypatch.setattr(IfcSession, "ifc_edit", past_the_record)
    with pytest.raises(mcp_worker.EditsLost, match="read it again"):
        mcp_worker.run(copy, "ifc_edit", _rename("Half"), write=True, max_step_id=5000, proposer="anna", held=held)
    assert held.model is None and not held.unwritten and _name(copy) != "Kept"


def test_only_a_large_copy_is_held_and_none_when_off(tmp_path: Path) -> None:
    copy = _copy(tmp_path)
    assert Residents(most=1, least_bytes=0, memory_mb=4096, timeout=60).wants(copy)
    assert not Residents(most=1, least_bytes=copy.stat().st_size + 1, memory_mb=4096, timeout=60).wants(copy)
    assert not Residents(most=0, least_bytes=0, memory_mb=4096, timeout=60).wants(copy)
    assert not Residents(most=1, least_bytes=0, memory_mb=4096, timeout=60).wants(tmp_path / "gone.ifc")


async def test_a_copy_keeps_its_worker_and_one_that_ends_starts_again(tmp_path: Path) -> None:
    copy, other = _copy(tmp_path), _copy(tmp_path, "other.ifc")
    held, starting = Residents(most=1, least_bytes=0, memory_mb=4096, timeout=120), FairTurns()
    try:
        walls = await held.call(copy, _asked("ifc_select", {"query": "IfcWall"}), starting)
        assert walls is not None and len(walls["result"]) == 3 and held.holds(copy)
        process = held._held[str(copy)].process
        edited = await held.call(copy, _asked("ifc_edit", _rename("Held"), write=True), starting)
        assert edited is not None and "error" not in edited, edited
        info = await held.call(copy, _asked("ifc_info", {"element_id": WALL}), starting)
        assert "Held" in json.dumps(info) and held._held[str(copy)].process is process, "the same worker"
        assert _name(copy) != "Held", "in memory until the calls pause"
        async with held.settled(copy):
            assert _name(copy) == "Held", "on the file once settled"
        assert await held.call(other, _asked("ifc_summary", {}), starting) is None, "no room: a worker per call"
        refused = await held.call(copy, _asked("ifc_edit", _rename("No")), starting)
        assert refused is not None and refused.get("refused") is True, "an edit needs write, as per call"

        await held.call(copy, _asked("ifc_edit", _rename("Unwritten"), write=True), starting)
        process.kill()
        await process.wait()
        with pytest.raises(CopyLost, match="may be lost"):
            await held.call(copy, _asked("ifc_summary", {}), starting)
        assert not held.holds(copy)
        again = await held.call(copy, _asked("ifc_info", {"element_id": WALL}), starting)
        assert again is not None and "Held" in json.dumps(again), "opened again from the file, as last written"
        assert "Unwritten" not in json.dumps(again)
        process = held._held[str(copy)].process
        process.kill()
        await process.wait()
        with pytest.raises(CopyLost, match="opens the copy again"):
            await held.call(copy, _asked("ifc_summary", {}), starting)
    finally:
        await held.close()
    assert not held.holds(copy)


async def test_the_edits_are_written_when_the_calls_pause_and_when_a_copy_is_let_go(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy, other, third = _copy(tmp_path), _copy(tmp_path, "other.ifc"), _copy(tmp_path, "third.ifc")
    held, starting = Residents(most=3, least_bytes=0, memory_mb=4096, timeout=120), FairTurns()
    monkeypatch.setattr(residents, "QUIET_SECONDS", 0.5)
    try:
        await held.call(third, _asked("ifc_edit", _rename("Quiet"), write=True), starting)
        for _ in range(120):
            if _name(third) == "Quiet":
                break
            await asyncio.sleep(0.5)
        assert _name(third) == "Quiet", "written once the calls paused"
        await held.call(third, _asked("ifc_edit", _rename("Never"), write=True), starting)
        ended = held._held[str(third)].process
        ended.kill()
        await ended.wait()
        for _ in range(120):
            if not held.holds(third):
                break
            await asyncio.sleep(0.5)
        with pytest.raises(CopyLost, match="may be lost"):
            await held.call(third, _asked("ifc_summary", {}), starting)  # found by the write in the background
        assert _name(third) == "Quiet"
        await held.call(copy, _asked("ifc_edit", _rename("Last"), write=True), starting)
        await held.call(other, _asked("ifc_summary", {}), starting)
        process = held._held[str(copy)].process
        await held.drop(other)
        assert not held.holds(other) and held.holds(copy)
        monkeypatch.setattr(residents, "IDLE_SECONDS", 0)
        for _ in range(120):  # a copy whose quiet write holds its lock is skipped until the write is done
            await held.reap()
            if not held.holds(copy) and not held.holds(third):
                break
            await asyncio.sleep(0.5)
        assert not held.holds(copy) and not held.holds(third)
        assert await asyncio.wait_for(process.wait(), timeout=60) == 0, "it ended as stdin closed"
        await asyncio.wait_for(asyncio.gather(*held._closing), timeout=60)  # the server moves its last write in after
        assert _name(copy) == "Last"
    finally:
        await held.close()


async def test_the_worker_writes_in_its_own_folder_and_the_server_moves_the_file_in(tmp_path: Path) -> None:
    """Shut in with Landlock where the system has it, the worker writes beside nothing but its own folder."""
    copy = _copy(tmp_path)
    held, starting = Residents(most=1, least_bytes=0, memory_mb=4096, timeout=120), FairTurns()
    try:
        await held.call(copy, _asked("ifc_edit", _rename("Moved"), write=True), starting)
        worker = held._held[str(copy)]
        assert worker.folder.is_dir() and not worker.written.exists(), "in memory until the calls pause"
        async with held.settled(copy):
            assert worker.written.is_file() and _name(copy) == "Moved"
        beside = await asyncio.to_thread(lambda: sorted(p.name for p in tmp_path.iterdir()))
        assert beside == ["copy.ifc"], "nothing left beside the copy"
        await held.call(copy, _asked("ifc_edit", _rename("Last"), write=True), starting)
    finally:
        await held.close()
    assert _name(copy) == "Last", "the last edit, written as the worker ended, moved in"
    assert not worker.folder.exists()
