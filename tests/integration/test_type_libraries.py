# This file was generated with the assistance of an AI coding tool.
"""Type libraries at every level (ADR 0038, F260, F261 a; PLAN 12 a to c), on PostgreSQL: who keeps each level, what
a member reaches from a container, the types read from the library's file, a change set that takes a type from a
library the container reaches, refused for one it does not, and the uploaded libraries of the server, an organisation
and a user with their versions."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataregium.main import create_app
from dataregium.settings import Settings
from tests.integration.conftest import bim_settings
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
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
        assert listed["links"]["file"].endswith(f"/documents/{library_version['document_id']}/versions/1/download")
        assert client.get(f"{libraries}/{library}/file", headers=editor.headers).status_code == 404, "the API's"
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


def _send(client: TestClient, url: str, headers: dict[str, str], data: bytes, name: str | None = None) -> Any:
    """A library's file as the request body, named in Content-Disposition."""
    disposition = {"Content-Disposition": 'attachment; filename="typer.ifc"'}
    params = {"name": name} if name else {}
    return client.post(url, params=params, content=data, headers={**headers, **disposition})


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_the_server_an_organisation_and_a_user_keep_uploaded_libraries(
    settings: Settings, clean_database: None
) -> None:
    """PLAN 12 b and c: the server's administrators, an organisation's managers and each user upload libraries with
    versions; a member reaches the server's, the organisation's of a linked project and the member's own, in that
    order after the project's, and a change set takes a type from the user's own."""
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    settings = bim_settings(settings)
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        admin = login_with_scope(client, world, "admin", "profile admin").headers
        owner = login_as(client, world, "outsider").headers  # the organisation's manager, outside the project
        manager, viewer = login_as(client, world, "manager").headers, login_as(client, world, "viewer").headers
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        library = _ifc4(library=True)

        server = "/admin/api/type-libraries"
        assert _send(client, server, manager, library, "Server").status_code == 403
        made = _send(client, server, admin, library, "Servertyper")
        assert made.status_code == 201, made.text
        server_library = made.json()["id"]
        assert (made.json()["level"], made.json()["version"]) == ("server", 1)
        assert made.json()["versions"][0]["sha256"] and made.json()["versions"][0]["file_name"] == "typer.ifc"
        assert _send(client, server, admin, library).status_code == 400, "a name is required"

        oid = client.post("/admin/api/organisations", json={"name": "City"}, headers=admin).json()["organisation_id"]
        for user, role in (("outsider", "manager"), ("viewer", "member")):
            client.put(
                f"/admin/api/organisations/{oid}/members/{world.users[user]}", json={"role": role}, headers=admin
            )
        link = f"/admin/api/projects/{world.project_id}/organisation"
        assert client.put(link, json={"organisation_id": oid}, headers=admin).status_code == 200
        organisation = f"{BASE}/organisations/{oid}/type-libraries"
        assert _send(client, organisation, viewer, library, "Typer").status_code == 403, "a member, no manager"
        assert _send(client, organisation, manager, library, "Typer").status_code == 404, "no member"
        made = _send(client, organisation, owner, library, "Stadens typer")
        assert made.status_code == 201, made.text
        organisation_library = made.json()["id"]
        wrong = client.post(
            organisation, params={"name": "Text"}, content=b"text",
            headers={**owner, "Content-Disposition": 'attachment; filename="typer.txt"'},
        )  # fmt: skip
        assert wrong.status_code == 400 and wrong.json()["field"] == "file"
        again = _send(client, f"{organisation}/{organisation_library}/versions", owner, library)
        assert again.status_code == 201 and [v["version"] for v in again.json()["versions"]] == [2, 1], again.text
        assert [item["id"] for item in client.get(organisation, headers=viewer).json()["items"]] == [
            organisation_library
        ]

        mine = f"{BASE}/users/me/type-libraries"
        made = _send(client, mine, editor.headers, library, "Mina typer")
        assert made.status_code == 201, made.text
        own_library = made.json()["id"]
        assert client.get(mine, headers=viewer).json()["items"] == [], "the user's alone"
        assert client.delete(f"{mine}/{own_library}", headers=viewer).status_code == 404

        libraries = f"{BASE}/projects/{world.project_id}/type-libraries"

        def levels(headers: dict[str, str]) -> list[tuple[str, str]]:
            answer = client.get(libraries, headers=headers)
            assert answer.status_code == 200, answer.text
            return [(item["id"], item["level"]) for item in answer.json()["items"]]

        assert levels(editor.headers) == [
            (own_library, "user"), (organisation_library, "organisation"), (server_library, "server")
        ]  # fmt: skip
        assert levels(viewer) == [(organisation_library, "organisation"), (server_library, "server")]
        listed = {item["id"]: item for item in client.get(libraries, headers=viewer).json()["items"]}
        assert listed[organisation_library]["version"] == 2 and listed[organisation_library]["file"]["sha256"]
        download = listed[server_library]["links"]["file"]
        assert download.endswith(f"/projects/{world.project_id}/type-libraries/{server_library}/file")
        got = client.get(download, headers=viewer)
        assert got.status_code == 200 and got.content == library, got.text
        assert got.headers["etag"] == f'"{listed[server_library]["file"]["sha256"]}"'
        unchanged = client.get(download, headers={**viewer, "If-None-Match": got.headers["etag"]})
        assert (
            unchanged.status_code == 304 and unchanged.headers["etag"] == got.headers["etag"] and not unchanged.content
        )
        assert client.get(download, headers={**viewer, "If-None-Match": '"0"'}).content == library
        assert client.get(f"{libraries}/{own_library}/file", headers=viewer).status_code == 404, "another's own"
        assert client.get(f"{libraries}/{own_library}/file", headers=editor.headers).content == library
        types = client.get(f"{libraries}/{server_library}/types", headers=viewer)
        assert types.status_code == 200, types.text
        assert LIBRARY_GUID in {item["guid"] for item in types.json()["items"]}
        assert client.get(f"{libraries}/{own_library}/types", headers=viewer).status_code == 404, "another's own"

        version = upload(client, world, editor, "modell.ifc", _ifc4(library=False))
        checked(client, editor, version)
        opened = client.post(SETS, json={"document_id": version["document_id"]}, headers=editor.headers)
        one = f"{SETS}/{opened.json()['changeset_id']}"
        step = {"tool": "append_type", "library": own_library, "type": LIBRARY_TYPE}
        assert client.post(f"{one}/steps", json={"ops": [step]}, headers=editor.headers).status_code == 200
        assert client.post(f"{one}/try", headers=editor.headers).status_code == 202
        trial = _trial(client, editor, opened.json()["changeset_id"])
        assert trial["result"]["failed"] is None and trial["result"]["created"]["new-1"] == LIBRARY_GUID, trial

        assert client.put(link, json={"organisation_id": None}, headers=admin).status_code == 200
        assert levels(viewer) == [(server_library, "server")], "an unlinked project's files reach it no more"
        assert client.delete(f"{mine}/{own_library}", headers=editor.headers).status_code == 204
        assert client.delete(f"{organisation}/{organisation_library}", headers=owner).status_code == 204
        assert client.delete(f"{server}/{server_library}", headers=admin).status_code == 204
        assert levels(editor.headers) == []
        kept = [p for p in settings.data_dir.rglob("*") if "type-libraries" in p.parts and p.is_file()]
        assert kept == [], "the versions' files go with their library"


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_an_assets_libraries_are_kept_by_its_organisation_and_reached_from_its_projects(
    settings: Settings, clean_database: None
) -> None:
    """PLAN 12, F261 a: an organisation's managers keep the libraries of its assets, its members read them, and the
    files of a project linked to the asset reach them, between the project's and the organisation's; a project linked
    to another asset does not, and neither an asset nor its organisation is deleted while it keeps libraries."""
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    settings = bim_settings(settings)
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        admin = login_with_scope(client, world, "admin", "profile admin").headers
        owner = login_as(client, world, "outsider").headers  # the organisation's manager, outside the project
        manager, viewer = login_as(client, world, "manager").headers, login_as(client, world, "viewer").headers
        library = _ifc4(library=True)

        def made(url: str, body: dict[str, str]) -> str:
            answer = client.post(url, json=body, headers=admin)
            assert answer.status_code == 201, answer.text
            return answer.json()

        oid = made("/admin/api/organisations", {"name": "City"})["organisation_id"]
        hall = made(f"/admin/api/organisations/{oid}/assets", {"name": "Town hall"})["asset_id"]
        school = made(f"/admin/api/organisations/{oid}/assets", {"name": "School"})["asset_id"]
        other = made("/admin/api/organisations", {"name": "Elsewhere"})["organisation_id"]
        stranger = made(f"/admin/api/organisations/{other}/assets", {"name": "Depot"})["asset_id"]
        for user, role in (("outsider", "manager"), ("viewer", "member")):
            client.put(
                f"/admin/api/organisations/{oid}/members/{world.users[user]}", json={"role": role}, headers=admin
            )
        link = f"/admin/api/projects/{world.project_id}/organisation"
        assert client.put(link, json={"organisation_id": oid, "asset_id": hall}, headers=admin).status_code == 200

        assets = f"{BASE}/organisations/{oid}/assets/{hall}/type-libraries"
        assert _send(client, assets, viewer, library, "Typer").status_code == 403, "a member, no manager"
        assert _send(client, assets, manager, library, "Typer").status_code == 404, "no member"
        foreign = f"{BASE}/organisations/{oid}/assets/{stranger}/type-libraries"
        assert _send(client, foreign, owner, library, "Typer").status_code == 404, "another organisation's asset"
        assert client.get(foreign, headers=viewer).status_code == 404
        answer = _send(client, assets, owner, library, "Stadshusets typer")
        assert answer.status_code == 201, answer.text
        hall_library = answer.json()["id"]
        assert (answer.json()["level"], answer.json()["asset_id"], answer.json()["organisation_id"]) == (
            "asset", hall, oid
        )  # fmt: skip
        again = _send(client, f"{assets}/{hall_library}/versions", owner, library)
        assert again.status_code == 201 and [v["version"] for v in again.json()["versions"]] == [2, 1], again.text
        assert [item["id"] for item in client.get(assets, headers=viewer).json()["items"]] == [hall_library]
        organisation = f"{BASE}/organisations/{oid}/type-libraries"
        assert client.get(organisation, headers=viewer).json()["items"] == [], "the asset's are not the organisation's"
        city_library = _send(client, organisation, owner, library, "Stadens typer").json()["id"]
        school_libraries = f"{BASE}/organisations/{oid}/assets/{school}/type-libraries"
        assert client.get(school_libraries, headers=viewer).json()["items"] == []
        assert client.delete(f"{school_libraries}/{hall_library}", headers=owner).status_code == 404

        libraries = f"{BASE}/projects/{world.project_id}/type-libraries"

        def levels() -> list[tuple[str, str]]:
            answer = client.get(libraries, headers=viewer)
            assert answer.status_code == 200, answer.text
            return [(item["id"], item["level"]) for item in answer.json()["items"]]

        assert levels() == [(hall_library, "asset"), (city_library, "organisation")]
        listed = {item["id"]: item for item in client.get(libraries, headers=viewer).json()["items"]}
        assert listed[hall_library]["asset_id"] == hall and listed[hall_library]["version"] == 2
        got = client.get(listed[hall_library]["links"]["file"], headers=viewer)
        assert got.status_code == 200 and got.content == library, got.text

        refused = client.delete(f"/admin/api/assets/{hall}", headers=admin)
        assert client.put(link, json={"organisation_id": oid, "asset_id": school}, headers=admin).status_code == 200
        assert levels() == [(city_library, "organisation")], "a project of another asset reaches it no more"
        assert client.put(link, json={"organisation_id": None}, headers=admin).status_code == 200
        kept = client.delete(f"/admin/api/assets/{hall}", headers=admin)
        assert kept.status_code == 409, "an asset keeping libraries stays, so that their files go with them"
        assert (
            refused.status_code == 409
            and client.delete(f"/admin/api/organisations/{oid}", headers=admin).status_code == 409
        )
        assert client.delete(f"{assets}/{hall_library}", headers=owner).status_code == 204
        assert client.delete(f"{organisation}/{city_library}", headers=owner).status_code == 204
        assert client.delete(f"/admin/api/assets/{hall}", headers=admin).status_code == 204
        files = [p for p in settings.data_dir.rglob("*") if "type-libraries" in p.parts and p.is_file()]
        assert files == [], "the versions' files go with their library"


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_an_ai_lists_the_libraries_and_takes_a_type_through_mcp(settings: Settings, clean_database: None) -> None:
    """PLAN 12 d: list_type_libraries gives the libraries and their types; append_type names one by its id, and a
    library the document does not reach is refused when the step is added, quoting nothing."""
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    from tests.integration.test_mcp_change_sets import _bound, _ok, _tool

    settings = bim_settings(settings, mcp_enabled=True)
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        admin = login_with_scope(client, world, "admin", "profile admin").headers
        policy = client.patch(f"/admin/api/projects/{world.project_id}", json={"ai_policy": "cloud"}, headers=admin)
        assert policy.status_code == 200, policy.text
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        version = upload(client, world, editor, "modell.ifc", _ifc4(library=False))
        checked(client, editor, version)
        made = _send(client, "/admin/api/type-libraries", admin, _ifc4(library=True), "Servertyper")
        library = made.json()["id"]
        ai = _bound(client, world, "editor", "mcp mcp:propose")

        listed = _ok(_tool(client, ai, "list_type_libraries", {"project_id": world.project_id, "document_id": None}))
        (found,) = listed["libraries"]
        assert (found["id"], found["level"], found["version"]) == (library, "server", 1)
        assert LIBRARY_GUID in {item["guid"] for item in found["types"]}, "the types read for the AI"

        opened = _ok(
            _tool(client, ai, "open_changeset", {"document_id": version["document_id"], "version_index": None})
        )
        handle = opened["changeset_id"]
        stranger = "6f6f6f6f-6f6f-4f6f-8f6f-6f6f6f6f6f6f"
        refused = _tool(client, ai, "append_type", {"changeset_id": handle, "library": stranger, "type": LIBRARY_TYPE})
        assert refused["isError"] is True and stranger not in refused["content"][0]["text"]
        taken = _ok(
            _tool(client, ai, "append_type", {"changeset_id": handle, "library": library, "type": LIBRARY_TYPE})
        )
        assert taken["ref"] == "new-1", taken
        steps = _ok(_tool(client, ai, "manage_changeset", {"changeset_id": handle, "action": "list"}))
        assert len(steps["steps"]) == 1, steps


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_an_administrator_keeps_the_servers_libraries_on_a_page(made: tuple[TestClient, World]) -> None:
    """ADR 0033 and 0038: the module's page in the administration uploads a library and its next version from a form
    without JavaScript, refuses a file that is no IFC file, and removes a library with the administrator's password;
    no one else sees it."""
    from tests.integration.test_web_signin import form_token

    client, world = made
    page = "/admin/cde/type-libraries"
    web_sign_in(client, world, "editor")
    assert client.get(page).status_code == 404, "an HTML 404 for anyone but an administrator"
    client.cookies.clear()
    web_sign_in(client, world, "admin")
    shown = client.get(page)
    assert shown.status_code == 200 and 'enctype="multipart/form-data"' in shown.text

    def send(path: str, html: str, files: dict[str, Any] | None = None, **fields: str) -> str:
        sent = client.post(
            path, data={"form_token": form_token(html), **fields}, files=files or {}, follow_redirects=False
        )
        assert sent.status_code == 303, sent.text[:300]
        return sent.headers["location"]

    assert send(page, shown.text, {"file": ("typer.txt", b"ISO-10303-21;")}, name="Servertyper").endswith(
        "notice=file_refused"
    )
    assert send(page, shown.text, {"file": ("typer.ifc", b"")}, name="Servertyper").endswith("notice=file_refused")
    assert send(page, shown.text, {"file": ("typer.ifc", b"ISO-10303-21;")}, name="Servertyper").endswith(
        "notice=created"
    )
    admin = login_with_scope(client, world, "admin", "profile admin").headers
    (library,) = client.get("/admin/api/type-libraries", headers=admin).json()["items"]
    assert (library["name"], library["version"], library["versions"][0]["file_name"]) == ("Servertyper", 1, "typer.ifc")

    shown = client.get(page)
    forms = shown.text.split(f'action="{page}/{library["id"]}"')
    assert len(forms) == 3, "the next version and the removal"
    action = f"{page}/{library['id']}"
    assert send(action, forms[1], {"file": ("typer2.ifczip", b"PK\x03\x04")}, action="version").endswith("notice=saved")
    assert client.get("/admin/api/type-libraries", headers=admin).json()["items"][0]["version"] == 2
    assert send(action, forms[1], {"file": ("x.ifc", b"ISO")}, action="version").endswith("notice=saved")
    assert send(page, forms[1], {"file": ("x.ifc", b"ISO")}, name="Other").endswith("notice=form_expired"), (
        "a library's token is not the new library's"
    )
    assert send(action, forms[2], action="remove", confirm_password="wrong").endswith("notice=wrong_password")
    assert send(action, forms[2], action="remove", confirm_password=world.password).endswith("notice=deleted")
    assert client.get("/admin/api/type-libraries", headers=admin).json()["items"] == []
    assert client.post(action, data={"form_token": form_token(forms[2])}).status_code == 404
    events = [e["type"] for e in client.get("/admin/api/audit", headers=admin).json()["items"]]
    assert {"admin.type_library_added", "admin.type_library_version", "admin.type_library_removed"} <= set(events)


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_type_with_a_shape_is_previewed_as_gltf(settings: Settings, clean_database: None) -> None:
    """Dataspatium's F521 a: a type with a shape names its preview, which is binary glTF kept by its ETag; a type
    without one names none, and neither it nor an unknown GlobalId has a preview."""
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    import ifcopenshell.api.context
    import ifcopenshell.api.geometry
    import ifcopenshell.api.root

    from tests.unit.test_ifc_ops import new_model

    model = new_model()
    body = ifcopenshell.api.context.add_context(
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=model.by_type("IfcGeometricRepresentationContext")[0],
    )
    table = ifcopenshell.api.root.create_entity(model, ifc_class="IfcFurnitureType", name="Bord")
    shape = ifcopenshell.api.geometry.add_wall_representation(
        model, context=body, length=1.2, height=0.75, thickness=0.8
    )
    ifcopenshell.api.geometry.assign_representation(model, product=table, representation=shape)
    bare = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWallType", name="Skikt")

    settings = bim_settings(settings)
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        admin = login_with_scope(client, world, "admin", "profile admin").headers
        viewer = login_as(client, world, "viewer").headers
        made = _send(client, "/admin/api/type-libraries", admin, model.to_string().encode("utf-8"), "Möbler")
        assert made.status_code == 201, made.text
        types = f"{BASE}/projects/{world.project_id}/type-libraries/{made.json()['id']}/types"
        listed = client.get(types, headers=viewer)
        assert listed.status_code == 200, listed.text
        found = {item["guid"]: item for item in listed.json()["items"]}
        assert found[bare.GlobalId]["preview"] is None, "layers alone are drawn by the client"
        url = found[table.GlobalId]["preview"]["gltf_url"]
        assert url.endswith(f"/types/{table.GlobalId}/preview.glb"), url

        preview = client.get(url, headers=viewer)
        assert preview.status_code == 200, preview.text
        assert preview.headers["content-type"] == "model/gltf-binary" and preview.content[:4] == b"glTF"
        assert preview.headers["cache-control"] == "private, max-age=86400"
        etag = preview.headers["etag"]
        again = client.get(url, headers={**viewer, "If-None-Match": etag})
        assert (again.status_code, again.content) == (304, b"")
        assert client.get(f"{types}/{bare.GlobalId}/preview.glb", headers=viewer).status_code == 404
        assert client.get(f"{types}/{'0' * 22}/preview.glb", headers=viewer).status_code == 404
        assert client.get(f"{types}/{table.GlobalId}/preview.glb").status_code == 401
