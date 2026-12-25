# This file was generated with the assistance of an AI coding tool.
"""An element's history through a document's versions, made in the background and kept with them (F300 d)."""

from __future__ import annotations

import time
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings
from tests.integration.conftest import bim_settings
from tests.integration.conftest_accounts import build_world, login_as
from tests.integration.test_documents_api import save_metadata, start_upload, upload_file
from tests.integration.test_ifc_validation import MODEL, WALLS, upload
from tests.integration.test_web_signin import web_sign_in
from tests.unit.test_ifc_diff import edited_copy

pytestmark = pytest.mark.integration
pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_an_element_is_followed_through_the_versions(settings: Settings, clean_database: None, tmp_path: Any) -> None:
    settings = bim_settings(settings, ifcgraph_validate_uploads=False)
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        editor, viewer = login_as(client, world, "editor"), login_as(client, world, "viewer")
        web_sign_in(client, world, "editor")
        url = client.get("/.well-known/dataregium").json()["extensions"]["ifc_history"]["url"]
        document = upload(client, world, editor, "walls.ifc", MODEL.read_bytes())["document_id"]
        edited = tmp_path / "edited.ifc"
        added, removed = edited_copy(edited)

        def next_version(data: bytes, number: str) -> None:
            named = {"file_name": "walls.ifc", "session_file_id": "e", "document_id": document}
            started = start_upload(client, editor, [named])
            plan = client.post(
                save_metadata(
                    client, started["upload_ui_url"], world.project_id, {"title_0": "walls", "version_0": number}
                ),
                json={"files": [{"session_file_id": "e", "size_in_bytes": len(data)}]},
                headers=editor.headers,
            ).json()["documents_to_upload"][0]
            assert upload_file(client, editor, plan, data)["version_index"] == int(number)

        next_version(edited.read_bytes(), "2")
        next_version(MODEL.read_bytes(), "3")

        def history(guid: str) -> dict[str, Any]:
            deadline = time.monotonic() + 240
            while True:
                answer = client.get(url.format(document_id=document, guid=guid), headers=viewer.headers)
                assert answer.status_code == 200, answer.text
                if not answer.json()["waiting"]:
                    return dict(answer.json())
                assert time.monotonic() < deadline, "the versions were not compared in time"
                time.sleep(0.5)

        def steps(guid: str) -> list[tuple[int, str]]:
            return [(step["version_index"], step["change"]) for step in history(guid)["steps"]]

        assert steps(removed) == [(1, "added"), (2, "removed"), (3, "returned")]
        assert steps(added) == [(2, "added"), (3, "removed")]
        assert steps(WALLS[0]) == [(1, "added"), (2, "changed"), (3, "changed")]
        paths = {each["path"]: each for each in history(WALLS[0])["steps"][1]["attributes"]}
        assert paths["Name"] == {"path": "Name", "old": "YVT-A", "new": "Renamed"}
        assert steps("0" * 22) == [] and history(removed)["untold"] == []

        kept = client.get(f"/documents/1.0/documents/{document}/versions/1/ifc-diff/2", headers=viewer.headers).json()
        assert [each["guid"] for each in kept["added"]] == [added] and kept["by"] == "step"

        page = f"/documents/1.0/documents/{document}/versions/3/details/ifc-history"
        shown = client.get(page, params={"guid": removed}, headers={"Accept-Language": "en"})
        assert shown.status_code == 200 and "Back again" in shown.text and "Removed" in shown.text
        wrong = client.get(page, params={"guid": "<b>"}, headers={"Accept-Language": "en"})
        assert wrong.status_code == 200 and "22 characters" in wrong.text and "<b>" not in wrong.text

        outsider = login_as(client, world, "outsider")
        asked = url.format(document_id=document, guid=removed)
        assert client.get(asked, headers=outsider.headers).status_code == 404
        assert client.get(asked).status_code == 401
        bad = url.format(document_id=document, guid="x")
        assert client.get(bad, headers=viewer.headers).status_code in (400, 422)
