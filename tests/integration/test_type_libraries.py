# This file was generated with the assistance of an AI coding tool.
"""Type libraries at the project's, the team's and the file's level (ADR 0038, F260, F261 a; PLAN 12 a), on PostgreSQL:
who keeps each level, what a member reaches from a container, the types read from the library's file, and a change
set that takes a type from a library the container reaches, refused for one it does not."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from opencde.main import create_app
from opencde.settings import Settings
from tests.integration.conftest import bim_settings
from tests.integration.conftest_accounts import World, build_world, login_as
from tests.integration.test_container_search_and_locks import _container
from tests.integration.test_containers import _uploaded
from tests.integration.test_ifc_validation import checked, upload
from tests.integration.test_model_ops import _trial
from tests.integration.test_web_signin import web_sign_in

pytestmark = [pytest.mark.integration, pytest.mark.security]

BASE = "/documents/1.0"
SETS = "/model-ops/1.0/change-sets"
LIBRARY_GUID, LIBRARY_TYPE = "0Lib0Type0000000000001", "YV-LIB"


def _ifc4(*, library: bool) -> bytes:
    """An IFC4 model, and with ``library`` one with a wall type the model does not hold."""
    import ifcopenshell.api.root

    from tests.unit.test_ifc_ops import new_model

    model = new_model()
    if library:
        wall_type = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWallType", name=LIBRARY_TYPE)
        wall_type.GlobalId = LIBRARY_GUID
    return model.to_string().encode("utf-8")


@pytest.fixture
def made(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World]]:
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world


def _ifc(client: TestClient, world: World, editor: Any, title: str) -> str:
    """A container whose file is named as an IFC file (the routes read only its name without the IFC-DB module)."""
    data = b"ISO-10303-21;"
    body = {"title": title, "file": {"file_name": f"{title}.ifc", "size_in_bytes": len(data)}}
    made = client.post(f"{BASE}/projects/{world.project_id}/containers", json=body, headers=editor.headers)
    assert made.status_code == 201, made.text
    _uploaded(client, editor, made.json()["upload"], data)
    return made.json()["container"]["document_id"]


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_each_level_is_kept_by_its_keeper_and_reached_from_its_files(made: tuple[TestClient, World]) -> None:
    client, world = made
    manager, editor = login_as(client, world, "manager"), login_as(client, world, "editor")
    viewer, outsider = login_as(client, world, "viewer"), login_as(client, world, "outsider")
    base = f"{BASE}/projects/{world.project_id}"
    libraries = f"{base}/type-libraries"
    shared = _ifc(client, world, editor, "Typer")
    own = _ifc(client, world, editor, "Egna typer")
    model = _ifc(client, world, editor, "Modell")
    other = _ifc(client, world, editor, "Annan modell")
    text = _container(client, world, editor, {"title": "Beskrivning"}, b"text")

    as_project = {"document_id": shared, "level": "project"}
    assert client.post(libraries, json=as_project, headers=editor.headers).status_code == 403, "a manager's"
    assert client.post(libraries, json=as_project, headers=outsider.headers).status_code == 404
    added = client.post(libraries, json=as_project, headers=manager.headers)
    assert added.status_code == 201, added.text
    project_library = added.json()["id"]
    assert client.post(libraries, json=as_project, headers=manager.headers).status_code == 409
    not_ifc = client.post(libraries, json={"document_id": text, "level": "project"}, headers=manager.headers)
    assert not_ifc.status_code == 400 and not_ifc.json()["field"] == "document_id"

    as_file = {"document_id": own, "level": "file", "container_id": model}
    assert client.post(libraries, json=as_file, headers=viewer.headers).status_code == 403, "who changes the file"
    itself = client.post(libraries, json={**as_file, "container_id": own}, headers=editor.headers)
    assert itself.status_code == 400 and itself.json()["field"] == "container_id"
    filed = client.post(libraries, json=as_file, headers=editor.headers)
    assert filed.status_code == 201, filed.text
    file_library = filed.json()["id"]
    no_team = client.post(libraries, json={"document_id": own, "level": "team"}, headers=manager.headers)
    assert no_team.status_code == 400 and no_team.json()["field"] == "team_id"

    def reached(session: Any, container: str | None = None) -> list[tuple[str, str]]:
        params = {"container_id": container} if container else {}
        answer = client.get(libraries, params=params, headers=session.headers)
        assert answer.status_code == 200, answer.text
        return [(item["id"], item["level"]) for item in answer.json()["items"]]

    assert reached(viewer) == [(project_library, "project")], "the project's from anywhere"
    assert reached(editor, model) == [(file_library, "file"), (project_library, "project")], "the file's first"
    assert reached(editor, other) == [(project_library, "project")], "a file's library serves that file alone"
    item = client.get(libraries, params={"container_id": model}, headers=editor.headers).json()["items"][0]
    assert (item["name"], item["version"], item["types"], item["container_id"]) == ("Egna typer", 1, None, model)
    assert client.get(libraries, headers=outsider.headers).status_code == 404
    unseen = client.get(
        libraries, params={"container_id": "6f6f6f6f-6f6f-4f6f-8f6f-6f6f6f6f6f6f"}, headers=editor.headers
    )
    assert unseen.status_code == 404, "a container the member does not see"
    for library in (file_library, "6f6f6f6f-6f6f-4f6f-8f6f-6f6f6f6f6f6f", "x"):
        assert client.get(f"{libraries}/{library}/types", headers=editor.headers).status_code == 404

    assert client.delete(f"{libraries}/{project_library}", headers=editor.headers).status_code == 403
    assert client.delete(f"{libraries}/{project_library}", headers=manager.headers).status_code == 204
    assert client.delete(f"{libraries}/{file_library}", headers=editor.headers).status_code == 204
    assert (
        reached(editor, model) == []
        and client.get(f"{base}/containers/{own}", headers=editor.headers).status_code == 200
    )


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_change_set_takes_a_type_from_a_library_its_file_reaches(settings: Settings, clean_database: None) -> None:
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    settings = bim_settings(settings)
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        manager, editor = login_as(client, world, "manager"), login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        version = upload(client, world, editor, "modell.ifc", _ifc4(library=False))
        checked(client, editor, version)
        library_version = upload(client, world, editor, "typbibliotek.ifc", _ifc4(library=True))
        libraries = f"{BASE}/projects/{world.project_id}/type-libraries"
        added = client.post(
            libraries, json={"document_id": library_version["document_id"], "level": "project"}, headers=manager.headers
        )
        assert added.status_code == 201, added.text
        library = added.json()["id"]
        (listed,) = client.get(libraries, headers=editor.headers).json()["items"]
        assert listed["types"] is not None and listed["types"] >= 1, listed
        types = client.get(f"{libraries}/{library}/types", headers=editor.headers)
        assert types.status_code == 200, types.text
        found = {item["guid"]: item for item in types.json()["items"]}
        assert (found[LIBRARY_GUID]["name"], found[LIBRARY_GUID]["ifc_class"]) == (LIBRARY_TYPE, "IfcWallType")

        opened = client.post(SETS, json={"document_id": version["document_id"]}, headers=editor.headers)
        assert opened.status_code == 201, opened.text
        one = f"{SETS}/{opened.json()['changeset_id']}"
        for stranger in ("6f6f6f6f-6f6f-4f6f-8f6f-6f6f6f6f6f6f", library_version["document_id"], "Typbibliotek"):
            step = {"tool": "append_type", "library": stranger, "type": LIBRARY_TYPE}
            refused = client.post(f"{one}/steps", json={"ops": [step]}, headers=editor.headers)
            assert refused.status_code == 400 and refused.json()["field"] == "library", refused.text
            assert stranger not in refused.json()["message"], "said alike, quoting nothing"
        step = {"tool": "append_type", "library": library, "type": LIBRARY_TYPE}
        assert client.post(f"{one}/steps", json={"ops": [step]}, headers=editor.headers).status_code == 200
        assert client.post(f"{one}/try", headers=editor.headers).status_code == 202
        trial = _trial(client, editor, opened.json()["changeset_id"])
        assert trial["state"] == "done", trial
        assert trial["result"]["failed"] is None, trial["result"]
        assert trial["result"]["created"]["new-1"] == LIBRARY_GUID, "the library's GlobalId is kept"
