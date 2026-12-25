# This file was generated with the assistance of an AI coding tool.
"""Searching and locking containers (F256 a-F258 a, step 10 f) against hostile input: a field sought is a name and a
code of the template's form and nothing else, so that no text of a client's reaches the query but as a value; and the
lock wants a token before anything, whatever the store."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataregium.documents.routes_containers import _fields_sought
from dataregium.errors import ApiError
from dataregium.main import create_app
from tests.conftest import test_settings as make_settings

pytestmark = pytest.mark.security


def test_a_field_sought_is_a_name_and_a_code() -> None:
    assert _fields_sought(["type:M", "number:0001"]) == {"type": "M", "number": "0001"}
    for hostile in (
        ["type"],
        ["type:"],
        [":M"],
        ["Type:M"],
        ["type:M'--"],
        ['type:M"}'],
        ["type:M", "type:D"],
        ["type:M:D"],
        ["type:" + "M" * 21],
        ["t" * 41 + ":M"],
        ["type:\uff2d"],  # a full-width letter
        ["type:M\n"],
    ):
        with pytest.raises(ApiError) as refused:
            _fields_sought(hostile)
        assert refused.value.status_code == 400 and refused.value.details == {"field": "field"}


def test_the_lock_wants_a_token_first(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, store_url="postgresql://cde@127.0.0.1:9/cde")
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        lock = f"/documents/1.0/projects/{'0' * 32}/containers/{'0' * 32}/lock"
        assert client.put(lock, json={"minutes": 5}).status_code == 401
        assert client.delete(lock).status_code == 401
        listed = client.get(f"/documents/1.0/projects/{'0' * 32}/containers", params={"q": "x", "field": "a:B"})
        assert listed.status_code == 401
