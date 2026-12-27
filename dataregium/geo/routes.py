# This file was generated with the assistance of an AI coding tool.
"""OGC API - Features - Part 1: Core, read-only, over the layers the geodata module has read (F211 a; step 8.1 part 3).

``/geo/1.0/projects/{project_id}/`` is a project's landing page, with its conformance, its API definition and its
collections: one for each layer of the latest version the module has read of each geodata document, with the id
``{document_id}.{layer}``. Items are GeoJSON in CRS84, ``limit`` (1-10000, 1000 unless given), ``offset`` through the
``next`` link and ``bbox``; ``?version=`` on a collection, its items and an item reads an earlier version that the
module has read (F219 a), and a collection names the versions and links its predecessor. A query parameter the API
does not define answers 400. Every query starts at the caller's
membership of the project, with a token of the Documents scope, as the Documents API's do (B-85); a project the caller
is no member of is 404.
"""

from __future__ import annotations

import json
import re
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import PostgresDep, SettingsDep
from dataregium.errors import wrong_field
from dataregium.geo import cql2
from dataregium.ids import is_uuid, normalize_guid
from dataregium.postgres.database import Postgres
from dataregium.timeutil import now_iso

router = APIRouter(prefix="/geo/1.0/projects/{project_id}", tags=["Geodata (extension)"])

GEOJSON = "application/geo+json"
CRS84 = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
CONFORMANCE = (  # the Features API's; the tiles' are dataregium.geo.tiles.CONFORMANCE
    "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core",
    "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/geojson",
    "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/oas30",
)
DEFAULT_LIMIT = 1000
MAX_LIMIT = 10_000
#: The query parameters each kind of answer defines; any other is 400 (Part 1, /req/core/query-param-unknown).
ITEMS_PARAMETERS = frozenset({"limit", "offset", "bbox", "datetime", "f", "version", "filter", "filter-lang"})
#: Features Part 3 and Basic CQL2 in text (F219 c), which the items' ``filter`` reads.
FILTER_CONFORMANCE = (
    "http://www.opengis.net/spec/ogcapi-features-3/1.0/conf/queryables",
    "http://www.opengis.net/spec/ogcapi-features-3/1.0/conf/filter",
    "http://www.opengis.net/spec/ogcapi-features-3/1.0/conf/features-filter",
    "http://www.opengis.net/spec/cql2/1.0/conf/basic-cql2",
    "http://www.opengis.net/spec/cql2/1.0/conf/cql2-text",
)
JSON_SCHEMA_TYPES = {"INTEGER": "integer", "INT": "integer", "BIGINT": "integer", "SMALLINT": "integer",
                     "MEDIUMINT": "integer", "TINYINT": "integer", "REAL": "number", "DOUBLE": "number",
                     "FLOAT": "number", "BOOLEAN": "boolean"}  # fmt: skip
OTHER_PARAMETERS = frozenset({"f"})
ONE_PARAMETERS = frozenset({"f", "version"})
#: The layers may be limited to an information model's (step 10 d4).
COLLECTIONS_PARAMETERS = frozenset({"f", "model"})
FORMATS = frozenset({"json", "geojson"})
#: A feature's id: an ASCII whole number within PostgreSQL's bigint.
_FEATURE_ID = re.compile(r"[0-9]{1,18}")
_COLLECTION = re.compile(r"^(?P<document>[0-9a-fA-F-]{36})\.(?P<layer>.+)$")

