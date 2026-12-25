# This file was generated with the assistance of an AI coding tool.
"""A rule of buildingSMART's that never tried the file is said not to have run, and is not a rule the file kept to."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("ifc_db", reason="the ifc-db extra is not installed")
from ifc_db.gherkin import CannotRun

from dataregium.ifcgraph.rules import NOT_TRIED, outcomes_of

GHERKIN_ENV = os.environ.get("DATAREGIUM_TEST_GHERKIN_ENV", "")


def _feature(name: str, status: str, **said: list[dict[str, Any]]) -> dict[str, Any]:
    packed = {key: [{"data": base64.b64encode(json.dumps(value).encode()).decode()}] for key, value in said.items()}
    return {"name": f"{name} - words", "status": status, "elements": [packed]}


def _report(tmp_path: Path, *features: dict[str, Any]) -> Path:
    path = tmp_path / "report.json"
    path.write_text(json.dumps(features), encoding="utf-8")
    return path


def test_a_rule_that_failed_without_a_word_is_said_not_to_have_run(tmp_path: Path) -> None:
    found = {"severity": "Error", "inst": 7}
    raised = {"error_type": "KeyError"}
    outcomes, caught = outcomes_of(
        _report(
            tmp_path,
            _feature("AAA001", "passed"),
            _feature("BBB001", "failed", validation_outcomes=[found]),
            _feature("CCC001", "failed", caught_exceptions=[raised]),
            _feature("DDD001", "failed"),
            _feature("EEE001", "skipped"),
        )
    )
    assert outcomes == [{**found, "rule": "BBB001"}]
    assert caught == [{**raised, "rule": "CCC001"}, {"rule": "DDD001", "error_type": NOT_TRIED}]


def test_a_file_no_rule_could_try_has_no_answer(tmp_path: Path) -> None:
    with pytest.raises(CannotRun):
        outcomes_of(_report(tmp_path, _feature("AAA001", "failed"), _feature("EEE001", "skipped")))
    with pytest.raises(CannotRun):
        outcomes_of(_report(tmp_path))


@pytest.mark.skipif(not GHERKIN_ENV, reason="DATAREGIUM_TEST_GHERKIN_ENV names no environment for ifc-gherkin-rules")
def test_the_installed_rules_give_no_answer_on_what_they_cannot_open(tmp_path: Path) -> None:
    command = [sys.executable, "-m", "dataregium.ifcgraph.rules", str(tmp_path / "none.ifc"), "--env", GHERKIN_ENV]
    done = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603
    assert done.returncode == 2 and done.stdout == "" and "no rule could try the file" in done.stderr


@pytest.mark.skipif(not GHERKIN_ENV, reason="DATAREGIUM_TEST_GHERKIN_ENV names no environment for ifc-gherkin-rules")
def test_the_rules_in_shares_find_the_same_in_the_same_order(tmp_path: Path) -> None:
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    from tests.unit.test_ifcgraph_elements import broken

    command = [sys.executable, "-m", "dataregium.ifcgraph.rules", str(broken(tmp_path)), "--env", GHERKIN_ENV]
    answers = []
    for parts in ("1", "3"):
        done = subprocess.run([*command, "--parts", parts], capture_output=True, text=True, check=False)  # noqa: S603
        assert done.returncode == 1, done.stderr
        answers.append(json.loads(done.stdout))
    assert answers[0] == answers[1] and answers[0]["issue_count"] > 0
