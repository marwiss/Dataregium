# This file was generated with the assistance of an AI coding tool.
"""A team's work in progress is the team's (K9, K14; step 10 c): every statement that reads a document's versions, or
what the server keeps about one, for a member asks the visibility functions of migration 0017. A new statement that
does not fails here until it does, or is named below with the reason it need not."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import dataregium

pytestmark = pytest.mark.security

#: What is kept about a version of a document, read per member.
VERSION_DATA = re.compile(
    r"\b(document_versions|document_heads|conversions|proposals|clashes|ifc_copies|change_set_drafts|merges)\b"
)
ASKS = ("version_visible", "index_visible", "side_visible", "container_visible", "container_insider")
#: Statements that read for a member and need not ask, and why.
EXEMPT = {
    ("dataregium.geo.files", "UPLOAD"): "the user's own upload, found again by its idempotency key",
    ("dataregium.postgres.tables", "WIPE"): "the backup's restore empties the tables",
    ("dataregium.store.jobs.postgres", "CLASHES_OPEN"): "counts the user's own running checks",
    ("dataregium.store.jobs.postgres", "COPY_OPEN"): "the route has read the version for the user first",
    ("dataregium.store.jobs.postgres", "DRAFT_OPEN"): "the route has read the version for the user first",
    ("dataregium.store.jobs.postgres", "MERGE_PREPARED"): "the user's own prepared copy, both sides read at the start",
}


def _statements() -> list[tuple[str, str, str]]:
    """Every string constant of the server's modules, read from the source, so that nothing is imported."""
    root = Path(dataregium.__file__).parent
    found = []
    for path in sorted(root.rglob("*.py")):
        module = ".".join(path.relative_to(root.parent).with_suffix("").parts)
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            target = node.targets[0] if isinstance(node, ast.Assign) else getattr(node, "target", None)
            value = getattr(node, "value", None)
            if isinstance(target, ast.Name) and target.id.isupper() and isinstance(value, ast.Constant):
                sql = value.value
                if isinstance(sql, str) and "memberships" in sql and VERSION_DATA.search(sql):
                    found.append((module, target.id, sql))
    return found


def test_every_members_read_of_a_version_asks_who_sees_it() -> None:
    statements = _statements()
    assert len(statements) > 20, "the statements are found"
    missing = [
        f"{module}.{name}"
        for module, name, sql in statements
        if (module, name) not in EXEMPT and not any(asked in sql for asked in ASKS)
    ]
    assert not missing, f"these read a version for a member without asking whether the member sees it: {missing}"


def test_the_exemptions_are_still_there() -> None:
    present = {(module, name) for module, name, _ in _statements()}
    assert set(EXEMPT) <= present, "an exemption whose statement is gone is taken out"