#: The layers of the latest version the module has read of each document of the project, if the caller is a member,
#: of the versions the member sees (ADR 0035, version_visible); of an information model's members alone with $3.
LAYERS = """
SELECT l.id, l.document_id, l.version_index, l.name, l.title, l.srid, l.geometry_type, l.bbox, l.feature_count,
       l.fid_key,
       d.title AS document_title
FROM memberships m
JOIN geo.layers l ON l.project_id = m.project_id
JOIN documents d ON d.document_id = l.document_id
WHERE m.user_id = $1 AND m.project_id = $2
  AND ($3::text IS NULL
       OR l.document_id IN (SELECT mm.document_id FROM information_model_members mm WHERE mm.model_id = $3))
  AND l.version_index = (
      SELECT max(o.version_index) FROM geo.layers o JOIN document_versions ov ON ov.id = o.version_id
      WHERE o.document_id = l.document_id AND version_visible(ov.revision_id, d.team_id, m.role, m.user_id)
  )
ORDER BY d.title, l.document_id, l.name
"""
MEMBER = "SELECT 1 FROM memberships WHERE user_id = $1 AND project_id = $2"
MODEL = "SELECT 1 FROM information_models WHERE id = $1 AND project_id = $2"
#: One layer of one document, of a version or of the latest version read, if the caller is a member of its project.
LAYER = """
SELECT l.id, l.document_id, l.version_index, l.name, l.title, l.srid, l.geometry_type, l.bbox, l.feature_count,
       l.fid_key, l.fields,
       d.title AS document_title
FROM memberships m
JOIN geo.layers l ON l.project_id = m.project_id
JOIN documents d ON d.document_id = l.document_id
JOIN document_versions v ON v.id = l.version_id AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
WHERE m.user_id = $1 AND m.project_id = $2 AND l.document_id = $3 AND l.name = $4
  AND l.version_index = coalesce($5::integer, (
      SELECT max(o.version_index) FROM geo.layers o JOIN document_versions ov ON ov.id = o.version_id
      WHERE o.document_id = l.document_id AND version_visible(ov.revision_id, d.team_id, m.role, m.user_id)
  ))
"""
#: The versions read of a document that have the layer, newest first.
VERSIONS = """
SELECT l.version_index, l.created_at
FROM memberships m
JOIN geo.layers l ON l.project_id = m.project_id
JOIN documents d ON d.document_id = l.document_id
JOIN document_versions v ON v.id = l.version_id AND version_visible(v.revision_id, d.team_id, m.role, m.user_id)
WHERE m.user_id = $4 AND l.project_id = $1 AND l.document_id = $2 AND l.name = $3
ORDER BY l.version_index DESC
"""
#: The objects of the layer ($1) within the box ($2); a filter adds its condition, whose names and values are the
#: parameters after these: CQL2's tree written with numbers alone, never the filter's text (dataregium.geo.cql2).
COUNT = """
SELECT count(*) AS n FROM geo.features
WHERE layer_id = $1 AND ($2::double precision[] IS NULL
      OR geom && ST_MakeEnvelope($2[1], $2[2], $2[3], $2[4], 4326) AND ST_Intersects(geom, ST_MakeEnvelope($2[1], $2[2], $2[3], $2[4], 4326)))
"""
ITEMS = """
SELECT fid, properties, ST_AsGeoJSON(geom, 9) AS geometry FROM geo.features
WHERE layer_id = $1 AND ($2::double precision[] IS NULL
      OR geom && ST_MakeEnvelope($2[1], $2[2], $2[3], $2[4], 4326) AND ST_Intersects(geom, ST_MakeEnvelope($2[1], $2[2], $2[3], $2[4], 4326)))
"""
ITEM = "SELECT fid, properties, ST_AsGeoJSON(geom, 9) AS geometry FROM geo.features WHERE layer_id = $1 AND fid = $2"

Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT)]
#: A version of the document that the module has read; the latest when none is given (F219 a).
Version = Annotated[int | None, Query(ge=1, le=1_000_000_000)]
Offset = Annotated[int, Query(ge=0, le=1_000_000_000)]


def _checked(request: Request, allowed: frozenset[str]) -> None:
    unknown = sorted(set(request.query_params) - allowed)
    if unknown:
        raise HTTPException(400, f"Unknown query parameter: {', '.join(unknown)}")
    if request.query_params.get("f", "json") not in FORMATS:
        raise wrong_field("Only f=json is offered", "f")


def _project(project_id: str) -> str:
    if not is_uuid(project_id):
        raise HTTPException(404, "Project not found")
    return normalize_guid(project_id)


def _base(settings: Any, project_id: str) -> str:
    return f"{settings.public_url.rstrip('/')}/geo/1.0/projects/{project_id}"


