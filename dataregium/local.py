# This file was generated with the assistance of an AI coding tool.
# ruff: noqa: S310, S603  -- fixed addresses and commands of our own
"""The local engine without any container (F294 a, ADR 0042): PostgreSQL from built binaries, its data in the user's own
folder, and Dataregium in tier 2 beside it. ``dataregium local`` runs it, and the start files run that."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import locale
import os
import platform
import re
import shutil
import signal
import socket
import subprocess  # nosec B404  # PostgreSQL's programs and our own, with fixed arguments
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
import webbrowser
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any

RELEASE = "17.12.0"
BINARIES = "https://github.com/theseus-rs/postgresql-binaries/releases/download"
#: The archive of each system and its SHA-256, as the release's page gave them on 2026-12-24.
ARCHIVES = {
    ("Linux", "x86_64"): (
        "x86_64-unknown-linux-gnu",
        "af316b6e42266ec0a153bdc9194e0b1b5f12c9ce4f0b13d9a96dfca77d9aaecc",
    ),
    ("Linux", "aarch64"): (
        "aarch64-unknown-linux-gnu",
        "9b3ca376cbdecb297711f9b09bfe834ae0f7c231042de58b7cb4bb2c0a526301",
    ),
    ("Windows", "AMD64"): (
        "x86_64-pc-windows-msvc",
        "11c843939c303aceb70ad79d4c3c27da4b7dec2ffb2d5022ec8edd501517b21b",
    ),
    ("Windows", "ARM64"): (
        "aarch64-pc-windows-msvc",
        "65de60f8b27d64266483f1f34d49ea69d207984f7485210f110a3f75abdbfda1",
    ),
    ("Darwin", "arm64"): (
        "aarch64-apple-darwin",
        "2f752033b208f9a6a12ef64a9ee23bf19149cff160841980db1e221bf7d24809",
    ),
    ("Darwin", "x86_64"): (
        "x86_64-apple-darwin",
        "34ba0eca0f15776b4ab9a07b2decc6fb0b1910a57870ad7d7dacb7399b43c9bd",
    ),
}
EXE = ".exe" if os.name == "nt" else ""
ADDRESS = "http://127.0.0.1:8000"
PORT = 8000
#: The first project, so that the app has somewhere to save; its name in Swedish or not.
FIRST_PROJECT = {True: "Mitt projekt", False: "My project"}
STORE_PORT = 5442
SECONDS = 180


class LocalError(Exception):
    """What stops the local engine, in words for the person who started it."""


def user_folder() -> Path:
    """Where the engine lives unless a folder is given: the system's own place for a program's data."""
    home = Path.home()
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local") / "Dataregium"
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Dataregium"
    return Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "dataregium"


def postgresql(folder: Path) -> Path:
    """The folder with PostgreSQL's programs, fetched the first time. The archive's sum is held to before anything is
    unpacked, and the folder gets its name when it is whole."""
    known = ARCHIVES.get((platform.system(), platform.machine()))
    if known is None:
        raise LocalError(f"there is no PostgreSQL for {platform.system()} on {platform.machine()} here")
    triple, sha256 = known
    name = f"postgresql-{RELEASE}-{triple}"
    if (folder / name).is_dir():
        return folder / name / "bin"
    part = folder / "postgresql.part"
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir()
    archive = part / f"{name}.tar.gz"
    with (
        urllib.request.urlopen(f"{BINARIES}/{RELEASE}/{archive.name}", timeout=60) as answer,  # nosec B310
        archive.open("wb") as out,
    ):
        shutil.copyfileobj(answer, out, 1024 * 1024)
    with archive.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != sha256:
            raise LocalError(f"{archive.name} is not the archive this release knows; nothing of it was unpacked")
    with tarfile.open(archive) as packed:
        packed.extractall(part, filter="data")
    (part / name).rename(folder / name)
    shutil.rmtree(part, ignore_errors=True)
    return folder / name / "bin"


def new_database(binaries: Path, data: Path, password: str, port: int) -> None:
    """An empty cluster that answers on the loopback alone, with a password. It gets its name when it is whole, so that
    an interrupted start begins again."""
    part = data.with_name("database.part")
    shutil.rmtree(part, ignore_errors=True)
    secret = data.with_name("password.part")
    secret.unlink(missing_ok=True)
    with os.fdopen(os.open(secret, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        file.write(password)
    try:
        command = [binaries / f"initdb{EXE}", "-D", part, "-U", "dataregium", "--auth=scram-sha-256"]
        command += [f"--pwfile={secret}", "--encoding=UTF8", "--locale=C"]
        done = subprocess.run(command, capture_output=True, timeout=SECONDS, check=False)  # nosec B603
    finally:
        secret.unlink()
    if done.returncode:
        raise LocalError(f"PostgreSQL could not make its database: {done.stderr.decode('utf-8', 'replace')[-1000:]}")
    with (part / "postgresql.conf").open("a", encoding="utf-8") as settings:
        settings.write(f"listen_addresses = '127.0.0.1'\nport = {port}\nunix_socket_directories = ''\n")
    part.rename(data)


def _pg_ctl(binaries: Path, data: Path, *command: str) -> int:
    """PostgreSQL's own way to start and stop. It inherits nothing of ours, as on Windows the server would hold a pipe
    open for ever, and is in a group of its own there, so that Ctrl+C stops the engine before its database."""
    group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    return subprocess.run(  # nosec B603
        [binaries / f"pg_ctl{EXE}", "-D", data, *command],
        timeout=SECONDS,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=group,
        check=False,
    ).returncode


def start_database(binaries: Path, data: Path) -> None:
    if _pg_ctl(binaries, data, "status") == 0:  # left from a start whose window was closed
        return
    log = data.with_name("postgresql.log")
    if _pg_ctl(binaries, data, "-l", str(log), "-w", "start"):
        raise LocalError(f"PostgreSQL did not start; {log} says why")


async def _own_database(port: int, password: str) -> None:
    import asyncpg

    server = await asyncpg.connect(
        host="127.0.0.1", port=port, user="dataregium", password=password, database="postgres"
    )
    try:
        if not await server.fetchval("SELECT 1 FROM pg_database WHERE datname = 'dataregium'"):
            await server.execute("CREATE DATABASE dataregium")
    finally:
        await server.close()


def _taken(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(2)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _free_port() -> int:
    """PostgreSQL's port: the local engine's usual one, or any that is free when another program has it."""
    if not _taken(STORE_PORT):
        return STORE_PORT
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def answers() -> str | None:
    """The version of the Dataregium that answers on the engine's address, or None."""
    try:
        with urllib.request.urlopen(f"{ADDRESS}/healthz", timeout=5) as answer:  # nosec B310
            found = json.loads(answer.read(4096))
    except (OSError, ValueError):
        return None
    return (
        str(found["version"])
        if isinstance(found, dict) and found.get("status") == "ok" and "version" in found
        else None
    )


