# This file was generated with the assistance of an AI coding tool.
"""A digital comprehensive plan as Lantmäteriet's national specification Översiktsplan has it (step 8, SA-314).

A delivery is a GeoJSON FeatureCollection whose ``feature:mediatyp`` is ``application/vnd.lm.oversiktsplan.v2+json``.
Its features carry no GeoJSON geometry: an ``innehallOP`` has its own in ``geometri``, in one of SWEREF 99's
projections, and the plan and its decisions have none. :func:`read` gives them as the layers ``oversiktsplan``,
``beslut`` and ``innehall``, so that the plan shows on the map. Nothing is left out in silence: an object that cannot
be read refuses the file, naming the object by its place and never by a text of the file.
"""

from __future__ import annotations

import json
from typing import Any

from opencde.geo.detaljplan import CRS, GEOMETRIES, flattened
from opencde.geo.gpkg import NotAGeoPackage

MEDIA_TYPE = "application/vnd.lm.oversiktsplan.v2+json"
CONTENT = "innehallOP"
CONTENT_LAYER = "innehall"
#: What a feature is and the layer it goes to.
LAYERS = {"oversiktsplan": "oversiktsplan", "beslutOP": "beslut", CONTENT: CONTENT_LAYER}
#: The projection of a delivery without a geometry: SWEREF 99 TM.
NATIONAL = 3006

Row = tuple[int, dict[str, Any], str | None]


def recognised(document: Any) -> bool:
    """Whether a parsed GeoJSON document is a delivery of a comprehensive plan."""
    return (
        isinstance(document, dict)
        and document.get("type") == "FeatureCollection"
        and document.get("feature:mediatyp") == MEDIA_TYPE
        and isinstance(document.get("features"), list)
    )


def _word(value: Any) -> Any:
    """A value of the national catalogue as its word, several as one text; anything else as it is."""
    if isinstance(value, dict) and isinstance(value.get("varde"), str):
        return value["varde"]
    if isinstance(value, list) and value and all(isinstance(_word(item), str) for item in value):
        return ", ".join(_word(item) for item in value)
    return value


def _geometry(value: Any, place: int) -> tuple[int, str]:
    """A content's geometry: its projection and its position in two dimensions as GeoJSON text."""
    refused = NotAGeoPackage(f"feature {place} has a geometry that is not the national specification's")
    if not isinstance(value, dict):
        raise refused
    kind, crs, position = value.get("typ"), value.get("koordinatsystemPlan"), value.get("position")
    if not isinstance(kind, str) or not isinstance(crs, str) or crs not in CRS or not isinstance(position, dict):
        raise refused
    flat = flattened(position) if position.get("type") == GEOMETRIES.get(kind) else None
    if flat is None:
        raise refused
    return int(crs.removeprefix("EPSG:")), json.dumps(flat)


def read(document: dict[str, Any]) -> list[tuple[str, int, list[Row]]]:
    """The delivery's layers as name, projection and rows. Contents in a second projection get a layer of their own,
    ``innehall_3010``, as a layer has one projection."""
    rows: dict[str, list[Row]] = {name: [] for name in LAYERS.values()}
    srids: dict[str, int] = {}
    for place, feature in enumerate(document["features"], start=1):
        properties = feature.get("properties") if isinstance(feature, dict) else None
        kind = properties.get("feature:typ") if isinstance(properties, dict) else None
        if not isinstance(properties, dict) or not isinstance(kind, str) or kind not in LAYERS:
            raise NotAGeoPackage(f"feature {place} is no plan, decision or content of a comprehensive plan")
        name, geometry = LAYERS[kind], None
        if kind == CONTENT and properties.get("geometri") is not None:
            srid, geometry = _geometry(properties["geometri"], place)
            if srids.setdefault(name, srid) != srid:
                name = f"{name}_{srid}"
                srids[name] = srid
        shown = {key: _word(value) for key, value in properties.items() if key != "geometri"}
        rows.setdefault(name, []).append((place, shown, geometry))
    national = srids.get(CONTENT_LAYER, NATIONAL)
    return [(name, srids.get(name, national), found) for name, found in rows.items()]
