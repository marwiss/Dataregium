# This file was generated with the assistance of an AI coding tool.
"""The geometry of an IFC document version as glTF: an extension of the Documents API (OB-37).

``GET /documents/1.0/documents/{id}/versions/{index}/ifc-geometry`` answers with a binary glTF (``.glb``) of the
version's products, built from the geometry records IFC-DB's worker wrote, in tier 3 when the version was converted and in tier 2
the first time anyone asks, from the file alone (``ifcgraph/extracts.py``; 409 until then): every
shared mesh once and a node per product that instances it, under one node per storey. ``lod=box`` gives the
products' boxes instead, a few bytes each; ``classes`` (IFC classes, comma-separated) and ``storey`` (a GlobalId)
pick the products. The file is built the first time it is asked for and kept; the ``ETag`` names the model and the
filters, so a client that sends ``If-None-Match`` gets ``304`` when it already has it. The same bearer token as the
Documents API; a member of the project reads it.
"""

from __future__ import annotations

import re
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from fastapi.responses import FileResponse

from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import SettingsDep
from dataregium.errors import CODE_CONFLICT, ApiError, wrong_field
from dataregium.ids import is_uuid
from dataregium.ifcgraph import extracts
from dataregium.ifcgraph.gltf import LODS
from dataregium.ifcgraph.service import STATE_DONE, STATE_FAILED, IfcGraphDep
from dataregium.store.documents.versions import DocumentsDep

TAG = "IFC geometry (extension)"
MEDIA_TYPE = "model/gltf-binary"
MAX_CLASSES = 50
_CLASS = re.compile(r"^Ifc[A-Za-z0-9]{1,60}$")
_GUID = re.compile(r"^[0-9A-Za-z_$]{22}$")

router = APIRouter(prefix="/documents/1.0", tags=[TAG])

DocumentId = Annotated[str, Path(alias="document_id", max_length=64)]
VersionIndex = Annotated[int, Path(alias="version_index", ge=1, le=1_000_000_000)]
Lod = Annotated[str, Query(description="`full` (the meshes) or `box` (a box per product).", max_length=8)]
Classes = Annotated[
    str | None, Query(description="IFC classes to keep, comma-separated, such as `IfcWall,IfcSlab`.", max_length=2000)
]
Storey = Annotated[str | None, Query(description="The GlobalId of the storey whose products to keep.", max_length=22)]


def _classes(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    names = tuple(sorted({name.strip() for name in value.split(",") if name.strip()}))
    if len(names) > MAX_CLASSES or any(not _CLASS.match(name) for name in names):
        raise wrong_field(f"classes is up to {MAX_CLASSES} IFC class names, comma-separated", "classes")
    return names


@router.get(
    "/documents/{document_id}/versions/{version_index}/ifc-geometry",
    summary="The geometry of an IFC document version as binary glTF",
    response_class=FileResponse,
    responses={
        200: {"content": {MEDIA_TYPE: {}}, "description": "The `.glb`; `ETag` names the model and the filters."},
        304: {"description": "The client's `If-None-Match` matches."},
        404: {
            "description": "Not a version of yours, not an IFC file, the geometry off, or no geometry for it (the "
            "geometry pass failed, with `reason` `final` in tier 2, or the version was converted before it existed)."
        },
        409: {
            "description": "The geometry is being read from the file, or the version converted (`reason` `not_ready`); "
            "try again after `Retry-After` seconds."
        },
    },
)
async def ifc_geometry(
    request: Request,
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    version_index: VersionIndex,
    documents: DocumentsDep,
    ifcgraph: IfcGraphDep,
    settings: SettingsDep,
    lod: Lod = "full",
    classes: Classes = None,
    storey: Storey = None,
) -> Response:
    """The products of the version as glTF 2.0 binary, in metres, with the model turned Y up (IFC's Z up is kept in
    each product's own matrix). Every node is named by its product's GlobalId and carries its class, STEP id and
    storey in `extras`; the storey nodes are named by the storey's GlobalId. In tier 2 `extras` has the product's `name`
    too, and a storey's its `name` and `elevation` in metres."""
    if ifcgraph is None or not settings.geometry_on:
        raise HTTPException(404, "The geometry is off on this server")
    if lod not in LODS:
        raise wrong_field(f"lod is one of {', '.join(LODS)}", "lod")
    if storey is not None and not _GUID.match(storey):
        raise wrong_field("storey is a GlobalId of 22 characters", "storey")
    chosen = _classes(classes)
    if extracts.serves(ifcgraph):  # tier 2: from the file, without a graph
        record = await extracts.version_of(
            ifcgraph, user_id=principal.user_id, document_id=document_id, version_index=version_index
        )
        path, tag, made = await extracts.geometry(ifcgraph, record, lod=lod, classes=chosen, storey=storey)
        return _answer(request, path, f"{made}-{tag}", f"{document_id}-v{version_index}-{lod}.glb")
    if not is_uuid(document_id):
        raise HTTPException(404, "Document version not found")
    model = await ifcgraph.conversions.for_member(
        user_id=principal.user_id, document_id=document_id, version_index=version_index
    )
    if model is None:
        if await documents.version(user_id=principal.user_id, document_id=document_id, version_index=version_index):
            raise HTTPException(404, "This version has no IFC graph: it is not an IFC file, or came before the module")
        raise HTTPException(404, "Document version not found")
    if model["state"] == STATE_FAILED:
        raise HTTPException(404, "This version has no geometry: its conversion failed")
    if model["state"] != STATE_DONE or model.get("spatial_pending"):
        raise ApiError(
            409,
            "The version is still being converted; try again shortly",
            code=CODE_CONFLICT,
            headers={"Retry-After": str(extracts.RETRY_SECONDS)},
            details={"reason": "not_ready"},
        )
    if not model.get("geometry_key"):
        raise HTTPException(404, "This version has no geometry: its geometry pass failed, or came before it")
    try:
        built = await ifcgraph.geometry(model_id=str(model["id"]), lod=lod, classes=chosen, storey=storey)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    if built is None:
        raise HTTPException(404, "This version has no geometry")
    path, tag = built
    return _answer(request, path, f"{model['id']}-{tag}", f"{document_id}-v{version_index}-{lod}.glb")


def _answer(request: Request, path: FilePath, tag: str, file_name: str) -> Response:
    etag = f'"{tag}"'
    headers = {"ETag": etag, "Cache-Control": "private, max-age=3600", "Vary": "Authorization"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return FileResponse(path, media_type=MEDIA_TYPE, filename=file_name, headers=headers)