#: A layer's heaviest questions (a page of a large layer, a count with a filter, a tile) end after this long, so
#: that a member's requests cannot hold the database the core shares (review L3).
STATEMENT_TIMEOUT = "SET LOCAL statement_timeout = '15s'"


async def bounded(database: Postgres, *asked: Any) -> list[Any]:
    """Each of ``asked`` (a function of the transaction) in one transaction under ``STATEMENT_TIMEOUT``."""

    async def work(tx: Any) -> list[Any]:
        await tx.execute(STATEMENT_TIMEOUT)
        return [await ask(tx) for ask in asked]

    from asyncpg.exceptions import QueryCanceledError

    try:
        return await database.write(work)
    except QueryCanceledError:
        raise HTTPException(400, "The question took more than 15 seconds; ask for a smaller part") from None


def _database(postgres: Postgres | None) -> Postgres:
    """The server's PostgreSQL, which the module has whenever it is installed (``DATAREGIUM_MODULES`` wants it)."""
    if postgres is None:
        raise HTTPException(404, "Geodata are not served here")
    return postgres


async def _layers(
    postgres: Postgres | None, user_id: str, project_id: str, model: str | None = None
) -> list[dict[str, Any]]:
    """The layers the member sees, of an information model's members alone when ``model`` names one of the
    project's (404 else)."""
    postgres = _database(postgres)
    if not await postgres.one(MEMBER, user_id, project_id):
        raise HTTPException(404, "Project not found")
    if model is not None:
        if not is_uuid(model) or not await postgres.one(MODEL, normalize_guid(model), project_id):
            raise HTTPException(404, "Information model not found")
        model = normalize_guid(model)
    return await postgres.run(LAYERS, user_id, project_id, model)


def _collection_id(layer: dict[str, Any]) -> str:
    return f"{layer['document_id']}.{layer['name']}"


def _kept(version: int | None) -> dict[str, str]:
    """A version asked for by its number stays as it was read: private, since it is a member's, for an hour."""
    return {"Cache-Control": "private, max-age=3600"} if version is not None else {}


def _version(version: int | None) -> str:
    """The query that keeps an asked version in a link, or nothing for the latest."""
    return f"version={version}" if version is not None else ""


def _with(href: str, *parts: str) -> str:
    query = "&".join(part for part in parts if part)
    return f"{href}?{query}" if query else href


def _collection(base: str, layer: dict[str, Any], asked: int | None = None, files: bool = False) -> dict[str, Any]:
    cid = _collection_id(layer)
    href = f"{base}/collections/{cid}"
    bbox = layer["bbox"]
    links = [
        {"rel": "self", "type": "application/json", "href": _with(href, _version(asked)), "title": "This collection"},
        {"rel": "items", "type": GEOJSON, "href": _with(f"{href}/items", _version(asked)), "title": "Its objects"},
        {
            "rel": "http://www.opengis.net/def/rel/ogc/1.0/queryables",
            "type": "application/schema+json",
            "href": _with(f"{href}/queryables", _version(asked)),
            "title": "What a filter may name",
        },
        {  # OGC API - Tiles: the layer's vector tilesets, so that a client finds them from the collection (SA-295)
            "rel": "http://www.opengis.net/def/rel/ogc/1.0/tilesets-vector",
            "type": "application/json",
            "href": _with(f"{href}/tiles", _version(asked)),
            "title": "Its vector tiles",
        },
    ]
    links.append(_document_link(base, layer["document_id"], layer["version_index"], files))
    versions = layer.get("versions")
    key = layer.get("fid_key")
    document: dict[str, Any] = {
        "id": cid,
        "title": layer["title"] or layer["name"],
        "description": f"{layer['document_title']}, version {layer['version_index']}",
        "itemType": "feature",
        "crs": [CRS84],
        "extent": {"spatial": {"bbox": [list(bbox)] if bbox else [], "crs": CRS84}},
        "version_index": layer["version_index"],  # the Documents API's version of the document
        # fid is the file's own integer primary key, which the objects keep while the tool that writes the file keeps
        # it, or else a row number, which a client does not match across versions (SA-141).
        "fid_key": key,
        "fid_stable": key is not None and key != "rowid",
        "links": links,
    }
    if versions is not None:
        document["versions"] = [
            {**v, "links": [_document_link(base, layer["document_id"], v["version_index"], files)]} for v in versions
        ]
        shown = layer["version_index"]
        earlier = [v["version_index"] for v in versions if v["version_index"] < shown]
        later = [v["version_index"] for v in versions if v["version_index"] > shown]
        newest = versions[0]["version_index"] if versions else shown
        for rel, index, kept in (
            ("predecessor-version", earlier[0] if earlier else None, True),
            ("successor-version", later[-1] if later else None, later[-1] != newest if later else True),
            ("latest-version", newest if newest != shown else None, False),
        ):
            if index is not None:
                target = _with(href, _version(index)) if kept else href
                links.append({"rel": rel, "type": "application/json", "href": target, "title": f"Version {index}"})
    return document


