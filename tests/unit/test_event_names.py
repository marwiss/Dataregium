# This file was generated with the assistance of an AI coding tool.
"""The audit log says each event in words (F347 a): an event the code records has a name in the texts."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import dataregium

PACKAGE = Path(dataregium.__file__).parent
CALL = re.compile(r'(?:record|recorded|_audit|_record)\((?:[^"()]|\([^()]*\)){0,120}"([a-z_]+(?:\.[a-z_]+)+)"')
CHOICE = re.compile(r'"([a-z_]+(?:\.[a-z_]+)+)" if [^"\n]+ else "([a-z_]+(?:\.[a-z_]+)+)",?\n')
WRAPPED = ("", "admin.", "manage.", "git.")  # what the helpers of the administration, the managers and git put first


def recorded() -> set[str]:
    found: set[str] = set()
    for path in PACKAGE.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        found |= set(CALL.findall(source))
        if "audit" in source:
            found |= {name for pair in CHOICE.findall(source) for name in pair if not name.startswith("ai.")}
    return {name for name in found if not name.startswith(("page.", "notice.", "docs.", "admin.secret", "signin."))}


@pytest.mark.parametrize("language", ["sv", "en", "de"])
def test_every_event_has_words(language: str) -> None:
    texts = json.loads((PACKAGE / "ui" / "i18n" / f"{language}.json").read_text(encoding="utf-8"))
    events = recorded()
    assert len(events) > 90, "the scan still finds them"
    assert [name for name in sorted(events) if not any(f"event.{first}{name}" in texts for first in WRAPPED)] == []


def test_a_value_in_the_audit_logs_csv_is_never_a_formula() -> None:
    from dataregium.admin.routes_overview import _cell

    for sent in ("=1+1", "+1", "-1", "@SUM(A1)", "\t=1", "\r=1"):
        assert _cell(sent) == "'" + sent
    assert (_cell(None), _cell("anna"), _cell('{"a": 1}')) == ("", "anna", '{"a": 1}')
