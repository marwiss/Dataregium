# This file was generated with the assistance of an AI coding tool.
"""Information containers' templates (ADR 0035, B-107, B-108; step 10 a) without a database: the shipped templates,
the information identifier from fields and code lists (K1, K2), the classification (K5), the path as metadata, and the
capabilities, which announce the containers only with PostgreSQL (F232 a)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from dataregium.documents import containers, revisions
from dataregium.documents.containers import Template, TemplateError
from dataregium.main import create_app
from tests.conftest import test_settings as make_settings


def _filled(name: str = "neutral") -> Template:
    """A shipped template with its empty lists filled, as a project's manager would."""
    body = containers.PRESETS[name]
    fields = [
        {**field, "codes": [{"code": "PRJ", "title": ""}, {"code": "ARK", "title": ""}]}
        if field.get("codes") == []
        else field
        for field in body["identifier"]["fields"]
    ]
    return Template.model_validate({**body, "identifier": {**body["identifier"], "fields": fields}})


def test_every_shipped_template_is_valid_and_neutral_names_no_project() -> None:
    for name in containers.PRESETS:
        template = containers.preset(name)
        assert template.name == name and template.container_types
    neutral = containers.preset("neutral")
    assert [field.name for field in neutral.identifier.fields] == ["project", "originator", "type", "number"]
    assert neutral.identifier.fields[0].codes == [], "no project is named until the project agrees on it"
    assert neutral.classification.system is None
    assert containers.preset("sv-exempel").classification.system == "CoClass"
    swedish = [code.code for code in containers.preset("sv-exempel").status_codes]
    assert swedish[-4:] == ["FU", "BL", "BH", "RH"], "the Swedish stages' documents (F276 a)"
    assert "BL" not in [code.code for code in neutral.status_codes]
    elements = [(code.code, code.title) for code in containers.preset("sv-exempel").element_status_codes]
    assert elements[2] == ("installed", "Monterad") and len(elements) == 5, "the elements' statuses (F278 a)"
    assert [code.code for code in neutral.element_status_codes] == [code for code, _ in elements]
    with pytest.raises(TemplateError, match="no such template"):
        containers.preset("nope")


def test_the_identifier_is_built_from_the_fields_and_held_to_the_code_lists() -> None:
    template = _filled()
    fields = {"project": "PRJ", "originator": "ARK", "type": "M", "number": "0001"}
    assert containers.identifier(template, fields) == "PRJ-ARK-M-0001"
    arabic_digits = "".join(chr(0x0661 + n) for n in range(4))
    for wrong, words in (
        ({**fields, "type": "X"}, "the field type takes no value 'X'"),
        ({**fields, "number": "12"}, "the field number is a number of 4 digits"),
        ({**fields, "number": arabic_digits}, "the field number is a number of 4 digits"),
        ({key: value for key, value in fields.items() if key != "originator"}, "the field originator is missing"),
        ({**fields, "colour": "red"}, "the template has no field colour"),
    ):
        with pytest.raises(TemplateError, match=words) as refused:
            containers.identifier(template, wrong)
        assert refused.value.field == "fields", "the request's field, never the identifier's, which may be made up"
    with pytest.raises(TemplateError, match="takes no value"):
        containers.identifier(containers.preset("neutral"), fields)  # an empty list takes nothing


def test_a_template_given_whole_is_held_to_the_servers_limits() -> None:
    body = containers.PRESETS["neutral"]
    for broken in (
        {**body, "container_types": ["Model"]},
        {**body, "container_types": ["model", "model"]},
        {**body, "status_codes": []},
        {**body, "element_status_codes": [{"code": "done"}, {"code": "done"}]},
        {**body, "element_status_codes": [{"code": "not done"}]},
        {**body, "identifier": {"delimiter": "/", "fields": body["identifier"]["fields"]}},
        {**body, "identifier": {"fields": [{"name": "a", "codes": [], "digits": 2}]}},
        {**body, "identifier": {"fields": [{"name": "a", "digits": 2}, {"name": "a", "digits": 3}]}},
        {**body, "identifier": {"fields": [{"name": "a", "codes": [{"code": "x y"}]}]}},
        {**body, "extra": 1},
    ):
        with pytest.raises(ValidationError):
            Template.model_validate(broken)


def test_the_classification_follows_the_templates_system() -> None:
    assert containers.classified(containers.preset("sv-exempel"), "B.1") == "B.1", "any code of the system"
    assert containers.classified(containers.preset("neutral"), None) is None
    with pytest.raises(TemplateError, match="names no classification system"):
        containers.classified(containers.preset("neutral"), "B.1")
    listed = Template.model_validate(
        {**containers.PRESETS["sv-exempel"], "classification": {"system": "CoClass", "codes": [{"code": "A"}]}}
    )
    with pytest.raises(TemplateError, match="takes no value") as refused:
        containers.classified(listed, "B")
    assert refused.value.field == "classification"


def test_a_path_is_metadata_in_one_normal_form() -> None:
    assert containers.normal_path(None) == "/" and containers.normal_path(" / ") == "/"
    assert containers.normal_path("Modeller/Arkitekt/") == "/Modeller/Arkitekt"
    assert containers.normal_path("/Ritningar") == "/Ritningar"
    for wrong in ("/a//b", "/a/../b", "/./a", "/a\x00b", "/" + "x" * 201, "/a" * 600):
        with pytest.raises(TemplateError) as refused:
            containers.normal_path(wrong)
        assert refused.value.field == "path"