def _document_link(base: str, document_id: str, version_index: int, files: bool = False) -> dict[str, Any]:
    """The document version in the Documents API that the layer was read from (SA-141), or the module's own file
    where the server has no Documents API (F219 e)."""
    if files:
        return {
            "rel": "describedby",
            "type": "application/json",
            "href": f"{base}/files/{document_id}",
            "title": f"The file, whose version {version_index} this is",
        }
    public = base.split("/geo/1.0/", 1)[0]
    return {
        "rel": "describedby",
        "type": "application/json",
        "href": f"{public}/documents/1.0/documents/{document_id}/versions/{version_index}",
        "title": f"The document's version {version_index}",
    }


async def _layer(
    postgres: Postgres | None, user_id: str, project_id: str, collection_id: str, version: int | None = None
) -> dict[str, Any]:
    """The layer the collection names, of the version asked or of the latest read, with the versions that have it."""
    found = _COLLECTION.match(collection_id)
    database = _database(postgres)
    if not await database.one(MEMBER, user_id, project_id):
        raise HTTPException(404, "Project not found")
    layer = (
        await database.one(LAYER, user_id, project_id, normalize_guid(found["document"]), found["layer"], version)
        if found is not None and is_uuid(found["document"])
        else None
    )
    if layer is None:
        raise HTTPException(404, "Collection not found")
    rows = await database.run(VERSIONS, project_id, layer["document_id"], layer["name"], user_id)
    return {**layer, "versions": [{"version_index": r["version_index"], "created_at": r["created_at"]} for r in rows]}


def _feature(row: dict[str, Any]) -> dict[str, Any]:
    properties = row["properties"]
    if isinstance(properties, str):
        properties = json.loads(properties)
    return {
        "type": "Feature",
        "id": row["fid"],
        "geometry": json.loads(row["geometry"]) if row["geometry"] else None,
        "properties": properties,
    }


def _bbox(text: str | None) -> list[float] | None:
    if text is None:
        return None
    try:
        values = [float(part) for part in text.split(",")]
    except ValueError:
        raise wrong_field("bbox is four numbers: west,south,east,north in CRS84", "bbox") from None
    if len(values) != 4 or not (-180 <= values[0] <= values[2] <= 180 and -90 <= values[1] <= values[3] <= 90):
        raise wrong_field("bbox is four numbers: west,south,east,north in CRS84", "bbox")
    return values


@router.get("/", summary="Geodata (extension): a project's landing page (OGC API - Features)")
async def landing(
    request: Request, project_id: str, principal: DocumentsPrincipal, postgres: PostgresDep, settings: SettingsDep
) -> JSONResponse:
    _checked(request, OTHER_PARAMETERS)
    project_id = _project(project_id)
    await _layers(postgres, principal.user_id, project_id)
    base = _base(settings, project_id)
    return JSONResponse(
        {
            "title": "Dataregium geodata",
            "description": "The project's geodata layers, read from its GeoPackage documents.",
            "links": [
                {"rel": "self", "type": "application/json", "href": f"{base}/", "title": "This page"},
                {
                    "rel": "service-desc",
                    "type": "application/vnd.oai.openapi+json;version=3.0",
                    "href": f"{base}/api",
                    "title": "The API's definition",
                },
                {"rel": "conformance", "type": "application/json", "href": f"{base}/conformance"},
                {"rel": "data", "type": "application/json", "href": f"{base}/collections"},
            ],
        }
    )


