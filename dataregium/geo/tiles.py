# This file was generated with the assistance of an AI coding tool.
"""OGC API - Tiles - Part 1: vector tiles (MVT) of the geodata layers in WebMercatorQuad (F219 b; step 8.1 part 5).

A collection has one tileset, ``…/collections/{cid}/tiles/WebMercatorQuad``, with its metadata as OGC 20-057 asks and
TileJSON's ``minzoom``, ``maxzoom``, ``bounds`` and ``vector_layers`` beside it, and its tiles at
``…/tiles/WebMercatorQuad/{tileMatrix}/{tileRow}/{tileCol}``: PostGIS cuts them with ``ST_AsMVTGeom`` and ``ST_AsMVT``,
at most ``MAX_TILE_FEATURES`` objects a tile, and an empty tile is 204. ``?version=`` reads an earlier version, as the
Features API does, and the same token and membership hold: a tile is a member's, with a Documents token.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Path, Request
from fastapi.responses import JSONResponse, Response

from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import PostgresDep, SettingsDep
from dataregium.errors import wrong_field
from dataregium.etag import etag_for, matches
from dataregium.geo.routes import (
    CRS84,
    Version,
    _base,
    _collection_id,
    _database,
    _kept,
    _layer,
    _layers,
    _project,
    _version,
    _with,
    bounded,
)

router = APIRouter(prefix="/geo/1.0/projects/{project_id}", tags=["Geodata (extension)"])

MVT = "application/vnd.mapbox-vector-tile"
WEB_MERCATOR_QUAD = "http://www.opengis.net/def/tilematrixset/OGC/1.0/WebMercatorQuad"
EPSG_3857 = "http://www.opengis.net/def/crs/EPSG/0/3857"
TILING_SCHEME = "http://www.opengis.net/def/rel/ogc/1.0/tiling-scheme"
CONFORMANCE = (
    "http://www.opengis.net/spec/ogcapi-tiles-1/1.0/conf/core",
    "http://www.opengis.net/spec/ogcapi-tiles-1/1.0/conf/tileset",
    "http://www.opengis.net/spec/ogcapi-tiles-1/1.0/conf/tilesets-list",
    "http://www.opengis.net/spec/ogcapi-tiles-1/1.0/conf/geodata-tilesets",
    "http://www.opengis.net/spec/ogcapi-tiles-1/1.0/conf/mvt",
    "http://www.opengis.net/spec/ogcapi-tiles-1/1.0/conf/oas30",
)
MAX_ZOOM = 22
EXTENT = 4096
BUFFER = 64
MAX_TILE_FEATURES = 20_000
#: The half side of the Web Mercator square, in metres, and the cell size of level 0 for tiles of 256 pixels.
HALF = 20037508.3427892
CELL_0 = 156543.03392804097
PARAMETERS = frozenset({"f", "version"})

#: The layer's objects within the tile, cut to it in the tile's own coordinates; the name and the id are the API's.
TILE = """
WITH bounds AS (SELECT ST_TileEnvelope($2, $3, $4) AS box),
picked AS (
    SELECT f.geom, f.fid, f.properties FROM geo.features f, bounds
    WHERE f.layer_id = $1 AND f.geom && ST_Transform(bounds.box, 4326)
    ORDER BY f.fid
    LIMIT $7 + 1
),
cut AS (
    SELECT ST_AsMVTGeom(ST_Transform(p.geom, 3857), bounds.box, $5, $6, true) AS geom, p.fid, p.properties
    FROM (SELECT * FROM picked ORDER BY fid LIMIT $7) p, bounds
)
SELECT (SELECT ST_AsMVT(cut.*, $8, $5, 'geom', 'fid') FROM cut WHERE cut.geom IS NOT NULL) AS tile,
       (SELECT count(*) FROM picked) > $7 AS thinned
