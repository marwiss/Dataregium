# This file was generated with the assistance of an AI coding tool.
"""``/kpl/1.0`` (F228 a to F231 a, Dataspatium's B-102): the caller's projects with its role, a control point's
properties under If-Match, the server's signature on a verifikat, which then stays as it was, and the template."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from opencde.accounts.roles import Role
from opencde.kpl import signing
from opencde.main import create_app
from opencde.settings import Settings
from tests.integration.conftest_accounts import World, build_world, login_as, login_with_scope
from tests.integration.test_performers import _role, _topic

pytestmark = pytest.mark.integration


@pytest.fixture
def plan(settings: Settings, clean_database: None) -> Iterator[tuple[TestClient, World, Settings]]:
    world = build_world(settings)
    _role(settings, world.project_id, world.users["contributor"], Role.PERFORMER)
    _role(settings, world.project_id, world.users["viewer"], Role.COMMENTER)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        yield client, world, settings


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_projects_and_properties(plan: tuple[TestClient, World, Settings]) -> None:
    client, world, _ = plan
    manager = login_as(client, world, "manager").headers
    performer = login_as(client, world, "contributor").headers
    nämnd = login_as(client, world, "viewer").headers
    listed = client.get("/kpl/1.0/projects", headers=performer)
    assert listed.status_code == 200, listed.text
    (project,) = [p for p in listed.json()["projects"] if p["project_id"] == world.project_id]
    assert project["role"] == "performer" and project["template"] is None
    assert listed.json()["user"]["id"] == "contributor"
    assert client.get("/kpl/1.0/projects").status_code == 401

    mine = _topic(client, world, manager, "Fuktmätning", "contributor")
    other = _topic(client, world, manager, "Brandcell", "editor")
    url = f"/kpl/1.0/projects/{world.project_id}/topics/{mine}/properties"
    empty = client.get(url, headers=performer)
    assert empty.status_code == 200 and empty.json() == {"properties": {}}
    first = {"measured_value": {"value": 2.1, "unit": "%"}, "requirements": [3, 9], "plan_version": "B"}
    put = client.put(url, json={"properties": first}, headers={**performer, "If-Match": empty.headers["ETag"]})
    assert put.status_code == 200 and put.json() == {"properties": first}, put.text
    assert put.headers["ETag"] != empty.headers["ETag"]
    stale = client.put(url, json={"properties": {}}, headers={**performer, "If-Match": empty.headers["ETag"]})
    assert stale.status_code == 412, "a write on a stale read is refused"
    read = client.get(url, headers=nämnd)
    assert read.json() == {"properties": first} and read.headers["ETag"] == put.headers["ETag"]
    assert client.put(url, json={"properties": {}}, headers=nämnd).status_code == 403, "a commenter only comments"
    for wrong in ({"requirements": [12]}, {"unknown": 1}, {"basis": "x" * 3000}):
        assert client.put(url, json={"properties": wrong}, headers=performer).status_code == 400
    hidden = f"/kpl/1.0/projects/{world.project_id}/topics/{other}/properties"
    assert client.get(hidden, headers=performer).status_code == 404, "another's topic does not exist for it"
    outsider = login_as(client, world, "outsider").headers
    assert client.get(url, headers=outsider).status_code == 404


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_signed_verifikat_verifies_and_stays(plan: tuple[TestClient, World, Settings]) -> None:
    client, world, settings = plan
    manager = login_as(client, world, "manager").headers
    performer = login_as(client, world, "contributor").headers
    topic = _topic(client, world, manager, "Fuktmätning", "contributor")
    base = f"/bcf/3.0/projects/{world.project_id}/topics/{topic}"
    client.put(
        f"/kpl/1.0/projects/{world.project_id}/topics/{topic}/properties",
        json={"properties": {"plan_version": "B"}},
        headers=performer,
    )
    said = client.post(f"{base}/comments", json={"comment": "Uppmätt 2,1 %"}, headers=performer)
    assert said.status_code == 201, said.text
    comment = said.json()["guid"]
    url = f"/kpl/1.0/projects/{world.project_id}/topics/{topic}/comments/{comment}/signature"
    assert client.get(url, headers=performer).status_code == 404, "not signed yet"
    assert client.post(url, headers=manager).status_code == 403, "its author alone has it signed"

    made = client.post(url, headers=performer)
    assert made.status_code == 201, made.text
    answer: dict[str, Any] = made.json()
    assert answer["algorithm"] == "Ed25519"
    keys = client.get("/kpl/1.0/signing-key").json()["keys"]
    (key,) = [k for k in keys if k["key_id"] == answer["key_id"]]
    assert key["active"] and signing.verify(key["public_key"], answer["signed"], answer["signature"])
    signed = json.loads(answer["signed"])
    assert signed["comment_guid"] == comment and signed["user"]["id"] == "contributor"
    assert signed["plan_version"] == "B" and signed["server"] == settings.public_url.rstrip("/")
    assert client.get(url, headers=manager).json() == answer, "every member reads it"
    assert client.post(url, headers=performer).status_code == 409, "signed once"

    changed = client.put(f"{base}/comments/{comment}", json={"comment": "Uppmätt 1,9 %"}, headers=performer)
    assert changed.status_code == 409, "a signed verifikat is not changed"
    assert client.delete(f"{base}/comments/{comment}", headers=manager).status_code == 409, "nor deleted"
    legacy = f"/bcf/2.1/projects/{world.project_id}/topics/{topic}/comments/{comment}"
    assert client.put(legacy, json={"comment": "x"}, headers=performer).status_code == 409, "nor through BCF 2.1"
    assert client.get(f"{base}/comments/{comment}", headers=manager).json()["comment"] == "Uppmätt 2,1 %"
    assert client.delete(base, headers=manager).status_code == 409, "nor its topic"
    legacy_topic = f"/bcf/2.1/projects/{world.project_id}/topics/{topic}"
    assert client.delete(legacy_topic, headers=manager).status_code == 409, "in BCF 2.1 either"
    assert client.get(base, headers=manager).status_code == 200
    unsigned = _topic(client, world, manager, "Ingen signatur", None)
    assert client.delete(f"/bcf/3.0/projects/{world.project_id}/topics/{unsigned}", headers=manager).status_code == 200


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_project_made_from_the_template(plan: tuple[TestClient, World, Settings]) -> None:
    client, world, settings = plan
    admin = login_with_scope(client, world, "admin", "profile admin").headers
    made = client.post("/admin/api/projects", json={"name": "Villa Ek", "template": "kontrollplan-pbl"}, headers=admin)
    assert made.status_code == 201, made.text
    project_id = made.json()["project_id"]
    assert client.post("/admin/api/projects", json={"name": "X", "template": "other"}, headers=admin).status_code == 400
    _role(settings, project_id, world.users["manager"], Role.MANAGER)
    manager = login_as(client, world, "manager").headers
    extensions = client.get(f"/bcf/3.0/projects/{project_id}/extensions", headers=manager).json()
    assert "Kontrollpunkt" in extensions["topic_type"] and "Egenskapskrav 11" in extensions["topic_label"]
    listed = client.get("/kpl/1.0/projects", headers=manager).json()["projects"]
    assert [p["template"] for p in listed if p["project_id"] == project_id] == ["kontrollplan-pbl"]
    well_known = client.get("/.well-known/dataregium").json()["extensions"]["kpl"]
    assert well_known["enabled"] and well_known["templates"] == ["kontrollplan-pbl"]


@pytest.mark.security
@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_comment_on_a_control_plans_topic_is_signed_as_a_jws_document(
    plan: tuple[TestClient, World, Settings],
) -> None:
    """F266 d, SA-254: the server signs every comment on a topic with the label Kontrollplan as it arrives, keeps the
    signature as F230 a does and adds it as a JWS in a BCF document the topic references, which its performer reads
    and verifies with the published key set; the documents the topic referenced are bound by their SHA-256."""
    import hashlib

    client, world, settings = plan
    admin = login_with_scope(client, world, "admin", "profile admin").headers
    made = client.post("/admin/api/projects", json={"name": "Villa Ek", "template": "kontrollplan-pbl"}, headers=admin)
    project_id = made.json()["project_id"]
    _role(settings, project_id, world.users["manager"], Role.MANAGER)
    _role(settings, project_id, world.users["contributor"], Role.PERFORMER)
    manager = login_as(client, world, "manager").headers
    performer = login_as(client, world, "contributor").headers
    base = f"/bcf/3.0/projects/{project_id}"

    def topic(labels: list[str]) -> str:
        body = {"title": "Fuktmätning", "assigned_to": "contributor", "labels": labels}
        created = client.post(f"{base}/topics", json=body, headers=manager)
        assert created.status_code == 201, created.text
        return created.json()["guid"]

    point = topic(["Kontrollplan", "Mätning"])
    disposition = {"Content-Disposition": 'attachment; filename="protokoll.pdf"'}
    attachment = client.post(f"{base}/documents", content=b"protokoll", headers={**manager, **disposition}).json()
    reference = {"document_guid": attachment["guid"], "description": "Bilaga"}
    assert client.post(f"{base}/topics/{point}/document_references", json=reference, headers=manager).status_code == 201

    said = client.post(f"{base}/topics/{point}/comments", json={"comment": "Uppmätt 2,1 %"}, headers=performer)
    assert said.status_code == 201, said.text
    comment = said.json()["guid"]
    kpl = f"/kpl/1.0/projects/{project_id}/topics/{point}/comments/{comment}/signature"
    assert client.get(kpl, headers=performer).status_code == 200, "signed as it arrived, as F230 a keeps it"
    assert client.post(kpl, headers=performer).status_code == 409
    changed = client.put(f"{base}/topics/{point}/comments/{comment}", json={"comment": "1,9 %"}, headers=performer)
    assert changed.status_code == 409, "a signed verifikat is not changed"

    references = client.get(f"{base}/topics/{point}/document_references", headers=performer).json()
    (signed,) = [r for r in references if r["description"] == "Serverns signatur (JWS)"]
    listed = {d["guid"]: d["filename"] for d in client.get(f"{base}/documents", headers=performer).json()}
    assert listed[signed["document_guid"]] == f"{comment}.jws"
    token = client.get(f"{base}/documents/{signed['document_guid']}", headers=performer).content.decode("ascii")
    payload = signing.jws_payload(token, client.get("/documents/1.0/jwks").json())
    assert payload is not None, "it verifies with the published key set"
    assert payload["kind"] == "control_plan_verification" and payload["v"] == 1
    assert (payload["project_id"], payload["topic_guid"], payload["comment_guid"]) == (project_id, point, comment)
    assert payload["author_id"] == world.users["contributor"] and payload["labels"] == ["Kontrollplan", "Mätning"]
    assert payload["comment_sha256"] == hashlib.sha256("Uppmätt 2,1 %".encode()).hexdigest()
    assert payload["documents"] == [{"guid": attachment["guid"], "sha256": hashlib.sha256(b"protokoll").hexdigest()}]
    assert payload["server"] == settings.public_url.rstrip("/") and payload["viewpoint_guid"] is None

    other = topic(["Mätning"])
    plain = client.post(f"{base}/topics/{other}/comments", json={"comment": "Noterat"}, headers=performer).json()
    unsigned = f"/kpl/1.0/projects/{project_id}/topics/{other}/comments/{plain['guid']}/signature"
    assert client.get(unsigned, headers=performer).status_code == 404, "a topic without the label is no control plan's"
    assert client.get(f"{base}/topics/{other}/document_references", headers=performer).json() == []


@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_project_made_from_the_template_before_gets_the_label(plan: tuple[TestClient, World, Settings]) -> None:
    """Migration 0029 (F266 d): a project of the template without the label gets it first, once; others stay."""
    from opencde.postgres import schema

    client, world, _ = plan
    postgres = client.app.state.postgres  # type: ignore[attr-defined]
    call = client.portal.call  # type: ignore[union-attr]
    older = {"topic_label": ["Egenskapskrav 1", "Mätning"], "stage": ["Grund"]}
    call(postgres.execute, "UPDATE projects SET template = 'kontrollplan-pbl', extensions = $2::jsonb WHERE project_id = $1",
         world.project_id, older)  # fmt: skip
    before = call(postgres.run, "SELECT project_id, extensions FROM projects WHERE project_id <> $1", world.project_id)
    migration = (schema.MIGRATIONS_DIR / "0029_control_plan_label.sql").read_text(encoding="utf-8")
    for _ in range(2):
        call(postgres.execute, migration)
    (row,) = call(postgres.run, "SELECT extensions FROM projects WHERE project_id = $1", world.project_id)
    assert row["extensions"] == {"topic_label": ["Kontrollplan", "Egenskapskrav 1", "Mätning"], "stage": ["Grund"]}
    after = call(postgres.run, "SELECT project_id, extensions FROM projects WHERE project_id <> $1", world.project_id)
    assert after == before, "a project of no template stays as it was"


@pytest.mark.security
@pytest.mark.parametrize("store_kind", ["postgres"], indirect=True)
def test_a_version_holding_a_control_plan_is_signed_as_a_jws_document(settings: Settings, clean_database: None) -> None:
    """F266 d, F268 a: a version whose IfcWorkPlan has the GlobalId of a topic with the label is signed as a JWS in a
    BCF document the topic references, each next version naming the one before; a plan without such a topic is not."""
    pytest.importorskip("ifcopenshell", reason="the ifc-db extra is not installed")
    import hashlib
    import time
    import uuid

    import ifcopenshell.api.root
    import ifcopenshell.guid

    from tests.integration.conftest import bim_settings
    from tests.integration.test_git_repos import _upload
    from tests.integration.test_web_signin import web_sign_in
    from tests.unit.test_ifc_ops import new_model

    settings = bim_settings(settings, ifcgraph_validate_uploads=False)
    world = build_world(settings)
    with TestClient(create_app(settings, startup_wait_seconds=30)) as client:
        postgres = client.app.state.postgres  # type: ignore[attr-defined]
        client.portal.call(  # type: ignore[union-attr]
            postgres.execute,
            "UPDATE projects SET extensions = extensions || $2::jsonb WHERE project_id = $1",
            world.project_id,
            {"topic_label": ["Kontrollplan"]},
        )
        manager = login_as(client, world, "manager").headers
        editor = login_as(client, world, "editor")
        web_sign_in(client, world, "editor")
        base = f"/bcf/3.0/projects/{world.project_id}"
        plan_topic = str(uuid.uuid4())
        made = client.post(
            f"{base}/topics", json={"guid": plan_topic, "title": "Kontrollplan", "labels": ["Kontrollplan"]},
            headers=manager,
        )  # fmt: skip
        assert made.status_code == 201, made.text

        model = new_model()
        plan = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWorkPlan", name="Kontrollplan")
        plan.GlobalId = ifcopenshell.guid.compress(uuid.UUID(plan_topic).hex)
        stray = ifcopenshell.api.root.create_entity(model, ifc_class="IfcWorkPlan", name="Utan ärende")
        first_file = model.to_string().encode("utf-8")
        first = _upload(client, world, editor, {"file_name": "modell.ifc"}, first_file, "1")

        def signatures(count: int) -> list[dict[str, Any]]:
            for _ in range(240):
                found = [
                    r
                    for r in client.get(f"{base}/topics/{plan_topic}/document_references", headers=manager).json()
                    if r["description"] == "Serverns signatur (JWS)"
                ]
                if len(found) >= count:
                    return found
                time.sleep(0.5)
            raise AssertionError("the version was not signed")

        def payload(reference: dict[str, Any]) -> tuple[str, dict[str, Any]]:
            token = client.get(f"{base}/documents/{reference['document_guid']}", headers=manager).content.decode()
            signed = signing.jws_payload(token, client.get("/documents/1.0/jwks").json())
            assert signed is not None, "it verifies with the published key set"
            return token, signed

        (one,) = signatures(1)
        token, signed = payload(one)
        assert signed["kind"] == "container_version" and signed["v"] == 1
        assert (signed["document_id"], signed["version_index"]) == (first["document_id"], 1)
        assert signed["topic_guid"] == plan_topic and signed["previous"] is None
        assert len(signed["file_sha256"]) == 64 and signed["project_id"] == world.project_id
        listed = {d["guid"]: d["filename"] for d in client.get(f"{base}/documents", headers=manager).json()}
        assert listed[one["document_guid"]] == f"{first['document_id']}-v1.jws"

        stray.Name = "Ändrad"
        second_file = model.to_string().encode("utf-8")
        _upload(client, world, editor, {"file_name": "modell.ifc", "document_id": first["document_id"],
                "base_version_index": 1}, second_file, "2")  # fmt: skip
        later = [r for r in signatures(2) if r["document_guid"] != one["document_guid"]]
        (two,) = later
        _, next_signed = payload(two)
        assert next_signed["version_index"] == 2
        assert next_signed["previous"] == hashlib.sha256(token.encode()).hexdigest(), "the chain"
        assert next_signed["file_sha256"] != signed["file_sha256"]
