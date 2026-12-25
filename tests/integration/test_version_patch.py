# This file was generated with the assistance of an AI coding tool.
"""F284 a: a new version of an IFC document as a STEP patch on one of its versions, sent for a file of an upload
session in place of the instructions, the parts and the completion."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.settings import Settings
from tests.conformance.schemas import validate_documents
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.helpers import Session
from tests.integration.test_documents_api import completion_status, save_metadata, start_upload, upload_file
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.conformance, pytest.mark.both_stores]

HEAD = (
    b"ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');\n"
    b"/* " + b"longer than its patch " * 100 + b"*/\n"
    b"FILE_NAME('a.ifc','2026-12-20T00:00:00',(''),(''),'','','');\nFILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n"
)
WALL_A = b"#1=IFCWALL('1Xezbq735AdBO_4DerG66G',$,'A',$,$,$,$,$,$);\n"
WALL_B = b"#2=IFCWALL('2Xezbq735AdBO_4DerG66G',$,'B',$,$,$,$,$,$);\n"
WALL_B2 = "#2=IFCWALL('2Xezbq735AdBO_4DerG66G',$,'B2',$,$,$,$,$,$);"
WALL_C = "#3=IFCWALL('3Xezbq735AdBO_4DerG66G',$,'C',$,$,$,$,$,$);"
TAIL = b"ENDSEC;\nEND-ISO-10303-21;\n"
BASE = HEAD + WALL_A + WALL_B + TAIL
RESULT = HEAD + WALL_A + WALL_B2.encode() + b"\n" + WALL_C.encode() + b"\n" + TAIL
URL = "/documents/1.0/upload-sessions/{session_id}/patches/{session_file_id}"


@pytest.fixture
def world(settings: Settings, clean_database: None) -> World:
    return build_world(settings)


def patch_body(document_id: str, base: bytes, result: bytes, **rest: Any) -> bytes:
    body = {
        "form": "dataregium-ifc-patch/1",
        "base": {"document_id": document_id, "version_index": 1, "sha256": hashlib.sha256(base).hexdigest()},
        "header": None,
        "lines": [[2, WALL_B2], [3, WALL_C]],
        "result_sha256": hashlib.sha256(result).hexdigest(),
        **rest,
    }
    return json.dumps(body).encode("utf-8")


def new_version_session(client: TestClient, session: Session, world: World, file: dict[str, Any]) -> str:
    """The address the patch for the session's file goes to, from the ``upload_documents_url`` the page gives."""
    started = start_upload(client, session, [file])
    url = save_metadata(client, started["upload_ui_url"], world.project_id, {"title_0": "a", "version_0": "2"})
    session_id = url.rsplit("/", 2)[-2]
    return URL.format(session_id=session_id, session_file_id=file["session_file_id"])


def send(client: TestClient, session: Session, url: str, body: bytes) -> Any:
    return client.post(url, content=body, headers={**session.headers, "Content-Type": "application/json"})


def first_version(client: TestClient, session: Session, world: World) -> dict[str, Any]:
    started = start_upload(client, session, [{"file_name": "a.ifc", "session_file_id": "f"}])
    url = save_metadata(client, started["upload_ui_url"], world.project_id, {"title_0": "a", "version_0": "1"})
    plan = client.post(
        url, json={"files": [{"session_file_id": "f", "size_in_bytes": len(BASE)}]}, headers=session.headers
    )
    assert plan.status_code == 200, plan.text
    return upload_file(client, session, plan.json()["documents_to_upload"][0], BASE)


