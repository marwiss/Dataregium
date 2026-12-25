# This file was generated with the assistance of an AI coding tool.
"""The local engine without containers (F294 a, ADR 0042): what ``dataregium local`` refuses, and the bundle the start
files fetch. The engine itself is started in ``local-engine.yml``, on the systems a person has."""

# ruff: noqa: S603, S607  -- Windows' own shell, on a file of the test's
from __future__ import annotations

import hashlib
import importlib.util
import io
import os
import re
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from dataregium import local
from dataregium.cli import app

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


def test_the_first_start_says_the_password_on_its_own_and_names_the_first_project() -> None:
    from dataregium.local import ADDRESS, welcome

    for swedish, words in ((True, ("Lösenord:", "Mitt projekt")), (False, ("Password:", "My project"))):
        told = welcome("s3cret-word", swedish)
        assert told.count("s3cret-word") == 1 and ADDRESS in told and all(word in told for word in words)
        assert told.splitlines()[1] == told.splitlines()[-1] and set(told.splitlines()[1]) == {"="}


def test_the_page_that_signs_in_is_the_persons_own_and_holds_the_secret_in_a_form(tmp_path: Path) -> None:
    page = local.sign_in_page("s" * 43, True, tmp_path)
    text = page.read_text(encoding="utf-8")
    assert page.name.startswith(local.PAGE_PREFIX) and page.suffix == ".html"
    assert f'action="{local.ADDRESS}/signin/link"' in text and 'method="post"' in text
    assert text.count("s" * 43) == 1 and "Öppna Dataregium" in text and "no-referrer" in text
    if os.name != "nt":
        assert page.stat().st_mode & 0o077 == 0
    for wrong in ("", "short", 'x"><script>' + "x" * 40):
        with pytest.raises(local.LocalError):
            local.sign_in_page(wrong, True, tmp_path)
    assert list(tmp_path.iterdir()) == [page]


@pytest.mark.parametrize(("code", "said"), [(0, "noise\n" + "s" * 43 + "\n"), (1, ""), (0, "not a secret\n")])
def test_the_browser_opens_signed_in_or_at_the_password(
    code: int, said: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[str] = []
    monkeypatch.setattr(local.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(local.webbrowser, "open", opened.append)
    monkeypatch.setattr(local.subprocess, "run", lambda *a, **_k: subprocess.CompletedProcess(a[0], code, said, ""))
    left = tmp_path / f"{local.PAGE_PREFIX}old.html"
    left.touch()
    timer = local._open_browser(["dataregium"], {}, tmp_path)
    assert not left.exists(), "what a start that was cut off left"
    if code == 0 and "s" * 43 in said:
        assert timer is not None
        timer.cancel()
        assert opened[0].startswith("file:") and "s" * 43 not in opened[0], "the secret is in no address"
        timer.function(**timer.kwargs)
        assert not list(tmp_path.iterdir())
    else:
        assert timer is None and opened == [f"{local.ADDRESS}/signin"]


def test_root_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(local.os, "geteuid", lambda: 0, raising=False)
    done = CliRunner().invoke(app, ["local", "--folder", str(tmp_path / "engine")])
    assert done.exit_code == 1 and "root" in done.output and not (tmp_path / "engine").exists()


def test_the_bundle_fetches_only_what_has_a_hash(bundle, tmp_path: Path) -> None:
    export = (
        "# made by uv\nhttpx==0.28.1 \\\n    --hash=sha256:aa \\\n    --hash=sha256:bb\n    # via dataregium\n"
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
    files = {path.name: path.read_text(encoding="utf-8") for path in bundle.START.iterdir()}
    assert sorted(files) == [f"dataregium{kind}.{end}" for kind in ("-containers", "") for end in ("cmd", "sh")]
    for name, text in files.items():
        assert "@VERSION@" in text and "@SHA256@" in text
        assert set(re.findall(r"https?://[^/\s\"]+", text)) <= {"https://github.com", "http://127.0.0.1:8000"}
        if "-containers" not in name:
            assert "--require-hashes --only-binary :all:" in text


@pytest.mark.skipif(os.name != "nt", reason="the command file is Windows' own")
def test_the_container_start_file_starts_and_stops_on_windows(bundle, tmp_path: Path) -> None:
    """With a program that stands in for Docker and writes down what it is asked."""
    import http.server
    import tarfile
    import threading

    class Healthy(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_args: object) -> None:
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Healthy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    packed = tmp_path / "bundle.tar.gz"
    with tarfile.open(packed, "w:gz") as archive:
        archive.add(bundle.ROOT / "docker" / "compose.yaml", "docker/compose.yaml")
    (tmp_path / "docker.cmd").write_text(
        f'@echo off\r\n(echo %*)>>"{tmp_path / "asked.txt"}"\r\nif "%1"=="run" echo DATAREGIUM_TIER=bim-gis\r\n',
        newline="",
    )
    text = (bundle.START / "dataregium-containers.cmd").read_text(encoding="utf-8")
    text = text.replace("@VERSION@", "9.9.9").replace("@SHA256@", hashlib.sha256(packed.read_bytes()).hexdigest())
    text = text.replace("127.0.0.1:8000", f"127.0.0.1:{server.server_port}")
    start = tmp_path / "start here.cmd"
    start.write_text(text, newline="\r\n")
    home = tmp_path / "the engine"
    env = {**os.environ, "PATH": f"{tmp_path};{os.environ['PATH']}", "DATAREGIUM_HOME": str(home)}
    env |= {"DATAREGIUM_BUNDLE": packed.as_uri(), "DATAREGIUM_NO_BROWSER": "1", "DATAREGIUM_NO_PAUSE": "1"}

    def run(*arguments: str) -> str:
        done = subprocess.run(
            ["cmd.exe", "/d", "/c", str(start), *arguments],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert done.returncode == 0, done.stdout + done.stderr
        return done.stdout

    try:
        assert "Write the password down" in run()
        assert "Write the password down" not in run()
        assert '--project "My project"' in (tmp_path / "asked.txt").read_text()
        run("stop")
    finally:
        server.shutdown()
    kept = home / "containers"
    assert (kept / ".env").read_text().split() == ["DATAREGIUM_TIER=bim-gis", "COMPOSE_PROJECT_NAME=dataregium-local"]
    assert (kept / "docker" / "compose.yaml").is_file() and not (kept / "bundle.tar.gz").exists()
    asked = (tmp_path / "asked.txt").read_text().splitlines()
    assert asked.count("compose up -d --no-build") == 2 and asked[-1] == "compose stop"
    assert sum(line.startswith("run --rm --network none") for line in asked) == 1
    packed.write_bytes(b"something else")
    (kept / "version").unlink()
    with pytest.raises(AssertionError, match="not the file this start file knows"):
        run()
