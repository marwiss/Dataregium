# This file was generated with the assistance of an AI coding tool.
"""The IFC workers under Landlock (F225 a, B-85): what ``dataregium.ifcgraph.confined`` lets a worker open.

A worker reads the files the server gives it as a ``File`` and writes only in its job's temporary folder; a client's
string is never a file it may open, and a checkout the server runs from gives its packages, not its ``.env`` or
``secrets/``. Where the system has Landlock (CI's Linux) a worker is shown to open its own file and nothing else.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from dataregium.confine import landlock_abi
from dataregium.ifcgraph import confined
from dataregium.ifcgraph.confined import MODULE, File, Tree, installation, wrap


def _options(command: list[str]) -> tuple[list[str], list[str], list[str]]:
    split = command.index("--")
    options = command[3:split]
    read = [o.partition("=")[2] for o in options if o.startswith("--read=")]
    write = [o.partition("=")[2] for o in options if o.startswith("--write=")]
    return read, write, command[split + 1 :]


def test_a_worker_reads_its_stored_files_and_writes_only_in_its_jobs_folder(tmp_path: Path) -> None:
    storage = tmp_path / "data"
    stored = storage / "documents" / "model.ifc"
    stored.parent.mkdir(parents=True)
    stored.write_bytes(b"ISO-10303-21;")
    with tempfile.TemporaryDirectory(prefix="ifcgraph-") as job, tempfile.TemporaryDirectory() as scratch:
        records = Path(job) / "records.jsonl"
        command = [sys.executable, "-m", "ifc_db.worker", File(stored), File(records), "--memory-mb", "4096"]
        wrapped = wrap(command, Path(scratch), storage)
        assert wrapped[:3] == [sys.executable, "-m", MODULE]
        read, write, rest = _options(wrapped)
        assert read == [str(stored.resolve())], "the stored file, read, though the test's storage is in the temp"
        assert write == [scratch, str(Path(job).resolve())]
        assert rest == ["ifc_db.worker", str(stored), str(records), "--memory-mb", "4096"], "the module as it was"


def test_a_clients_string_is_never_a_file_the_worker_may_open(tmp_path: Path) -> None:
    """A username or a tool's argument that looks like a path is a string, so it opens nothing (B-85)."""
    with tempfile.TemporaryDirectory() as scratch:
        command = [sys.executable, "-m", "dataregium.ifcgraph.apply", str(tmp_path), f"--proposer={tmp_path}"]
        read, write, _rest = _options(wrap(command, Path(scratch), tmp_path / "data"))
        assert read == [] and write == [scratch]
        with pytest.raises(ValueError, match="must be a file that exists"):
            wrap([sys.executable, "-m", "ifc_db.writer", File(Path.home() / "nowhere.ifc")], Path(scratch), tmp_path)
        (tmp_path / "data").mkdir()
        with pytest.raises(ValueError, match="must be a file"):  # never a whole folder, such as the storage
            wrap([sys.executable, "-m", "ifc_db.ids", File(tmp_path / "data")], Path(scratch), tmp_path / "data")


def test_the_gherkin_rules_read_and_run_from_their_environment(tmp_path: Path) -> None:
    """The rules run behave in an interpreter of their own, which the worker starts shut in as it is."""
    model, env = tmp_path / "data" / "model.ifc", tmp_path / "gherkin"
    model.parent.mkdir()
    model.write_bytes(b"ISO-10303-21;")
    env.mkdir()
    with tempfile.TemporaryDirectory() as scratch:
        command = [sys.executable, "-m", "ifc_db.gherkin", File(model), "--env", Tree(env)]
        wrapped = wrap(command, Path(scratch), tmp_path / "data")
        read, write, rest = _options(wrapped)
        assert read == [str(model.resolve())] and write == [scratch]
        assert f"--run={env.resolve()}" in wrapped and rest == ["ifc_db.gherkin", str(model), "--env", str(env)]
        with pytest.raises(ValueError, match="folder that exists"):
            wrap([*command[:-1], Tree(tmp_path / "nowhere")], Path(scratch), tmp_path / "data")


