# This file was generated with the assistance of an AI coding tool.
# ruff: noqa: S310, S603  -- fixed addresses and commands of our own
"""The local engine on this computer without any container (F294 a): PostgreSQL from built binaries, its data in a
folder of its own, and Dataregium in tier 2 beside it. Run by the workflow ``local-engine.yml``; exits 1 when a step
fails.

    python tests/local_engine.py NEW_FOLDER
"""

from __future__ import annotations

import hashlib
import os
import platform
import re
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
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
SECONDS = 180
MODEL = ROOT / "tests" / "fixtures" / "three_walls_gtin.ifc"


def said(step: str, started: float) -> None:
    print(f"{time.monotonic() - started:6.1f} s  {step}", flush=True)


def postgresql(folder: Path) -> Path:
    """The binaries, whose sum is held to before anything is unpacked."""
    triple, sha256 = ARCHIVES[(platform.system(), platform.machine())]
    name = f"postgresql-{RELEASE}-{triple}"
    archive = folder / f"{name}.tar.gz"
    with urllib.request.urlopen(f"{BINARIES}/{RELEASE}/{name}.tar.gz", timeout=60) as answer, archive.open("wb") as out:
        while chunk := answer.read(1024 * 1024):
            out.write(chunk)
    with archive.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != sha256:
            raise SystemExit(f"{archive.name} is not the archive this script knows")
    with tarfile.open(archive) as packed:
        packed.extractall(folder, filter="data")
    return folder / name / "bin"


def start_database(binaries: Path, data: Path, password: str) -> None:
    secret = data.with_name("password.txt")
    secret.write_text(password, encoding="utf-8")
    try:
        command = [binaries / f"initdb{EXE}", "-D", data, "-U", "opencde", "--auth=scram-sha-256"]
        subprocess.run([*command, f"--pwfile={secret}", "--encoding=UTF8", "--locale=C"], check=True, timeout=SECONDS)
    finally:
        secret.unlink()
    with (data / "postgresql.conf").open("a", encoding="utf-8") as settings:
        settings.write("listen_addresses = '127.0.0.1'\nport = 5442\nunix_socket_directories = ''\n")
    subprocess.run(  # nothing of ours is inherited: on Windows the server would hold a pipe open for ever
        [binaries / f"pg_ctl{EXE}", "-D", data, "-l", data.with_name("postgresql.log"), "-w", "start"],
        check=True,
        timeout=SECONDS,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        [binaries / f"createdb{EXE}", "-h", "127.0.0.1", "-p", "5442", "-U", "opencde", "opencde"],
        check=True,
        timeout=SECONDS,
        env={**os.environ, "PGPASSWORD": password},
    )


def healthy(process: subprocess.Popen[bytes]) -> str:
    deadline = time.monotonic() + SECONDS
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8000/healthz", timeout=5) as answer:
                return answer.read().decode("utf-8")
        except OSError:
            time.sleep(1)
    raise SystemExit("the server did not answer")


def main(folder: Path) -> None:
    started = time.monotonic()
    print(platform.platform(), platform.machine(), platform.python_version(), flush=True)
    binaries = postgresql(folder)
    said("PostgreSQL is here", started)
    opencde = [str(Path(sys.executable).with_name(f"opencde{EXE}"))]
    where = ["--local", "--no-container", "--tier", "bim-gis", "--path", str(folder / ".env")]
    subprocess.run([*opencde, "init", *where], check=True, timeout=SECONDS, cwd=ROOT)
    found = re.search(r"^OPENCDE_STORE_PASSWORD=(.+)$", (folder / ".env").read_text(encoding="utf-8"), re.MULTILINE)
    if found is None:
        raise SystemExit("init wrote no password")
    data = folder / "data"
    server = None
    try:
        start_database(binaries, data, found[1])
        said("the database answers", started)
        env = {**os.environ, "PYTHONPATH": str(ROOT), "OPENCDE_DATA_DIR": str(folder / "files")}
        server = subprocess.Popen([*opencde, "serve"], cwd=folder, env=env)
        print(healthy(server), flush=True)
        said("the server answers", started)
        subprocess.run([*opencde, "doctor"], check=True, timeout=SECONDS, cwd=folder, env=env)
        said("the doctor finds nothing wrong", started)
        check = [sys.executable, "-m", "opencde.ifcgraph.confined", f"--read={MODEL}", f"--write={folder}", "--"]
        check += ["ifc_db.validation", str(MODEL), "--report", "--memory-mb", "2048"]
        report = subprocess.run(check, timeout=SECONDS, cwd=folder, env=env, capture_output=True, check=False)
        if report.returncode not in (0, 1) or b'"issue_count"' not in report.stdout:
            raise SystemExit(f"the check of a model failed: {report.stderr.decode('utf-8', 'replace')[-2000:]}")
        said("a model is checked", started)
    finally:
        if server is not None:
            server.terminate()
            server.wait(timeout=60)
        if data.is_dir():
            subprocess.run([binaries / f"pg_ctl{EXE}", "-D", data, "-m", "fast", "stop"], timeout=SECONDS, check=False)


if __name__ == "__main__":
    # A folder made as any other: on Windows Python gives a temporary one to its owner and the administrators alone,
    # and initdb, which an administrator starts, runs itself again without those rights and could not read itself.
    where = Path(sys.argv[1]).resolve()
    where.mkdir()
    main(where)
