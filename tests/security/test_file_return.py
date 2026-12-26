# This file was generated with the assistance of an AI coding tool.
"""The way back for an app opened as a file (F322 b, ADR 0049): off unless asked for, local alone, and never the code."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from dataregium.main import create_app
from tests.conftest import test_settings as make_settings

ANSWER = "/return-to-file?code=the-one-time-code&state=the-state"


def _get(tmp_path: Path, path: str, **settings: bool):
    # a local engine's settings ask for a database; the page needs none, so the setting is put in past the check
    app = create_app(make_settings(tmp_path).model_copy(update=settings), startup_wait_seconds=0)
    with TestClient(app) as client:
        return client.get(path)


def test_the_page_is_there_only_when_it_is_turned_on(tmp_path: Path) -> None:
    assert _get(tmp_path, ANSWER).status_code == 404
    assert _get(tmp_path, ANSWER, file_return_enabled=True).status_code == 200


@pytest.mark.parametrize("environment", ["test", "development", "production"])
def test_only_the_local_engine_takes_the_setting(tmp_path: Path, environment: str) -> None:
    production = (
        {"public_url": "https://cde.example.org", "cors_origins": ["null"]} if environment == "production" else {}
    )
    with pytest.raises(ValidationError, match="DATAREGIUM_FILE_RETURN_ENABLED is only for the local environment"):
        make_settings(tmp_path, environment=environment, file_return_enabled=True, **production)


def test_the_page_asks_first_and_carries_no_code(tmp_path: Path) -> None:
    answer = _get(tmp_path, ANSWER, file_return_enabled=True)
    assert "the-one-time-code" not in answer.text and "the-state" not in answer.text, "nor in the language links"
    assert 'data-answer="yes"' in answer.text and "<noscript>" in answer.text
    assert answer.headers["cache-control"] == "no-store"
    assert answer.headers["referrer-policy"] == "no-referrer"
    assert answer.headers["cross-origin-opener-policy"] == "unsafe-none", "or the opener is cut off"
    assert "frame-ancestors 'none'" in answer.headers["content-security-policy"]


def test_an_address_without_an_answer_has_nothing_to_hand_over(tmp_path: Path) -> None:
    page = _get(tmp_path, "/return-to-file", file_return_enabled=True)
    assert page.status_code == 200 and "data-answer" not in page.text and "file-return.js" not in page.text


def test_the_capabilities_name_the_address(tmp_path: Path) -> None:
    def said(**settings: bool) -> object:
        return _get(tmp_path, "/.well-known/dataregium", **settings).json()["extensions"]["file_return"]

    assert said() == {"enabled": False}
    assert said(file_return_enabled=True) == {"enabled": True, "url": "/return-to-file"}
