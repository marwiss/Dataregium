# This file was generated with the assistance of an AI coding tool.
"""Backups encrypted with age (F272 a, ADR 0040): a folder goes in whole and comes out the same with the private key
alone, a wrong key or a file that is no backup is refused, and nothing in an archive lands outside the working
folder. The setting takes age public keys only. The round trips need ``age`` and ``age-keygen`` on the path."""

from __future__ import annotations

import io
import shutil
import subprocess  # nosec B404  # age and age-keygen, fixed arguments
import tarfile
from pathlib import Path
from types import SimpleNamespace
from typing import IO

import pytest

from dataregium import backup_age
from dataregium.backup import BackupError
from dataregium.settings import Settings

NEEDS_AGE = pytest.mark.skipif(
    shutil.which("age") is None or shutil.which("age-keygen") is None, reason="age is not installed here"
)
KEY = "age1" + "q" * 58


def _settings(recipients: str) -> Settings:
    return Settings(_env_file=None, environment="test", tier="experimental", backup_age_recipients=recipients)  # type: ignore[call-arg]


def test_the_setting_takes_age_public_keys_alone() -> None:
    assert _settings("").backup_recipients == []
    assert _settings(f" {KEY},\n{KEY} ").backup_recipients == [KEY, KEY]
    for wrong in ("age1short", "ssh-ed25519 AAAA", "AGE-SECRET-KEY-1" + "Q" * 58, KEY + "x"):
        with pytest.raises(ValueError, match="no age public key"):
            _settings(wrong)


def _key(folder: Path, name: str) -> tuple[Path, str]:
    identity = folder / name
    subprocess.run(["age-keygen", "-o", str(identity)], check=True, capture_output=True)  # noqa: S603, S607
    public = subprocess.run(  # noqa: S603
        ["age-keygen", "-y", str(identity)],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return identity, public


def _backup(root: Path) -> Path:
    folder = root / ".dataregium-backup-20261207T120000Z"
    (folder / "storage").mkdir(parents=True)
    (folder / "manifest.json").write_text('{"format": 1}', encoding="utf-8")
    (folder / "storage" / "model.ifc").write_bytes(b"ISO-10303-21;\n" * 1000)
    return folder


@NEEDS_AGE
def test_a_backup_comes_back_whole_with_the_private_key_alone(tmp_path: Path) -> None:
    identity, public = _key(tmp_path, "key.txt")
    other, other_public = _key(tmp_path, "other.txt")
    folder = _backup(tmp_path)
    sealed = tmp_path / ("dataregium-backup-20261207T120000Z" + backup_age.SUFFIX)
    backup_age.seal(folder, sealed, [public, other_public])
    assert sealed.read_bytes().startswith(b"age-encryption.org/v1")
    assert b"ISO-10303-21" not in sealed.read_bytes()
    assert not sealed.with_name(sealed.name + ".partial").exists()

    for key in (identity, other):
        into = tmp_path / f"into-{key.stem}"
        into.mkdir()
        opened = backup_age.unseal(sealed, key, into)
        assert opened.name == "dataregium-backup-20261207T120000Z", "named without the hidden dot"
        assert (opened / "storage" / "model.ifc").read_bytes() == (folder / "storage" / "model.ifc").read_bytes()

    stranger, _ = _key(tmp_path, "stranger.txt")
    into = tmp_path / "into-stranger"
    into.mkdir()
    with pytest.raises(BackupError, match="could not"):
        backup_age.unseal(sealed, stranger, into)


@NEEDS_AGE
def test_a_bad_recipient_leaves_no_file(tmp_path: Path) -> None:
    sealed = tmp_path / ("dataregium-backup-x" + backup_age.SUFFIX)
    with pytest.raises(BackupError, match="age could not encrypt"):
        backup_age.seal(_backup(tmp_path), sealed, [KEY])  # not a point on the curve
    assert list(tmp_path.glob("dataregium-backup-x*")) == []


def test_age_that_stops_as_the_last_bytes_are_written_is_told_as_any_other_way(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Gone(io.BytesIO):
        def close(self) -> None:
            super().close()
            raise BrokenPipeError(32, "Broken pipe")

    def stopped(*_: object, stderr: IO[bytes], **__: object) -> SimpleNamespace:
        stderr.write(b"age: error: malformed recipient\n")
        return SimpleNamespace(stdin=Gone(), wait=lambda: 1)

    monkeypatch.setattr(backup_age.shutil, "which", lambda _: "age")
    monkeypatch.setattr(backup_age.subprocess, "Popen", stopped)
    with pytest.raises(BackupError, match=r"age could not encrypt the backup: .*malformed recipient"):
        backup_age.seal(_backup(tmp_path), tmp_path / ("x" + backup_age.SUFFIX), [KEY])


def _sealed_archive(tmp_path: Path, public: str, members: list[tuple[str, bytes]]) -> Path:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    sealed = tmp_path / "crafted.tar.age"
    subprocess.run(  # noqa: S603
        ["age", "--encrypt", "--recipient", public, "--output", str(sealed)],  # noqa: S607
        input=buffer.getvalue(),
        check=True,
    )
    return sealed


@NEEDS_AGE
def test_nothing_lands_outside_the_working_folder(tmp_path: Path) -> None:
    identity, public = _key(tmp_path, "key.txt")
    into = tmp_path / "into"
    into.mkdir()
    escaping = _sealed_archive(tmp_path, public, [("../outside.txt", b"x")])
    with pytest.raises(BackupError):
        backup_age.unseal(escaping, identity, into)
    assert not (tmp_path / "outside.txt").exists()

    into = tmp_path / "into-2"
    into.mkdir()
    loose = _sealed_archive(tmp_path, public, [("notes.txt", b"not a backup")])
    with pytest.raises(BackupError, match="no backup folder"):
        backup_age.unseal(loose, identity, into)


def test_restore_asks_for_the_private_key_of_an_encrypted_backup(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from dataregium.cli import app

    sealed = tmp_path / ("dataregium-backup-x" + backup_age.SUFFIX)
    sealed.write_bytes(b"age-encryption.org/v1\n")
    refused = CliRunner().invoke(app, ["restore", str(sealed)])
    assert refused.exit_code == 1 and "--identity" in refused.output
