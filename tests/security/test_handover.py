# This file was generated with the assistance of an AI coding tool.
"""A project's handover (K17, step 10 e) against hostile input: the date it is kept until is a real date in a bounded
window and nothing else, so that no text of a client's reaches the database as a date or keeps a project for ever;
and the routes want a token before anything, whatever the store."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataregium import handover
from dataregium.main import create_app
from tests.conftest import test_settings as make_settings

pytestmark = pytest.mark.security

TODAY = date(2026, 12, 5)


def test_the_date_kept_until_is_a_date_within_a_hundred_years() -> None:
    assert handover.retain_until("2026-12-05", TODAY) == "2026-12-05"
    assert handover.retain_until("2126-12-04", TODAY) == "2126-12-04"
    for hostile in (
        "2026-12-04",
        "2127-01-01",
        "9999-12-31",
        "2026-13-01",
        "2026-02-30",
        "2026-12-05T00:00:00Z",
        "2026-12-05'; DROP TABLE projects; --",
        " 2026-12-06",
        "\uff12\uff10\uff12\uff17-01-01",  # full-width digits
        "",
    ):
        with pytest.raises(handover.HandoverError) as refused:
            handover.retain_until(hostile, TODAY)
        assert refused.value.field == "retain_until" and (not hostile or hostile not in str(refused.value))


def test_the_routes_want_a_token_first(tmp_path: Path) -> None:
    with TestClient(create_app(make_settings(tmp_path), startup_wait_seconds=0)) as client:
        assert "handover" not in str(client.get("/.well-known/dataregium").json()["extensions"]["containers"])
        project = f"/documents/1.0/projects/{'0' * 32}/handover"
        assert client.get(project).status_code == 401
        assert client.post(project, json={"retain_until": "2030-01-01"}).status_code == 401
        information = f"/documents/1.0/organisations/{'0' * 32}/assets/{'0' * 32}/information"
        assert client.get(information).status_code == 401
        assert client.get(f"{information}/{'0' * 32}/download").status_code == 401