def test_an_ifcmcp_edit_reads_the_copy_and_writes_in_its_jobs_folder(tmp_path: Path) -> None:
    """The edited file is written in the job's folder and moved in by the server, never beside the other copies."""
    copy = tmp_path / "data" / "copies" / "model.ifc"
    copy.parent.mkdir(parents=True)
    copy.write_bytes(b"ISO-10303-21;")
    with tempfile.TemporaryDirectory(prefix="ifcmcp-") as job, tempfile.TemporaryDirectory() as scratch:
        listed, written = Path(job) / "arguments.json", Path(job) / "written.ifc"
        listed.write_text("{}")
        command = [
            *[sys.executable, "-m", "dataregium.ifcgraph.mcp_worker", File(copy), "ifc_edit", File(listed)],
            *["--write", "--written", File(written)],
        ]
        read, write, _rest = _options(wrap(command, Path(scratch), tmp_path / "data"))
        assert read == [str(copy.resolve())] and write == [scratch, str(Path(job).resolve())]


def test_a_checkout_gives_its_packages_and_not_its_secrets(tmp_path: Path) -> None:
    (tmp_path / "dataregium").mkdir()
    (tmp_path / "dataregium" / "__init__.py").write_text("")
    (tmp_path / "secrets").mkdir()
    (tmp_path / ".env").write_text("DATAREGIUM_SECRET_KEY=x")
    found = installation([str(tmp_path)])
    assert tmp_path.resolve() / "dataregium" in found
    assert tmp_path.resolve() not in found and tmp_path.resolve() / "secrets" not in found


def test_under_landlock_the_worker_opens_its_own_file_and_nothing_else(tmp_path: Path) -> None:
    if not landlock_abi():
        pytest.skip("this system has no Landlock: the workers run unconfined")
    own, other = tmp_path / "own.ifc", tmp_path / "another-projects.ifc"
    own.write_text("own")
    other.write_text("other")
    with tempfile.TemporaryDirectory() as scratch:
        command = wrap([sys.executable, "-m", __name__, File(own), str(other)], Path(scratch), tmp_path)
        ran = subprocess.run(command, capture_output=True, text=True, check=True)  # noqa: S603  # the test's own
    answer = {"own": "own", "other": "refused", "types": "read"}
    assert json.loads(ran.stdout.splitlines()[-1]) == answer, ran.stderr


def _probe(own: str, other: str) -> None:
    """Run as the confined worker: read the file it was given, then try another; and guess a type, which reads
    /etc/mime.types where Ubuntu has it (xmlschema does so for every IDS)."""
    import mimetypes

    try:
        opened = Path(other).read_text()
    except PermissionError:
        opened = "refused"
    print(
        json.dumps({"own": Path(own).read_text(), "other": opened, "types": mimetypes.guess_type("ids.xml") and "read"})
    )  # the answer to the test


if __name__ == "__main__":
    _probe(sys.argv[1], sys.argv[2])


def test_macos_which_refuses_the_memory_limit_runs_the_worker_without_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """The module's own call for the limit is stopped too: it takes the function from IFC-DB's worker."""
    worker = pytest.importorskip("ifc_db.worker", reason="the ifc-db extra is not installed")
    limited: list[int] = []
    ran: list[str] = []

    def module(name: str, **_: object) -> None:
        worker.limit_memory(2048)
        ran.append(name)

    monkeypatch.setattr(worker, "limit_memory", limited.append)
    monkeypatch.setattr(confined.runpy, "run_module", module)
    monkeypatch.setattr("dataregium.confine.confine", lambda **_: None)
    monkeypatch.setattr("dataregium.ifcgraph.characters.prepare", lambda _: None)
    monkeypatch.setattr(sys, "argv", [])
    monkeypatch.setattr(sys, "platform", "linux")
    confined.main(["--memory-mb=512", "--", "a.module"])
    assert limited == [512, 2048] and ran == ["a.module"]
    monkeypatch.setattr(sys, "platform", "darwin")
    confined.main(["--memory-mb=512", "--", "a.module"])
    assert limited == [512, 2048] and ran == ["a.module"] * 2
