# This file was generated with the assistance of an AI coding tool.
# ruff: noqa: S603, S607  -- fixed commands of our own
"""What a release carries for a computer without containers and without git (ADR 0042): the bundle
``dataregium-local-VERSION.tar.gz`` with the locked requirements, every one held to its SHA-256, and wheels of the
server and of the packages that have none on PyPI; and the start files with the bundle's own sum written in.

    python .github/release/local.py --out FOLDER
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
START = Path(__file__).resolve().parent / "start"
EXPORT = ["uv", "export", "--frozen", "--no-dev", "--extra", "postgres", "--extra", "ifc-db", "--no-emit-project"]


def without_wheels(lock: str) -> set[str]:
    """The packages PyPI has as source alone; the person's computer builds nothing."""
    return {p["name"] for p in tomllib.loads(lock)["package"] if "registry" in p["source"] and not p.get("wheels")}


def split(export: str, built: set[str]) -> tuple[list[str], list[str]]:
    """The export's requirements: those fetched as they are, with their hashes, and those whose wheels we make."""
    fetched, made = [], []
    text = re.sub(r"^\s*#.*\n", "", export, flags=re.MULTILINE).replace("\\\n", " ")
    for line in filter(None, (" ".join(line.split()) for line in text.splitlines())):
        name = re.split(r"[ =@;\[]", line, maxsplit=1)[0]
        if name in built or "git+" in line:
            made.append(line)
        elif "--hash=" in line:
            fetched.append(line)
        else:
            raise SystemExit(f"{name} has no hash in uv.lock")
    return fetched, made


def pinned(wheel: Path) -> str:
    """The requirement that takes this very wheel and no other."""
    name, version = wheel.name.split("-")[:2]
    return f"{name.replace('_', '-').lower()}=={version} --hash=sha256:{hashlib.sha256(wheel.read_bytes()).hexdigest()}"


def main(out: Path) -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        wheels = work / "wheels"
        wheels.mkdir()
        export = subprocess.run(EXPORT, cwd=ROOT, capture_output=True, text=True, check=True).stdout
        fetched, made = split(export, without_wheels((ROOT / "uv.lock").read_text(encoding="utf-8")))
        subprocess.run(["uv", "build", "-q", "--wheel", "--out-dir", wheels, ROOT], check=True)
        (wheels / ".gitignore").unlink(missing_ok=True)
        for line in made:
            # A git address is held to its commit; a source from PyPI to the hashes the line carries.
            (work / "one.txt").write_text(line + "\n", encoding="utf-8")
            subprocess.run(
                [sys.executable, "-m", "pip", "wheel", "-q", "--no-deps", "-w", wheels, "-r", work / "one.txt"],
                check=True,
            )
        ours = sorted(wheels.iterdir())
        if foreign := [wheel.name for wheel in ours if not wheel.name.endswith("-none-any.whl")]:
            raise SystemExit(f"built for this system alone: {', '.join(foreign)}")
        requirements = "\n".join([*fetched, *map(pinned, ours)]) + "\n"
        (work / "requirements.txt").write_text(requirements, encoding="utf-8", newline="\n")
        bundle = out / f"dataregium-local-{version}.tar.gz"
        with gzip.open(bundle, "wb") as raw, tarfile.open(fileobj=raw, mode="w") as packed:
            packed.add(work / "requirements.txt", "requirements.txt")
            packed.add(wheels, "wheels")
            packed.add(ROOT / "LICENSE", "LICENSE")
            # For the start files that use Docker or Podman instead.
            for name in ("compose.yaml", "compose.local.yaml"):
                packed.add(ROOT / "docker" / name, f"docker/{name}")
    values = {"@VERSION@": version, "@SHA256@": hashlib.sha256(bundle.read_bytes()).hexdigest()}
    for template in sorted(START.iterdir()):
        text = template.read_text(encoding="utf-8")
        for name, value in values.items():
            text = text.replace(name, value)
        # Windows finds the labels of a command file with its own line ends alone.
        newline = "\r\n" if template.suffix == ".cmd" else "\n"
        (out / template.name).write_text(text, encoding="utf-8", newline=newline)
        shutil.copymode(template, out / template.name)
    print(f"{bundle.name}: {len(fetched)} fetched, {len(ours)} carried, {bundle.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    main(parser.parse_args().out.resolve())