@router.get("/api", summary="Geodata (extension): the API's definition (OpenAPI)")
async def api_definition(
    request: Request, project_id: str, principal: DocumentsPrincipal, postgres: PostgresDep
) -> JSONResponse:
    _checked(request, OTHER_PARAMETERS)
    await _layers(postgres, principal.user_id, _project(project_id))
    document = request.app.openapi()
    paths = {path: item for path, item in document.get("paths", {}).items() if path.startswith("/geo/")}
    return JSONResponse({**document, "paths": paths}, media_type="application/vnd.oai.openapi+json;version=3.0")


@router.get("/conformance", summary="Geodata (extension): the conformance classes")
async def conformance(
    request: Request, project_id: str, principal: DocumentsPrincipal, postgres: PostgresDep
) -> JSONResponse:
    _checked(request, OTHER_PARAMETERS)
    await _layers(postgres, principal.user_id, _project(project_id))
    from dataregium.geo.tiles import CONFORMANCE as TILES

    return JSONResponse({"conformsTo": [*CONFORMANCE, *FILTER_CONFORMANCE, *TILES]})


@router.get("/collections", summary="Geodata (extension): the layers")
async def collections(
    request: Request, project_id: str, principal: DocumentsPrincipal, postgres: PostgresDep, settings: SettingsDep
) -> JSONResponse:
    """The layers, or with ``?model={model_id}`` those of the information model's member containers (step 10 d4)."""
    _checked(request, COLLECTIONS_PARAMETERS)
    project_id = _project(project_id)
    model = request.query_params.get("model")
    layers = await _layers(postgres, principal.user_id, project_id, model)
    base = _base(settings, project_id)
    self_href = f"{base}/collections" + (f"?model={normalize_guid(model)}" if model else "")
    return JSONResponse(
        {
            "links": [{"rel": "self", "type": "application/json", "href": self_href}],
            "collections": [
                _collection(base, layer, files="cde" not in settings.modules)
                for layer in layers
                if "/" not in layer["name"]
            ],
        }
    )


@router.get("/collections/{collection_id}", summary="Geodata (extension): a layer")
async def collection(
    request: Request,
    project_id: str,
    collection_id: str,
    principal: DocumentsPrincipal,
    postgres: PostgresDep,
    settings: SettingsDep,
    version: Version = None,
) -> JSONResponse:
    _checked(request, ONE_PARAMETERS)
    project_id = _project(project_id)
    layer = await _layer(postgres, principal.user_id, project_id, collection_id, version)
    files = "cde" not in settings.modules
    return JSONResponse(_collection(_base(settings, project_id), layer, version, files), headers=_kept(version))


