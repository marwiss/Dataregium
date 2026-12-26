# This file was generated with the assistance of an AI coding tool.
"""The boundary between the core and the modules (ADR 0033, F216 c): the core imports no module's package.

The core is everything under ``dataregium`` outside the modules' packages. Today's crossings are listed below, each to be
replaced by a hook a module gives; a new one fails, and so does a listed one that is gone, so that the list only
shrinks. Step 8.0 is done when it is empty.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2] / "dataregium"

#: The packages of the OpenCDE module (``cde``): the official APIs and the extensions beside them.
MODULES = {
    "cde": (
        "dataregium.cde",
        "dataregium.kpl",
        "dataregium.foundation",
        "dataregium.bcf",
        "dataregium.documents",
        "dataregium.ifcgraph",
        "dataregium.mcp",
        "dataregium.relay",
        "dataregium.repos",
        "dataregium.store.documents",
        "dataregium.store.bcf",
        "dataregium.store.jobs",
        "dataregium.store.cde",
    ),
    "geo": ("dataregium.geo",),
}

#: The core's imports of a module's package that are still there (file → imported modules).
CROSSINGS: dict[str, set[str]] = {}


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


def test_no_module_imports_another_modules_package() -> None:
    """Each module stands on the core alone (ADR 0033, F216 c): the OpenCDE module never imports the geodata module's
    package, nor it the OpenCDE module's, so that either can be left out or moved to a repository of its own."""
    found: dict[str, list[str]] = {}
    for name, packages in MODULES.items():
        others = [package for other, group in MODULES.items() if other != name for package in group]
        for path in sorted(ROOT.rglob("*.py")):
            here = _dotted(path)
            if not any(here == package or here.startswith(f"{package}.") for package in packages):
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
                elif isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                else:
                    continue
                hits = [n for n in names if any(n == p or n.startswith(f"{p}.") for p in others)]
                if hits:
                    found.setdefault(here, []).extend(hits)
    assert not found, f"a module imports another module's package: {found}"
