# This file was generated with the assistance of an AI coding tool.
"""Going back to an earlier version of a document (ADR 0037, F248 b): a new version with the earlier file as it was,
its STEP ids kept and the guard of the document's history written, a commit on main where the server keeps
repositories, and the answers a client acts on."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.test_git_repos import _git, _metadata, _upload
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.security]
POSTGRES = pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)  # the repositories are (F99 a)

HEAD = b"ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n"
TAIL = b"ENDSEC;\nEND-ISO-10303-21;\n"
FIRST = HEAD + b"#1=IFCPROJECT('0YvctVUKr0kugbFTf53O9L',$,'P',$,$,$,$,$,$);\n#5=IFCCARTESIANPOINT((0.,0.,0.));\n" + TAIL
SECOND = FIRST.replace(TAIL, b"#6=IFCCARTESIANPOINT((1.,0.,0.));\n#8=IFCCARTESIANPOINT((2.,0.,0.));\n" + TAIL)


@pytest.fixture
def git_client(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World, Settings]]:
    settings = settings.model_copy(update={"git_enabled": True})
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world, settings


def _revert(client: TestClient, session: Any, document_id: str, **body: Any) -> Any:
    return client.post(f"/documents/1.0/documents/{document_id}/revert", json=body, headers=session.headers)


def _two_versions(client: TestClient, world: World, editor: Any) -> str:
    first = _upload(client, world, editor, {"file_name": "model.ifc"}, FIRST, "1")
    document_id = first["document_id"]
    _upload(client, world, editor, {"file_name": "model.ifc", "document_id": document_id, "base_version_index": 1},
            SECOND, "2")  # fmt: skip
    return document_id


@POSTGRES
def test_an_earlier_version_becomes_the_latest_with_its_ids_and_the_guard(
    git_client: tuple[TestClient, World, Settings],
) -> None:
    client, world, settings = git_client
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    document_id = _two_versions(client, world, editor)

    response = _revert(client, editor, document_id, version_index=1, base_version_index=2)
    assert response.status_code == 201, response.text
    version = response.json()
    assert version["version_index"] == 3 and version["file_description"]["name"] == "model.ifc"
    assert version["version_number"] == "3", "its own number, not the earlier version's"
    metadata = _metadata(client, editor, version)
    assert metadata["reverted_from_version_index"] == ["1"] and metadata["base_version_index"] == ["2"]
    assert metadata["ifc_max_step_id"] == ["9"], "the guard's own id: the history never drops"
    assert "ifc_renumbered" not in metadata, "the earlier instances keep their ids"
    kept = client.get(version["links"]["document_version_download"]["url"], headers=editor.headers)
    assert kept.status_code == 200
    assert kept.content == FIRST.replace(TAIL, b"#9=IFCDOCUMENTREFERENCE($,'8','StepIdGuard',$,$);\n" + TAIL)
    log = _git(settings, world.project_id, "log", "-1", "--format=%B", "main")
    assert "Revert to version 1" in log and "Dataregium-Base: 2" in log

    again = _revert(client, editor, document_id, version_index=1, base_version_index=2)
    assert again.status_code == 412 and again.json()["code"] == "version_conflict", "a retry finds the revert done"
    latest = _revert(client, editor, document_id, version_index=3, base_version_index=3)
    assert latest.status_code == 422 and latest.json()["field"] == "version_index"
    assert _revert(client, editor, document_id, version_index=99, base_version_index=3).status_code == 404


@POSTGRES
def test_only_who_may_add_versions_reverts_and_others_learn_nothing(
    git_client: tuple[TestClient, World, Settings],
) -> None:
    client, world, _settings = git_client
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    document_id = _two_versions(client, world, editor)
    viewer, outsider = login_as(client, world, "viewer"), login_as(client, world, "outsider")
    assert _revert(client, viewer, document_id, version_index=1, base_version_index=2).status_code == 403
    hidden = _revert(client, outsider, document_id, version_index=1, base_version_index=2)
    assert hidden.status_code == 404 and document_id not in hidden.text
    missing = _revert(client, editor, "00000000-0000-4000-8000-000000000000", version_index=1, base_version_index=2)
    assert missing.status_code == 404 and missing.json()["message"] == hidden.json()["message"]
    long = _revert(client, editor, document_id, version_index=1, base_version_index=2, message="x" * 2001)
    assert long.status_code == 400 and "x" * 50 not in long.text, "never the data"
    extra = _revert(client, editor, document_id, version_index=1, base_version_index=2, path="../etc")
    assert extra.status_code == 400
    assert _revert(client, editor, document_id, version_index=0, base_version_index=2).status_code == 400
    assert _revert(client, editor, document_id, version_index=1, base_version_index=2).status_code == 201


@pytest.mark.both_stores
def test_a_server_without_repositories_reverts_as_well(settings: Settings, clean_database: None) -> None:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        document_id = _two_versions(client, world, editor)
        response = _revert(client, editor, document_id, version_index=1, base_version_index=2)
        assert response.status_code == 201, response.text
        metadata = _metadata(client, editor, response.json())
        assert metadata["reverted_from_version_index"] == ["1"] and "git_commit" not in metadata
        assert metadata["ifc_max_step_id"] == ["9"]


@POSTGRES
def test_the_version_page_goes_back_with_a_form_for_who_may(
    git_client: tuple[TestClient, World, Settings],
) -> None:
    client, world, _settings = git_client
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    document_id = _two_versions(client, world, editor)
    page = client.get(f"/documents/1.0/documents/{document_id}/versions/1/details")
    token = re.search(r'name="form_token" value="([^"]+)"', page.text)
    assert page.status_code == 200 and token is not None
    assert "/2/details/revert" not in client.get(f"/documents/1.0/documents/{document_id}/versions/2/details").text
    action = f"/documents/1.0/documents/{document_id}/versions/1/details/revert"
    other = client.post(action.replace("/1/", "/2/"), data={"form_token": token.group(1)}, follow_redirects=False)
    assert other.status_code == 403, "the token is for version 1"
    done = client.post(action, data={"form_token": token.group(1)}, follow_redirects=False)
    assert done.status_code == 303 and done.headers["location"].endswith(f"/{document_id}/versions/3/details")
    again = client.post(action, data={"form_token": token.group(1)}, follow_redirects=False)
    assert again.status_code == 412, "the page was shown with version 2 as the latest"
    client.cookies.clear()
    web_sign_in(client, world, "viewer")
    assert "details/revert" not in client.get(f"/documents/1.0/documents/{document_id}/versions/1/details").text
    assert client.post(action, data={"form_token": token.group(1)}, follow_redirects=False).status_code == 403
