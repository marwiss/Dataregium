# This file was generated with the assistance of an AI coding tool.
"""The quick word on a change (F802 a): what it broke, and not what was broken before. That a trial carries it is
proved against a database in ``tests/integration/test_ifc_proposal.py``."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import FIXTURES_DIR

pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
MODEL = FIXTURES_DIR / "three_walls_gtin.ifc"


def test_only_what_the_change_broke_is_told(tmp_path: Path) -> None:
    import ifcopenshell

    from dataregium.ifcgraph.quick import quick

    model = ifcopenshell.open(str(MODEL))
    first, second = model.by_type("IfcWall")[:2]
    second.OwnerHistory = None  # an attribute IFC2X3 requires, which the file lacked before the change
    base, changed = tmp_path / "base.ifc", tmp_path / "changed.ifc"
    model.write(str(base))
    first.Name = second.Name = "Renamed"
    model.write(str(changed))
    said = quick(base, changed)
    assert said["ok"] is True and said["errors"] == 0 and said["findings"] == [] and said["why"] is None
    assert 0 < said["checked"] < said["instances"]

    first.OwnerHistory = None
    model.write(str(changed))
    said = quick(base, changed)
    assert said["ok"] is False and said["errors"] >= 1
    assert {finding["id"] for finding in said["findings"]} == {first.id()}


def test_the_worker_answers_in_json_and_says_when_it_cannot(tmp_path: Path) -> None:
    command = [sys.executable, "-m", "dataregium.ifcgraph.quick", str(MODEL)]
    done = subprocess.run([*command, str(MODEL)], capture_output=True, timeout=120, check=True)  # noqa: S603
    assert json.loads(done.stdout)["errors"] == 0
    lost = subprocess.run([*command, str(tmp_path / "none.ifc")], capture_output=True, timeout=120, check=False)  # noqa: S603
    assert lost.returncode == 2 and "error" in json.loads(lost.stderr.splitlines()[-1])
