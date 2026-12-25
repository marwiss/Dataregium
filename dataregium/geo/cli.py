# This file was generated with the assistance of an AI coding tool.
"""The geodata module's commands (ADR 0033): ``dataregium geo drop`` takes the module's schema out of the database."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from dataregium import cli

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
    from dataregium.geo import schema

    if not yes and not typer.confirm("This deletes every layer of the geodata module. Continue?"):
        raise typer.Exit(code=1)

    async def work(store, _settings):
        if store.postgres is None:
            raise cli._fail("the geodata module lives in PostgreSQL: set DATAREGIUM_STORE_URL")
        await schema.drop(store.postgres, postgis=with_postgis)

    cli._run(work)
    print("OK      the schema geo is gone")


@geo_app.command("catalogue")
def geo_catalogue(
    accept_terms: Annotated[
        bool,
        typer.Option("--accept-terms", help="Accept Boverket's terms for its open data on plan provisions."),
    ] = False,
    file: Annotated[
        Path | None,
        typer.Option(
            "--file", help="Read the release from a file fetched from Boverket's API, instead of fetching it."
        ),
    ] = None,
) -> None:
    """Fetch Boverket's catalogue of plan provisions from Boverket's API and keep it in this installation, for
    DP-Krav-0017 of the detailed plans (F255 a). The installation uses the catalogue under Boverket's terms, as their
    licensee; run it again for a newer release."""
    from dataregium.geo import catalogue

    if not accept_terms:
        raise cli._fail(f"read Boverket's terms ({catalogue.TERMS}) and give --accept-terms to accept them")
    if file is not None:
        data = file.read_bytes()
    else:
        import httpx

        try:
            with httpx.stream("GET", catalogue.URL, timeout=120, follow_redirects=False) as answer:
                answer.raise_for_status()
                chunks: list[bytes] = []
                size = 0
                for chunk in answer.iter_bytes():
                    chunks.append(chunk)
                    size += len(chunk)
                    if size > catalogue.MAX_BYTES:
                        raise cli._fail(f"the catalogue is larger than {catalogue.MAX_BYTES} bytes")
                data = b"".join(chunks)
        except httpx.HTTPError as exc:
            raise cli._fail(f"Boverket's API did not answer: {type(exc).__name__}") from None
    try:
        found = catalogue.parse(data)
    except catalogue.CatalogueError as exc:
        raise cli._fail(str(exc)) from None

    async def work(store, _settings):
        if store.postgres is None:
            raise cli._fail("the geodata module lives in PostgreSQL: set DATAREGIUM_STORE_URL")
        await catalogue.store(store.postgres, found)

    cli._run(work)
    print(f"OK      release {found.release} of Boverket's catalogue, {len(found.provisions)} provisions")
