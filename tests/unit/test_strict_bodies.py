# This file was generated with the assistance of an AI coding tool.
"""Every request body says number, integer and boolean in the API document, and takes nothing else for them: pydantic
would take ``true`` for 1 and ``"2"`` for 2 (Schemathesis, 2026-12-24)."""

from __future__ import annotations

import inspect
from collections.abc import Iterator
from pathlib import Path
from typing import Any, get_args

from pydantic import BaseModel

from dataregium.main import create_app
from tests.conftest import test_settings as make_settings  # aliased so pytest does not collect it as a test


def _bodies(routes: list[Any]) -> Iterator[Any]:
    for route in routes:
        if hasattr(route, "dependant"):
            yield from (param.field_info.annotation for param in route.dependant.body_params)
        elif hasattr(route, "original_router"):  # an included router, as FastAPI keeps it
            yield from _bodies(route.original_router.routes)
        elif hasattr(getattr(route, "app", None), "routes"):
            yield from _bodies(route.app.routes)


def _models(annotation: Any, found: set[type[BaseModel]]) -> None:
    if inspect.isclass(annotation) and issubclass(annotation, BaseModel) and annotation not in found:
        found.add(annotation)
        for field in annotation.model_fields.values():
            _models(field.annotation, found)
    for argument in get_args(annotation):
        _models(argument, found)


def _counts(annotation: Any) -> bool:
    return annotation in (int, float, bool) or any(_counts(argument) for argument in get_args(annotation))


def test_no_request_body_takes_a_string_or_a_boolean_for_a_number(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, ifcgraph_enabled=True, store_url="postgresql://cde@127.0.0.1:9/cde")
    models: set[type[BaseModel]] = set()
    for body in _bodies(create_app(settings, startup_wait_seconds=0).routes):
        _models(body, models)
    counting = {m for m in models if any(_counts(field.annotation) for field in m.model_fields.values())}
    assert len(counting) > 30, "the routes were found"
    loose = sorted(f"{m.__module__}.{m.__name__}" for m in counting if not m.model_config.get("strict"))
    assert loose == [], "give each strict=True, as ApiModel has"
