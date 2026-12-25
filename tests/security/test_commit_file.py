# This file was generated with the assistance of an AI coding tool.
"""A document's file at a commit of its history (ADR 0030): the document's own file and nothing else of the project's
repository, only for one who sees the commit (K9), and never a value that reaches git unchecked. The documents' store
is stood in for; ``tests/integration/test_document_history.py`` has the database's side."""

from __future__ import annotations

import asyncio
import shutil
import tempfile
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataregium.auth.dependencies import get_tokens
from dataregium.main import create_app
from dataregium.repos.deps import get_git
from dataregium.repos.git import Git
from dataregium.repos.writer import prepare
from dataregium.store.documents.versions import VersionRecord, document_repository
from tests.conftest import test_settings as make_settings
from tests.mcp_support import BEARER, OneToken, principal

pytestmark = [
    pytest.mark.security,
    pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed"),
]
PROJECT = str(uuid.uuid4())
DATA = b"ISO-10303-21;\r\nHEADER;\r\nENDSEC;\r\nDATA;\r\n#1= IFCWALL('%s');\r\nENDSEC;\r\nEND-ISO-10303-21;\r\n"


@dataclass
class Documents:
    """The documents' store as the route asks it: what a member sees of one document, and whether they change it."""

    seen: list[VersionRecord] = field(default_factory=list)
    changes: bool = True

    async def latest(self, *, user_id: str, document_id: str) -> VersionRecord | None:
        return max((r for r in self.seen if r.document_id == document_id), key=lambda r: r.version_index, default=None)

    async def versions(self, *, user_id: str, document_id: str) -> list[VersionRecord]:
        return [record for record in self.seen if record.document_id == document_id]

    async def may_change(self, *, user_id: str, document_id: str) -> bool:
        return self.changes


def _commit(git: Git, folder: Path, document_id: str, index: int, data: bytes, head: str | None) -> VersionRecord:
    """A version as a commit on the project's main."""
    path = folder / f"{uuid.uuid4()}.ifc"
    path.write_bytes(data)

    async def make() -> str:
        made = await prepare(
            git, project_id=PROJECT, path=path, file_name="m.ifc", title="t", author="a", author_id=None
        )
        assert made is not None
        sha = await made.make(
            head=head,
            document_id=document_id,
            version_index=index,
            version_number=str(index),
            created="2026-12-23T00:00:00Z",
        )
        await made.move(new=sha, old=head)
        return sha

    return VersionRecord(
        document_id=document_id,
        project_id=PROJECT,
        project_name="P",
        version_id=str(uuid.uuid4()),
        version_index=index,
        version_number=str(index),
        creation_date="2026-12-23T00:00:00Z",
        title="t",
        file_name="modell å.ifc",
        size_in_bytes=len(data),
        sha256="0" * 64,
        storage_key="documents/none",
        author="a",
        metadata=[],
        commit=asyncio.run(make()),
    )


@pytest.fixture
def history(tmp_path: Path) -> Iterator[tuple[TestClient, Documents, list[VersionRecord]]]:
    """Two versions of one document and then one of another, on the project's main."""
    git = Git(tmp_path / "git")
    mine, other = str(uuid.uuid4()), str(uuid.uuid4())
    first = _commit(git, tmp_path, mine, 1, DATA % b"one", None)
    second = _commit(git, tmp_path, mine, 2, DATA % b"two", first.commit)
    others = _commit(git, tmp_path, other, 1, DATA % b"secret", second.commit)
    documents = Documents([first, second])
    app = create_app(make_settings(tmp_path / "server"), startup_wait_seconds=0)
    app.dependency_overrides[get_tokens] = lambda: OneToken(replace(principal(), scopes=("documents",), resource=None))
    app.dependency_overrides[document_repository] = lambda: documents
    app.dependency_overrides[get_git] = lambda: git
    with TestClient(app) as client:
        yield client, documents, [first, second, others]


def _file(client: TestClient, document_id: str, commit: str | None) -> tuple[int, bytes]:
    answer = client.get(f"/documents/1.0/documents/{document_id}/commits/{commit}/file", headers=BEARER)
    return answer.status_code, answer.content


def test_a_commit_gives_the_file_as_it_was(
    history: tuple[TestClient, Documents, list[VersionRecord]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, (first, second, _) = history
    folders = tmp_path / "folders"
    folders.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folders))
    assert _file(client, first.document_id, first.commit) == (200, DATA % b"one")
    address = f"/documents/1.0/documents/{first.document_id}/commits/{second.commit}/file"
    answer = client.get(address, headers=BEARER)
    assert answer.content == DATA % b"two" and answer.headers["content-length"] == str(len(answer.content))
    assert answer.headers["content-disposition"].startswith("attachment;")
    assert answer.headers["x-content-type-options"] == "nosniff"
    assert not list(folders.iterdir()), "nothing is left of what was read out"
    assert client.get(address).status_code == 401


def test_another_documents_commit_never_gives_its_file(
    history: tuple[TestClient, Documents, list[VersionRecord]],
) -> None:
    client, documents, (first, second, others) = history
    assert _file(client, others.document_id, others.commit)[0] == 404, "a document that is not the caller's"
    # The whole tree is in every commit: at another document's, this one's own file stands as it was.
    assert _file(client, first.document_id, others.commit) == (200, DATA % b"two")
    documents.changes = False  # outside the container's team only the commits of the versions seen (K9)
    assert _file(client, first.document_id, others.commit)[0] == 404
    documents.seen = [first]
    assert _file(client, first.document_id, second.commit)[0] == 404
    assert _file(client, first.document_id, first.commit) == (200, DATA % b"one")


@pytest.mark.parametrize("commit", ["HEAD", "main", "0" * 39, "A" * 40, "--output=x", "0" * 40 + ":x"])
def test_only_a_commits_name_reaches_git(
    history: tuple[TestClient, Documents, list[VersionRecord]], commit: str
) -> None:
    client, _, (first, *_) = history
    assert _file(client, first.document_id, commit)[0] == 400
    assert _file(client, first.document_id, "0" * 40)[0] == 404
