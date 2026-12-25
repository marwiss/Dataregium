# This file was generated with the assistance of an AI coding tool.
"""The geodata module's own way in for its files, on a server without the OpenCDE module (F219 e, SA-189).

An editor sends a GeoPackage as one body, the module reads it in its round, and the file, its versions and their
layers are listed; the type is told by the body's first bytes, a digest is checked, an Idempotency-Key gives the first
answer again, ``DELETE`` follows ``If-Match``, and a viewer, an outsider and a server with the OpenCDE module are
refused. Against PostGIS.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from dataregium.geo import imports
from dataregium.graph.cleanup import ExpiryCleaner
from dataregium.main import create_app
from dataregium.postgres.database import Postgres
from dataregium.settings import GraphDialect, Settings
from dataregium.storage import LocalStorage
from tests.conftest import test_settings
from tests.geo_support import LAYER, make_geojson, make_gpkg
from tests.integration.conftest import NO_GRAPH, PostgresTarget
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.test_geo_features import _emptied

pytestmark = pytest.mark.integration

GPKG = "application/geopackage+sqlite3"


def _settings(target: PostgresTarget, tmp_path: Path, modules: list[str]) -> Settings:
    return test_settings(
        tmp_path,
        graph_dialect=GraphDialect.NEO4J,
        graph_uri=NO_GRAPH,
        store_url=target.url,
        store_password=SecretStr(target.password),
        ifcgraph_enabled=False,
        modules=modules,
        cleanup_interval_seconds=3600,
    )


def _round(settings: Settings) -> int:
    async def run() -> int:
        postgres = Postgres(
            settings.store_url or "", settings.store_password.get_secret_value(), connect_timeout_seconds=10
        )
        try:
            return await imports.each_round(postgres, LocalStorage(settings.data_dir), settings)
        finally:
            await postgres.close()

    return asyncio.run(run())


@pytest.fixture
def geo_only(
    postgis_target: PostgresTarget, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, World, Settings]]:
    # The server's own first round, at its start, could take the file before the test's does.
    monkeypatch.setattr(ExpiryCleaner, "start", lambda _self: None)
    asyncio.run(_emptied(postgis_target))
    settings = _settings(postgis_target, tmp_path, ["geo"])
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world, settings


def _send(
    client: TestClient, url: str, data: bytes, headers: dict[str, str], name: str | None = None, **more: str
) -> Any:
    """A POST of ``data`` as a GeoPackage, with ``name`` and the headers ``more`` gives (underscores as dashes)."""
    extra = {key.replace("_", "-"): value for key, value in more.items()}
    params = {"name": name} if name is not None else {}
    return client.post(url, content=data, params=params, headers={"Content-Type": GPKG, **headers, **extra})


def _stored(settings: Settings) -> set[Path]:
    folder = Path(settings.data_dir) / "documents"
    return set(folder.glob("*")) if folder.exists() else set()


def test_an_editor_adds_a_geopackage_and_the_module_reads_it(
    geo_only: tuple[TestClient, World, Settings], tmp_path: Path
) -> None:
    client, world, settings = geo_only
    editor = login_as(client, world, "editor").headers
    base = f"/geo/1.0/projects/{world.project_id}"
    data = make_gpkg(tmp_path / "plankarta.gpkg").read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    made = _send(client, f"{base}/files", data, editor, name="plankarta.gpkg")
    assert made.status_code == 201, made.text
    body = made.json()
    assert body["version_index"] == 1 and body["state"] == "waiting" and body["sha256"] == digest
    assert body["size_in_bytes"] == len(data) and body["content_type"] == GPKG and body["name"] == "plankarta.gpkg"
    file_id = body["file_id"]
    assert made.headers["location"].endswith(f"{base}/files/{file_id}")
    assert _round(settings) == 1

    shown = client.get(f"{base}/files/{file_id}", headers=editor).json()
    (version,) = shown["versions"]
    assert version["state"] == "done" and version["etag"] == shown["etag"]
    (layer,) = version["layers"]
    assert layer["name"] == LAYER and layer["source_epsg"] == 3006 and layer["features"] == 2
    west, south, east, north = version["bbox"]
    assert 12.9 < west < east < 13.4 and 55.5 < south < north < 55.8
    viewer = login_as(client, world, "viewer").headers
    (listed,) = client.get(f"{base}/files", headers=viewer).json()["files"]
    assert listed["file_id"] == file_id and listed["latest"]["sha256"] == digest
    (collection,) = client.get(f"{base}/collections", headers=viewer).json()["collections"]
    described = next(link for link in collection["links"] if link["rel"] == "describedby")
    assert described["href"].endswith(f"{base}/files/{file_id}"), "no Documents API here: the file itself"
    caps = client.get("/.well-known/dataregium").json()["extensions"]["geo"]["files"]
    assert caps["enabled"] and caps["max_size_in_bytes"] == settings.geo_max_file_bytes
    (project,) = client.get("/geo/1.0/projects", headers=viewer).json()["projects"]
    files = next(link["href"] for link in project["links"] if link["rel"] == "files")
    assert files.endswith(f"{base}/files") and project["layers"] == 1, "the module takes the files here (F222 a)"

    # the next version, with its digest in Content-Digest (RFC 9530)
    sent = base64.b64encode(hashlib.sha256(data).digest()).decode()
    again = _send(client, f"{base}/files/{file_id}/versions", data, editor, Content_Digest=f"sha-256=:{sent}:")
    assert again.status_code == 201 and again.json()["version_index"] == 2, again.text


def test_what_is_not_a_geodata_file_or_not_the_bytes_said_is_refused_and_not_kept(
    geo_only: tuple[TestClient, World, Settings], tmp_path: Path
) -> None:
    client, world, settings = geo_only
    editor = login_as(client, world, "editor").headers
    base = f"/geo/1.0/projects/{world.project_id}"
    data = make_gpkg(tmp_path / "plankarta.gpkg").read_bytes()
    stored = _stored(settings)
    for name, body, headers, status in (
        ("plankarta.gpkg", b"#!/bin/sh\necho not a database\n", {}, 415),
        ("plankarta.gpkg", data, {"Content-Type": "application/octet-stream"}, 415),
        ("plankarta.geojson", data, {"Content-Type": "application/geo+json"}, 415),
        ("../../etc/passwd.gpkg", data, {}, 400),
        ("plankarta.shp", data, {}, 400),
        ("plankarta.gpkg", b"", {}, 415),
    ):
        refused = client.post(
            f"{base}/files", params={"name": name}, content=body, headers={"Content-Type": GPKG, **editor, **headers}
        )
        assert refused.status_code == status, (name, headers, refused.text)
    wrong = client.post(
        f"{base}/files",
        params={"name": "plankarta.gpkg", "sha256": "0" * 64},
        content=data,
        headers={"Content-Type": GPKG, **editor},
    )
    assert wrong.status_code == 400
    assert _stored(settings) == stored, "nothing refused stays in the storage"
    geojson = make_geojson(tmp_path / "plan.geojson").read_bytes()
    taken = client.post(
        f"{base}/files",
        params={"name": "plan.geojson"},
        content=geojson,
        headers={"Content-Type": "application/geo+json", **editor},
    )
    assert taken.status_code == 201 and taken.json()["content_type"] == "application/geo+json", taken.text


def test_the_same_idempotency_key_gives_the_first_answer_and_other_bytes_422(
    geo_only: tuple[TestClient, World, Settings], tmp_path: Path
) -> None:
    client, world, _ = geo_only
    editor = login_as(client, world, "editor").headers
    base = f"/geo/1.0/projects/{world.project_id}"
    data = make_gpkg(tmp_path / "plankarta.gpkg").read_bytes()
    key = "upload-of-the-plan-1"
    first = _send(client, f"{base}/files", data, editor, name="plankarta.gpkg", Idempotency_Key=key)
    second = _send(client, f"{base}/files", data, editor, name="plankarta.gpkg", Idempotency_Key=key)
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json(), "a retry makes no second file"
    assert len(client.get(f"{base}/files", headers=editor).json()["files"]) == 1
    other = _send(client, f"{base}/files", data + b"\x00", editor, name="plankarta.gpkg", Idempotency_Key=key)
    assert other.status_code == 422


def test_only_an_editor_of_the_project_adds_or_removes_and_delete_follows_if_match(
    geo_only: tuple[TestClient, World, Settings], tmp_path: Path
) -> None:
    client, world, settings = geo_only
    base = f"/geo/1.0/projects/{world.project_id}"
    data = make_gpkg(tmp_path / "plankarta.gpkg").read_bytes()
    assert client.post(f"{base}/files", params={"name": "p.gpkg"}, content=data).status_code == 401, "a token, always"
    for who, status in (("viewer", 403), ("contributor", 403), ("outsider", 404)):
        headers = login_as(client, world, who).headers
        assert _send(client, f"{base}/files", data, headers, name="p.gpkg").status_code == status, who
    editor = login_as(client, world, "editor").headers
    file_id = _send(client, f"{base}/files", data, editor, name="p.gpkg").json()["file_id"]
    assert _round(settings) == 1
    outsider = login_as(client, world, "outsider").headers
    assert client.get(f"{base}/files/{file_id}", headers=outsider).status_code == 404
    assert client.get(f"{base}/files/not-a-file", headers=editor).status_code == 404
    viewer = login_as(client, world, "viewer").headers
    assert client.delete(f"{base}/files/{file_id}", headers=viewer).status_code == 403
    looked = client.get(f"{base}/files/{file_id}", headers=editor)
    newer = _send(client, f"{base}/files/{file_id}/versions", data, editor)
    assert newer.status_code == 201
    stale = client.delete(f"{base}/files/{file_id}", headers={**editor, "If-Match": looked.json()["etag"]})
    assert stale.status_code == 412, "the file changed since the client looked"
    current = client.get(f"{base}/files/{file_id}", headers=editor)
    gone = client.delete(f"{base}/files/{file_id}", headers={**editor, "If-Match": current.headers["etag"]})
    assert gone.status_code == 204, gone.text
    assert client.get(f"{base}/files/{file_id}", headers=editor).status_code == 404
    assert client.get(f"{base}/collections", headers=editor).json()["collections"] == [], "its layers went too"


def test_with_the_dataregium_module_the_documents_api_is_the_way_in(
    postgis_target: PostgresTarget, tmp_path: Path
) -> None:
    asyncio.run(_emptied(postgis_target))
    settings = _settings(postgis_target, tmp_path, ["cde", "geo"])
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        editor = login_as(client, world, "editor").headers
        base = f"/geo/1.0/projects/{world.project_id}"
        data = make_gpkg(tmp_path / "plankarta.gpkg").read_bytes()
        assert _send(client, f"{base}/files", data, editor, name="p.gpkg").status_code == 404
        assert client.get(f"{base}/files", headers=editor).status_code == 404
        assert not client.get("/.well-known/dataregium").json()["extensions"]["geo"]["files"]["enabled"]
