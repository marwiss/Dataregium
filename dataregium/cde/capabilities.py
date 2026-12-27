# This file was generated with the assistance of an AI coding tool.
"""The OpenCDE module's part of the capabilities document (ADR 0033): its APIs, its BCF versions and its extensions.

The core's ``dataregium.capabilities`` merges it into ``GET /.well-known/dataregium``; the keys are as they were before
the module was apart, as agreed with Dataspatium.
"""

from __future__ import annotations

from typing import Any, get_args

from dataregium.accounts.templates import TEMPLATES
from dataregium.auth.resources import APP_API, APP_MCP_PATH
from dataregium.auth.scopes import APP_SCOPES
from dataregium.documents import requirements
from dataregium.documents.changes import (
    FILE_SNIPPET_TYPE,
    MAX_CHANGES,
    MAX_REJECT_COMMENT,
    OPS_FORM,
    OPS_TOOLS,
    REJECT_REASONS,
    SCHEMA_PATH,
    SNIPPET_TYPE,
    Maker,
)
from dataregium.documents.containers import PRESETS as CONTAINER_PRESETS
from dataregium.documents.patch import MAX_PATCH_LINES, PATCH_FORM, PATCH_SCHEMA_PATH, PATCH_SNIPPET_TYPE
from dataregium.documents.patch_out import MAX_LINES
from dataregium.foundation.routes import BCF_OLDER_VERSION, BCF_VERSION, DOCUMENTS_VERSION, FOUNDATION_VERSION
from dataregium.ifcgraph.diff import MAX_ENTRIES as DIFF_MAX_ENTRIES
from dataregium.ifcgraph.facts import FROM_THE_FILE
from dataregium.ifcgraph.gltf import LODS
from dataregium.ifcgraph.queries import CHANGED_SINCE, QUERIES
from dataregium.ifcgraph.queries import MAX_ROWS as QUERIES_MAX_ROWS
from dataregium.mcp import write_tools
from dataregium.mcp.protocol import PROTOCOL_VERSIONS as MCP_PROTOCOL_VERSIONS
from dataregium.settings import Settings
from dataregium.store.accounts.projects import DEFAULT_AI_POLICY
from dataregium.store.jobs.drafts import MAX_OPEN, MAX_STEPS
from dataregium.web.file_return import FILE_RETURN_PATH

# The MCP endpoint (ADR 0028): the scopes of its tokens; the revisions it answers are its own (newest first).
MCP_SCOPES = ("mcp", "mcp:propose")


def offered_apis(settings: Settings) -> dict[str, str]:
    """Each API the server offers with its version (DATAREGIUM_APIS); for BCF, the newest version on offer."""
    bcf = next((version for version in (BCF_VERSION, BCF_OLDER_VERSION) if settings.offers(f"bcf-{version}")), None)
    apis = {"foundation": FOUNDATION_VERSION if settings.offers("foundation") else None, "bcf": bcf}
    apis["documents"] = DOCUMENTS_VERSION if settings.offers("documents") else None
    return {api: version for api, version in apis.items() if version}