def test_the_containers_are_announced_with_postgresql_alone(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, store_url="postgresql://cde@127.0.0.1:9/cde")
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        announced = client.get("/.well-known/dataregium").json()["extensions"]["containers"]
        assert announced == {
            "enabled": True,
            "parts": [
                "list",
                "template",
                "update",
                "create",
                "versions",
                "transitions",
                "revisions",
                "journal",
                "information_models",
                "requirements",
                "organisations",
                "handover",
                "search",
                "lock",
                "type_libraries",
                "revision_signature",
                "requirement_ids",
                "decision",
                "element_status",
                "teams",
                "model_publication",
                "element_status_batch",
                "search_sha256",
                "trash",
            ],
            "states": ["wip", "shared", "published"],
            "team_visibility": True,
            "list_url": "/documents/1.0/projects/{project_id}/containers",
            "container_url": "/documents/1.0/projects/{project_id}/containers/{document_id}",
            "template_url": "/documents/1.0/projects/{project_id}/container-template",
            "trash_url": "/documents/1.0/projects/{project_id}/trash",
            "teams_url": "/documents/1.0/projects/{project_id}/teams",
            "information_models_url": "/documents/1.0/projects/{project_id}/information-models",
            "information_model_url": "/documents/1.0/projects/{project_id}/information-models/{model_id}",
            "model_publication_url": "/documents/1.0/projects/{project_id}/information-models/{model_id}/publication",
            "requirements_url": "/documents/1.0/projects/{project_id}/information-requirements",
            "requirement_url": "/documents/1.0/projects/{project_id}/information-requirements/{requirement_id}",
            "container_requirements_url": "/documents/1.0/projects/{project_id}/containers/{document_id}/requirements",
            "organisations_url": "/documents/1.0/organisations",
            "organisation_url": "/documents/1.0/organisations/{organisation_id}",
            "organisation_requirements_url": "/documents/1.0/organisations/{organisation_id}/information-requirements",
            "organisation_requirement_url": "/documents/1.0/organisations/{organisation_id}/information-requirements/"
            "{requirement_id}",
            "organisation_requirement_ids_url": "/documents/1.0/organisations/{organisation_id}"
            "/information-requirements/{requirement_id}/ids",
            "project_organisation_url": "/documents/1.0/projects/{project_id}/organisation",
            "handover_url": "/documents/1.0/projects/{project_id}/handover",
            "asset_information_url": "/documents/1.0/organisations/{organisation_id}/assets/{asset_id}/information",
            "lock_url": "/documents/1.0/projects/{project_id}/containers/{document_id}/lock",
            "type_libraries_url": "/documents/1.0/projects/{project_id}/type-libraries",
            "organisation_type_libraries_url": "/documents/1.0/organisations/{organisation_id}/type-libraries",
            "asset_type_libraries_url": "/documents/1.0/organisations/{organisation_id}/assets/{asset_id}/type-libraries",
            "my_type_libraries_url": "/documents/1.0/users/me/type-libraries",
            "revision_signature": True,
            "revision_signature_url": "/documents/1.0/projects/{project_id}/containers/{document_id}"
            "/revisions/{revision_id}/signature",
            "decision_url": "/documents/1.0/projects/{project_id}/containers/{document_id}"
            "/revisions/{revision_id}/decision",
            "element_status_url": "/documents/1.0/projects/{project_id}/information-models/{model_id}/element-status",
            "element_status_batch_url": "/documents/1.0/projects/{project_id}/information-models/{model_id}"
            "/element-status/batch",
            "signing_key_url": "/documents/1.0/signing-key",
            "jwks_url": "/documents/1.0/jwks",
            "presets": ["neutral", "sv-exempel"],
            "check_kinds": {"ifc_schema": ["ifc"], "step": ["ifc"], "gherkin": ["ifc"], "ids": ["ifc"]},
        }, "every part that is built; the geodata's checks only with the geodata module"
        urls = ("list_url", "template_url", "teams_url", "information_models_url")
        for url in (announced[name] for name in urls):
            refused = client.get(url.format(project_id="0" * 32))
            assert refused.status_code == 401 and refused.json()["code"] == "unauthenticated", "mounted, guarded"
    with TestClient(create_app(make_settings(tmp_path), startup_wait_seconds=0)) as client:
        assert client.get("/.well-known/dataregium").json()["extensions"]["containers"] == {"enabled": False}


def test_a_revision_code_follows_the_projects_rule() -> None:
    rule = containers.RevisionRule()
    assert (revisions.code(rule, "shared", 1), revisions.code(rule, "published", 12)) == ("P01", "C12")
    other = containers.RevisionRule(preliminary="PRE", contractual="K", digits=3)
    assert (revisions.code(other, "shared", 7), revisions.code(other, "published", 1)) == ("PRE007", "K001")
    document_id = "3f0c0000-0000-4000-8000-000000000000"
    assert revisions.tag_name(document_id, "P01", "shared") == f"containers/{document_id}/P01-shared"
    for wrong in (("p01", "shared"), ("P01", "wip"), ("P01;rm", "shared")):
        with pytest.raises(ValueError, match="revision code and a state"):
            revisions.tag_name(document_id, *wrong)
