# This file was generated with the assistance of an AI coding tool.
"""What a release's image holds, as JSON on standard output, for manifest.py: its version, its migrations, its
settings with their defaults (the secrets' left out) and the operations of its OpenAPI document. Run with the image's own Python, the release
before's image too, so it relies on nothing newer than what every release has:

    docker run --rm --network none --entrypoint python -v "$PWD/.github/release:/release:ro" IMAGE /release/facts.py
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import os
import tempfile

#: The server's module, called opencde until 0.3.0.
SERVER = "dataregium" if importlib.util.find_spec("dataregium") else "opencde"
os.environ[f"{SERVER.upper()}_ENV_FILE"] = (
    os.devnull
)  # the settings come from this file alone, not from a .env where it runs

from pydantic import SecretStr  # noqa: E402

__version__ = importlib.import_module(SERVER).__version__
migrations = importlib.import_module(f"{SERVER}.postgres.schema").migrations
Settings = importlib.import_module(f"{SERVER}.settings").Settings

# Every module and every optional set of routes on, so that the routes are all there; nothing is connected.
WANTED = {
    "store_url": "postgresql://facts@127.0.0.1:1/facts",
    "modules": ["cde", "geo"],
    "mcp_enabled": True,
    "admin_ui_enabled": True,
    "admin_api_enabled": True,
    "secret_key": SecretStr("f" * 48),
    "environment": "development",
}


def _default(field: object) -> object:
    value = getattr(field, "default", None)
    try:
        json.dumps(value)
    except TypeError:
        return str(value)
    return value


def main() -> None:
    os.chdir(tempfile.mkdtemp())  # the app makes its data folder where it stands
    fields = Settings.model_fields
    settings = Settings(**{name: value for name, value in WANTED.items() if name in fields})
    create_app = importlib.import_module(f"{SERVER}.main").create_app

    app = create_app(settings, startup_wait_seconds=0)
    methods = {"get", "put", "post", "delete", "patch", "options"}
    routes = {
        f"{method.upper()} {path}"
        for path, operations in app.openapi()["paths"].items()
        for method in operations
        if method in methods
    }
    try:
        MIGRATIONS_DIR = importlib.import_module(f"{SERVER}.geo.schema").MIGRATIONS_DIR

        geo = [migration.name for migration in migrations(MIGRATIONS_DIR)]
    except ImportError:
        geo = []
    defaults = {
        f"DATAREGIUM_{name.upper()}": _default(field)
        for name, field in fields.items()
        if field.annotation is not SecretStr and "SecretStr" not in str(field.annotation)
    }
    facts = {
        "version": __version__,
        "postgres": [migration.name for migration in migrations()],
        "geo": geo,
        "settings": sorted(f"DATAREGIUM_{name.upper()}" for name in fields),
        "defaults": defaults,
        "routes": sorted(routes),
    }
    print(json.dumps(facts, sort_keys=True))


if __name__ == "__main__":
    main()
