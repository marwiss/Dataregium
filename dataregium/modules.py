# This file was generated with the assistance of an AI coding tool.
"""The modules beside the core (ADR 0033, F215 b): what each gives the core, and which are installed.

A module is an object of :class:`Module`, named by an entry point in the group ``dataregium.modules``; the core never
imports a module's package, only asks this registry. The modules shipped in this repository are found by their path
too, so that a checkout whose installed metadata predates a module still finds it.
"""

from __future__ import annotations

import functools
import importlib
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from importlib.metadata import EntryPoint, entry_points
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import typer
    from fastapi import APIRouter

    from dataregium.admin.doctor import Check
    from dataregium.graph.graph import Graph
    from dataregium.postgres.database import Postgres
    from dataregium.settings import Settings
    from dataregium.store.protocols import ProjectStore

GROUP = "dataregium.modules"
#: The modules in this repository, by the object their entry point names.
SHIPPED = {"cde": "dataregium.cde:module", "geo": "dataregium.geo:module"}
#: The modules' commands, named by entry points of their own, so that the command line loads no routes.
COMMANDS = "dataregium.commands"
SHIPPED_COMMANDS = {"cde": "dataregium.cde.cli:register", "geo": "dataregium.geo.cli:register"}

#: Called with the application's state and the settings.
Hook = Callable[[Any, "Settings"], Awaitable[None]]
#: What is left to do once the project's row is deleted, told whether it was there.
Afterwards = Callable[[bool], Awaitable[None]]
#: Called with the state, the projects' store and the project's id before its row goes.
ProjectDeletion = Callable[[Any, "ProjectStore", str], Awaitable[Afterwards]]


@dataclass(frozen=True)
class RequirementCheck:
    """A check of information requirements that a module gives (ADR 0035, F245 a): its kind, the file types it is
    for, and how it reads its options and judges a version. It is judged wherever a requirement names it, also in a
    process that does not serve the module; it is offered for new requirements where the module is installed."""

    kind: str
    file_types: tuple[str, ...]
    #: The options of a request's ``check`` object besides ``kind``, normalised; ValueError says what is wrong.
    options: Callable[[dict[str, Any]], dict[str, Any]]
    #: What the judge reads of each of the versions, by version id; one it knows nothing of is left out.
    facts: Callable[[Any, list[str]], Awaitable[dict[str, Any]]]
    #: ``(status, detail, checked_at)`` of the options on a version's facts (None when it has none yet).
    judge: Callable[[dict[str, Any], dict[str, Any] | None], tuple[str, str | None, str | None]]


class Busy(ValueError):
    """The project has work under way."""


@dataclass(frozen=True)
class Trash:
    """A module's documents put in the trash (ADR 0045), for the administration."""

    #: What a project has there, the latest first, by name and size.
    listed: Callable[[Postgres, str], Awaitable[list[dict[str, Any]]]]
    #: Removes one for good, given the state and the project's and the document's ids; what it was, None when it is not
    #: there, and :class:`Busy` while the project has work under way.
    purge: Callable[[Any, str, str], Awaitable[dict[str, Any] | None]]


@dataclass(frozen=True)
class Module:
    """What a module gives the core: its routes and the paths they need, and its part of the process's life."""

    name: str
    routers: Callable[[Settings], Sequence[APIRouter]]
    #: Prefixes of its APIs, which CORS covers, and the patterns of its HTML pages under them, which it does not.
    api_prefixes: tuple[str, ...] = ()
    page_patterns: tuple[str, ...] = ()
    #: Headers of its answers that CORS exposes to a browser client, headers of its requests that CORS lets one send,
    #: and paths with a rate limit of their own, given the settings as (pattern, limit).
    exposed_headers: tuple[str, ...] = ()
    allowed_headers: tuple[str, ...] = ()
    rate_limits: Callable[[Settings], tuple[tuple[str, str], ...]] | None = None
    #: Prefixes and patterns of its uploads, which the size limit of a JSON body leaves to their own limits.
    upload_prefixes: tuple[str, ...] = ()
    upload_patterns: tuple[str, ...] = ()
    #: Its services on the state, started before the first request and stopped after the last.
    start: Hook | None = None
    #: What it does once the databases answer and have their schema and migrations, before the first request.
    prepared: Hook | None = None
    stop: Hook | None = None
    #: Its part of each round of the cleaner.
    each_round: Hook | None = None
    #: What it owns in a project that the rows' foreign keys do not take: files, repositories, another database.
    deleting_project: ProjectDeletion | None = None
    trash: Trash | None = None
    #: Its stores of the administration's figures, by the name the figures give them (``topics``, ``documents``, …).
    figures: Callable[[Graph, Postgres | None, Settings], dict[str, Any]] | None = None
    #: Its part of the capabilities document: ``apis``, ``bcf_versions`` and ``extensions``, merged into the core's.
    capabilities: Callable[[Settings], dict[str, Any]] | None = None
    #: The projects' repositories it keeps, for the backup, if any.
    repositories: Callable[[Settings], Any] | None = None
    #: Its own migrations in the server's PostgreSQL: applied by ``dataregium migrate``, returning how many ran, and
    #: compared by ``dataregium upgrade-check``, as the shipped ones the database lacks, by name, and the versions it has
    #: that this release does not ship.
    migrate: Callable[[Postgres], Awaitable[int]] | None = None
    pending_migrations: Callable[[Postgres], Awaitable[tuple[list[str], list[int]]]] | None = None
    #: Its rows of the doctor, given the settings and the server's PostgreSQL when it has one.
    doctor: Callable[[Settings, Postgres | None], Awaitable[list[Check]]] | None = None
    #: Its checks of information requirements.
    requirement_checks: tuple[RequirementCheck, ...] = ()
    #: Its pages in the administration under ``/admin/<name>/``, as (key, path); the menu names each ``nav.<key>``.
    admin_pages: tuple[tuple[str, str], ...] = ()
    #: The page a signed-in user comes to first, the user's own projects; None when it is not served.
    home: Callable[[Settings], str | None] | None = None