"""
#: The header that tells a client a tile holds fewer objects than its part of the layer (SA-145).
THINNED = "OGC-Tile-Thinned"

TileMatrix = Annotated[int, Path(ge=0, le=MAX_ZOOM)]
TileIndex = Annotated[int, Path(ge=0)]


def tile_matrix_set() -> dict[str, Any]:
    """WebMercatorQuad as OGC 17-083r4 (Two Dimensional Tile Matrix Set) defines it, levels 0 to ``MAX_ZOOM``."""
    matrices = []
    for z in range(MAX_ZOOM + 1):
        cell = CELL_0 / 2**z
        matrices.append(
            {
                "id": str(z),
                "scaleDenominator": cell / 0.00028,
                "cellSize": cell,
                "cornerOfOrigin": "topLeft",
                "pointOfOrigin": [-HALF, HALF],
                "tileWidth": 256,
                "tileHeight": 256,
                "matrixWidth": 2**z,
                "matrixHeight": 2**z,
            }
        )
    return {
        "id": "WebMercatorQuad",
        "title": "Google Maps Compatible for the World",
        "uri": WEB_MERCATOR_QUAD,
        "crs": EPSG_3857,
        "orderedAxes": ["X", "Y"],
        "wellKnownScaleSet": "http://www.opengis.net/def/wkss/OGC/1.0/GoogleMapsCompatible",
        "tileMatrices": matrices,
    }


def _checked(request: Request, *, metadata: bool) -> None:
    unknown = sorted(set(request.query_params) - PARAMETERS)
    if unknown:
        raise HTTPException(400, f"Unknown query parameter: {', '.join(unknown)}")
    wanted = request.query_params.get("f")
    if wanted is not None and wanted not in ({"json"} if metadata else {"mvt"}):
        raise wrong_field("Only f=json is offered for the metadata, and f=mvt for a tile", "f")


def _tileset(base: str, layer: dict[str, Any], version: int | None) -> dict[str, Any]:
    href = f"{base}/collections/{_collection_id(layer)}/tiles/WebMercatorQuad"
    item = f"{href}/{{tileMatrix}}/{{tileRow}}/{{tileCol}}"
    bbox = list(layer["bbox"]) if layer["bbox"] else [-180.0, -85.05112878, 180.0, 85.05112878]
    fields = {field: "String" for field in layer.get("field_names", [])}
    return {
        "title": layer["title"] or layer["name"],
        "dataType": "vector",
        "tileMatrixSetURI": WEB_MERCATOR_QUAD,
        "crs": EPSG_3857,
        "layers": [
            {
                "id": layer["name"],
                "dataType": "vector",
                "geometryDimension": _dimension(layer.get("geometry_type")),
                "minTileMatrix": "0",
                "maxTileMatrix": str(MAX_ZOOM),
            }
        ],
        "boundingBox": {"lowerLeft": bbox[:2], "upperRight": bbox[2:], "crs": CRS84},
        "minzoom": 0,
        "maxzoom": MAX_ZOOM,
        "bounds": bbox,
        "vector_layers": [{"id": layer["name"], "fields": fields, "minzoom": 0, "maxzoom": MAX_ZOOM}],
        "version_index": layer["version_index"],
        "links": [
            {"rel": "self", "type": "application/json", "href": _with(href, _version(version))},
            {"rel": "item", "type": MVT, "templated": True, "href": _with(item, _version(version))},
            {"rel": TILING_SCHEME, "type": "application/json", "href": f"{base}/tileMatrixSets/WebMercatorQuad"},
        ],
    }


def _dimension(geometry_type: str | None) -> int | None:
    kind = (geometry_type or "").upper()
    if "POINT" in kind:
        return 0
    if "LINE" in kind or "CURVE" in kind:
        return 1
    if "POLYGON" in kind or "SURFACE" in kind:
        return 2
    return None


async def _fields(postgres: Any, layer_id: str) -> list[str]:
    row = await _database(postgres).one("SELECT fields FROM geo.layers WHERE id = $1", layer_id)
    fields = row["fields"] if row else []
    if isinstance(fields, str):
        import json

        fields = json.loads(fields)
    return [str(field.get("name")) for field in fields or [] if isinstance(field, dict) and field.get("name")]


@router.get("/tileMatrixSets", summary="Geodata (extension): the tile matrix sets")
async def tile_matrix_sets(
    request: Request, project_id: str, principal: DocumentsPrincipal, postgres: PostgresDep, settings: SettingsDep
) -> JSONResponse:
    _checked(request, metadata=True)
    project_id = _project(project_id)
    await _layers(postgres, principal.user_id, project_id)
    href = f"{_base(settings, project_id)}/tileMatrixSets/WebMercatorQuad"
    return JSONResponse(
        {
            "tileMatrixSets": [
                {
                    "id": "WebMercatorQuad",
                    "title": "Google Maps Compatible for the World",
                    "uri": WEB_MERCATOR_QUAD,
                    "links": [{"rel": "self", "type": "application/json", "href": href}],
                }
            ]
        }
    )


@router.get("/tileMatrixSets/WebMercatorQuad", summary="Geodata (extension): WebMercatorQuad's definition")
async def web_mercator_quad(
    request: Request, project_id: str, principal: DocumentsPrincipal, postgres: PostgresDep
) -> JSONResponse:
    _checked(request, metadata=True)
    await _layers(postgres, principal.user_id, _project(project_id))
    return JSONResponse(tile_matrix_set())


@router.get("/collections/{collection_id}/tiles", summary="Geodata (extension): a layer's tilesets")
async def tilesets(
    request: Request,
    project_id: str,
    collection_id: str,
    principal: DocumentsPrincipal,
    postgres: PostgresDep,
    settings: SettingsDep,
    version: Version = None,
) -> JSONResponse:
    _checked(request, metadata=True)
    project_id = _project(project_id)
    layer = await _layer(postgres, principal.user_id, project_id, collection_id, version)
    tileset = _tileset(_base(settings, project_id), layer, version)
    summary = {key: tileset[key] for key in ("title", "dataType", "tileMatrixSetURI", "crs", "links")}
    return JSONResponse({"tilesets": [summary]}, headers=_kept(version))


@router.get("/collections/{collection_id}/tiles/WebMercatorQuad", summary="Geodata (extension): a layer's tileset")
async def tileset(
    request: Request,
    project_id: str,
    collection_id: str,
    principal: DocumentsPrincipal,
    postgres: PostgresDep,
    settings: SettingsDep,
    version: Version = None,
) -> JSONResponse:
    _checked(request, metadata=True)
    project_id = _project(project_id)
    layer = await _layer(postgres, principal.user_id, project_id, collection_id, version)
    layer = {**layer, "field_names": await _fields(postgres, layer["id"])}
    return JSONResponse(_tileset(_base(settings, project_id), layer, version), headers=_revalidated(version))


@router.get(
    "/collections/{collection_id}/tiles/WebMercatorQuad/{tile_matrix}/{tile_row}/{tile_col}",
    summary="Geodata (extension): a vector tile (MVT)",
    response_class=Response,
)
async def tile(
    request: Request,
    project_id: str,
    collection_id: str,
    tile_matrix: TileMatrix,
    tile_row: TileIndex,
    tile_col: TileIndex,
    principal: DocumentsPrincipal,
    postgres: PostgresDep,
    version: Version = None,
) -> Response:
    _checked(request, metadata=False)
    project_id = _project(project_id)
    if tile_row >= 2**tile_matrix or tile_col >= 2**tile_matrix:
        raise HTTPException(404, "No such tile in WebMercatorQuad")
    layer = await _layer(postgres, principal.user_id, project_id, collection_id, version)
    (row,) = await bounded(
        _database(postgres),
        lambda tx: tx.one(
            TILE, layer["id"], tile_matrix, tile_col, tile_row, EXTENT, BUFFER, MAX_TILE_FEATURES, layer["name"]
        ),
    )
    data = bytes(row["tile"]) if row and row["tile"] is not None else b""
    headers = _revalidated(version)
    if row and row["thinned"]:
        headers[THINNED] = "true"
    if not data:
        return Response(status_code=204, headers=headers)
    # The server's ETags are for JSON; a tile gets its own, so that a map asks again and gets 304 (SA-145).
    tag = etag_for(data)
    headers["ETag"] = tag
    if matches(request.headers.get("if-none-match"), tag):
        return Response(status_code=304, headers=headers)
    return Response(content=data, media_type=MVT, headers=headers)


def _revalidated(version: int | None) -> dict[str, str]:
    """A tile or tileset of the latest version may be kept by the member's browser but is asked again each time, by
    its ETag, so that a map that pans gets 304 and never a stale tile (SA-145); a version by number for an hour."""
    return _kept(version) if version is not None else {"Cache-Control": "private, no-cache"}
