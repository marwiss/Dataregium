# This file was generated with the assistance of an AI coding tool.
"""The server's own storage apart from the IFC graph (ADR 0027): one connection by default, its own when configured,
and a protocol per repository that says what each area answers for, which the graph's repositories and those of
PostgreSQL (ADR 0029) both answer to."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest
from pydantic import ValidationError

from dataregium.bootstrap import make_store
from dataregium.graph.dialect import GraphDialect
from dataregium.store import cde, protocols
from dataregium.store.accounts.postgres import (
    PostgresProjectRepository,
    PostgresTeamRepository,
    PostgresUserRepository,
    PostgresWebSessionRepository,
)
from dataregium.store.accounts.projects import ProjectRepository
from dataregium.store.accounts.sessions import WebSessionRepository
from dataregium.store.accounts.teams import TeamRepository
from dataregium.store.accounts.users import UserRepository
from dataregium.store.bcf.comments import CommentRepository
from dataregium.store.bcf.documents import BcfDocumentRepository
from dataregium.store.bcf.events import BcfEventRepository
from dataregium.store.bcf.postgres import (
    PostgresBcfDocumentRepository,
    PostgresBcfEventRepository,
    PostgresCommentRepository,
    PostgresTopicLinkRepository,
    PostgresTopicRepository,
    PostgresViewpointRepository,
)
from dataregium.store.bcf.topic_links import TopicLinkRepository
from dataregium.store.bcf.topics import TopicRepository
from dataregium.store.bcf.viewpoints import ViewpointRepository
from dataregium.store.documents.postgres import (
    PostgresDocumentRepository,
    PostgresSelectionSessionRepository,
    PostgresUploadSessionRepository,
)
from dataregium.store.documents.sessions import SelectionSessionRepository, UploadSessionRepository
from dataregium.store.documents.versions import DocumentRepository
from dataregium.store.jobs.clashes import ClashRepository
from dataregium.store.jobs.conversions import ConversionRepository
from dataregium.store.jobs.drafts import ChangeSetDraftRepository
from dataregium.store.jobs.merges import MergeRepository
from dataregium.store.jobs.postgres import (
    PostgresChangeSetDraftRepository,
    PostgresClashRepository,
    PostgresConversionRepository,
    PostgresMergeRepository,
    PostgresProposalRepository,
    PostgresValidationRepository,
)
from dataregium.store.jobs.proposals import ProposalRepository
from dataregium.store.jobs.validations import ValidationRepository
from dataregium.store.logbook.audit import AuditLogRepository
from dataregium.store.logbook.postgres import (
    PostgresAuditLogRepository,
    PostgresRequestLogRepository,
    PostgresSignInThrottleRepository,
)
from dataregium.store.logbook.requests import RequestLogRepository
from dataregium.store.logbook.throttle import SignInThrottleRepository
from dataregium.store.oauth2.clients import ClientRepository
from dataregium.store.oauth2.postgres import PostgresClientRepository, PostgresTokenRepository
from dataregium.store.oauth2.tokens import TokenRepository
from tests.conftest import test_settings as make_settings

REPOSITORIES = (
    UserRepository,
    ProjectRepository,
    TeamRepository,
    WebSessionRepository,
    ClientRepository,
    TokenRepository,
    TopicRepository,
    CommentRepository,
    ViewpointRepository,
    TopicLinkRepository,
    BcfDocumentRepository,
    BcfEventRepository,
    DocumentRepository,
    UploadSessionRepository,
    SelectionSessionRepository,
    ConversionRepository,
    ProposalRepository,
    ChangeSetDraftRepository,
    ValidationRepository,
    ClashRepository,
    MergeRepository,
    AuditLogRepository,
    RequestLogRepository,
    SignInThrottleRepository,
    PostgresUserRepository,
    PostgresProjectRepository,
    PostgresTeamRepository,
    PostgresWebSessionRepository,
    PostgresClientRepository,
    PostgresTokenRepository,
    PostgresDocumentRepository,
    PostgresUploadSessionRepository,
    PostgresSelectionSessionRepository,
    PostgresTopicRepository,
    PostgresCommentRepository,
    PostgresViewpointRepository,
    PostgresTopicLinkRepository,
    PostgresBcfDocumentRepository,
    PostgresBcfEventRepository,
    PostgresConversionRepository,
    PostgresProposalRepository,
    PostgresChangeSetDraftRepository,
    PostgresValidationRepository,
    PostgresClashRepository,
    PostgresMergeRepository,
    PostgresAuditLogRepository,
    PostgresRequestLogRepository,
    PostgresSignInThrottleRepository,
)


def test_the_store_shares_the_ifc_graphs_connection_unless_configured(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    assert not settings.has_store and make_store(settings) is None
    assert not make_settings(tmp_path, store_graph_uri="  ").has_store, "an empty value is none"

    own = make_settings(tmp_path, store_graph_uri="bolt://127.0.0.1:9", store_graph_dialect=GraphDialect.MEMGRAPH)
    assert own.has_store and own.store_database_name == "memgraph"
    store = make_store(own)
    assert store is not None and store.dialect.name is GraphDialect.MEMGRAPH and store.database == "memgraph"
    named = make_settings(tmp_path, store_graph_uri="neo4j://127.0.0.1:9", store_graph_database="cde")
    assert named.store_database_name == "cde", "another database of the same product"

    with pytest.raises(ValidationError, match="DATAREGIUM_STORE_GRAPH_URI must use one of"):
        make_settings(tmp_path, store_graph_uri="http://127.0.0.1:9")


def test_production_wants_the_stores_password_too(tmp_path: Path) -> None:
    production = {"environment": "production", "public_url": "https://cde.example.org", "graph_password": "x" * 20}
    with pytest.raises(ValidationError, match="DATAREGIUM_STORE_GRAPH_PASSWORD is required"):
        make_settings(tmp_path, store_graph_uri="bolt://store:7687", **production)
    settings = make_settings(tmp_path, store_graph_uri="bolt://store:7687", store_graph_password="y" * 20, **production)
    assert settings.has_store


@pytest.mark.parametrize("repository", REPOSITORIES, ids=lambda cls: cls.__name__)
def test_a_protocol_names_every_public_method_of_its_repository_as_it_is(repository: type) -> None:
    """The protocols are generated from the repositories; a method added, renamed or given another parameter shows
    up here until the protocol is made anew."""
    name = repository.__name__.removeprefix("Postgres").replace("Repository", "Store")
    protocol = getattr(protocols, name, None) or getattr(cde, name)  # the core's, or the OpenCDE module's (ADR 0033)
    public = {name: fn for name, fn in vars(repository).items() if not name.startswith("_") and inspect.isfunction(fn)}
    declared = {name: fn for name, fn in vars(protocol).items() if not name.startswith("_") and inspect.isfunction(fn)}
    assert set(declared) == set(public), "the same methods"
    for name, fn in public.items():
        assert list(inspect.signature(fn).parameters) == list(inspect.signature(declared[name]).parameters), name
        assert inspect.iscoroutinefunction(fn) == inspect.iscoroutinefunction(declared[name]), name


def test_the_store_can_be_postgresql_alone(tmp_path: Path) -> None:
    """``DATAREGIUM_STORE_URL`` (ADR 0029): a PostgreSQL URL without the password, not beside a graph of its own, in
    every environment, and then the server uses no graph unless IFC-DB is on (tiers 1 and 2, F58 a)."""
    settings = make_settings(tmp_path, store_url=" postgresql://cde@db:5432/cde ", store_password="p" * 20)
    assert settings.store_url == "postgresql://cde@db:5432/cde" and not settings.has_store
    assert make_settings(tmp_path, store_url="  ").store_url is None, "an empty value is none"
    for url, words in (
        ("mysql://cde@db/cde", "DATAREGIUM_STORE_URL must use one of"),
        ("postgresql://cde:secret@db/cde", "must not hold the password"),
        ("postgres://cde@db/cde?password=secret", "must not hold the password"),
    ):
        with pytest.raises(ValidationError, match=words) as refused:
            make_settings(tmp_path, store_url=url)
        assert "secret" not in str(refused.value), "a refused value is never repeated"
    with pytest.raises(ValidationError, match="exclude each other"):
        make_settings(tmp_path, store_url="postgresql://cde@db/cde", store_graph_uri="bolt://store:7687")
    development = make_settings(tmp_path, store_url="postgresql://cde@db/cde", environment="development")
    assert development.store_url == "postgresql://cde@db/cde" and not development.uses_graph
    assert make_settings(tmp_path, store_url="postgresql://cde@db/cde", ifcgraph_enabled=True).uses_graph
    assert make_settings(tmp_path).uses_graph, "the graph holds it all without DATAREGIUM_STORE_URL"