def _wait_for(server: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + SECONDS
    while time.monotonic() < deadline and server.poll() is None:
        if answers():
            return
        time.sleep(0.5)
    raise LocalError("the server did not start; what it wrote above says why")


@contextlib.contextmanager
def _stopped_in_order() -> Generator[None]:
    """A closed terminal and a polite stop end the engine as Ctrl+C does, so that the database is stopped too."""

    def stop(*_: Any) -> None:
        raise KeyboardInterrupt

    names = [name for name in ("SIGTERM", "SIGHUP", "SIGBREAK") if hasattr(signal, name)]
    before = {name: signal.signal(getattr(signal, name), stop) for name in names}
    try:
        yield
    finally:
        for name, handler in before.items():
            signal.signal(getattr(signal, name), handler)


def in_swedish() -> bool:
    """Whether the person's own language is Swedish, as the system names it (``sv_SE``, ``Swedish_Sweden``)."""
    try:
        locale.setlocale(locale.LC_CTYPE, "")
        name = locale.getlocale()[0] or ""
    except (locale.Error, ValueError):
        name = ""
    return name.lower().startswith(("sv", "swedish"))


def welcome(password: str, swedish: bool) -> str:
    """What the first start says last, on its own between two rules, so that it is seen among the server's log."""
    project = FIRST_PROJECT[swedish]
    lines = (
        [
            "Dataregium är igång på den här datorn.",
            f"  Adress:     {ADDRESS}",
            "  Användare:  admin",
            f"  Lösenord:   {password}",
            f"Skriv upp lösenordet nu: det visas bara den här gången. Projektet {project} finns redan att börja i.",
        ]
        if swedish
        else [
            "Dataregium is running on this computer.",
            f"  Address:   {ADDRESS}",
            "  User:      admin",
            f"  Password:  {password}",
            f"Write the password down now: it is shown this once. The project {project} is there to start in.",
        ]
    )
    rule = "=" * max(len(line) for line in lines)
    return "\n".join(["", rule, *lines, rule, ""])


#: The page that signs the browser in: its name in the person's folder, and how long it lies there.
PAGE_PREFIX = "dataregium-signin-"
PAGE_SECONDS = 60
#: A form on a file of the person's own that posts the secret, so that it stands in no address, no history and no list
#: of the computer's programs. Without JavaScript the button does it.
PAGE = """<!doctype html>
<html lang="{lang}"><meta charset="utf-8"><meta name="referrer" content="no-referrer"><title>Dataregium</title>
<form method="post" action="{address}/signin/link"><input type="hidden" name="token" value="{token}">
<p><button>{button}</button></p></form><script>document.forms[0].submit()</script></html>
"""


def sign_in_page(token: str, swedish: bool, folder: Path) -> Path:
    """The page, readable by its owner alone. It lies in the person's folder itself, since a browser in a snap reads
    no hidden folder and no temporary one."""
    if re.fullmatch(r"[A-Za-z0-9_-]{20,128}", token) is None:
        raise LocalError("the server gave no way in")
    handle, name = tempfile.mkstemp(prefix=PAGE_PREFIX, suffix=".html", dir=folder)  # 0600
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        text = PAGE.format(
            lang="sv" if swedish else "en",
            address=ADDRESS,
            token=token,
            button="Öppna Dataregium" if swedish else "Open Dataregium",
        )
        file.write(text)
    return Path(name)


def _open_browser(dataregium: list[str], ours: dict[str, str], folder: Path) -> threading.Timer | None:
    """Open the engine as ``DATAREGIUM_LOCAL_SIGN_IN`` says (F310 b): signed in with a page that is removed after a
    minute, or at the pages that sign in themselves. Whatever stops the way in leaves the password's page."""
    home = Path.home()
    for left in home.glob(f"{PAGE_PREFIX}*.html"):  # of a start that was cut off
        with contextlib.suppress(OSError):
            left.unlink()
    made = subprocess.run(  # nosec B603
        [*dataregium, "user", "sign-in-link"], cwd=folder, env=ours, check=False, capture_output=True, text=True
    )
    if made.returncode == 0:
        try:
            page = sign_in_page(made.stdout.strip().rpartition("\n")[2].strip(), in_swedish(), home)
        except (LocalError, OSError):
            page = None
        if page is not None:
            remover = threading.Timer(PAGE_SECONDS, page.unlink, kwargs={"missing_ok": True})
            remover.start()
            webbrowser.open(page.as_uri())
            return remover
    webbrowser.open(f"{ADDRESS}/signin")
    return None


def _value(env: Path, pattern: str) -> str:
    found = re.search(pattern, env.read_text(encoding="utf-8"), re.MULTILINE)
    if found is None:
        raise LocalError(
            f"{env} lacks a line the local engine needs; it was written by the first start, or by a release before 0.3.0"
        )
    return found[1]


def run(folder: Path, *, write_env: Callable[[Path, int], None], say: Callable[[str], None], browser: bool) -> None:
    """Start the engine in ``folder`` and stay until it is stopped. The first start fetches PostgreSQL, makes the
    database, the settings and an administrator, whose password is said once."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        raise LocalError("do not start this as root: PostgreSQL refuses it, and the engine needs no such rights")
    env = folder / ".env"
    dataregium = [str(Path(sys.executable).with_name(f"dataregium{EXE}"))]
    ours = {**os.environ, "DATAREGIUM_ENV_FILE": str(env), "DATAREGIUM_DATA_DIR": str(folder / "files")}
    if _taken(PORT):
        if (version := answers()) is None:
            raise LocalError(f"another program already uses port {PORT}; stop it and start again")
        say(f"Dataregium {version} already runs on {ADDRESS}")
        if browser and env.exists():
            _open_browser(dataregium, ours, folder)  # the page's timer keeps this process until the page is gone
        elif browser:
            webbrowser.open(ADDRESS)
        return
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not env.exists():
        write_env(env, _free_port())
    port = int(_value(env, r"^DATAREGIUM_STORE_URL=postgresql://dataregium@127\.0\.0\.1:(\d+)/dataregium\s*$"))
    password = _value(env, r"^DATAREGIUM_STORE_PASSWORD=(\S+)\s*$")
    if not (
        folder / f"postgresql-{RELEASE}-{ARCHIVES.get((platform.system(), platform.machine()), ('',))[0]}"
    ).is_dir():
        say("Fetching PostgreSQL, the first time only ...")
    binaries = postgresql(folder)
    data = folder / "database"
    server = None
    opened = None
    with _stopped_in_order():
        try:
            if not data.is_dir():
                new_database(binaries, data, password, port)
            start_database(binaries, data)
            asyncio.run(_own_database(port, password))
            server = subprocess.Popen([*dataregium, "serve"], cwd=folder, env=ours)  # nosec B603
            _wait_for(server)
            welcomed = folder / "administrator-made"
            if not welcomed.exists():
                swedish = in_swedish()
                made = subprocess.run(  # nosec B603
                    [*dataregium, "user", "create", "admin", "--admin", "--project", FIRST_PROJECT[swedish]],
                    cwd=folder,
                    env=ours,
                    check=False,
                    stdout=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                )
                secret = re.search(r"^\s+password (\S+)", made.stdout, re.MULTILINE)
                if made.returncode == 0 and secret is not None:
                    say(welcome(secret[1], swedish))
                    welcomed.touch()
                else:  # tried again at the next start; what it wrote above says why
                    say(
                        "No administrator was made. If there is one already, `dataregium user set-password admin` gives a new password."
                    )
            say(f"Dataregium runs on {ADDRESS} for this computer alone. Close it with Ctrl+C.")
            if browser:
                opened = _open_browser(dataregium, ours, folder)
            server.wait()
        except KeyboardInterrupt:
            say("Stopping ...")
        finally:
            if opened is not None and opened.is_alive():
                opened.cancel()
                opened.function(**opened.kwargs)
            if server is not None and server.poll() is None:
                server.terminate()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    server.wait(timeout=60)
            if data.is_dir():
                _pg_ctl(binaries, data, "-m", "fast", "-w", "stop")
