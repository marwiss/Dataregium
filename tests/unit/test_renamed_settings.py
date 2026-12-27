# This file was generated with the assistance of an AI coding tool.
"""The settings are DATAREGIUM_… since 0.3.0 (B-149): a server given one by its old name says so instead of starting
without it, and the IFC-DB module's have their own prefix."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from dataregium.admin.api import _settings_payload
from dataregium.settings import STACK_NAMES, Settings, env_name, names_unread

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


def test_a_misspelt_setting_is_named_with_the_one_it_looks_like(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A name nothing reads leaves the setting at its default in silence: the server's log and ``doctor`` name it, and
    never its value. What the Compose files read stands in the same file and is no mistake."""
    written = tmp_path / ".env"
    lines = (
        "DATAREGIUM_SMPT_HOST=mail.example",
        "DATAREGIUM_DOMAIN=a.example",
        "DATAREGIUM_PUBLIC_URL=http://a",
        "PATHX=1",
    )
    written.write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.setitem(Settings.model_config, "env_file", str(written))
    monkeypatch.setenv("DATAREGIUM_PUBLIK_URL", "secret-value")
    monkeypatch.setenv("DATAREGIUM_QQQQQQQQQQQQ", "secret-value")
    found = names_unread()
    assert found["DATAREGIUM_PUBLIK_URL"] == "DATAREGIUM_PUBLIC_URL" and found["DATAREGIUM_QQQQQQQQQQQQ"] == ""
    assert "DATAREGIUM_SMPT_HOST" in found and "secret-value" not in str(found)
    assert not {"DATAREGIUM_DOMAIN", "DATAREGIUM_PUBLIC_URL", "PATHX"} & set(found)


def test_every_name_the_stack_reads_is_known() -> None:
    root = Path(__file__).parents[2]
    files = [p for folder in ("docker", ".github/release") for p in (root / folder).rglob("*") if p.is_file()]
    text = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in files)
    read = set(re.findall(r"[$%]\{?(DATAREGIUM_[A-Z0-9_]*[A-Z0-9])", text))
    settings = {env_name(field) for field in Settings.model_fields}
    assert len(read) > 20 and not read - settings - STACK_NAMES, "a new one is written in settings.STACK_NAMES"
