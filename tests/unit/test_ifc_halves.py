# This file was generated with the assistance of an AI coding tool.
"""The whole check in two shares says what the check in one says, and is shared only where there is room."""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from dataregium.ifcgraph import service as service_module
from dataregium.ifcgraph.halves import MAX_REPORTED, SHARES, joined
from dataregium.ifcgraph.service import IfcGraphService, _beside, _together
from dataregium.storage import LocalStorage
from tests.conftest import test_settings as make_settings

MODEL = Path(__file__).parents[1] / "fixtures" / "three_walls_gtin.ifc"


def _said(*command: str) -> dict[str, Any]:
    done = subprocess.run(  # noqa: S603 - this Python and its own modules
        [sys.executable, "-m", *command], capture_output=True, text=True, encoding="utf-8"
    )
    assert done.returncode in (0, 1), done.stderr[-1000:]
    return json.loads(re.sub(r"0x[0-9A-Fa-f]+", "0x", done.stdout))  # an address in a rule's message is of the run


def _both(path: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    pytest.importorskip("ifcopenshell")
    with ThreadPoolExecutor() as pool:
        whole = pool.submit(_said, "ifc_db.validation", str(path), "--report")
        shares = [pool.submit(_said, "dataregium.ifcgraph.halves", str(path), share) for share in SHARES]
    return whole.result(), shares[0].result(), shares[1].result()


def test_the_shares_say_together_what_the_whole_check_says(tmp_path: Path) -> None:
    text = MODEL.read_text(encoding="utf-8")
    wall = re.search(r"IFCWALLSTANDARDCASE\('([^']+)'", text)
    assert wall is not None
    broken = tmp_path / "broken.ifc"  # a GlobalId that is none, and a project without the name its rule asks for
    text = text.replace(wall.group(1), "not a GlobalId", 1)
    text = re.sub(r"(IFCPROJECT\('[^']+',(?:#\d+|\$)),'[^']*'", r"\1,$", text)
    broken.write_text(text, encoding="utf-8")
    whole, schema, rules = _both(broken)
    assert schema["issue_count"] and rules["issue_count"], "each share has something to say"
    assert joined(schema, rules) == whole


def test_a_schema_nobody_knows_is_told_once(tmp_path: Path) -> None:
    strange = tmp_path / "strange.ifc"
    strange.write_text(
        re.sub(r"FILE_SCHEMA\(\('[^']+'\)\)", "FILE_SCHEMA(('IFC99'))", MODEL.read_text("utf-8")), "utf-8"
    )
    whole, schema, rules = _both(strange)
    assert whole["issue_count"] and joined(schema, rules) == whole


def test_a_long_report_is_cut_as_the_whole_one_is() -> None:
    one = {
        "ruleset": "r",
        "issue_count": MAX_REPORTED,
        "error_count": 1,
        "truncated": False,
        "issues": [1] * MAX_REPORTED,
    }
    both = joined(one, {**one, "issue_count": 2, "issues": [2, 2]})
    assert both["truncated"] and both["issue_count"] == MAX_REPORTED + 2 and both["issues"] == one["issues"]


@pytest.mark.parametrize(
    ("room", "asked"), [(1, ["ifc_db.validation"]), (2, ["schema", "rules"]), (4, ["schema", "rules"])]
)
async def test_the_check_is_shared_where_there_is_room(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, room: int, asked: list[str]
) -> None:
    settings = make_settings(tmp_path, ifcgraph_enabled=True)
    service = IfcGraphService(object(), LocalStorage(tmp_path), settings)  # type: ignore[arg-type]
    ran: list[str] = []

    async def process(command: list[Any], what: str, answers: tuple[int, ...] = (0,)) -> str:
        assert "--memory-mb" in command and answers == (0, 1)
        ran.append(command[4] if command[2] == "dataregium.ifcgraph.halves" else command[2])
        return json.dumps({"ruleset": "r", "issue_count": 0, "error_count": 0, "truncated": False, "issues": []})

    monkeypatch.setattr(service, "_in_a_process", process)
    monkeypatch.setattr(service_module, "at_once", lambda source, most: min(room, most))
    model = tmp_path / "model.ifc"
    with model.open("wb") as file:
        file.truncate(service_module.SHARED_FROM_BYTES)
    assert (await service._validation(model))["issue_count"] == 0 and ran == asked


def test_a_small_file_has_one_worker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service_module, "at_once", lambda source, most: most)
    small = tmp_path / "small.ifc"
    small.write_bytes(b"ISO-10303-21;")
    assert _beside(small, 4) == 1 and _beside(tmp_path / "none.ifc", 4) == 1


async def test_nothing_goes_on_after_the_other_failed() -> None:
    ended: list[str] = []

    async def slow() -> None:
        await asyncio.sleep(0.01)
        ended.append("slow")

    async def fails() -> None:
        raise ValueError("its own")

    with pytest.raises(ValueError, match="its own"):
        await _together(fails(), slow())
    assert ended == ["slow"], "a late one would write to a trial that is over"


@pytest.mark.parametrize("room", [1, 4])
async def test_the_steps_of_a_trial_give_the_same_with_and_without_room(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, room: int
) -> None:
    monkeypatch.setattr(service_module, "_beside", lambda source, most: room)
    order: list[str] = []

    async def step(name: str, seconds: float) -> str:
        await asyncio.sleep(seconds)
        order.append(name)
        return name

    assert await IfcGraphService._one_or_both(tmp_path, step("quick", 0.02), step("check", 0)) == ["quick", "check"]
    assert order == (["quick", "check"] if room == 1 else ["check", "quick"])