@functools.cache
def _entry_points(group: str) -> tuple[EntryPoint, ...]:
    """The installed packages' entry points in the group, read once a process: finding them opens a file of every
    package, and the capabilities document and each page of the administration ask for them."""
    return tuple(entry_points(group=group))


def load(name: str) -> Module:
    """The installed module of that name: its entry point, or the one shipped here."""
    found = [point for point in _entry_points(GROUP) if point.name == name]
    target = found[0].value if found else SHIPPED.get(name)
    if target is None:
        raise LookupError(f"no module named {name!r} is installed (entry points in {GROUP})")
    path, _, attribute = target.partition(":")
    module = getattr(importlib.import_module(path), attribute)
    if not isinstance(module, Module) or module.name != name:
        raise LookupError(f"{target} is not the module {name!r}")
    return module


def available() -> list[Module]:
    """Every module that can be loaded here, installed in DATAREGIUM_MODULES or not: the entry points and the ones
    shipped here."""
    names = dict.fromkeys([*SHIPPED, *(point.name for point in _entry_points(GROUP))])
    return [load(name) for name in names]


def commands() -> list[Callable[[typer.Typer], None]]:
    """What adds each module's commands to ``dataregium``'s, installed or not: the entry points in
    ``dataregium.commands`` and the ones shipped here, which load the commands alone, not the module's routes."""
    targets = {**SHIPPED_COMMANDS, **{point.name: point.value for point in _entry_points(COMMANDS)}}
    found = []
    for target in targets.values():
        path, _, attribute = target.partition(":")
        found.append(getattr(importlib.import_module(path), attribute))
    return found


def installed(settings: Settings) -> list[Module]:
    """The installed modules, served here or not, in the order DATAREGIUM_MODULES names them."""
    return [load(name) for name in settings.modules]


def served(settings: Settings) -> list[Module]:
    """The installed modules this process serves, in the order DATAREGIUM_MODULES names them."""
    return [module for module in installed(settings) if settings.serves(module.name)]


def _trash(state: Any) -> Trash | None:
    return next((module.trash for module in installed(state.settings) if module.trash is not None), None)


async def trash_of(state: Any, project_id: str) -> list[dict[str, Any]]:
    """What is in the project's trash; nothing without PostgreSQL or a module that has one."""
    trash = _trash(state)
    return [] if trash is None or state.postgres is None else await trash.listed(state.postgres, project_id)


async def purge(state: Any, project_id: str, document_id: str) -> dict[str, Any] | None:
    """Remove a document in the trash for good, as :class:`Trash` says."""
    trash = _trash(state)
    return None if trash is None or state.postgres is None else await trash.purge(state, project_id, document_id)


async def delete_project(state: Any, projects: ProjectStore, project_id: str) -> bool:
    """Delete a project with what every installed module owns in it: each module does what must come before the
    row goes, then the row goes with what its foreign keys own, then each module does the rest. Returns whether the
    project was there. It runs in the process that deletes, which shares the storage with the modules' processes."""
    afterwards = [
        await module.deleting_project(state, projects, project_id)
        for module in installed(state.settings)
        if module.deleting_project is not None
    ]
    deleted = await projects.delete(project_id)
    for after in afterwards:
        await after(deleted)
    return deleted
