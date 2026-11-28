# This file was generated with the assistance of an AI coding tool.
"""The geodata module's commands (ADR 0033): ``opencde geo drop`` takes the module's schema out of the database."""

from __future__ import annotations

from typing import Annotated

import typer

from opencde import cli

geo_app = typer.Typer(no_args_is_help=True, help="The geodata module (ADR 0033).")


def register(app: typer.Typer) -> None:
    app.add_typer(geo_app, name="geo")


@geo_app.command("drop")
def geo_drop(
    yes: Annotated[bool, typer.Option("--yes", help="Confirm without a prompt.")] = False,
    with_postgis: Annotated[
        bool,
        typer.Option("--with-postgis", help="Drop the PostGIS extension too, before moving to an image without it."),
    ] = False,
) -> None:
    """Remove the geodata module from the database: the schema geo with the layers and their objects, and PostGIS with
    --with-postgis. The files they were read from stay; with the module on again, its next start makes them anew."""
    from opencde.geo import schema

    if not yes and not typer.confirm("This deletes every layer of the geodata module. Continue?"):
        raise typer.Exit(code=1)

    async def work(store, _settings):
        if store.postgres is None:
            raise cli._fail("the geodata module lives in PostgreSQL: set OPENCDE_STORE_URL")
        await schema.drop(store.postgres, postgis=with_postgis)

    cli._run(work)
    print("OK      the schema geo is gone")