@router.get("/collections/{collection_id}/items", summary="Geodata (extension): a layer's objects (GeoJSON)")
async def items(
    request: Request,
    project_id: str,
    collection_id: str,
    principal: DocumentsPrincipal,
    postgres: PostgresDep,
    settings: SettingsDep,
    limit: Limit = DEFAULT_LIMIT,
    offset: Offset = 0,
    bbox: str | None = None,
    version: Version = None,
    filter_text: Annotated[str | None, Query(alias="filter")] = None,
    filter_lang: Annotated[str | None, Query(alias="filter-lang")] = None,
) -> JSONResponse:
    _checked(request, ITEMS_PARAMETERS)
    project_id = _project(project_id)
    layer = await _layer(postgres, principal.user_id, project_id, collection_id, version)
    box = _bbox(bbox)
    database = _database(postgres)
    counting: list[Any] = [layer["id"], box]
    listing: list[Any] = [layer["id"], box, offset, limit]
    condition = condition_for_listing = ""
    if filter_text is not None:
        if (filter_lang or "cql2-text") != "cql2-text":
            raise wrong_field("Only filter-lang=cql2-text is offered", "filter-lang")
        try:
            tree = cql2.parse(filter_text, _queryables(layer))
            condition = " AND " + cql2.checked(cql2.to_sql(tree, counting))
            condition_for_listing = " AND " + cql2.checked(cql2.to_sql(tree, listing))
        except cql2.FilterError as exc:
            raise wrong_field(f"filter: {exc}", "filter") from None
    matched, rows = await bounded(
        database,
        lambda tx: tx.one(COUNT + condition, *counting),
        lambda tx: tx.run(ITEMS + condition_for_listing + " ORDER BY fid OFFSET $3 LIMIT $4", *listing),
    )
    total = int(matched["n"]) if matched else 0
    href = f"{_base(settings, project_id)}/collections/{_collection_id(layer)}/items"
    kept = [f"bbox={bbox}" if bbox else "", _version(version)]
    if filter_text is not None:
        kept.append(f"filter={quote(filter_text, safe='')}")
    links = [{"rel": "self", "type": GEOJSON, "href": _with(href, f"limit={limit}", f"offset={offset}", *kept)}]
    if offset + len(rows) < total:
        following = _with(href, f"limit={limit}", f"offset={offset + limit}", *kept)
        links.append({"rel": "next", "type": GEOJSON, "href": following})
    links.append(
        {"rel": "collection", "type": "application/json", "href": _with(href.removesuffix("/items"), _version(version))}
    )
    return JSONResponse(
        {
            "type": "FeatureCollection",
            "features": [_feature(row) for row in rows],
            "numberMatched": total,
            "numberReturned": len(rows),
            "timeStamp": now_iso(),
            "links": links,
        },
        media_type=GEOJSON,
        headers=_kept(version),
    )


def _queryables(layer: dict[str, Any]) -> dict[str, str]:
    """The layer's fields by name, with their JSON Schema types (Features Part 3)."""
    fields = layer.get("fields") or []
    if isinstance(fields, str):
        fields = json.loads(fields)
    found: dict[str, str] = {}
    for field in fields:
        if isinstance(field, dict) and isinstance(field.get("name"), str):
            kind = str(field.get("type") or "").upper().split("(")[0].strip()
            found[field["name"]] = JSON_SCHEMA_TYPES.get(kind, "string")
    return found


@router.get("/collections/{collection_id}/queryables", summary="Geodata (extension): what a filter may name")
async def queryables(
    request: Request,
    project_id: str,
    collection_id: str,
    principal: DocumentsPrincipal,
    postgres: PostgresDep,
    settings: SettingsDep,
    version: Version = None,
) -> JSONResponse:
    _checked(request, ONE_PARAMETERS)
    project_id = _project(project_id)
    layer = await _layer(postgres, principal.user_id, project_id, collection_id, version)
    href = f"{_base(settings, project_id)}/collections/{_collection_id(layer)}/queryables"
    return JSONResponse(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": _with(href, _version(version)),
            "type": "object",
            "title": layer["title"] or layer["name"],
            "properties": {name: {"type": kind} for name, kind in _queryables(layer).items()},
            "additionalProperties": False,
        },
        media_type="application/schema+json",
        headers=_kept(version),
    )


@router.get("/collections/{collection_id}/items/{feature_id}", summary="Geodata (extension): one object (GeoJSON)")
async def item(
    request: Request,
    project_id: str,
    collection_id: str,
    feature_id: str,
    principal: DocumentsPrincipal,
    postgres: PostgresDep,
    settings: SettingsDep,
    version: Version = None,
) -> JSONResponse:
    _checked(request, ONE_PARAMETERS)
    project_id = _project(project_id)
    layer = await _layer(postgres, principal.user_id, project_id, collection_id, version)
    if not _FEATURE_ID.fullmatch(feature_id):
        raise HTTPException(404, "Feature not found")
    row = await _database(postgres).one(ITEM, layer["id"], int(feature_id))
    if row is None:
        raise HTTPException(404, "Feature not found")
    href = f"{_base(settings, project_id)}/collections/{_collection_id(layer)}"
    feature = _feature(row)
    feature["links"] = [
        {"rel": "self", "type": GEOJSON, "href": _with(f"{href}/items/{feature_id}", _version(version))},
        {"rel": "collection", "type": "application/json", "href": _with(href, _version(version))},
    ]
    return JSONResponse(feature, media_type=GEOJSON, headers=_kept(version))
