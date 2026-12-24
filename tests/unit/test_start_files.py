# This file was generated with the assistance of an AI coding tool.
"""The local engine without containers (F294 a, ADR 0042): what ``opencde local`` refuses, and the bundle the start
files fetch. The engine itself is started in ``local-engine.yml``, on the systems a person has."""

from __future__ import annotations

import hashlib
import importlib.util
import io
from pathlib import Path

import pytest
from typer.testing import CliRunner

from opencde import local
from opencde.cli import app

RELEASE = Path(__file__).resolve().parents[2] / ".github" / "release"


@pytest.fixture
def bundle():
    spec = importlib.util.spec_from_file_location("release_local", RELEASE / "local.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_an_archive_with_another_sum_is_not_unpacked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(local.platform, "system", lambda: "Linux")
    monkeypatch.setattr(local.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(local.urllib.request, "urlopen", lambda *_a, **_k: io.BytesIO(b"something else"))
    with pytest.raises(local.LocalError, match="nothing of it was unpacked"):
        local.postgresql(tmp_path)
    assert not [path for path in tmp_path.iterdir() if path.name != "postgresql.part"]


def test_a_port_another_program_has_stops_the_start(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(local.os, "geteuid", lambda: 1000, raising=False)
    monkeypatch.setattr(local, "_taken", lambda _port: True)
    monkeypatch.setattr(local, "answers", lambda: None)
    done = CliRunner().invoke(app, ["local", "--folder", str(tmp_path / "engine"), "--no-browser"])
    assert done.exit_code == 1 and "another program already uses port 8000" in done.output
    assert not (tmp_path / "engine").exists()


def test_root_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(local.os, "geteuid", lambda: 0, raising=False)
    done = CliRunner().invoke(app, ["local", "--folder", str(tmp_path / "engine")])
    assert done.exit_code == 1 and "root" in done.output and not (tmp_path / "engine").exists()


def test_the_bundle_fetches_only_what_has_a_hash(bundle, tmp_path: Path) -> None:
    export = (
        "# made by uv\nhttpx==0.28.1 \\\n    --hash=sha256:aa \\\n    --hash=sha256:bb\n    # via opencde-server\n"
        "ifc-model-ops @ git+https://example.org/ops@c0ffee\nsly==0.4 \\\n    --hash=sha256:cc\n"
    )
    fetched, made = bundle.split(export, {"sly"})
    assert fetched == ["httpx==0.28.1 --hash=sha256:aa --hash=sha256:bb"]
    assert made == ["ifc-model-ops @ git+https://example.org/ops@c0ffee", "sly==0.4 --hash=sha256:cc"]
    with pytest.raises(SystemExit, match="loose has no hash"):
        bundle.split("loose==1.0\n", set())
    wheel = tmp_path / "ifc_model_ops-1.0-py3-none-any.whl"
    wheel.write_bytes(b"wheel")
    assert bundle.pinned(wheel) == f"ifc-model-ops==1.0 --hash=sha256:{hashlib.sha256(b'wheel').hexdigest()}"


def test_the_start_files_hold_all_they_fetch_to_a_sum(bundle) -> None:
    for name in ("dataregium.sh", "dataregium.cmd"):
        text = (bundle.START / name).read_text(encoding="utf-8")
        assert "@VERSION@" in text and "@SHA256@" in text
        assert "--require-hashes --only-binary :all:" in text
        assert text.count("http") == text.count("https://github.com/")
