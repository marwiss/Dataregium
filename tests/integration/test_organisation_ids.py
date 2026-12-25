# This file was generated with the assistance of an AI coding tool.
"""An organisation's IDS file on its OIR or AIR (SA-261): a manager puts the file on an ``ids`` requirement under
If-Match, every member of the organisation reads it, nobody else; the file reaches the IFC check of the projects the
requirement reaches, named by the requirement, and a revision's result follows the file's SHA-256."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from dataregium.bootstrap import make_postgres
from dataregium.documents import requirements
from dataregium.documents.routes_organisations import MAX_IDS_BYTES
from dataregium.main import create_app
from dataregium.settings import Settings
from tests.conftest import FIXTURES_DIR
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
from tests.integration.test_containers import _uploaded
from tests.integration.test_requirements import CHECKED, WHEN

pytestmark = [
    pytest.mark.integration,
    pytest.mark.security,
    pytest.mark.parametrize("store_kind", ["postgres"], indirect=True),
]
BASE = "/documents/1.0"
IDS = (FIXTURES_DIR / "walls.ids").read_bytes()


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World, Settings]]:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world, settings


def _checked(settings: Settings, document_id: str, requirement_id: str, sha256: str) -> None:
    """The check of the container's first version as the IFC module keeps it, with the requirement's IDS file as a
    source: its specification "Walls carry a GTIN" failed."""
    checks = [
        {"name": "schema", "state": "done", "ruleset": "IFC4", "issue_count": 0},
        {
            "name": "ids",
            "state": "done",
            "ruleset": "IDS",
            "issue_count": 1,
            "documents": [{"requirement_id": requirement_id, "level": "OIR", "sha256": sha256, "title": "OIR-9 x"}],
            "specifications": [
                {
                    "requirement_id": requirement_id,
                    "name": "Walls carry a GTIN",
                    "usage": "required",
                    "ifc_versions": ["IFC4"],
                    "for_this_schema": True,
                    "status": "failed",
                    "applicable": 1,
                    "issues": 1,
                }
            ],
        },
    ]
    fields = {"checked_at": WHEN, "issue_count": 1, "error_count": 1, "checks": json.dumps(checks)}

    async def write() -> None:
        postgres = make_postgres(settings)
        assert postgres is not None
        try:
            await postgres.execute(CHECKED, document_id, WHEN, fields)
        finally:
            await postgres.close()

    asyncio.run(write())


def test_an_oir_holds_its_ids_file_and_judges_the_projects_files(made: tuple[TestClient, World, Settings]) -> None:
    client, world, settings = made
    admin = login_with_scope(client, world, "admin", "profile admin").headers
    owner = login_as(client, world, "outsider").headers  # the organisation's manager, outside the project
    viewer = login_as(client, world, "viewer").headers  # a member of both
    manager = login_as(client, world, "manager").headers  # the project's manager, outside the organisation
    editor = login_as(client, world, "editor")

    oid = client.post("/admin/api/organisations", json={"name": "City"}, headers=admin).json()["organisation_id"]
    for user, role in (("outsider", "manager"), ("viewer", "member")):
        client.put(f"/admin/api/organisations/{oid}/members/{world.users[user]}", json={"role": role}, headers=admin)
    linked = client.put(
        f"/admin/api/projects/{world.project_id}/organisation", json={"organisation_id": oid}, headers=admin
    )
    assert linked.status_code == 200, linked.text

    listed = f"{BASE}/organisations/{oid}/information-requirements"
    made_ = client.post(
        listed, json={"level": "OIR", "code": "OIR-9", "title": "Walls", "check": {"kind": "ids"}}, headers=owner
    )
    assert made_.status_code == 201, made_.text
    assert made_.json()["check"] == {"kind": "ids", "ids_file": None}
    rid = made_.json()["requirement_id"]
    one = f"{listed}/{rid}"
    url = f"{one}/ids"
    assert client.get(url, headers=viewer).status_code == 404, "no file yet"

    etag = client.get(one, headers=owner).headers["ETag"]
    put = {
        **owner,
        "Content-Type": "application/xml",
        "Content-Disposition": "attachment; filename=\"vaggar.ids\"; filename*=UTF-8''v%C3%A4ggar.ids",
    }
    assert client.put(url, content=IDS, headers=put).status_code == 428
    assert client.put(url, content=IDS, headers={**put, "If-Match": '"stale"'}).status_code == 412
    assert client.put(url, content=IDS, headers={**viewer, "If-Match": etag}).status_code == 403
    assert client.put(url, content=IDS, headers={**manager, "If-Match": etag}).status_code == 404
    refused = client.put(url, content=b"<x/>", headers={**put, "If-Match": etag})
    assert refused.status_code == 400 and refused.json()["field"] == "body"
    too_big = client.put(url, content=IDS + b" " * MAX_IDS_BYTES, headers={**put, "If-Match": etag})
    assert too_big.status_code == 413
    done = client.put(url, content=IDS, headers={**put, "If-Match": etag})
    assert done.status_code == 200, done.text
    sha256 = hashlib.sha256(IDS).hexdigest()
    held = done.json()["check"]["ids_file"]
    assert (held["name"], held["sha256"], held["size"], held["url"]) == ("väggar.ids", sha256, len(IDS), url)
    assert "storage_key" not in held

    fetched = client.get(url, headers=viewer)
    assert fetched.status_code == 200 and fetched.content == IDS
    assert fetched.headers["content-type"].startswith("application/xml")
    assert client.get(url, headers={**viewer, "If-None-Match": fetched.headers["ETag"]}).status_code == 304
    assert client.get(url, headers=manager).status_code == 404, "the project's manager is no member"

    # The project sees the requirement and its file, without a way to fetch it outside the organisation.
    reached = client.get(f"{BASE}/projects/{world.project_id}/information-requirements", headers=manager).json()
    (oir,) = [r for r in reached if r["requirement_id"] == rid]
    assert oir["check"]["ids_file"]["sha256"] == sha256 and "url" not in oir["check"]["ids_file"]

    async def sources() -> list[dict[str, str]]:
        postgres = make_postgres(settings)
        assert postgres is not None
        try:
            return await requirements.organisation_ids(postgres, world.project_id, 50)
        finally:
            await postgres.close()

    (source,) = asyncio.run(sources())
    assert (source["requirement_id"], source["level"], source["title"], source["sha256"]) == (
        rid,
        "OIR",
        "OIR-9 Walls",
        sha256,
    )
    assert source["storage_key"].startswith("requirements/")

    body = {"title": "House", "file": {"file_name": "house.ifc", "size_in_bytes": 3}}
    container = client.post(f"{BASE}/projects/{world.project_id}/containers", json=body, headers=editor.headers)
    document = container.json()["container"]["document_id"]
    _uploaded(client, editor, container.json()["upload"], b"one")
    requirements_url = f"{BASE}/projects/{world.project_id}/containers/{document}/requirements"
    _checked(settings, document, rid, sha256)
    (entry,) = client.get(requirements_url, headers=editor.headers).json()["requirements"]
    assert (entry["code"], entry["status"], entry["detail"]) == ("OIR-9", "failed", "Walls carry a GTIN")

    checked = client.get(f"{BASE}/documents/{document}/versions/1/ifc-validation", headers=editor.headers)
    assert checked.status_code == 200, checked.text
    ids = checked.json()["checks"][1]
    assert ids["documents"] == [{"requirement_id": rid, "level": "OIR", "sha256": sha256, "title": "OIR-9 x"}]
    assert ids["specifications"][0]["requirement_id"] == rid and "document_id" not in ids["specifications"][0]

    # A new file: the check made against the old one no longer judges.
    etag = client.get(one, headers=owner).headers["ETag"]
    newer = IDS.replace(b"Walls for reuse", b"Walls for reuse, again")
    assert client.put(url, content=newer, headers={**put, "If-Match": etag}).status_code == 200
    (entry,) = client.get(requirements_url, headers=editor.headers).json()["requirements"]
    assert (entry["status"], entry["detail"]) == ("not_checked", "the file was checked against an older IDS")

    # Another check lets the file go.
    etag = client.get(one, headers=owner).headers["ETag"]
    changed = client.patch(one, json={"check": {"kind": "step"}}, headers={**owner, "If-Match": etag})
    assert changed.status_code == 200 and changed.json()["check"] == {"kind": "step"}
    assert client.get(url, headers=viewer).status_code == 404
    assert asyncio.run(sources()) == []
