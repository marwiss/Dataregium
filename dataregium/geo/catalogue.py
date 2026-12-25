# This file was generated with the assistance of an AI coding tool.
"""Boverket's catalogue of plan provisions for DP-Krav-0017 (F255 a, PLAN step 10 g).

A detailed plan's provision names the catalogue's provision it uses (``planbestammelsekatalogreferens``) and words it
as the catalogue does (``bestammelseformulering``). Boverket offers the catalogue as open data through its API, under
terms that license its use through the API (dnr 5913/2024); so each installation fetches the current release itself,
by ``dataregium geo catalogue``, and keeps its provisions in ``geo.plan_provisions``. The check reads only that copy and
never asks Boverket. Until an installation has fetched it, DP-Krav-0017 is not checked there.

What comes from Boverket is data: only an id that is a UUID and a wording of bounded length are kept.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from dataregium.timeutil import now_iso

if TYPE_CHECKING:
    from dataregium.postgres.database import Postgres, Tx

#: The current release with every provision, flat (Boverket's technical description 1.0, 3.8).
URL = "https://api.boverket.se/planbestammelsekatalogen/release/full/platt/aktuell"
TERMS = (
    "https://www.boverket.se/contentassets/ae0f088994ab44cd80b03e1d3f359b28/"
    "anvandarvillkor-for-oppna-data-om-planbestammelser.pdf"
)
MAX_BYTES = 64 * 1024 * 1024
MAX_PROVISIONS = 50_000
MAX_WORDING = 4000
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_RELEASE = re.compile(r"^[0-9A-Za-z._-]{1,40}$")

CLEAR = "DELETE FROM geo.plan_provisions"
ADD = """
INSERT INTO geo.plan_provisions (id, wording, release, fetched_at)
SELECT x.id, x.wording, $3, $4 FROM unnest($1::text[], $2::text[]) AS x (id, wording)
"""
HELD = "SELECT release, count(*) AS n FROM geo.plan_provisions GROUP BY release"


class CatalogueError(ValueError):
    """A catalogue that is not one; the message says why, without its text."""


@dataclass(frozen=True)
class Catalogue:
    release: str
    provisions: dict[str, str]


def parse(data: bytes) -> Catalogue:
    """The release's name and its provisions by id, from the API's flat release."""
    if len(data) > MAX_BYTES:
        raise CatalogueError(f"the catalogue is larger than {MAX_BYTES} bytes")
    try:
        found = json.loads(data)
    except (ValueError, UnicodeDecodeError):
        raise CatalogueError("the catalogue is not JSON") from None
    if not isinstance(found, dict) or not isinstance(found.get("bestammelser"), list):
        raise CatalogueError("the catalogue has no list bestammelser")
    release = found.get("namn")
    if not isinstance(release, str) or not _RELEASE.match(release):
        raise CatalogueError("the catalogue's release has no name")
    entries: list[Any] = found["bestammelser"]
    if not entries or len(entries) > MAX_PROVISIONS:
        raise CatalogueError(f"the catalogue holds no provisions or more than {MAX_PROVISIONS}")
    provisions: dict[str, str] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        identity, wording = entry.get("id"), entry.get("bestammelseformulering")
        if isinstance(identity, str) and _UUID.match(identity) and isinstance(wording, str):
            if 0 < len(wording) <= MAX_WORDING:
                provisions[identity.lower()] = wording
    if not provisions:
        raise CatalogueError("the catalogue holds no provision with an id and a wording")
    return Catalogue(release, provisions)


async def store(postgres: Postgres, catalogue: Catalogue) -> None:
    """Replace the installation's copy with ``catalogue``, at once."""
    ids, wordings = list(catalogue.provisions), list(catalogue.provisions.values())

    async def work(tx: Tx) -> None:
        await tx.execute(CLEAR)
        await tx.execute(ADD, ids, wordings, catalogue.release, now_iso())

    await postgres.write(work)


async def held(postgres: Postgres | Tx) -> tuple[str, int] | None:
    """The release the installation holds and how many provisions, or None before the first fetch."""
    rows = await postgres.run(HELD)
    return (str(rows[0]["release"]), int(rows[0]["n"])) if rows else None
