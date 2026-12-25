# This file was generated with the assistance of an AI coding tool.
"""The settings are DATAREGIUM_… since 0.3.0 (B-149): a server given one by its old name says so instead of starting
without it, and the IFC-DB module's have their own prefix."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from dataregium.admin.api import _settings_payload
from dataregium.settings import Settings, env_name

BASE = {"environment": "test", "tier": "experimental", "public_url": "http://testserver", "secret_key": "k" * 40}


def settings(tmp_path: Path, env_file: Path | None = None, **values: object) -> Settings:
    return Settings(_env_file=env_file, data_dir=tmp_path / "data", **{**BASE, **values})  # type: ignore[call-arg]


def test_a_setting_by_its_old_name_stops_the_server_without_its_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = tmp_path / ".env"
    env.write_text("# OPENCDE_LOG_LEVEL=DEBUG\nexport OPENCDE_STORE_PASSWORD=hidden-value\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="rename OPENCDE_STORE_PASSWORD") as refused:
        settings(tmp_path, env_file=env)
    assert "hidden-value" not in str(refused.value) and "LOG_LEVEL" not in str(refused.value), "a comment sets nothing"
    assert settings(tmp_path).environment == "test", "the refusal is of what was given, not of what comes after"
    monkeypatch.setenv("OPENCDE_GIT_PATH", "old")
    with pytest.raises(ValidationError, match="rename OPENCDE_GIT_PATH"):
        settings(tmp_path)


def test_the_name_a_setting_is_read_from(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert env_name("ifcgraph_enabled") == "DATAREGIUM_IFC_DB_ENABLED"
    assert env_name("graph_uri") == "DATAREGIUM_GRAPH_URI"
    monkeypatch.setenv("DATAREGIUM_IFC_DB_MEMORY_MB", "2048")
    assert settings(tmp_path).ifcgraph_memory_mb == 2048
    raw = _settings_payload(settings(tmp_path, ifcgraph_enabled=True))["raw"]
    assert raw["DATAREGIUM_IFC_DB_ENABLED"] is True, "and the field's own name sets it in code"
