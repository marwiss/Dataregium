# This file was generated with the assistance of an AI coding tool.
"""An upload that settles a conflict (`resolves_conflict_commit`): the upload that did not merge stays in the
document's history as a parent of the version, also when the server merges once more or a new conflict comes."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.settings import Settings
from tests.conftest import FIXTURES_DIR
from tests.integration.conftest_accounts import World, login_as
from tests.integration.test_document_history import _refused
from tests.integration.test_documents_api import CALLBACK
from tests.integration.test_git_repos import _upload
from tests.integration.test_proposal_merges import _metadata
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)]
pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
DATA = (FIXTURES_DIR / "three_walls_gtin.ifc").read_bytes()


def _model(first: str = "YVT-A", second: str = "YVT-B") -> bytes:
    return DATA.replace(b"'YVT-A'", f"'{first}'".encode()).replace(b"'YVT-B'", f"'{second}'".encode())


def _asked(client: TestClient, session: Any, file: dict[str, Any]) -> Any:
    body = {"callback": {"url": CALLBACK, "expires_in": 600}, "files": [{"session_file_id": "f", **file}]}
    return client.post("/documents/1.0/upload-documents", json=body, headers=session.headers)


def test_a_conflict_the_client_settled_stays_in_the_history(
    merging: tuple[TestClient, World, Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataregium.repos import upkeep as upkeep_module

    client, world, _ = merging
    assert client.get("/.well-known/dataregium").json()["extensions"]["git"]["resolves_conflicts"] is True
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    file: dict[str, Any] = {"file_name": "model.ifc"}
    document_id = _upload(client, world, editor, file, DATA, "1")["document_id"]
    file["document_id"] = document_id
    second = _upload(client, world, editor, {**file, "base_version_index": 1}, _model("Main"), "2")
    mine = {**file, "base_version_index": 1, "message": "The kitchen moved"}
    conflict = _refused(client, world, editor, mine, _model("Mine"))["conflict_commit"]

    settled = {**file, "base_version_index": 2, "resolves_conflict_commit": conflict}
    third = _upload(client, world, editor, {**settled, "message": "YVT-A: Mine, not Main"}, _model("Mine"), "3")
    named = _metadata(client, editor, third)
    assert named["resolves_conflict"] == ["true"]
    assert (named["base_version_index"], named["merged_with_version_index"]) == (["2"], ["2"])

    commit = client.get(f"/documents/1.0/documents/{document_id}/versions/3/commit", headers=editor.headers).json()
    assert commit["parents"] == [_metadata(client, editor, second)["git_commit"][0], conflict]
    assert commit["side_commit"] == conflict and commit["resolves_conflict"] is True
    assert "YVT-A: Mine, not Main" in commit["message"]

    # The conflict is no longer one that expires: the upkeep of a later day leaves it, with its file.
    state = client.app.state  # type: ignore[attr-defined]
    monkeypatch.setattr(upkeep_module, "now_iso", lambda: "2999-01-01T00:00:00Z")
    assert client.portal.call(upkeep_module.upkeep, state.git, None).conflicts == 0  # type: ignore[union-attr]
    entries = client.get(f"/documents/1.0/documents/{document_id}/history", headers=editor.headers).json()
    kept = next(entry for entry in entries if entry["commit"] == conflict)
    assert kept["kind"] == "conflict" and "expires_at" not in kept and "The kitchen moved" in kept["message"]
    assert (kept["base_version_index"], kept["merged_with_version_index"]) == (1, 2)
    version = next(entry for entry in entries if entry.get("version_index") == 3)
    assert version["resolves_conflict"] is True and conflict in version["parents"]
    assert "YVT-A: Mine, not Main" in version["message"], "what was chosen, without asking for the commit"
    sent = client.get(f"/documents/1.0/documents/{document_id}/commits/{conflict}/file", headers=editor.headers)
    assert sent.status_code == 200 and sent.content == _model("Mine")

    again = _asked(client, editor, settled)
    assert again.status_code == 400 and again.json()["field"] == "resolves_conflict_commit", "it is settled"


def test_a_settled_upload_that_meets_a_newer_version_keeps_the_chain(
    merging: tuple[TestClient, World, Settings],
) -> None:
    client, world, _ = merging
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    file: dict[str, Any] = {"file_name": "model.ifc"}
    document_id = _upload(client, world, editor, file, DATA, "1")["document_id"]
    file["document_id"] = document_id
    _upload(client, world, editor, {**file, "base_version_index": 1}, _model("Main"), "2")
    first = _refused(client, world, editor, {**file, "base_version_index": 1}, _model("Mine"))["conflict_commit"]
    _upload(client, world, editor, {**file, "base_version_index": 2}, _model("Third"), "3")

    # Settled on version 2, but version 3 changed the same: a new conflict, which holds the first.
    settling = {**file, "base_version_index": 2, "resolves_conflict_commit": first}
    second = _refused(client, world, editor, settling, _model("Mine"))["conflict_commit"]
    history = f"/documents/1.0/documents/{document_id}/history"
    entries = {entry["commit"]: entry for entry in client.get(history, headers=editor.headers).json()}
    assert entries[second]["parents"][1] == first and "expires_at" in entries[second]
    assert _asked(client, editor, settling).status_code == 400, "the first is part of the second"

    # Settled on version 3, and version 4 changed something else: the server merges, and the chain is the upload's.
    _upload(client, world, editor, {**file, "base_version_index": 3}, _model("Third", "Other"), "4")
    settling = {**file, "base_version_index": 3, "resolves_conflict_commit": second}
    fifth = _upload(client, world, editor, settling, _model("Mine"), "5")
    named = _metadata(client, editor, fifth)
    assert (named["merged_with_version_index"], named["resolves_conflict"]) == (["4"], ["true"])
    commit = client.get(f"/documents/1.0/documents/{document_id}/versions/5/commit", headers=editor.headers).json()
    entries = {entry["commit"]: entry for entry in client.get(history, headers=editor.headers).json()}
    assert len(commit["parents"]) == 2 and entries[commit["side_commit"]]["parents"][1] == second
    assert {first, second} <= set(entries)


def test_only_an_open_conflict_of_the_same_document_is_settled(merging: tuple[TestClient, World, Settings]) -> None:
    client, world, _ = merging
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    file: dict[str, Any] = {"file_name": "model.ifc"}
    document_id = _upload(client, world, editor, file, DATA, "1")["document_id"]
    other = _upload(client, world, editor, file, DATA, "1")
    file["document_id"] = document_id
    second = _upload(client, world, editor, {**file, "base_version_index": 1}, _model("Main"), "2")
    conflict = _refused(client, world, editor, {**file, "base_version_index": 1}, _model("Mine"))["conflict_commit"]

    on_second = {**file, "base_version_index": 2}
    for commit in ("0" * 40, _metadata(client, editor, second)["git_commit"][0], "main", "--all", conflict[:12]):
        assert _asked(client, editor, {**on_second, "resolves_conflict_commit": commit}).status_code == 400, commit
    elsewhere = {**file, "document_id": other["document_id"], "base_version_index": 1}
    assert _asked(client, editor, {**elsewhere, "resolves_conflict_commit": conflict}).status_code == 400
    assert _asked(client, editor, {**file, "resolves_conflict_commit": conflict}).status_code == 400, "no base"
    outsider = login_as(client, world, "outsider")
    assert _asked(client, outsider, {**on_second, "resolves_conflict_commit": conflict}).status_code == 400

    # The container's own route takes the field too, under the same rules.
    container = f"/documents/1.0/projects/{world.project_id}/containers/{document_id}"
    held = {**editor.headers, "If-Match": client.get(container, headers=editor.headers).headers["ETag"]}
    body = {"file": {"file_name": "model.ifc", "size_in_bytes": len(DATA)}, "base_version_index": 2}
    for commit, status in (("0" * 40, 400), (conflict, 200)):
        asked = client.post(f"{container}/versions", json={**body, "resolves_conflict_commit": commit}, headers=held)
        assert asked.status_code == status, asked.text
    alone = {"file": body["file"], "resolves_conflict_commit": conflict}
    assert client.post(f"{container}/versions", json=alone, headers=held).status_code == 400
