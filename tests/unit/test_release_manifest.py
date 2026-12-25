# This file was generated with the assistance of an AI coding tool.
"""Servern's points 1, 4 and 5: release.json, the release's facts beside the one before, and the notes' paragraph on
going back, as release.yml makes them from .github/release/facts.py run in both images."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / ".github" / "release"
DIGEST = "sha256:" + "a" * 64
GHERKIN = "sha256:" + "b" * 64
COMMIT = "c" * 40


def _module() -> Any:
    spec = importlib.util.spec_from_file_location("release_manifest", FOLDER / "manifest.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


manifest = _module()


def facts(version: str, **changes: Any) -> dict[str, Any]:
    base = {
        "version": version,
        "postgres": ["0001_core", "0002_documents"],
        "geo": ["0001_geo"],
        "settings": ["DATAREGIUM_A", "DATAREGIUM_B"],
        "defaults": {"DATAREGIUM_A": 1, "DATAREGIUM_B": "x"},
        "routes": ["GET /a", "POST /b"],
    }
    return {**base, **changes}


def build(current: dict[str, Any], previous: dict[str, Any] | None, **given: str | None) -> dict[str, Any]:
    arguments = {
        "tag": "v0.7.3",
        "previous_tag": "v0.7.2",
        "commit": COMMIT,
        "image": "ghcr.io/marwiss/dataregium",
        "digest": DIGEST,
        "gherkin_digest": GHERKIN,
    }
    return manifest.manifest(current, previous, **(arguments | given))


def test_a_release_with_a_migration_cannot_be_gone_back_from_without_the_backup() -> None:
    now = facts(
        "0.7.3",
        postgres=["0001_core", "0002_documents", "0003_more"],
        settings=["DATAREGIUM_A", "DATAREGIUM_C"],
        defaults={"DATAREGIUM_A": 2, "DATAREGIUM_C": True},
        routes=["GET /a", "GET /c"],
    )
    built = build(now, facts("0.7.2"))
    assert built["images"] == {
        "default": {"name": "ghcr.io/marwiss/dataregium:0.7.3", "digest": DIGEST},
        "gherkin": {"name": "ghcr.io/marwiss/dataregium:0.7.3-gherkin", "digest": GHERKIN},
    }
    assert built["migrations"]["postgres"] == {"before": 2, "after": 3, "added": ["0003_more"]}
    assert built["migrations"]["geo"] == {"before": 1, "after": 1, "added": []}
    assert built["reversible"] is False and built["previous_reads_database"] is False
    assert built["settings"] == {
        "added": ["DATAREGIUM_C"],
        "removed": ["DATAREGIUM_B"],
        "changed_defaults": {"DATAREGIUM_A": {"before": 1, "after": 2}},
    }
    assert built["routes"] == {"added": ["GET /c"], "removed": ["POST /b"]}
    assert "0003_more" in built["going_back"] and "needs the backup" in built["going_back"]
    assert built["previous"] == {"release": "0.7.2", "tag": "v0.7.2"} and built["commit"] == COMMIT


def test_a_release_without_migrations_goes_back_by_its_image() -> None:
    built = build(facts("0.7.3"), facts("0.7.2"))
    assert built["reversible"] is True and built["previous_reads_database"] is True
    assert "adds no migrations" in built["going_back"] and built["routes"] == {"added": [], "removed": []}


def test_the_first_release_has_none_before_it() -> None:
    built = build(facts("0.7.3"), None, previous_tag=None)
    assert built["previous"] is None and built["reversible"] is False
    assert built["migrations"]["postgres"] == {"before": 0, "after": 2, "added": ["0001_core", "0002_documents"]}
    assert "first release" in built["going_back"] and "`dataregium restore`" in built["going_back"]
    with pytest.raises(ValueError, match="go together"):
        build(facts("0.7.3"), None)


@pytest.mark.parametrize(
    "given",
    [
        {"tag": "v0.7.3; rm -rf /"},
        {"previous_tag": "main"},
        {"digest": "sha256:short"},
        {"gherkin_digest": DIGEST.upper()},
        {"commit": "HEAD"},
        {"tag": "v0.7.4"},  # the image says 0.7.3
    ],
)
def test_what_is_not_in_its_form_is_refused(given: dict[str, str]) -> None:
    with pytest.raises(ValueError, match=r"form|the image says"):
        build(facts("0.7.3"), facts("0.7.2"), **given)


def test_the_command_writes_release_json_and_the_paragraph_on_going_back(tmp_path: Path) -> None:
    now, before = tmp_path / "now.json", tmp_path / "before.json"
    now.write_text(json.dumps(facts("0.7.3", postgres=["0001_core", "0002_documents", "0003_more"])), encoding="utf-8")
    before.write_text(json.dumps(facts("0.7.2")), encoding="utf-8")
    notes = tmp_path / "notes.md"
    notes.write_text("- Something new.\n", encoding="utf-8")
    done = subprocess.run(  # noqa: S603  # this test's own arguments
        [
            sys.executable,
            "-I",
            str(FOLDER / "manifest.py"),
            *("--current", str(now), "--previous", str(before), "--out", str(tmp_path / "release.json")),
            *("--notes", str(notes), "--tag", "v0.7.3", "--previous-tag", "v0.7.2", "--commit", COMMIT),
            *("--image", "ghcr.io/marwiss/dataregium", "--digest", DIGEST, "--gherkin-digest", GHERKIN),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    assert json.loads((tmp_path / "release.json").read_text(encoding="utf-8"))["form"] == "dataregium-release/1"
    text = notes.read_text(encoding="utf-8")
    assert text.startswith("- Something new.\n") and "### Going back" in text and "`release.json`" in text


def test_the_facts_of_this_checkout_name_its_migrations_settings_and_routes() -> None:
    """facts.py as release.yml runs it in an image, here with this checkout's Python."""
    done = subprocess.run(  # noqa: S603  # this test's own arguments
        [sys.executable, "-I", str(FOLDER / "facts.py")], capture_output=True, text=True, timeout=120, cwd=ROOT
    )
    assert done.returncode == 0, done.stderr
    found = json.loads(done.stdout)
    from dataregium import __version__
    from dataregium.postgres.schema import migrations

    assert found["version"] == __version__ and found["postgres"] == [m.name for m in migrations()]
    assert (
        "DATAREGIUM_MIGRATE_AT_START" in found["settings"] and found["defaults"]["DATAREGIUM_MIGRATE_AT_START"] is True
    )
    assert "DATAREGIUM_SECRET_KEY" in found["settings"] and "DATAREGIUM_SECRET_KEY" not in found["defaults"]
    assert "POST /documents/1.0/upload-sessions/{session_id}/patches/{session_file_id}" in found["routes"]
    assert "GET /geo/1.0/collections" in found["routes"] or any(r.startswith("GET /geo/") for r in found["routes"])
