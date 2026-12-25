# This file was generated with the assistance of an AI coding tool.
"""OGC API - Tiles - Part 1: the geodata layers as vector tiles (F219 b, SA-145; step 8.1 part 5), against PostGIS.

The tileset's metadata with TileJSON's fields, the tile matrix set, a tile as MVT where the layer has objects and 204
where it has none, 404 outside the matrix, the latest kept by the browser only to be asked again by its ETag, a thinned
tile said in a header, and a bucket of their own in the rate limit.
"""

from __future__ import annotations

import math

import pytest
from fastapi.testclient import TestClient

from dataregium.geo import tiles
from tests.geo_support import LAYER
from tests.integration.conftest_accounts import World, login_as
from tests.integration.test_geo_features import geodata  # noqa: F401  # the fixture, reused

pytestmark = pytest.mark.integration


def _tile_of(lon: float, lat: float, z: int) -> tuple[int, int]:
    """The column and row of WebMercatorQuad at level ``z`` that hold a point."""
    n = 2**z
    col = int((lon + 180.0) / 360.0 * n)
    row = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
    return col, row


def test_a_layer_has_a_tileset_with_its_metadata(geodata: tuple[TestClient, World, str]) -> None:  # noqa: F811
    client, world, document_id = geodata
    headers = login_as(client, world, "viewer").headers
    base = f"/geo/1.0/projects/{world.project_id}"
    cid = f"{document_id}.{LAYER}"
    collection = client.get(f"{base}/collections/{cid}", headers=headers).json()
    (found,) = [link for link in collection["links"] if link["rel"].endswith("/tilesets-vector")]
    assert found["href"].endswith(f"/collections/{cid}/tiles"), "the collection leads to its tilesets (SA-295)"
    (listed,) = client.get(f"{base}/collections/{cid}/tiles", headers=headers).json()["tilesets"]
    assert listed["tileMatrixSetURI"] == tiles.WEB_MERCATOR_QUAD and listed["dataType"] == "vector"
    answer = client.get(f"{base}/collections/{cid}/tiles/WebMercatorQuad", headers=headers)
    assert answer.headers["cache-control"] == "private, no-cache" and answer.headers.get("etag")
    tileset = answer.json()
    item = next(link for link in tileset["links"] if link["rel"] == "item")
    assert item["templated"] and item["href"].endswith("/tiles/WebMercatorQuad/{tileMatrix}/{tileRow}/{tileCol}")
    assert any(link["rel"] == tiles.TILING_SCHEME for link in tileset["links"])
    assert tileset["minzoom"] == 0 and tileset["maxzoom"] == tiles.MAX_ZOOM
    (layer,) = tileset["vector_layers"]
    assert layer["id"] == LAYER and {"namn", "dokumentavsnitt"} <= set(layer["fields"])
    assert tileset["layers"][0]["geometryDimension"] == 0, "points"
    matrices = client.get(f"{base}/tileMatrixSets/WebMercatorQuad", headers=headers).json()["tileMatrices"]
    assert len(matrices) == tiles.MAX_ZOOM + 1 and matrices[3]["matrixWidth"] == 8
    conforms = client.get(f"{base}/conformance", headers=headers).json()["conformsTo"]
    assert "http://www.opengis.net/spec/ogcapi-tiles-1/1.0/conf/mvt" in conforms
    assert client.get("/.well-known/dataregium").json()["extensions"]["geo"]["tiles"]["format"] == "mvt"


def test_a_tile_is_mvt_where_the_layer_is_and_204_where_it_is_not(
    geodata: tuple[TestClient, World, str],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, world, document_id = geodata
    headers = login_as(client, world, "viewer").headers
    tile = f"/geo/1.0/projects/{world.project_id}/collections/{document_id}.{LAYER}/tiles/WebMercatorQuad"
    col, row = _tile_of(13.0, 55.6, 10)  # Malmö
    found = client.get(f"{tile}/10/{row}/{col}", headers=headers)
    assert found.status_code == 200 and found.headers["content-type"] == tiles.MVT
    assert LAYER.encode() in found.content and b"Malm" in found.content, "the layer and its properties"
    assert tiles.THINNED not in found.headers
    again = client.get(f"{tile}/10/{row}/{col}", headers={**headers, "If-None-Match": found.headers["etag"]})
    assert again.status_code == 304, "the browser asks again and gets nothing new"
    assert client.get(f"{tile}/10/0/0", headers=headers).status_code == 204, "an empty tile"
    assert client.get(f"{tile}/1/5/5", headers=headers).status_code == 404, "outside the matrix"
    assert client.get(f"{tile}/23/0/0", headers=headers).status_code in (400, 422)
    assert client.get(f"{tile}/0/0/0", params={"f": "png"}, headers=headers).status_code == 400
    monkeypatch.setattr(tiles, "MAX_TILE_FEATURES", 1)
    thinned = client.get(f"{tile}/0/0/0", headers=headers)
    assert thinned.status_code == 200 and thinned.headers[tiles.THINNED] == "true"
    outsider = login_as(client, world, "outsider").headers
    assert client.get(f"{tile}/10/{row}/{col}", headers=outsider).status_code == 404
    assert client.get(f"{tile}/10/{row}/{col}").status_code == 401