def test_a_new_version_as_a_step_patch(client: TestClient, world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    first = first_version(client, editor, world)
    document_id = first["document_id"]
    metadata = client.get(f"/documents/1.0/documents/{document_id}/versions/1/metadata", headers=editor.headers)
    sha256 = next(entry["value"][0] for entry in metadata.json()["metadata"] if entry["name"] == "sha256")
    assert sha256 == hashlib.sha256(BASE).hexdigest(), "the client takes the base's SHA-256 from the metadata"
    announced = client.get("/.well-known/dataregium").json()["extensions"]["ifc_changes"]
    assert announced.get("version_patch_url") in (None, URL)

    file = {"file_name": "a.ifc", "session_file_id": "f", "document_id": document_id}
    url = new_version_session(client, editor, world, file)

    # The refusals that send the client to the whole file; each leaves the session's file as it was.
    changed = send(client, editor, url, patch_body(document_id, b"other bytes", RESULT))
    assert changed.status_code == 409 and changed.json()["code"] == "base_changed", changed.text
    mismatch = send(client, editor, url, patch_body(document_id, BASE, b"another result"))
    assert mismatch.status_code == 422 and mismatch.json()["code"] == "patch_mismatch", mismatch.text
    bad = patch_body(document_id, BASE, RESULT, lines=[[2, "#9=IFCWALL();"]])
    invalid = send(client, editor, url, bad)
    assert invalid.status_code == 422 and invalid.json()["code"] == "invalid_patch", invalid.text
    assert invalid.json()["field"] == "lines[0]" and "IFCWALL" not in invalid.text, "the text is not repeated"
    assert (
        send(client, editor, url.rsplit("/", 1)[0] + "/other", patch_body(document_id, BASE, RESULT)).status_code == 404
    )
    viewer = login_as(client, world, "viewer")
    assert send(client, viewer, url, patch_body(document_id, BASE, RESULT)).status_code == 404, "not their session"

    body = patch_body(document_id, BASE, RESULT, provenance={"ai_model": "model-x", "tool_call": "edit_walls"})
    answered = send(client, editor, url, body)
    assert completion_status(answered) == 200, answered.text
    version = answered.json()
    validate_documents(version, "DocumentVersion")
    assert (version["document_id"], version["version_index"]) == (document_id, 2)
    download = client.get(version["links"]["document_version_download"]["url"], headers=editor.headers)
    assert download.content == RESULT, "the file the patch makes, byte for byte"
    metadata = client.get(f"/documents/1.0/documents/{document_id}/versions/2/metadata", headers=editor.headers).json()
    entries = {entry["name"]: entry["value"] for entry in metadata["metadata"]}
    assert entries["sha256"] == [hashlib.sha256(RESULT).hexdigest()]
    assert entries["base_version_index"] == ["1"] and entries["ai_model"] == ["model-x"]
    assert entries["tool_call"] == ["edit_walls"]
    again = send(client, editor, url, body)
    assert again.status_code == 200 and again.json()["version_index"] == 2, "an answer lost is asked for again"

    # The server gives the same patch the other way, to every member who sees both versions (F802 a).
    given = f"/documents/1.0/documents/{document_id}/versions/2/ifc-patch"
    back = client.get(given, params={"from": 1}, headers=viewer.headers)
    assert back.status_code == 200 and back.headers["content-encoding"] == "gzip", back.text
    assert back.json() == {**json.loads(patch_body(document_id, BASE, RESULT)), "provenance": None}
    assert back.headers["etag"] == f'"{hashlib.sha256(RESULT).hexdigest()}"'
    known = {**viewer.headers, "If-None-Match": back.headers["etag"]}
    assert client.get(given, params={"from": 1}, headers=known).status_code == 304
    plain = client.get(given, params={"from": 1}, headers={**viewer.headers, "Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers and plain.json() == back.json()
    outsider = login_as(client, world, "outsider")
    assert client.get(given, params={"from": 1}, headers=outsider.headers).status_code == 404
    assert client.get(given, params={"from": 9}, headers=viewer.headers).status_code == 404
    assert client.get(given, params={"from": 2}, headers=viewer.headers).status_code == 400
    assert client.get(given, params={"from": 1}).status_code == 401
    removed = client.get(given.replace("/2/", "/1/"), params={"from": 2}, headers=viewer.headers)
    assert removed.json()["lines"] == [[2, WALL_B.decode().rstrip()], [3, None]]
    monkeypatch.setattr("dataregium.documents.patch_out.MAX_LINES", 1)
    many = client.get(given, params={"from": 1}, headers=viewer.headers)
    assert (many.status_code, many.json()["code"], many.json()["reason"]) == (409, "no_patch", "too_many_lines")

    # A patch on version 1 now that the document has version 2: refused as an upload on that base is (412).
    late = send(client, editor, new_version_session(client, editor, world, file), body)
    assert completion_status(late) == 412, late.text

    # The base the session's file names and the patch's must agree, and the document must be the file's.
    on_two = {**file, "base_version_index": 2}
    assert send(client, editor, new_version_session(client, editor, world, on_two), body).status_code == 400
    other = first_version(client, editor, world)
    elsewhere = {**file, "document_id": other["document_id"]}
    assert send(client, editor, new_version_session(client, editor, world, elsewhere), body).status_code == 400


def test_after_a_refused_patch_the_whole_file_goes_in_the_same_session(client: TestClient, world: World) -> None:
    editor = login_as(client, world, "editor")
    web_sign_in(client, world, "editor")
    document_id = first_version(client, editor, world)["document_id"]
    file = {"file_name": "a.ifc", "session_file_id": "f", "document_id": document_id}
    url = new_version_session(client, editor, world, file)
    assert send(client, editor, url, patch_body(document_id, b"other bytes", RESULT)).status_code == 409
    instructions = url.rsplit("/patches/", 1)[0] + "/instructions"
    plan = client.post(
        instructions, json={"files": [{"session_file_id": "f", "size_in_bytes": len(RESULT)}]}, headers=editor.headers
    )
    assert plan.status_code == 200, plan.text
    version = upload_file(client, editor, plan.json()["documents_to_upload"][0], RESULT)
    assert version["version_index"] == 2
    # A file that is not STEP, or one that adds no version to a document, does not go as a patch.
    text = {"file_name": "notes.txt", "session_file_id": "t", "document_id": document_id}
    assert send(client, editor, new_version_session(client, editor, world, text), b"{}").status_code == 400
    new = {"file_name": "b.ifc", "session_file_id": "n"}
    assert send(client, editor, new_version_session(client, editor, world, new), b"{}").status_code == 400
