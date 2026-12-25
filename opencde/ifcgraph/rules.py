# This file was generated with the assistance of an AI coding tool.
"""buildingSMART's rules on one file, as ``python -m ifc_db.gherkin``, but a rule that never came to try the file is said
not to have run: the rules leave the same empty report of a file they could not open as of one without a fault.

``--parts`` tries that many shares of the rules at the same time. Every rule reads the file on its own, so the findings
are the same; each share is a process that holds the file."""

from __future__ import annotations

import argparse
import json
import subprocess  # nosec B404  # behave in the pinned environment
import sys
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

from ifc_db import gherkin
from ifc_db.gherkin_install import python_of
from ifc_db.worker import keep_stdout_for_the_answer

NOT_TRIED = "the rule stopped before it tried the file"
_read = gherkin.outcomes_of


def outcomes_of(report: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The outcomes and what the rules raised, and among the latter each rule that failed without saying anything.
    :class:`~ifc_db.gherkin.CannotRun` when no rule tried the file."""
    outcomes, caught = _read(report)
    said = {entry["rule"] for entry in (*outcomes, *caught)}
    states: dict[str, set[str]] = {}
    for feature in json.loads(report.read_text(encoding="utf-8")):
        rule = str(feature.get("name", "")).split(" ", 1)[0]
        states.setdefault(rule, set()).add(str(feature.get("status")))
    silent = sorted(rule for rule, found in states.items() if "failed" in found and rule not in said)
    if not any("passed" in found for found in states.values()) and not said:
        raise gherkin.CannotRun("no rule could try the file")
    return outcomes, [*caught, *({"rule": rule, "error_type": NOT_TRIED} for rule in silent)]


def run_parts(env: Path, path: Path, report: Path, timeout: float, *, parts: int) -> None:
    """``gherkin.run_rules`` in shares, whose reports become one in the order of a single run."""
    run = env / "run"
    features = sorted(found.relative_to(run).as_posix() for found in (run / "features").rglob("*.feature"))
    shares = [share for share in (features[start::parts] for start in range(parts)) if share]
    reports = [report.with_name(f"part-{number}.json") for number in range(len(shares))]

    def one(share: list[str], part: Path) -> None:
        command = [str(python_of(env / "venv")), "-m", "behave", "--tags=-disabled", "--define", f"input={path}"]
        for setting in ("execution_mode=ExecutionMode.TESTING", "max_outcomes_per_rule=0", "purepythonparser=False"):
            command += ["--define", setting]
        command += ["-f", "outcome_embedding_json", "-o", str(part), *share]
        subprocess.run(  # noqa: S603  # nosec B603  # the pinned interpreter, arguments of our own
            command, cwd=run, capture_output=True, timeout=timeout, check=False, env=gherkin._clean_environment()
        )

    with ThreadPoolExecutor(len(shares) or 1) as pool:
        try:
            list(pool.map(one, shares, reports))
        except subprocess.TimeoutExpired as exc:
            raise gherkin.CannotRun(f"the rules took longer than {timeout:.0f} s") from exc
    try:
        whole = [feature for part in reports for feature in json.loads(part.read_text(encoding="utf-8"))]
    except (OSError, ValueError) as exc:
        raise gherkin.CannotRun("the rules left no report") from exc
    whole.sort(key=lambda feature: str(feature.get("location")).rpartition(":")[0])
    report.write_text(json.dumps(whole), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--parts", type=int, choices=range(1, 5), default=1)
    ours, rest = parser.parse_known_args(argv)
    if ours.parts > 1:
        gherkin.run_rules = partial(run_parts, parts=ours.parts)
    gherkin.outcomes_of = outcomes_of  # ty: ignore[invalid-assignment]
    return gherkin.main(rest)


if __name__ == "__main__":
    keep_stdout_for_the_answer()
    sys.exit(main())
