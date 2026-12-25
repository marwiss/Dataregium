# This file was generated with the assistance of an AI coding tool.
"""The geodata module's checks of information requirements (ADR 0035, F241, F245 a; step 10 d4).

Three, for GeoPackage and GeoJSON, judged on what the module read of a version:

* ``geodata_readable``: the module read the file; failed with its reason when it could not.
* ``geodata_crs`` with ``crs`` (``EPSG:3006``): each layer's own coordinate system, the file's before the module's
  transform to EPSG:4326, is that one.
* ``geodata_layers`` with ``layers`` (``[{"name": …, "fields": […]}]``): the file has each of the layers with at
  least those fields, names as written.
* ``detaljplan_natspec`` with ``version`` (``"4.1"``): a GeoJSON file that is a detailed plan of Lantmäteriet's
  national specification breaks none of the requirements that stop a delivery (step 10 d5, ``geo/detaljplan.py``).
* ``oversiktsplan_natspec`` with ``version`` (``"1.0"``): the same of a comprehensive plan (step 8,
  ``geo/oversiktsplan.py``).

The core judges them wherever a requirement names them (``dataregium.modules.RequirementCheck``); a server whose
database has no schema ``geo`` finds nothing, and they are ``not_checked``. Names and reasons from a file are data.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any

from dataregium.geo import detaljplan, oversiktsplan, oversiktsplan_rules
from dataregium.modules import RequirementCheck

if TYPE_CHECKING:
    from dataregium.postgres.database import Postgres, Tx

FILE_TYPES = ("gpkg", "geojson")
MAX_LAYERS = 50
MAX_FIELDS = 100
NAME = 200
#: How a coordinate system may be named: EPSG:3006, 3006, the OGC URN or the OGC URI.
_CRS = re.compile(
    r"^(?:EPSG:|urn:ogc:def:crs:EPSG:[0-9.]*:|https?://www\.opengis\.net/def/crs/EPSG/[0-9.]+/)?([0-9]{1,6})$",
    re.IGNORECASE,
)
HERE = "SELECT to_regclass('geo.imports') IS NOT NULL AS here"
#: What the module read of each version: whether, why not, and the layers with their coordinate system and fields.
FACTS = """
SELECT i.version_id, i.state, i.error, i.finished_at, i.natspec,
       coalesce(jsonb_agg(jsonb_build_object('name', l.name, 'srid', l.srid, 'fields', l.fields) ORDER BY l.name)
                FILTER (WHERE l.id IS NOT NULL), '[]'::jsonb) AS layers
