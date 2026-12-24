# This file was generated with the assistance of an AI coding tool.
# ruff: noqa: S603  -- fixed addresses and commands of our own
"""The release's start file on this computer (F294 a): it fetches everything into a new folder and starts the engine;
then its doctor, the check of a model, a stop, and a second start on the same data. Run by the workflow
``local-engine.yml`` with any Python from 3.11; exits 1 when a step fails.

    python tests/local_engine.py NEW_FOLDER START_FILE
"""

from __future__ import annotations

import os
import platform
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

WINDOWS = os.name == "nt"
SECONDS = 600
MODEL = Path(__file__).resolve().parent / "fixtures" / "three_walls_gtin.ifc"


def said(step: str, started: float) -> None:
    print(f"{time.monotonic() - started:6.1f} s  {step}", flush=True)


def answers() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/healthz", timeout=5) as answer:
            return answer.status == 200
    except OSError:
        return False


def start(file: Path, folder: Path) -> subprocess.Popen[bytes]:
    shell = ["cmd.exe", "/d", "/c"] if WINDOWS else ["sh"]
    engine = subprocess.Popen(
        [*shell, str(file), "--no-browser"],
        env={**os.environ, "DATAREGIUM_HOME": str(folder), "DATAREGIUM_NO_PAUSE": "1"},
        stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
    )
    deadline = time.monotonic() + SECONDS
    while time.monotonic() < deadline and engine.poll() is None:
        if (folder / "administrator-made").exists() and answers():
            return engine
        time.sleep(1)
    raise SystemExit("the engine did not answer")


def stop(engine: subprocess.Popen[bytes], folder: Path) -> None:
    """As a person's Ctrl+C. The engine stops its database last; Windows' shell may ask on after it, so it is the
    database that is waited for."""
    engine.send_signal(getattr(signal, "CTRL_BREAK_EVENT", signal.SIGINT))
    deadline = time.monotonic() + 120
    while (folder / "database" / "postmaster.pid").exists():
        if time.monotonic() > deadline:
            raise SystemExit("the database was left running")
        time.sleep(0.5)
    if answers():
        raise SystemExit("the server was left running")
    if WINDOWS:
        time.sleep(2)
        engine.kill()
    elif engine.wait(timeout=60):
        raise SystemExit(f"the engine ended with {engine.returncode}")


def main(folder: Path, file: Path) -> None:
    started = time.monotonic()
    print(platform.platform(), platform.machine(), flush=True)
    engine = start(file, folder)
    try:
        said("the engine answers", started)
        venv = next(folder.glob("app-*")) / "venv"
        python = str(venv / "Scripts" / "python.exe" if WINDOWS else venv / "bin" / "python")
        env = {**os.environ, "OPENCDE_ENV_FILE": str(folder / ".env"), "OPENCDE_DATA_DIR": str(folder / "files")}
        opencde = [str(Path(python).with_name("opencde.exe" if WINDOWS else "opencde"))]
        subprocess.run([*opencde, "doctor"], check=True, timeout=SECONDS, cwd=folder, env=env)
        said("the doctor finds nothing wrong", started)
        check = [python, "-m", "opencde.ifcgraph.confined", f"--read={MODEL}", f"--write={folder}", "--"]
        check += ["ifc_db.validation", str(MODEL), "--report", "--memory-mb", "2048"]
        report = subprocess.run(check, timeout=SECONDS, cwd=folder, env=env, capture_output=True, check=False)
        if report.returncode not in (0, 1) or b'"issue_count"' not in report.stdout:
            raise SystemExit(f"the check of a model failed: {report.stderr.decode('utf-8', 'replace')[-2000:]}")
        said("a model is checked", started)
        stop(engine, folder)
        said("the engine has stopped", started)
        engine = start(file, folder)
        users = subprocess.run(
            [*opencde, "user", "list"], timeout=SECONDS, cwd=folder, env=env, capture_output=True, check=True
        )
        if b"admin" not in users.stdout:
            raise SystemExit("the administrator of the first start is gone")
        said("the engine answers again, with its data", started)
        stop(engine, folder)
        held = sum(path.stat().st_size for path in folder.rglob("*") if path.is_file() and not path.is_symlink())
        said(f"stopped again; the folder holds {held / 1e6:.0f} MB", started)
    finally:
        if engine.poll() is None:
            engine.kill()


if __name__ == "__main__":
    # A folder made as any other: on Windows Python gives a temporary one to its owner and the administrators alone,
    # and initdb, which an administrator starts, runs itself again without those rights and could not read itself.
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
