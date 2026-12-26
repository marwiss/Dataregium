# This file was generated with the assistance of an AI coding tool.
"""The OpenCDE module (ADR 0033): the official APIs and the extensions beside them, as the core serves them.

Foundation, BCF 3.0 and 2.1 and Documents, as DATAREGIUM_APIS chooses them, with the BIM functions, IFC-DB, the
projects' repositories and their mirrors, and the MCP endpoint. The entry point ``cde`` in ``dataregium.modules``
names :data:`module`.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING, Any

from dataregium.bcf import router as bcf_router
from dataregium.bcf import routes_teams
from dataregium.cde.capabilities import capabilities
from dataregium.documents import routes_ai_policy as documents_ai_policy
from dataregium.documents import routes_api as documents_api
from dataregium.documents import routes_changes as documents_changes
from dataregium.documents import routes_clash as documents_clash
from dataregium.documents import routes_containers as documents_containers
from dataregium.documents import routes_diff as documents_diff
from dataregium.documents import routes_element_status as documents_element_status
from dataregium.documents import routes_geometry as documents_geometry
from dataregium.documents import routes_handover as documents_handover
from dataregium.documents import routes_history as documents_history
from dataregium.documents import routes_merge as documents_merge
from dataregium.documents import routes_model_ops as documents_model_ops
from dataregium.documents import routes_model_publication as documents_model_publication
from dataregium.documents import routes_models as documents_models
from dataregium.documents import routes_open_files as documents_open_files
from dataregium.documents import routes_open_latest as documents_open_latest
from dataregium.documents import routes_organisations as documents_organisations
from dataregium.documents import routes_precheck as documents_precheck
from dataregium.documents import routes_projects as documents_projects
from dataregium.documents import routes_proposals as documents_proposals
from dataregium.documents import routes_publication as documents_publication
from dataregium.documents import routes_queries as documents_queries
from dataregium.documents import routes_requirements as documents_requirements
from dataregium.documents import routes_revert as documents_revert
from dataregium.documents import routes_revision_decisions as documents_revision_decisions
from dataregium.documents import routes_revision_signatures as documents_revision_signatures
from dataregium.documents import routes_runs as documents_runs
from dataregium.documents import routes_trash as documents_trash
from dataregium.documents import routes_type_libraries as documents_type_libraries
from dataregium.documents import routes_type_library_admin as documents_type_library_admin
from dataregium.documents import routes_type_library_files as documents_type_library_files
from dataregium.documents import routes_ui as documents_ui
from dataregium.documents import routes_unreachable as documents_unreachable
from dataregium.documents import routes_validation as documents_validation
from dataregium.documents.archives import prune_archives
from dataregium.documents.purge import purge, settle_all
from dataregium.documents.trash import listed
from dataregium.foundation import routes as foundation_routes
from dataregium.ifcgraph.maintenance import deleting_project
from dataregium.ifcgraph.service import IfcGraphService
from dataregium.mcp import auth as mcp_auth
from dataregium.mcp import routes as mcp_routes
from dataregium.modules import Module, Trash
from dataregium.relay import auth as relay_auth
from dataregium.relay import mcp as relay_mcp
from dataregium.relay import routes as relay_routes
from dataregium.relay.state import Relay
from dataregium.repos import doctor
from dataregium.repos import routes as routes_remote
from dataregium.repos.git import Git
from dataregium.repos.reading import prune
from dataregium.repos.remote import push_round
from dataregium.repos.upkeep import upkeep
from dataregium.store.accounts.remotes import PostgresRemotes
from dataregium.store.bcf.postgres import bcf_document_store, topic_store
from dataregium.store.documents.postgres import document_store, prunable_versions
from dataregium.store.jobs.conversions import migrate_models
from dataregium.store.jobs.postgres import conversion_store
from dataregium.store.logbook.postgres import audit_log_store

if TYPE_CHECKING:
    from fastapi import APIRouter

    from dataregium.graph.graph import Graph
    from dataregium.postgres.database import Postgres
    from dataregium.settings import Settings


def routers(settings: Settings) -> list[APIRouter]:
    """The module's routes: only the APIs the server offers (DATAREGIUM_APIS), and MCP and the relay to the app while
    each is on."""
    mounted: list[APIRouter] = []
    if settings.offers("foundation"):
        mounted.append(foundation_routes.router)
    if settings.offers("bcf-3.0"):
        mounted.append(foundation_routes.alias_router)
    if settings.mcp_enabled:
        mounted += [mcp_auth.router, mcp_routes.router]
    if settings.app_relay_enabled:
        mounted += [relay_auth.router, relay_routes.router, relay_mcp.router]
    if settings.offers("bcf-3.0"):
        mounted.append(bcf_router.v30)
    if settings.offers("bcf-2.1"):
        mounted.append(bcf_router.v21)
    if settings.offers("bcf-3.0") or settings.offers("bcf-2.1"):
        mounted.append(bcf_router.versions)
    if settings.offers("bcf-3.0"):  # control plans on the BCF API, with PostgreSQL (Dataspatium's B-102)
        from dataregium.kpl import routes as kpl_routes

        mounted.append(kpl_routes.router)
    if settings.offers("documents"):
        mounted += [
            documents_api.router,
            documents_validation.router,
            documents_precheck.router,
            documents_runs.router,
            documents_changes.router,
            documents_proposals.router,
            documents_diff.router,
            documents_history.router,
            documents_revert.router,
            documents_geometry.router,
            documents_queries.router,
            documents_clash.router,
            documents_unreachable.router,
            documents_publication.router,
            documents_merge.router,
            documents_ai_policy.router,
            documents_containers.router,
            documents_trash.router,
            documents_open_files.router,
            documents_open_files.page_router,
            documents_open_files.public_router,
            documents_open_latest.router,
            documents_open_latest.admin_router,
            documents_open_latest.public_router,
            documents_revision_signatures.router,
            documents_revision_decisions.router,
            documents_models.router,
            documents_model_publication.router,
            documents_element_status.router,
            documents_type_libraries.router,
            documents_type_library_files.router,
            documents_type_library_files.admin_router,
            documents_type_library_admin.router,
            documents_model_ops.router,
            documents_requirements.router,
            documents_organisations.router,
            documents_handover.router,
            documents_ui.router,
            documents_projects.router,
        ]
    # The teams, whose IDS documents say who approves a change set, and a project's mirror at a forge (ADR 0032),
    # 404 while it is off: under the core's /manage, and the module's.
    mounted += [routes_teams.router, routes_remote.router]
    return mounted


async def start(state: Any, settings: Settings) -> None:
    """A repository per project (ADR 0030), with the server's own data in PostgreSQL, and the BIM functions, on the
    files alone without IFC-DB (tier 2, F59)."""
    state.git = (
        Git(settings.data_dir / "git", settings.git_path, settings.git_timeout_seconds) if settings.git_on else None
    )
    state.ifcgraph = (
        IfcGraphService(
            state.graph if settings.ifcgraph_enabled else None,
            state.storage,
            settings,
            workcopy=state.workcopy,
            store=state.store,
            postgres=state.postgres,
            git=state.git,
        )
        if settings.bim_on
        else None
    )
    state.app_relay = Relay()  # what waits between an AI program and the app (ADR 0048), in memory alone
    state.pushing = None  # the mirrors' pushes to the forges (ADR 0032)


async def prepared(state: Any, settings: Settings) -> None:
    """The models of earlier releases get the server's record, a ``Conversion``, in each graph in use (IFC-DB's
    F38 a): cheap once done."""
    if state.uses_graph:
        for graph in dict.fromkeys(g for g in (state.graph, state.store, state.workcopy) if g is not None):
            await migrate_models(graph)


async def each_round(state: Any, settings: Settings) -> None:
    """Interrupted jobs taken up again, and the repositories' leftovers, branches, old files and mirrors."""
    state.app_relay.sweep()
    if state.ifcgraph is not None:
        await state.ifcgraph.resume_interrupted()
    if state.git is None:
        return
    if state.postgres is not None:
        await settle_all(state.postgres, state.git)
    trials = state.ifcgraph.proposals if state.ifcgraph is not None else None
    await upkeep(state.git, trials.open_among if trials is not None else None)
    postgres = state.postgres
    if settings.git_files_kept_days is not None and postgres is not None:  # F94 c
        await prune(
            state.git,
            state.storage,
            settings.git_files_kept_days,
            lambda offset, limit: prunable_versions(postgres, offset, limit),
        )
        await prune_archives(state.storage, postgres, settings.git_files_kept_days)  # F802 a
    pushing = state.pushing
    if settings.git_remotes_on and postgres is not None and (pushing is None or pushing.done()):
        state.pushing = asyncio.create_task(  # beside the round: a push may take a while
            push_round(
                state.git,
                PostgresRemotes(postgres),
                settings.secret_key.get_secret_value(),
                audit_log_store(state.store, postgres),
                settings.git_remote_hosts,
                _app(settings),
                settings.secret_key_previous.get_secret_value(),
            )
        )


