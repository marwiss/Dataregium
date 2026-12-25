# This file was generated with the assistance of an AI coding tool.
"""The authority's decision on a revision and the elements' statuses on site (F277 a, F278 a) against misuse: the
routes want a token first, the ids are plain ids and never paths, a decision's signed text names its own kind so that
it is never taken for a revision's status, and a status entry's writer comes from the token, never from the body."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataregium.documents import routes_element_status, routes_revision_decisions, routes_revision_signatures
from dataregium.main import create_app
from tests.conftest import test_settings as make_settings
from tests.security.test_revision_signatures import _signed_keys

pytestmark = pytest.mark.security

PROJECT = "0" * 32


def test_the_routes_want_a_token_first_and_plain_ids(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, store_url="postgresql://cde@127.0.0.1:9/cde")
    with TestClient(create_app(settings, startup_wait_seconds=0)) as client:
        decision = f"/documents/1.0/projects/{PROJECT}/containers/{'1' * 32}/revisions/{'2' * 32}/decision"
        statuses = f"/documents/1.0/projects/{PROJECT}/information-models/{'3' * 32}/element-status"
        assert client.post(f"{statuses}/batch", json={}).status_code == 401
        for url in (decision, statuses):
            assert client.get(url).status_code == 401
            assert client.post(url, json={}).status_code == 401
        for hostile in ("..%2F..%2Fetc", "a%20b", "x" * 65, "%27%20OR%201%3D1"):
            assert client.post(decision.replace("2" * 32, hostile), json={}).status_code in (401, 404, 422), hostile
            assert client.get(statuses.replace("3" * 32, hostile)).status_code in (401, 404, 422), hostile


def test_a_decisions_signed_text_names_its_own_kind() -> None:
    assert routes_revision_decisions.KIND == "container_revision_decision"
    assert routes_revision_decisions.KIND != routes_revision_signatures.KIND
    assert "kind" in _signed_keys(routes_revision_decisions.revision_decide)
    assert {"user", "key_id", "signed_at", "revision_id", "status"} <= _signed_keys(
        routes_revision_decisions.revision_decide
    ), "who, with which key and on what the server holds"


def test_a_status_entry_names_no_writer_of_its_own() -> None:
    given = set(routes_element_status.ElementStatusPOST.model_fields)
    assert given == {"global_id", "status", "at", "client_id", "note"}, "the writer and the team are the server's"
    assert routes_element_status.ElementStatusPOST.model_config.get("extra") == "forbid"
