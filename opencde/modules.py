# This file was generated with the assistance of an AI coding tool.
"""The modules beside the core (ADR 0033, F215 b): what each gives the core, and which are installed.

A module is an object of :class:`Module`, named by an entry point in the group ``dataregium.modules``; the core never
imports a module's package, only asks this registry. The modules shipped in this repository are found by their path
too, so that a checkout whose installed metadata predates a module still finds it.
"""

from __future__ import annotations

import importlib
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastapi import APIRouter

    from opencde.settings import Settings

GROUP = "dataregium.modules"
#: The modules in this repository, by the object their entry point names.
SHIPPED = {"cde": "opencde.cde:module"}

#: Called with the application's state and the settings.
Hook = Callable[[Any, "Settings"], Awaitable[None]]


@dataclass(frozen=True)
class Module:
    """What a module gives the core: its routes and the paths they need, and its part of the process's life."""

    name: str
    routers: Callable[[Settings], Sequence[APIRouter]]
    #: Prefixes of its APIs, which CORS covers, and the patterns of its HTML pages under them, which it does not.
    api_prefixes: tuple[str, ...] = ()
    page_patterns: tuple[str, ...] = ()
    #: Prefixes and patterns of its uploads, which the size limit of a JSON body leaves to their own limits.
    upload_prefixes: tuple[str, ...] = ()
    upload_patterns: tuple[str, ...] = ()
    #: Its services on the state, started before the first request and stopped after the last.
    start: Hook | None = None
    stop: Hook | None = None
    #: Its part of each round of the cleaner.
    each_round: Hook | None = None


def load(name: str) -> Module:
    """The installed module of that name: its entry point, or the one shipped here."""
    found = [point for point in entry_points(group=GROUP) if point.name == name]
    target = found[0].value if found else SHIPPED.get(name)
    if target is None:
        raise LookupError(f"no module named {name!r} is installed (entry points in {GROUP})")
    path, _, attribute = target.partition(":")
    module = getattr(importlib.import_module(path), attribute)
    if not isinstance(module, Module) or module.name != name:
        raise LookupError(f"{target} is not the module {name!r}")
    return module


def served(settings: Settings) -> list[Module]:
    """The installed modules this process serves, in the order OPENCDE_MODULES names them."""
    return [load(name) for name in settings.modules if settings.serves(name)]
