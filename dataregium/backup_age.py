# This file was generated with the assistance of an AI coding tool.
"""Backups encrypted with age (F272 a, ADR 0040).

``dataregium backup`` writes its folder as before and, when the server names age recipients
(``DATAREGIUM_BACKUP_AGE_RECIPIENTS``), streams it as a tar archive through ``age`` into one file,
``dataregium-backup-<time>.tar.age``, and removes the folder. The recipients are public keys: the server can write a
backup but never read one, so a copy of the backup volume, or of a stolen server, gives nothing away. ``dataregium
restore`` takes such a file with ``--identity``, the private key kept away from the server, and unpacks it into a
working folder that it removes after the restore. The archive is unpacked with tarfile's ``data`` filter: nothing
outside the working folder, no links out of it, no devices.
"""

from __future__ import annotations

import contextlib
import shutil
import subprocess  # nosec B404  # age, by its full path, with fixed arguments
import tarfile
import tempfile
from pathlib import Path
from typing import IO

from dataregium.backup import BackupError

SUFFIX = ".tar.age"
MAX_ERROR = 300


def _age() -> str:
    path = shutil.which("age")
    if path is None:
        raise BackupError("age is not installed; it encrypts the backups (ADR 0040)")
    return path


def _error(stream: IO[bytes]) -> str:
    stream.seek(0)
    return stream.read(MAX_ERROR).decode("utf-8", "replace").strip()


def seal(folder: Path, target: Path, to: list[str]) -> None:
    """Write ``folder`` as a tar archive encrypted to every recipient in ``to`` into ``target``, named in it as
    ``target`` without its suffix: first under a
    ``.partial`` name, renamed when age has finished, so that a file with the final name is always whole."""
    if not to:
        raise BackupError("no recipients to encrypt the backup to")
    partial = target.with_name(target.name + ".partial")
    command = [_age(), "--encrypt"]
    for recipient in to:
        command += ["--recipient", recipient]
    command += ["--output", str(partial)]
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=errors)  # noqa: S603  # nosec B603
        assert process.stdin is not None  # noqa: S101  # nosec B101  # stdin=PIPE
        try:
            with tarfile.open(fileobj=process.stdin, mode="w|") as archive:
                archive.add(folder, arcname=target.name.removesuffix(SUFFIX))
        except BrokenPipeError:
            pass  # age stopped: its exit code and message say why
        finally:
            with contextlib.suppress(BrokenPipeError):  # which the last bytes may meet first here
                process.stdin.close()
        code = process.wait()
        if code != 0:
            partial.unlink(missing_ok=True)
            raise BackupError(f"age could not encrypt the backup: {_error(errors)}")
    partial.replace(target)


def unseal(source: Path, identity: Path, into: Path) -> Path:
    """Decrypt ``source`` with the private key in ``identity`` and unpack it into ``into``; the backup folder it
    held. BackupError when the key does not open it or it holds anything but one backup folder."""
    command = [_age(), "--decrypt", "--identity", str(identity), str(source)]
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors)  # noqa: S603  # nosec B603
        assert process.stdout is not None  # noqa: S101  # nosec B101  # stdout=PIPE
        try:
            with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
                archive.extractall(into, filter="data")
        except tarfile.TarError as exc:
            process.kill()
            process.wait()
            raise BackupError(f"the backup could not be opened: {_error(errors) or exc}") from None
        finally:
            process.stdout.close()
        if process.wait() != 0:
            raise BackupError(f"age could not decrypt the backup: {_error(errors)}")
    folders = [path for path in into.iterdir()]
    if len(folders) != 1 or not folders[0].is_dir() or "-backup-" not in folders[0].name:
        raise BackupError("the file holds no backup folder of dataregium")
    return folders[0]
