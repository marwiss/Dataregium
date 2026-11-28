# This file was generated with the assistance of an AI coding tool.
"""The boundary between the core and the modules (ADR 0033, F216 c): the core imports no module's package.

The core is everything under ``opencde`` outside the modules' packages. Today's crossings are listed below, each to be
replaced by a hook a module gives; a new one fails, and so does a listed one that is gone, so that the list only
shrinks. Step 8.0 is done when it is empty.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2] / "opencde"

#: The packages of the OpenCDE module (``cde``): the official APIs and the extensions beside them.
MODULES = {
    "cde": (
        "opencde.cde",
        "opencde.foundation",
        "opencde.bcf",
        "opencde.documents",
        "opencde.ifcgraph",
        "opencde.mcp",
        "opencde.repos",
        "opencde.store.documents",
        "opencde.store.bcf",
        "opencde.store.jobs",
    ),
}

#: The core's imports of a module's package that are still there (file → imported modules).
CROSSINGS: dict[str, set[str]] = {
    "opencde.accounts.routes_remote": {"opencde.repos.remote"},
    "opencde.accounts.routes_teams": {"opencde.store.documents.versions"},
    "opencde.admin.api": {"opencde.ifcgraph"},
    "opencde.admin.doctor": {"opencde.repos.git", "opencde.repos.merge"},
    "opencde.admin.queries": {
        "opencde.store.bcf.postgres",
        "opencde.store.documents.postgres",
        "opencde.store.jobs.postgres",
    },
    "opencde.admin.routes_projects": {"opencde.ifcgraph.maintenance"},
    "opencde.backup": {"opencde.repos.git"},
    "opencde.bootstrap": {"opencde.store.jobs.postgres"},
    "opencde.capabilities": {
        "opencde.documents.changes",
        "opencde.foundation.routes",
        "opencde.ifcgraph.diff",
        "opencde.ifcgraph.gltf",
        "opencde.ifcgraph.queries",
        "opencde.mcp.protocol",
    },
    "opencde.cli": {
        "opencde.ifcgraph.maintenance",
        "opencde.ifcgraph.service",
        "opencde.repos.git",
        "opencde.repos.migrate",
    },
    "opencde.deps": {"opencde.repos.git"},
    "opencde.graph.schema": {"opencde.store.jobs.conversions"},
    "opencde.seed": {
        "opencde.bcf.schemas",
        "opencde.documents.assembly",
        "opencde.ifcgraph.service",
        "opencde.store.bcf.postgres",
        "opencde.store.documents.postgres",
        "opencde.store.documents.versions",
    },
    "opencde.store.accounts.postgres": {"opencde.ifcgraph.maintenance", "opencde.repos.git"},
    "opencde.store.accounts.projects": {"opencde.ifcgraph.maintenance"},
    "opencde.store.protocols": {
        "opencde.bcf.schemas",
        "opencde.documents.schemas",
        "opencde.documents.validation",
        "opencde.store.bcf.viewpoints",
        "opencde.store.documents.sessions",
        "opencde.store.documents.versions",
        "opencde.store.jobs.drafts",
    },
}


def _dotted(path: Path) -> str:
    parts = path.relative_to(ROOT.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _in_module(name: str) -> bool:
    return any(
        name == package or name.startswith(f"{package}.") for packages in MODULES.values() for package in packages
    )


def _crossings() -> dict[str, set[str]]:
    """Each core file's imports of a module's package, by the imported module's name."""
    found: dict[str, set[str]] = {}
    for path in sorted(ROOT.rglob("*.py")):
        here = _dotted(path)
        if _in_module(here):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
                target = node.module
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
                target = next((name for name in names if _in_module(name)), "")
            else:
                continue
            if any(_in_module(name) for name in names):
                found.setdefault(here, set()).add(target)
    return found


@pytest.fixture(scope="module")
def crossings() -> dict[str, set[str]]:
    return _crossings()


def test_the_core_imports_no_new_module_package(crossings: dict[str, set[str]]) -> None:
    new = {here: targets - CROSSINGS.get(here, set()) for here, targets in crossings.items()}
    new = {here: sorted(targets) for here, targets in new.items() if targets}
    assert not new, f"the core imports a module's package (ADR 0033): give the module a hook instead: {new}"


def test_the_list_of_crossings_only_shrinks(crossings: dict[str, set[str]]) -> None:
    gone = {here: targets - crossings.get(here, set()) for here, targets in CROSSINGS.items()}
    gone = {here: sorted(targets) for here, targets in gone.items() if targets}
    assert not gone, f"these crossings are gone: take them out of CROSSINGS: {gone}"


def test_a_module_package_exists() -> None:
    for packages in MODULES.values():
        for package in packages:
            path = ROOT.parent.joinpath(*package.split("."))
            assert path.is_dir() or path.with_suffix(".py").is_file(), package
