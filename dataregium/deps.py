# This file was generated with the assistance of an AI coding tool.
"""FastAPI dependencies that hand routes the shared application objects."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from dataregium.graph.graph import Graph
from dataregium.postgres.database import Postgres
from dataregium.settings import Settings
from dataregium.storage import LocalStorage
from dataregium.store.logbook.postgres import audit_log_store, request_log_store, sign_in_throttle_store
from dataregium.store.oauth2.postgres import client_store
from dataregium.store.protocols import (
    AuditLogStore,
    ClientStore,
    ProjectStore,
    RequestLogStore,
    SignInThrottleStore,
    UserStore,
)


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_graph(request: Request) -> Graph:
    """The graph of the server's own data; the IFC graph is the IFC-DB service's (F24 a)."""
    return request.app.state.store


def get_model_graph(request: Request) -> Graph:
    """The IFC graph, IFC-DB's models apart from the server's own data (ADR 0027): for the models that go when a
    project goes, which a route asks of it through the library alone."""
    return request.app.state.graph


def get_postgres(request: Request) -> Postgres | None:
    """The server's own data in PostgreSQL, when ``DATAREGIUM_STORE_URL`` names it (ADR 0029): the areas that have
    followed are read there, the others in the graph of ``get_graph``."""
    return getattr(request.app.state, "postgres", None)


def get_storage(request: Request) -> LocalStorage:
    return request.app.state.storage


def get_users(
    graph: Annotated[Graph, Depends(get_graph)], postgres: Annotated[Postgres | None, Depends(get_postgres)]
) -> UserStore:
    from dataregium.store.accounts.postgres import user_store  # it imports the modules that import this one

    return user_store(graph, postgres)


def get_projects(
    graph: Annotated[Graph, Depends(get_graph)], postgres: Annotated[Postgres | None, Depends(get_postgres)]
) -> ProjectStore:
    from dataregium.store.accounts.postgres import project_store  # it imports the modules that import this one

    return project_store(graph, postgres)


def get_clients(
    graph: Annotated[Graph, Depends(get_graph)],
    postgres: Annotated[Postgres | None, Depends(get_postgres)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ClientStore:
    return client_store(graph, postgres, settings)


def get_audit_log(
    graph: Annotated[Graph, Depends(get_graph)], postgres: Annotated[Postgres | None, Depends(get_postgres)]
) -> AuditLogStore:
    return audit_log_store(graph, postgres)


def get_request_log(
    graph: Annotated[Graph, Depends(get_graph)], postgres: Annotated[Postgres | None, Depends(get_postgres)]
) -> RequestLogStore:
    return request_log_store(graph, postgres)


def get_sign_in_throttle(
    graph: Annotated[Graph, Depends(get_graph)], postgres: Annotated[Postgres | None, Depends(get_postgres)]
) -> SignInThrottleStore:
    return sign_in_throttle_store(graph, postgres)


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


SettingsDep = Annotated[Settings, Depends(get_settings)]
GraphDep = Annotated[Graph, Depends(get_graph)]
PostgresDep = Annotated[Postgres | None, Depends(get_postgres)]
ModelGraphDep = Annotated[Graph, Depends(get_model_graph)]
StorageDep = Annotated[LocalStorage, Depends(get_storage)]
UsersDep = Annotated[UserStore, Depends(get_users)]
ProjectsDep = Annotated[ProjectStore, Depends(get_projects)]
ClientsDep = Annotated[ClientStore, Depends(get_clients)]
AuditLogDep = Annotated[AuditLogStore, Depends(get_audit_log)]
RequestLogDep = Annotated[RequestLogStore, Depends(get_request_log)]
SignInThrottleDep = Annotated[SignInThrottleStore, Depends(get_sign_in_throttle)]