def figures(graph: Graph, postgres: Postgres | None, settings: Settings) -> dict[str, Any]:
    """The module's stores of the administration's figures: the topics, documents, BCF documents and models."""
    return {
        "topics": topic_store(graph, postgres, id_prefix=settings.server_assigned_id_prefix),
        "documents": document_store(graph, postgres),
        "bcf_documents": bcf_document_store(graph, postgres),
        "conversions": conversion_store(graph, postgres),
    }


def _app(settings: Settings) -> tuple[int, Path] | None:
    """The server's GitHub App for the mirrors, when it is configured (F206 c)."""
    if not settings.github_app_on or settings.git_github_app_id is None or settings.git_github_app_key_file is None:
        return None
    return settings.git_github_app_id, settings.git_github_app_key_file


async def stop(state: Any, settings: Settings) -> None:
    if state.pushing is not None:
        state.pushing.cancel()
    if state.ifcgraph is not None:
        await state.ifcgraph.shutdown()


def _repositories(settings: Settings) -> Any:
    from dataregium.cde import cli

    return cli.repositories(settings)


module = Module(
    name="cde",
    routers=routers,
    api_prefixes=("/foundation/", "/bcf/", "/documents/1.0/", "/kpl/", "/model-ops/"),
    page_patterns=documents_ui.PAGE_PATHS,
    rate_limits=lambda settings: ((r"^/open/", documents_open_files.RATE),),
    upload_prefixes=("/documents/1.0/upload-part/",),
    upload_patterns=(
        *bcf_router.BINARY_UPLOAD_PATHS,
        *documents_ui.BROWSER_UPLOAD_PATHS,
        *documents_type_library_files.UPLOAD_PATHS,
        *documents_type_library_admin.UPLOAD_PATHS,
    ),
    start=start,
    prepared=prepared,
    stop=stop,
    each_round=each_round,
    deleting_project=deleting_project,
    trash=Trash(listed=listed, purge=purge),
    doctor=doctor.checks,
    figures=figures,
    capabilities=capabilities,
    repositories=_repositories,
    home=lambda settings: documents_projects.PAGE if settings.offers("documents") else None,
    admin_pages=(("type_libraries", documents_type_library_admin.PAGE),),
)
