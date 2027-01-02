# This file was generated with the assistance of an AI coding tool.
"""The capabilities document: shape, no secrets, settings reflected, and the administration API switch."""

import importlib.metadata
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataregium.capabilities import capabilities
from dataregium.main import create_app
from tests.conftest import test_settings as make_settings


def test_capabilities_document_has_the_agreed_shape_and_no_secrets(client: TestClient) -> None:
    response = client.get("/.well-known/dataregium", headers={"Origin": "https://app.example"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=300"
    assert response.headers["access-control-allow-origin"] == "*", "clients read it cross-origin"
    body = response.json()
    assert set(body) == {"server", "tier", "apis", "bcf_versions", "scopes", "extensions", "limits", "links"}
    assert body["tier"] == "experimental", "the tests' own servers are of tier 3"
    assert body["server"]["name"] == "Dataregium OpenCDE server" and body["server"]["public_url"] == "http://testserver"
    assert body["apis"] == {"foundation": "1.0", "bcf": "3.0", "documents": "1.0"}
    assert body["bcf_versions"] == ["3.0", "2.1"]
    assert body["scopes"] == ["profile", "bcf", "documents", "project", "admin"]
    extensions = body["extensions"]
    assert set(extensions) == {
        "dynamic_client_registration",
        "app_relay",
        "file_return",
        "request_log",
        "admin_api",
        "ifcgraph",
        "ifc_queries",
        "ifc_clash",
        "ifc_validation",
        "ifc_precheck",
        "ifc_runs",
        "project_administration",
        "publication",
        "headless_uploads",
        "revert",
        "open_files",
        "model_ops",
        "ifc_diff",
        "ifc_history",
        "git",
        "ifc_geometry",
        "ifc_changes",
        "ifc_merge",
        "graph_query",
        "ai_policy",
        "mcp",
        "kpl",
        "containers",
    }
    assert extensions["containers"] == {"enabled": False}, "the containers need PostgreSQL (F232 a)"
    assert extensions["revert"] == {"enabled": True, "url": "/documents/1.0/documents/{document_id}/revert"}
    assert extensions["model_ops"] == {"enabled": False}, "the modelling operations need the BIM functions"
    assert extensions["dynamic_client_registration"] == {
        "enabled": False,
        "public_clients": True,
        "initial_access_token": False,
        "approval": False,
        "unused_days": 30,
        "url": "/foundation/oauth2/reg",
    }
    assert extensions["request_log"] == {"enabled": False, "retention_hours": 72, "url": "/admin/api/requests"}
    assert extensions["admin_api"] == {"enabled": True, "version": 1, "url": "/admin/api", "scope": "admin"}
    assert extensions["ifcgraph"] == {"enabled": False, "bolt": None, "workcopy": False, "graph_store": "neo4j"}
    assert extensions["ifc_queries"] == {"enabled": False}, "the queries need the IFC-DB module"
    assert extensions["ifc_clash"] == {"enabled": False}, "the clash check is off until configured"
    assert extensions["ifc_validation"] == {"enabled": False}, "the checks of an upload need the IFC-DB module"
    assert extensions["ifc_precheck"] == {"enabled": False}, "the precheck needs the IFC-DB module"
    assert extensions["ifc_runs"] == {"enabled": False}, "off until configured (ADR 0043)"
    assert extensions["ifc_history"] == {"enabled": False}, "kept in PostgreSQL alone"
    assert extensions["ifc_diff"] == {"enabled": False}, "the diff needs the IFC-DB module"
    assert extensions["git"] == {"enabled": False}, "no repositories until configured"
    assert extensions["ifc_geometry"] == {"enabled": False}, "the geometry needs the IFC-DB module"
    assert extensions["ifc_changes"]["snippet_type"] == "DataregiumIfcChangeSet", "the form of a proposed change"
    assert extensions["ifc_changes"]["ifc_proposals_url"] == "/documents/1.0/documents/{document_id}/ifc-proposals"
    assert extensions["ifc_changes"]["max_copies"] == 500, "of one copy_elements or array_elements"
    assert extensions["ifc_changes"]["ops_form"] == "dataspatium-tools/1", "the write tools' operations, too"
    assert extensions["ifc_changes"]["ops_tools"] == [
        "create_storeys_and_grid",
        "define_type",
        "create_wall",
        "create_slab",
        "create_roof",
        "create_opening",
        "create_element",
        "create_spaces",
        "split_space",
        "join_spaces",
        "fit_spaces",
        "set_properties",
        "set_classification",
        "remove_classification",
        "assign",
        "set_material",
        "edit_element",
        "transform_elements",
        "delete_elements",
        "set_site",
        "set_responsible_party",
        "set_document",
        "set_group",
        "set_approval",
        "append_type",
        "update_type",
        "change_type",
        "purge_unused",
        "rotate_elements",
        "mirror_elements",
        "copy_elements",
        "lift_type",
        "edit_fill_type",
        "create_dormer",
        "set_reference_designation",
        "split_wall",
        "merge_walls",
        "align_walls",
        "extend_walls",
        "create_footings",
        "change_class",
        "define_pset_template",
        "set_attributes",
        "create_assembly",
        "array_elements",
        "remove_assembly",
        "create_coverings",
        "create_slab_opening",
        "define_type_from_element",
        "update_type_from_element",
        "create_separation_line",
        "create_terrain",
        "cut_terrain",
        "grade_terrain",
        "create_building",
        "create_existing_building",
        "create_property_line",
        "copy_building",
        "remove_properties",
        "set_quantities",
        "remove_psets",
        "compute_quantities",
        "tidy_owner_history",
        "tidy_relations",
        "create_drawing",
        "update_drawing",
        "set_revisions",
        "remove_drawing",
        "set_material_style",
        "set_status",
        "create_phase",
        "assign_phase",
        "remove_phase",
        "edit_type",
        "create_site",
        "create_grid",
        "edit_grid",
        "create_dimension",
        "create_spatial",
        "set_entity_attributes",
        "add_to_assembly",
        "create_group",
        "create_port",
        "connect_ports",
        "normalize_georeference",
        "attach_fill",
        "rebase_coordinates",
        "merge_storeys",
        "edit_storey",
        "adopt_guids",
        "renew_guids",
        "remove_representation",
        "rebuild_as_extrusion",
        "merge_stacked",
        "repair_geometry",
        "set_group_parent",
        "set_asset",
        "nest_elements",
        "move_spatial",
        "join_walls",
        "clip_elements",
        "create_work_schedule",
        "create_task",
        "set_task_time",
        "link_tasks",
        "move_task",
        "create_cost_schedule",
        "create_cost_item",
        "assign_cost",
        "set_units",
        "create_context",
        "set_true_north",
        "assign_actor",
        "create_elements",
        "create_geographic_element",
        "edit_curtain_wall",
        "edit_cost_item",
        "remove_cost_item",
        "create_work_calendar",
        "edit_work_calendar",
        "assign_work_calendar",
        "move_opening",
        "flip_fill",
        "swap_fill",
        "update_coverings",
        "set_constituents",
        "set_clearance",
        "set_shape_aspect",
        "set_surface_texture",
        "create_plan_symbols",
        "edit_array",
        "assign_layer",
        "edit_layer",
        "remove_layer",
        "set_face_style",
        "split_segment",
        "create_fitting",
        "insert_in_segment",
        "resize_run",
        "set_run_fall",
        "set_port_sizes",
        "append_element",
        "append_flat",
        "create_wall_framing",
        "layers_to_parts",
        "parts_to_layers",
        "fill_to_parts",
        "parts_to_fill",
        "create_reinforcing_bar",
        "create_stirrups",
        "create_alignment",
        "edit_alignment",
        "set_stationing",
        "place_along",
        "compute_space_boundaries",
        "create_structural_model",
        "create_structural_connection",
        "create_structural_member",
        "create_load_group",
        "create_structural_load",
        "edit_structural_item",
        "create_resource",
        "edit_resource",
        "assign_resource",
        "create_objective",
        "edit_objective",
        "assign_objective",
        "remove_objective",
        "add_classification",
        "remove_from_assembly",
        "update_alike_assemblies",
        "release_assemblies",
        "split_slab",
        "reference_elements",
        "set_performance_history",
        "set_service_life",
        "copy_work_schedule",
        "edit_property_line",
        "edit_port",
        "change_group_class",
        "relate_interference",
        "set_library",
        "set_library_information",
        "create_line",
        "set_line_events",
        "create_surface_feature",
        "create_pavement",
        "split_along",
        "array_along",
        "create_surface_layer",
        "mark_junction",
        "edit_surface_feature",
        "edit_sections",
        "edit_surface_layer",
        "create_annotation",
        "fill_wall_opening",
        "create_action_request",
        "create_project_order",
        "create_type",
        "move_origin",
        "set_type_solids",
        "create_run",
    ]
    assert extensions["project_administration"] == {
        "enabled": True,
        "url": "/manage/1.0/projects",
        "teams_url": "/manage/1.0/projects/{project_id}/teams",
        "scope": "project",
        "roles": ["viewer", "commenter", "performer", "contributor", "editor", "manager"],
        "for": "managers of a project",
    }, "managers administer their projects (OB-41)"
    assert extensions["publication"] == {
        "enabled": True,
        "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/publication",
        "roles": ["manager"],
        "formats": ["ifczip", "zip"],
    }, "a manager publishes a version (F9 a)"
    assert extensions["ifc_merge"] == {"enabled": False}, "the merge needs the IFC-DB module"
    assert extensions["graph_query"] == {"enabled": False}
    assert client.post("/admin/api/graph/query", json={"cypher": "RETURN 1"}).status_code == 404, "not mounted"
    assert extensions["mcp"] == {"enabled": False}, "the MCP endpoint is off until the operator turns it on"
    assert body["limits"]["access_token_ttl_seconds"] == 3600 and body["limits"]["max_upload_bytes"] > 0
    assert body["links"] == {"dataspatium": None}
    secret_like = ("test-password", "test-secret-key", "bolt://127.0.0.1:9", "secret", "password")
    assert not any(word in response.text for word in secret_like), "nothing from the configuration's secrets"


def test_the_former_path_answers_the_same_document(client: TestClient) -> None:
    current = client.get("/.well-known/dataregium")
    former = client.get("/.well-known/kontroll")
    assert former.status_code == 200 and former.json() == current.json()
    assert former.headers["cache-control"] == current.headers["cache-control"]


def test_capabilities_reflect_the_settings_and_the_admin_api_can_be_off(tmp_path: Path) -> None:
    settings = make_settings(
        tmp_path,
        request_log_enabled=True,
        dynamic_client_registration=True,
        dataspatium_url="https://app.example/",
        graph_public_bolt_url="bolt://cde.example.org:7687",
        admin_api_enabled=False,
        graph_query_enabled=True,
    )
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        body = client.get("/.well-known/dataregium").json()
        assert body["extensions"]["request_log"]["enabled"] is True
        assert body["extensions"]["dynamic_client_registration"]["enabled"] is True
        assert body["extensions"]["admin_api"]["enabled"] is False
        assert body["extensions"]["graph_query"] == {"enabled": False}, "the graph query needs the admin API"
        assert body["extensions"]["ifcgraph"]["bolt"] == "bolt://cde.example.org:7687"
        assert body["links"]["dataspatium"] == "https://app.example/"
        assert client.get("/admin/api/requests").status_code == 404, "the API is not mounted"
        assert client.post("/admin/api/graph/query", json={"cypher": "RETURN 1"}).status_code == 404
        assert client.get("/admin/requests", follow_redirects=False).status_code == 302, "the page still is"


def test_the_graph_query_is_announced_with_its_limits_when_on(tmp_path: Path) -> None:
    settings = make_settings(
        tmp_path, graph_query_enabled=True, graph_query_max_rows=50, graph_query_timeout_seconds=2.5
    )
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        body = client.get("/.well-known/dataregium").json()
        assert body["extensions"]["graph_query"] == {
            "enabled": True,
            "url": "/admin/api/graph/query",
            "max_rows": 50,
            "timeout_seconds": 2.5,
        }
        refused = client.post("/admin/api/graph/query", json={"cypher": "RETURN 1"})
        assert refused.status_code == 401 and refused.json()["code"] == "unauthenticated", "mounted, guarded"


def test_a_server_without_a_graph_announces_none_and_mounts_no_graph_query(tmp_path: Path) -> None:
    """Tiers 1 and 2 keep the server's own data in PostgreSQL and use no graph (F58 a): the models' store is none,
    a published Bolt address is not announced, and the administrators' Cypher page, which reads the store alone,
    is off (ADR 0029)."""
    settings = make_settings(
        tmp_path,
        store_url="postgresql://cde@127.0.0.1:9/cde",
        graph_query_enabled=True,
        graph_public_bolt_url="bolt://localhost:7697",
        workcopy_graph_uri="bolt://localhost:7698",
    )
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        extensions = client.get("/.well-known/dataregium").json()["extensions"]
        assert extensions["ifcgraph"] == {"enabled": False, "bolt": None, "workcopy": False, "graph_store": None}
        assert extensions["graph_query"] == {"enabled": False}
        assert client.post("/admin/api/graph/query", json={"cypher": "RETURN 1"}).status_code == 404
        assert client.app.state.workcopy is None, "the working copy is IFC-DB's alone"  # ty: ignore[unresolved-attribute]


def test_a_server_of_tier_1_offers_the_documents_api_and_says_so(tmp_path: Path) -> None:
    """OB-46 b: tier 1 (documents) offers the Foundation and Documents APIs unless DATAREGIUM_APIS says less, and the
    capabilities name the tier, as Dataspatium reads it (SA-105)."""
    settings = make_settings(tmp_path, tier="documents", store_url="postgresql://cde@127.0.0.1:9/cde")
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        body = client.get("/.well-known/dataregium").json()
        assert body["tier"] == "documents" and body["apis"] == {"foundation": "1.0", "documents": "1.0"}
        assert body["bcf_versions"] == [] and client.get("/bcf/versions").status_code == 404


def test_the_bim_functions_of_tier_2_are_announced_without_a_graph(tmp_path: Path) -> None:
    """F59: in tier 2 the checks, the precheck, the diff, the clash check and the change sets' trial run on the
    files, as the geometry and the elements do (PLAN 18), and what only IFC-DB's graph answers (the other named
    queries, merge, the unreachable) stays off."""
    settings = make_settings(
        tmp_path,
        tier="bim-gis",
        store_url="postgresql://cde@127.0.0.1:9/cde",
        bim_enabled=True,
        ifcgraph_clash_enabled=True,
    )
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        extensions = client.get("/.well-known/dataregium").json()["extensions"]
        on = ("ifc_validation", "ifc_precheck", "ifc_diff", "ifc_clash")
        assert all(extensions[name]["enabled"] for name in on), {name: extensions[name] for name in on}
        assert extensions["ifc_changes"]["tried"] is True and extensions["ifc_changes"]["unreachable_url"] is None
        model_ops = extensions["model_ops"]
        assert model_ops["enabled"] is True and model_ops["url"] == "/model-ops/1.0", (
            "with the BIM functions on the files"
        )
        assert model_ops["modes"] == ["propose"] and model_ops["max_open"] == 10 and model_ops["max_steps"] == 200
        assert "set_document" in model_ops["ops_tools"] and model_ops["catalogue"]
        refused = client.post("/model-ops/1.0/change-sets", json={"document_id": "0" * 32})
        assert refused.status_code == 401 and refused.json()["code"] == "unauthenticated", "mounted, guarded"
        assert extensions["ifc_queries"]["names"] == ["entity", "element-properties", "changed-since"]
        assert extensions["ifc_geometry"]["enabled"] is True and extensions["ifc_geometry"]["lods"] == ["full", "box"]
        guarded = client.get(f"/documents/1.0/documents/{'0' * 32}/versions/1/ifc-geometry")
        assert guarded.status_code == 401, "mounted, guarded"
        assert extensions["ifc_merge"] == {"enabled": False}
        assert extensions["ifcgraph"]["enabled"] is False and extensions["ifcgraph"]["graph_store"] is None
        service = client.app.state.ifcgraph  # ty: ignore[unresolved-attribute]
        assert service is not None and service.graph is None, "the service on the files alone"


def test_the_proposals_against_a_document_are_announced_beside_the_trial(client: TestClient) -> None:
    changes = client.get("/.well-known/dataregium").json()["extensions"]["ifc_changes"]
    assert changes["proposal_url"] == "/bcf/3.0/projects/{project_id}/topics/{topic_guid}/ifc-proposal"
    assert changes["approve_url"] == changes["proposal_url"] + "/approve"
    assert changes["reject_url"] == changes["proposal_url"] + "/reject" and changes["max_reject_comment"] == 2000
    assert changes["reject_reasons"] == ["wrong_solution", "incomplete", "conflicts", "out_of_scope", "other"]
    assert changes["ifc_proposals_url"] == "/documents/1.0/documents/{document_id}/ifc-proposals"
    refused = client.get(f"/documents/1.0/documents/{'0' * 32}/ifc-proposals")
    assert refused.status_code == 401 and refused.json()["code"] == "unauthenticated", "mounted, guarded"


def test_the_named_queries_are_announced_with_the_module(tmp_path: Path) -> None:
    from dataregium.ifcgraph.queries import MAX_ROWS, QUERIES

    with TestClient(create_app(make_settings(tmp_path, ifcgraph_enabled=True), startup_wait_seconds=0)) as client:
        announced = client.get("/.well-known/dataregium").json()["extensions"]["ifc_queries"]
        assert announced == {
            "enabled": True,
            "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/ifc-queries",
            "names": [*QUERIES, "changed-since"],
            "max_rows": MAX_ROWS,
        }
        refused = client.get(f"/documents/1.0/documents/{'0' * 32}/versions/1/ifc-queries")
        assert refused.status_code == 401 and refused.json()["code"] == "unauthenticated", "mounted, guarded"
    with TestClient(create_app(make_settings(tmp_path, apis=["bcf-2.1"]), startup_wait_seconds=0)) as client:
        assert client.get("/.well-known/dataregium").json()["extensions"]["ifc_queries"] == {"enabled": False}


def test_the_checks_of_an_upload_are_announced_with_whether_bsdd_is_asked(tmp_path: Path) -> None:
    for enabled in (False, True):
        settings = make_settings(tmp_path, ifcgraph_enabled=True, bsdd_enabled=enabled)
        with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
            announced = client.get("/.well-known/dataregium").json()["extensions"]["ifc_validation"]
            assert announced == {
                "enabled": True,
                "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/ifc-validation",
                "bsdd": enabled,
                "rooms": False,
            }, "bSDD is asked only when the operator turns it on (OB-42)"
    off = make_settings(tmp_path, ifcgraph_enabled=True, ifcgraph_validate_uploads=False, bsdd_enabled=True)
    with TestClient(create_app(off, startup_wait_seconds=0)) as client:
        assert client.get("/.well-known/dataregium").json()["extensions"]["ifc_validation"] == {"enabled": False}


def test_the_mcp_endpoint_is_announced_with_its_revisions_scopes_and_policy_when_on(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(tmp_path, mcp_enabled=True), startup_wait_seconds=0)) as client:
        announced = client.get("/.well-known/dataregium").json()["extensions"]["mcp"]
        assert announced == {
            "enabled": True,
            "url": "/mcp",
            "protocol_versions": ["2026-07-28", "2025-11-25", "2025-06-18", "2025-03-26"],
            "scopes": ["mcp", "mcp:propose"],
            "default_ai_policy": "local",
            "ai_policy_url": "/documents/1.0/projects/{project_id}/ai-policy",
        }, "the newest revision first, and a project nobody has set is local (F30 a)"
        refused = client.get(announced["ai_policy_url"].format(project_id="0" * 32))
        assert refused.status_code == 401 and refused.json()["code"] == "unauthenticated", "mounted, guarded"
    settings = make_settings(tmp_path, mcp_enabled=True, apis=["bcf-2.1"])
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        announced = client.get("/.well-known/dataregium").json()["extensions"]["mcp"]
        assert announced["ai_policy_url"] is None, "the policy is read through the Documents API"


def test_the_ai_policy_is_announced_whether_or_not_mcp_is_on(tmp_path: Path) -> None:
    """A client's own AI reads a project's policy too (F29 a), so its address does not wait for the MCP endpoint."""
    with TestClient(create_app(make_settings(tmp_path), startup_wait_seconds=0)) as client:
        announced = client.get("/.well-known/dataregium").json()["extensions"]["ai_policy"]
        assert announced == {
            "enabled": True,
            "url": "/documents/1.0/projects/{project_id}/ai-policy",
            "default": "local",
        }
    with TestClient(create_app(make_settings(tmp_path, apis=["bcf-2.1"]), startup_wait_seconds=0)) as client:
        assert client.get("/.well-known/dataregium").json()["extensions"]["ai_policy"] == {"enabled": False}


def test_the_rooms_are_announced_when_the_operator_turns_them_on(tmp_path: Path) -> None:
    """The rooms of each storey are off by default, and need the IFC-DB module (F36 a)."""
    assert make_settings(tmp_path).rooms_enabled is False, "off until configured"
    for enabled in (False, True):
        settings = make_settings(tmp_path, ifcgraph_enabled=True, rooms_enabled=enabled)
        with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
            assert client.get("/.well-known/dataregium").json()["extensions"]["ifc_validation"]["rooms"] is enabled
    module_off = make_settings(tmp_path, rooms_enabled=True)
    with TestClient(create_app(module_off, startup_wait_seconds=0)) as client:
        assert client.get("/.well-known/dataregium").json()["extensions"]["ifc_validation"] == {"enabled": False}


def test_the_installed_packages_are_not_read_for_every_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    """The document needs no sign-in, and finding the modules opens a file of every installed package."""
    settings = make_settings()
    capabilities(settings)
    read: list[str] = []
    real = importlib.metadata.entry_points
    monkeypatch.setattr("dataregium.modules.entry_points", lambda **kept: read.append(kept["group"]) or real(**kept))
    capabilities(settings)
    assert read == []
