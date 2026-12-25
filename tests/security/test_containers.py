# This file was generated with the assistance of an AI coding tool.
"""Information containers (ADR 0035, step 10 a) against hostile input: a template is held to the server's own limits
and patterns, so that a manager cannot make the server compile a pattern or keep an unbounded list; a path is
metadata in one normal form, never a place in the storage (B-108); and without PostgreSQL the routes do not exist."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from dataregium.documents import containers
from dataregium.documents.containers import Template, TemplateError
from dataregium.documents.routes_trash import TrashPOST
from dataregium.main import create_app
from dataregium.repos.git import Git, Person
from tests.conftest import test_settings as make_settings

pytestmark = pytest.mark.security


def test_a_template_cannot_grow_past_the_limits_or_carry_a_pattern() -> None:
    body = containers.PRESETS["neutral"]
    codes = [{"code": f"C{n}"} for n in range(containers.MAX_CODES + 1)]
    for hostile in (
        {**body, "identifier": {"fields": [{"name": "a", "codes": codes}]}},
        {**body, "identifier": {"fields": [{"name": f"f{n}", "digits": 1} for n in range(containers.MAX_FIELDS + 1)]}},
        {**body, "identifier": {"fields": [{"name": "a", "codes": [{"code": ".*"}]}]}},
        {**body, "identifier": {"fields": [{"name": "a", "codes": [{"code": "A", "title": "x" * 201}]}]}},
        {**body, "identifier": {"fields": [{"name": "a", "pattern": "^(a+)+$", "digits": 2}]}},
        {**body, "container_types": [f"t{n}" for n in range(containers.MAX_TYPES + 1)]},
        {**body, "container_types": ["../model"]},
    ):
        with pytest.raises(ValidationError):
            Template.model_validate(hostile)


def test_a_path_never_leaves_its_normal_form() -> None:
    for hostile in ("/../etc", "/a/./b", "/a/\x1b[2J", "/a/\x7f", "a//b", "/" + "x" * (containers.PATH + 1)):
        with pytest.raises(TemplateError):
            containers.normal_path(hostile)


def test_the_routes_need_postgresql(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(tmp_path), startup_wait_seconds=0)) as client:
        assert client.get("/.well-known/dataregium").json()["extensions"]["containers"] == {"enabled": False}
        url = f"/documents/1.0/projects/{'0' * 32}/containers"
        assert client.get(url).status_code == 401, "a token first, whatever the store"


async def test_a_tag_is_named_by_the_server_alone(tmp_path: Path) -> None:
    """A container's tag name is checked again where git is called, so that no option or ref of a client's reaches
    it (F238 a)."""
    git = Git(tmp_path)
    person = Person("a", "a@users.invalid", "2026-12-03T00:00:00Z")
    for hostile in ("--delete", "containers/../main", "refs/heads/main", "containers/x/P01-shared"):
        with pytest.raises(ValueError, match="named by the server"):
            await git.tag(tmp_path / "r.git", hostile, "0" * 40, "m", person)


def test_only_the_trash_and_the_backup_read_what_is_in_the_trash() -> None:
    """Every other statement reads the view ``documents``, which hides it (F312 a, ADR 0045)."""
    root = Path(create_app.__code__.co_filename).parent
    named = {p.relative_to(root).as_posix() for p in root.rglob("*.py") if "document_rows" in p.read_text("utf-8")}
    assert named == {"documents/trash.py", "documents/purge.py", "postgres/tables.py"}


def test_why_a_document_is_in_the_trash_is_a_short_text() -> None:
    for hostile in ({"reason": "x" * 1001}, {"reason": "a\x00b"}, {"reason": 1}, {"trashed_by": "someone"}):
        with pytest.raises(ValidationError):
            TrashPOST.model_validate(hostile)
