# This file was generated with the assistance of an AI coding tool.
"""Several people who upload on the same base at the same time: the one that loses the race is merged anew by the
server, and is told ``retry`` rather than a conflict when it loses every time."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.documents import routes_api
from dataregium.settings import Settings
from dataregium.store.documents.postgres import PostgresDocumentRepository
from dataregium.store.documents.versions import latest_moved
from tests.conftest import FIXTURES_DIR
from tests.integration.conftest_accounts import World, login_as
from tests.integration.test_documents_api import save_metadata, start_upload
from tests.integration.test_git_repos import _upload
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)]
pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
DATA = (FIXTURES_DIR / "three_walls_gtin.ifc").read_bytes()


def _sent(client: TestClient, world: World, editor: Any, document_id: str, data: bytes) -> str:
    """An upload on version 1 with its parts there: the address that completes it."""
    file = {"session_file_id": "f", "file_name": "model.ifc", "document_id": document_id, "base_version_index": 1}
    started = start_upload(client, editor, [file])
    told = {"title_0": "Plan", "version_0": "x"}
    instructions = save_metadata(client, started["upload_ui_url"], world.project_id, told)
    sizes = {"files": [{"session_file_id": "f", "size_in_bytes": len(data)}]}
    (plan,) = client.post(instructions, json=sizes, headers=editor.headers).json()["documents_to_upload"]
    for part in plan["upload_file_parts"]:
        chunk = data[part["content_range_start"] : part["content_range_end"] + 1]
        assert client.put(part["url"], content=chunk, headers=editor.headers).status_code == 200
    return str(plan["upload_completion"]["url"])


def test_uploads_at_the_same_time_all_become_versions(merging: tuple[TestClient, World, Settings]) -> None:
    client, world, _ = merging
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    document_id = _upload(client, world, editor, {"file_name": "model.ifc"}, DATA, "1")["document_id"]
    walls = ("YVT-A", "YVT-B", "YVT-C")
    changed = [DATA.replace(f"'{wall}'".encode(), f"'New {wall}'".encode()) for wall in walls]
    urls = [_sent(client, world, editor, document_id, data) for data in changed]
    with ThreadPoolExecutor(len(urls)) as pool:
        answers = list(pool.map(lambda url: client.post(url, headers=editor.headers), urls))
    assert [answer.status_code for answer in answers] == [200] * 3, [answer.text for answer in answers]
    assert sorted(answer.json()["version_index"] for answer in answers) == [2, 3, 4]
    latest = client.get(f"/documents/1.0/documents/{document_id}/versions/4/download", headers=editor.headers)
    assert latest.status_code == 200
    assert all(f"'New {wall}'".encode() in latest.content for wall in walls), "the last one holds what all three did"


def test_an_upload_that_loses_every_race_is_told_to_ask_again(
    merging: tuple[TestClient, World, Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, world, _ = merging
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    document_id = _upload(client, world, editor, {"file_name": "model.ifc"}, DATA, "1")["document_id"]
    url = _sent(client, world, editor, document_id, DATA.replace(b"'YVT-A'", b"'Mine'"))
    asked = []

    async def beaten(self: Any, **given: Any) -> None:
        asked.append(given["on_latest"])
        raise latest_moved(1, 2)

    with monkeypatch.context() as patched:
        patched.setattr(PostgresDocumentRepository, "create_version", beaten)
        refused = client.post(url, headers=editor.headers)
    assert refused.status_code == 412 and asked == [1] * routes_api.RACES
    body = refused.json()
    assert (body["code"], body["retry"]) == ("version_conflict", True) and "conflicts" not in body
    assert client.post(url, headers=editor.headers).status_code == 200, "the parts are still there"