def capabilities(settings: Settings) -> dict[str, Any]:
    """The module's APIs, BCF versions and extensions."""
    return {
        "apis": offered_apis(settings),
        "bcf_versions": [version for version in (BCF_VERSION, BCF_OLDER_VERSION) if settings.offers(f"bcf-{version}")],
        "extensions": {
            "ifcgraph": {
                "enabled": settings.ifcgraph_enabled,
                "bolt": (settings.graph_public_bolt_url or None) if settings.uses_graph else None,
                "workcopy": settings.has_workcopy and settings.ifcgraph_enabled,
                # the store of the models, for the queries a client offers; none without a graph (tiers 1 and 2)
                "graph_store": settings.graph_dialect.value if settings.uses_graph else None,
            },
            "ifc_queries": (
                {
                    "enabled": True,
                    "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/ifc-queries",
                    # in tier 2 what the files answer without a graph
                    "names": [*(QUERIES if settings.ifcgraph_enabled else FROM_THE_FILE), CHANGED_SINCE],
                    "max_rows": QUERIES_MAX_ROWS,
                }
                if (settings.ifcgraph_enabled or settings.files_answer) and settings.offers("documents")
                else {"enabled": False}
            ),
            "ifc_clash": (
                {
                    "enabled": True,
                    "url": "/documents/1.0/projects/{project_id}/ifc-clash",
                    "modes": ["intersection", "clearance"],
                    "max_clashes": settings.ifcgraph_clash_max_clashes,
                }
                if settings.bim_on and settings.ifcgraph_clash_enabled and settings.offers("documents")
                else {"enabled": False}
            ),
            "publication": (
                {
                    "enabled": True,
                    "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/publication",
                    "roles": ["manager"],
                    "formats": ["ifczip", "zip"],
                }
                if settings.offers("documents")
                else {"enabled": False}
            ),
            # control plans on the BCF API (Dataspatium's B-102, F228 a to F231 a), with PostgreSQL
            "kpl": (
                {
                    "enabled": True,
                    "version": "1.0",
                    "projects_url": "/kpl/1.0/projects",
                    "properties_url": "/kpl/1.0/projects/{project_id}/topics/{topic_id}/properties",
                    "templates": sorted(TEMPLATES),
                    "roles": ["commenter", "performer"],
                }
                if settings.offers("bcf-3.0") and settings.store_url is not None
                else {"enabled": False}
            ),
            # information containers on the documents (ADR 0035, B-103), with PostgreSQL (F232 a); a client turns on
            # each part only when it is listed in `parts` (SA-200)
            "containers": (
                {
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
                    "model_publication_url": "/documents/1.0/projects/{project_id}/information-models/{model_id}"
                    "/publication",
                    "requirements_url": "/documents/1.0/projects/{project_id}/information-requirements",
                    "requirement_url": "/documents/1.0/projects/{project_id}/information-requirements/{requirement_id}",
                    "container_requirements_url": "/documents/1.0/projects/{project_id}/containers/{document_id}"
                    "/requirements",
                    "organisations_url": "/documents/1.0/organisations",
                    "organisation_url": "/documents/1.0/organisations/{organisation_id}",
                    "organisation_requirements_url": "/documents/1.0/organisations/{organisation_id}"
                    "/information-requirements",
                    "organisation_requirement_url": "/documents/1.0/organisations/{organisation_id}"
                    "/information-requirements/{requirement_id}",
                    "organisation_requirement_ids_url": "/documents/1.0/organisations/{organisation_id}"
                    "/information-requirements/{requirement_id}/ids",
                    "project_organisation_url": "/documents/1.0/projects/{project_id}/organisation",
                    "handover_url": "/documents/1.0/projects/{project_id}/handover",
                    "asset_information_url": "/documents/1.0/organisations/{organisation_id}/assets/{asset_id}"
                    "/information",
                    "lock_url": "/documents/1.0/projects/{project_id}/containers/{document_id}/lock",
                    "type_libraries_url": "/documents/1.0/projects/{project_id}/type-libraries",
                    "organisation_type_libraries_url": "/documents/1.0/organisations/{organisation_id}/type-libraries",
                    "asset_type_libraries_url": (
                        "/documents/1.0/organisations/{organisation_id}/assets/{asset_id}/type-libraries"
                    ),
                    "my_type_libraries_url": "/documents/1.0/users/me/type-libraries",
                    # the server's signature on a revision's status (ADR 0039), verified with the published keys
                    "revision_signature": True,
                    "revision_signature_url": "/documents/1.0/projects/{project_id}/containers/{document_id}"
                    "/revisions/{revision_id}/signature",
                    # the authority's decision on a revision and the elements' statuses on site (SA-285)
                    "decision_url": "/documents/1.0/projects/{project_id}/containers/{document_id}"
                    "/revisions/{revision_id}/decision",
                    "element_status_url": "/documents/1.0/projects/{project_id}/information-models/{model_id}"
                    "/element-status",
                    "element_status_batch_url": "/documents/1.0/projects/{project_id}/information-models/{model_id}"
                    "/element-status/batch",
                    "signing_key_url": "/documents/1.0/signing-key",
                    "jwks_url": "/documents/1.0/jwks",
                    "presets": sorted(CONTAINER_PRESETS),
                    # the checks a requirement may name here, each with its file types (step 10 d4)
                    "check_kinds": {kind: list(types) for kind, types in requirements.offered(settings).items()},
                }
                if settings.offers("documents") and settings.store_url is not None
                else {"enabled": False}
            ),
            # a version anyone may fetch, by a manager's decision (ADR 0046)
            "open_files": (
                {
                    "enabled": True,
                    "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/open",
                    "list_url": "/documents/1.0/projects/{project_id}/open-files",
                    "about_url": "/open/{open_id}/about",
                    "file_url": "/open/{open_id}/file",
                    # the fixed address of an IDS or a type library, which gives the version opened last (F331)
                    "latest": {
                        "url": "/open/latest/{address_id}",
                        "about_url": "/open/latest/{address_id}/about",
                        "document_url": "/documents/1.0/documents/{document_id}/open-address",
                        "library_url": "/documents/1.0/type-libraries/{library_id}/open-address",
                        "library_open_url": "/documents/1.0/type-libraries/{library_id}/versions/{version_index}/open",
                    },
                }
                if settings.offers("documents") and settings.open_files_on
                else {"enabled": False}
            ),
            # going back to an earlier version as a new one, its ids kept and the guard written (ADR 0037, F248 b)
            "revert": (
                {"enabled": True, "url": "/documents/1.0/documents/{document_id}/revert"}
                if settings.offers("documents")
                else {"enabled": False}
            ),
            # the modelling operations over REST: change sets opened, tried and proposed (ADR 0036 step 2, SA-233)
            "model_ops": (
                {
                    "enabled": True,
                    "url": "/model-ops/1.0",
                    "change_sets_url": "/model-ops/1.0/change-sets",
                    "catalogue": str(write_tools.CATALOGUE["catalogue"]),
                    "ops_tools": list(OPS_TOOLS),
                    "max_open": MAX_OPEN,
                    "max_steps": MAX_STEPS,
                    "modes": ["propose"],
                }
                if settings.bim_on and settings.offers("documents") and settings.offers("bcf-3.0")
                else {"enabled": False}
            ),
            "headless_uploads": {
                "enabled": settings.offers("documents"),
                "url": "/documents/1.0/upload-documents",
                "for": "confidential clients an administrator approved",
            },
            "git": (
                {
                    "enabled": True,
                    "ifcmerge": settings.merge_on,
                    "merge_engine": "ifc3way",  # IFC Three-Way Merge, since F227 b; kept for older clients (SA-195)
                    "resolves_conflicts": True,  # an upload may name the conflict it settles
                    "stale_values": settings.merge_on,  # a merged version's metadata has ifc_stale_*, once it is read
                    "max_message": 2000,
                    "history_url": "/documents/1.0/documents/{document_id}/history",
                    "commit_url": "/documents/1.0/documents/{document_id}/versions/{version_index}/commit",
                    "file_url": "/documents/1.0/documents/{document_id}/commits/{commit}/file",
                    "remote": (  # a project's mirror at a forge, set by its managers (ADR 0032)
                        {
                            "enabled": True,
                            "url": "/manage/1.0/projects/{project_id}/remote",
                            "hosts": settings.git_remote_hosts,
                            # the server's GitHub App, through which an administrator connects a project (F206 c)
                            "github_app": settings.github_app_on,
                        }
                        if settings.git_remotes_on
                        else {"enabled": False}
                    ),
                }
                if settings.git_on and settings.offers("documents")
                else {"enabled": False}
            ),
            "ifc_history": (
                {"enabled": True, "url": "/documents/1.0/documents/{document_id}/ifc-history/{guid}"}
                if settings.bim_on and settings.store_url is not None and settings.offers("documents")
                else {"enabled": False}
            ),
            "ifc_diff": (
                {
                    "enabled": True,
                    "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/ifc-diff/{other_index}",
                    "sides_url": "/documents/1.0/documents/{document_id}/ifc-diff?a={a}&b={b}",
                    "max_entries": DIFF_MAX_ENTRIES,
                }
                if settings.bim_on and settings.offers("documents")
                else {"enabled": False}
            ),
            "ifc_geometry": (
                {
                    "enabled": True,
                    "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/ifc-geometry",
                    "format": "model/gltf-binary",
                    "lods": list(LODS),
                }
                if settings.geometry_on and settings.offers("documents")
                else {"enabled": False}
            ),
            "ifc_validation": (
                {
                    "enabled": True,
                    "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/ifc-validation",
                    "bsdd": settings.bsdd_enabled,
                    "rooms": settings.rooms_enabled,
                }
                if settings.bim_on and settings.ifcgraph_validate_uploads and settings.offers("documents")
                else {"enabled": False}
            ),
            "ifc_precheck": (
                {"enabled": True, "url": "/documents/1.0/projects/{project_id}/ifc-precheck"}
                if settings.bim_on and settings.ifcgraph_validate_uploads and settings.offers("documents")
                else {"enabled": False}
            ),
            "ifc_runs": (
                {
                    "enabled": True,
                    "url": "/documents/1.0/projects/{project_id}/ifc-runs",
                    "run_url": "/documents/1.0/projects/{project_id}/ifc-runs/{run_id}",
                    "kinds": ["change", "check"],
                }
                if settings.ifc_runs_on and settings.offers("documents")
                else {"enabled": False}
            ),
            "ifc_changes": (
                {
                    "enabled": True,
                    "schema": SCHEMA_PATH,
                    "snippet_type": SNIPPET_TYPE,
                    "file_snippet_type": FILE_SNIPPET_TYPE,
                    "patch_snippet_type": PATCH_SNIPPET_TYPE,
                    "patch_form": PATCH_FORM,
                    "patch_schema": PATCH_SCHEMA_PATH,
                    "max_patch_lines": MAX_PATCH_LINES,
                    "patch_out": {
                        "form": PATCH_FORM,
                        "url": "/documents/1.0/documents/{document_id}/versions/{version_index}/ifc-patch?from={from}",
                        "max_lines": MAX_LINES,
                    },
                    "version_patch_url": "/documents/1.0/upload-sessions/{session_id}/patches/{session_file_id}",
                    "max_changes": MAX_CHANGES,
                    "max_copies": write_tools.MAX_COPIES,
                    "tried": settings.bim_on,
                    "proposal_url": "/bcf/3.0/projects/{project_id}/topics/{topic_guid}/ifc-proposal",
                    "approve_url": "/bcf/3.0/projects/{project_id}/topics/{topic_guid}/ifc-proposal/approve",
                    "reject_url": "/bcf/3.0/projects/{project_id}/topics/{topic_guid}/ifc-proposal/reject",
                    "approval_by_another": True,
                    "reject_reasons": list(REJECT_REASONS),
                    "max_reject_comment": MAX_REJECT_COMMENT,
                    "proposal_file_url": "/bcf/3.0/projects/{project_id}/topics/{topic_guid}/ifc-proposal/file",
                    "ifc_proposals_url": "/documents/1.0/documents/{document_id}/ifc-proposals",
                    "ops": ["set", "add", "remove", "delete"],
                    "ops_form": OPS_FORM,
                    "ops_tools": list(OPS_TOOLS),
                    "made_by": list(get_args(Maker)),
                    "unreachable_url": "/documents/1.0/projects/{project_id}/ifc-unreachable"
                    if settings.ifcgraph_enabled
                    else None,
                }
                if settings.offers("documents") and settings.offers("bcf-3.0")
                else {"enabled": False}
            ),
            "ifc_merge": (
                {
                    "enabled": True,
                    "url": "/documents/1.0/projects/{project_id}/ifc-merge",
                    "report_url": "/documents/1.0/projects/{project_id}/ifc-merge/report",
                    "prepare_url": "/documents/1.0/projects/{project_id}/ifc-merge/prepare",
                    "choices": ["a", "b", "new"],
                    "roles": ["manager"],
                }
                if settings.ifcgraph_enabled and settings.offers("documents")
                else {"enabled": False}
            ),
            "ai_policy": (
                {
                    "enabled": True,
                    "url": "/documents/1.0/projects/{project_id}/ai-policy",
                    "default": DEFAULT_AI_POLICY,
                }
                if settings.offers("documents")
                else {"enabled": False}
            ),
            "file_return": (
                {"enabled": True, "url": FILE_RETURN_PATH} if settings.file_return_enabled else {"enabled": False}
            ),
            "app_relay": (
                {"enabled": True, "url": APP_API, "mcp_url": APP_MCP_PATH, "scopes": list(APP_SCOPES)}
                if settings.app_relay_enabled
                else {"enabled": False}
            ),
            "mcp": (
                {
                    "enabled": True,
                    "url": "/mcp",
                    "protocol_versions": list(MCP_PROTOCOL_VERSIONS),
                    "scopes": list(MCP_SCOPES),
                    "default_ai_policy": DEFAULT_AI_POLICY,
                    "ai_policy_url": "/documents/1.0/projects/{project_id}/ai-policy"
                    if settings.offers("documents")
                    else None,
                }
                if settings.mcp_enabled
                else {"enabled": False}
            ),
        },
    }