FROM geo.imports i LEFT JOIN geo.layers l ON l.version_id = i.version_id
WHERE i.version_id = ANY($1::text[])
GROUP BY i.version_id, i.state, i.error, i.finished_at, i.natspec
"""

Result = tuple[str, str | None, str | None]


def _none(given: dict[str, Any]) -> dict[str, Any]:
    if given:
        raise ValueError(f"the check geodata_readable takes no {', '.join(sorted(given))}")
    return {}


def crs_code(value: Any) -> str:
    """``EPSG:<code>`` for a coordinate system named as EPSG:3006, 3006, its URN or its URI; ValueError else."""
    found = _CRS.match(value.strip()) if isinstance(value, str) else None
    if found is None or int(found.group(1)) == 0:
        raise ValueError("crs names an EPSG coordinate system, as EPSG:3006")
    return f"EPSG:{int(found.group(1))}"


def _crs(given: dict[str, Any]) -> dict[str, Any]:
    unknown = sorted(set(given) - {"crs"})
    if unknown:
        raise ValueError(f"the check geodata_crs takes no {', '.join(unknown)}")
    return {"crs": crs_code(given.get("crs"))}


def _name(value: Any, what: str) -> str:
    if not isinstance(value, str) or not value or len(value) > NAME or any(ord(c) < 32 for c in value):
        raise ValueError(f"{what} is a name of 1 to {NAME} characters")
    return value


def _layers(given: dict[str, Any]) -> dict[str, Any]:
    unknown = sorted(set(given) - {"layers"})
    if unknown:
        raise ValueError(f"the check geodata_layers takes no {', '.join(unknown)}")
    layers = given.get("layers")
    if not isinstance(layers, list) or not 1 <= len(layers) <= MAX_LAYERS:
        raise ValueError(f"layers lists 1 to {MAX_LAYERS} layers")
    wanted: list[dict[str, Any]] = []
    for layer in layers:
        if not isinstance(layer, dict) or set(layer) - {"name", "fields"}:
            raise ValueError('each of the layers is {"name": …, "fields": […]}')
        fields = layer.get("fields", [])
        if not isinstance(fields, list) or len(fields) > MAX_FIELDS:
            raise ValueError(f"a layer lists up to {MAX_FIELDS} fields")
        name = _name(layer.get("name"), "a layer")
        if any(w["name"] == name for w in wanted):
            raise ValueError(f"the layer {name} is listed twice")
        wanted.append({"name": name, "fields": list(dict.fromkeys(_name(f, "a field") for f in fields))})
    return {"layers": wanted}


async def facts(database: Postgres | Tx, version_ids: list[str]) -> dict[str, Any]:
    """What the module read of the versions, by version id; nothing where the database has no schema ``geo``."""
    here = await database.one(HERE)
    if not here or not here["here"]:
        return {}
    return {row["version_id"]: dict(row) for row in await database.run(FACTS, version_ids)}


def _loaded(raw: Any) -> Any:
    return json.loads(raw) if isinstance(raw, str) else raw


def _read(found: dict[str, Any] | None) -> Result | None:
    """The result while the file is not read, or None once it is."""
    if found is None or found.get("state") == "running":
        return "not_checked", "the geodata module has not read the file yet", None
    if found.get("state") != "done":
        return "not_checked", "the file could not be read", found.get("finished_at")
    return None


def judge_readable(options: dict[str, Any], found: dict[str, Any] | None) -> Result:
    if found is not None and found.get("state") == "failed":
        return "failed", str(found.get("error") or "the file could not be read"), found.get("finished_at")
    return _read(found) or ("passed", None, (found or {}).get("finished_at"))


def judge_crs(options: dict[str, Any], found: dict[str, Any] | None) -> Result:
    early = _read(found)
    if early is not None or found is None:
        return early or ("not_checked", None, None)
    layers = _loaded(found["layers"]) or []
    at = found.get("finished_at")
    if not layers:
        return "failed", "the file has no layers", at
    wanted = str(options.get("crs") or "")
    other = [f"{layer['name']} (EPSG:{layer['srid']})" for layer in layers if f"EPSG:{layer['srid']}" != wanted]
    return ("failed", "; ".join(other), at) if other else ("passed", None, at)


def judge_layers(options: dict[str, Any], found: dict[str, Any] | None) -> Result:
    early = _read(found)
    if early is not None or found is None:
        return early or ("not_checked", None, None)
    held = {layer["name"]: layer for layer in _loaded(found["layers"]) or []}
    missing: list[str] = []
    for wanted in options.get("layers") or []:
        layer = held.get(wanted["name"])
        if layer is None:
            missing.append(f"layer {wanted['name']}")
            continue
        fields = {f.get("name") for f in _loaded(layer.get("fields")) or [] if isinstance(f, dict)}
        missing += [f"field {name} in {wanted['name']}" for name in wanted.get("fields", []) if name not in fields]
    at = found.get("finished_at")
    return ("failed", "; ".join(missing), at) if missing else ("passed", None, at)


def _specified(kind: str, held: str, given: dict[str, Any]) -> dict[str, Any]:
    unknown = sorted(set(given) - {"version"})
    if unknown:
        raise ValueError(f"the check {kind} takes no {', '.join(unknown)}")
    version = given.get("version", held)
    if version != held:
        raise ValueError(f"version is the national specification's {held}")
    return {"version": version}


def _natspec(given: dict[str, Any]) -> dict[str, Any]:
    return _specified("detaljplan_natspec", detaljplan.VERSION, given)


def _natspec_op(given: dict[str, Any]) -> dict[str, Any]:
    return _specified("oversiktsplan_natspec", oversiktsplan_rules.VERSION, given)


def judge_natspec(options: dict[str, Any], found: dict[str, Any] | None) -> Result:
    """A detailed plan against the national specification (step 10 d5, F249 a): ``failed`` when a requirement that
    stops a delivery to the national geodata platform fails, ``passed`` otherwise, with the warnings in its words."""
    if found is not None and found.get("state") == "failed":
        return "failed", "the file could not be read", found.get("finished_at")
    early = _read(found)
    if early is not None or found is None:
        return early or ("not_checked", None, None)
    at = found.get("finished_at")
    natspec = _loaded(found.get("natspec"))
    if not isinstance(natspec, dict) or "specification" in natspec:
        return "failed", f"the file is no detailed plan of the national specification ({detaljplan.MEDIA_TYPE})", at
    status, words = detaljplan.judged([f for f in natspec.get("findings") or [] if isinstance(f, dict)])
    return status, words, at


def judge_natspec_op(options: dict[str, Any], found: dict[str, Any] | None) -> Result:
    """A comprehensive plan against the national specification, as :func:`judge_natspec` a detailed one; a file the
    module could not read fails with the reason, which names the object that is not the specification's."""
    if found is not None and found.get("state") == "failed":
        return judge_readable(options, found)
    early = _read(found)
    if early is not None or found is None:
        return early or ("not_checked", None, None)
    at = found.get("finished_at")
    natspec = _loaded(found.get("natspec"))
    if not isinstance(natspec, dict) or natspec.get("specification") != oversiktsplan.SPECIFICATION:
        said = f"the file is no comprehensive plan of the national specification ({oversiktsplan.MEDIA_TYPE})"
        return "failed", said, at
    status, words = detaljplan.judged([f for f in natspec.get("findings") or [] if isinstance(f, dict)])
    return status, words, at


CHECKS = (
    RequirementCheck("geodata_readable", FILE_TYPES, _none, facts, judge_readable),
    RequirementCheck("geodata_crs", FILE_TYPES, _crs, facts, judge_crs),
    RequirementCheck("geodata_layers", FILE_TYPES, _layers, facts, judge_layers),
    RequirementCheck("detaljplan_natspec", ("geojson",), _natspec, facts, judge_natspec),
    RequirementCheck("oversiktsplan_natspec", ("geojson",), _natspec_op, facts, judge_natspec_op),
)
