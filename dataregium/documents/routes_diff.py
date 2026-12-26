# This file was generated with the assistance of an AI coding tool.
"""The difference between two IFC document versions: an extension of the Documents API (ADR 0021, OB-30).

``GET /documents/1.0/documents/{id}/versions/{index}/ifc-diff/{other_index}`` compares two versions of a document, or
with ``?other_document_id=`` a version of another document of a project the member is in, and
``GET /documents/1.0/documents/{id}/ifc-diff?a=&b=`` two sides of a document that are each a version or a commit of
its history (ADR 0030, fas 5.5), read out of the project's repository, element by element: what
the other has that this one lacks, what it lacks, and what differs, by GlobalId and path, as the worker
``dataregium.ifcgraph.diff`` finds it. Two versions of one document whose GlobalIds keep their STEP ids are compared
instance by instance too, and each element names the STEP ids brought to it (``by: "step"``, UL-48, fas 5.1); a
re-export, or two documents, are compared by GlobalId alone (``by: "guid"``). Each version's difference from the one
before it is kept with it (F300 d); any other is computed on request in a worker process and not stored.

``GET /documents/1.0/documents/{id}/versions/{index}/ifc-patch?from=`` is the difference as bytes: the STEP patch that makes
the one version of the other (``documents.patch_out``, F802 a).

``GET /documents/1.0/documents/{id}/ifc-history/{guid}`` is an element's history out of the kept ones: each version that
added, changed, removed or brought back the element with the GlobalId. The same bearer token as the Documents API.
"""

from __future__ import annotations

import gzip
import tempfile
from pathlib import Path as FilePath
from typing import Annotated, Any, Literal

import anyio
from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from dataregium.auth.dependencies import DocumentsPrincipal
from dataregium.deps import SettingsDep, StorageDep
from dataregium.documents import patch_out
from dataregium.documents.patch import IfcPatch
from dataregium.documents.routes_history import held_commit
from dataregium.documents.step import is_step
from dataregium.errors import CODE_NO_PATCH, ApiError
from dataregium.etag import matches
from dataregium.ids import is_uuid, normalize_guid
from dataregium.ifcgraph import histories
from dataregium.ifcgraph.service import IfcGraphDep, IfcGraphService
from dataregium.ifcgraph.worker_errors import Refused
from dataregium.repos.deps import GitDep
from dataregium.repos.git import Git
from dataregium.repos.reading import restore_record
from dataregium.storage import LocalStorage
from dataregium.store.documents.versions import DocumentsDep, VersionRecord

TAG = "IFC diff (extension)"

router = APIRouter(prefix="/documents/1.0", tags=[TAG])

DocumentId = Annotated[str, Path(alias="document_id", max_length=64)]
VersionIndex = Annotated[int, Path(alias="version_index", ge=1, le=1_000_000_000)]
OtherIndex = Annotated[int, Path(alias="other_index", ge=1, le=1_000_000_000)]
OtherDocument = Annotated[str | None, Query(alias="other_document_id", max_length=64)]
GUID = r"^[0-3][0-9A-Za-z_$]{21}$"  # an IFC GlobalId
#: A side of ``ifc-diff?a=&b=``: a version's index, or a commit's 40 hexadecimal characters.
Side = Annotated[str, Query(min_length=1, max_length=40, pattern=r"^(?:[0-9]{1,10}|[0-9a-f]{40})$")]


class IfcDiffMoved(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vector: list[float] = Field(description="How far it went, `[x, y, z]` in metres in the project's coordinates.")
    distance: float = Field(description="The vector's length, in metres.")
    turned: float = Field(description="How much it turned, in degrees.")


class _IfcDiffPair(BaseModel):
    model_config = ConfigDict(extra="forbid")

    old: str = Field(description="The GlobalId in `a`, also in `removed`.")
    new: str = Field(description="The GlobalId in `b`, also in `added`.")


class IfcDiffReplaced(_IfcDiffPair):
    why: Literal["place", "tag", "name"] = Field(
        description="`place`: the same class, place and shape; in a file whose GlobalIds are nearly all new also `tag`: "
        "the only one of its class with the Tag, and `name`: the only one of its class and name in the storey, which "
        "has no shape."
    )


class IfcDiffReplacedUnsure(_IfcDiffPair):
    why: Literal["shape", "moved", "name"] = Field(
        description="`shape`: another shape in nearly the same room; `moved`: the same shape at another place; `name`: "
        "in a file whose GlobalIds are nearly all new, the only one of its class and name in the storey."
    )
    shared: float | None = Field(
        description="How much of the room the two take up together both take up, 0 to 1; null when the same shape or "
        "the name is what paired them."
    )


class IfcDiffUnitScale(BaseModel):
    model_config = ConfigDict(extra="forbid")

    a: float | None = Field(None, description="Metres in one unit of length of a's file; none when it cannot be read.")
    b: float | None = Field(None, description="The same of b's file.")


class IfcDiffElement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    guid: str
    type: str
    name: str | None = None
    storey: str | None = None
    host: str | None = Field(None, description="Of an opening, a door or a window: the element it is in, by GlobalId.")
    step_ids: list[int] | None = Field(
        None,
        description="With `by` `step`: the STEP ids in b's file of the instances added or changed that were brought "
        "to this element (the element itself, or what it reaches), at most 1000.",
    )
    step_ids_count: int | None = Field(None, description="How many there were, when `step_ids` was cut.")
    step_ids_removed: list[int] | None = Field(
        None,
        description="With `by` `step`: the STEP ids in a's file of the instances removed (or, for a relationship, "
        "that let the element go) that were brought to this element, at most 1000.",
    )
    step_ids_removed_count: int | None = Field(
        None, description="How many there were, when `step_ids_removed` was cut."
    )


class IfcDiffAttribute(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(
        description="A direct attribute by its name, a property as `Pset.Property`, `ObjectPlacement` (the 4 by 4 "
        "matrix), `Representation` (a fingerprint of the shape), `Container` (the storey's GlobalId), `Type` (the "
        "type object's GlobalId), or `type` when the class changed."
    )
    old: Any = None
    new: Any = None


class IfcDiffChanged(IfcDiffElement):
    attributes: list[IfcDiffAttribute]
    moved: IfcDiffMoved | None = Field(None, description="How it went, when its place differs.")


class IfcDiffSide(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    version_index: int | None = Field(None, description="The version, unless the side is a commit that is none.")
    commit: str | None = Field(None, description="The side's commit, where the server keeps a repository.")


class IfcDiffLoose(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_id: int
    type: str | None = Field(None, description="The class as the schema writes it, such as `IfcOwnerHistory`.")
    side: Literal["a", "b"] = Field(description="The file the STEP id is in.")
    change: Literal["added", "removed", "changed"]
    objects: int | None = Field(None, description="In `shared`: how many objects reach the instance.")


class IfcDiffDangling(BaseModel):
    model_config = ConfigDict(extra="forbid")

    side: Literal["a", "b"] = Field(description="The file the reference is in.")
    step_id: int = Field(description="The instance that refers to what the file lacks.")
    entity: str = Field(description="Its class, such as `IfcRelDefinesByProperties`.")
    guid: str | None = Field(None, description="Its GlobalId, where it has one.")
    attribute: str | None = Field(None, description="The schema's name of the attribute the reference is in.")
    missing: int = Field(description="The STEP id the file lacks.")


class IfcDiffNameless(BaseModel):
    model_config = ConfigDict(extra="forbid")

    side: Literal["a", "b"] = Field(description="The file the object is in.")
    step_id: int
    type: str = Field(description="Its class.")


class IfcDiffUnread(BaseModel):
    model_config = ConfigDict(extra="forbid")

    side: Literal["a", "b"] = Field(description="The file the element is in.")
    guid: str | None = None
    type: str = Field(description="Its class.")
    what: list[str] = Field(description="Of `host`, `placement`, `properties`, `shape`, `storey` and `type`.")


class IfcDiff(BaseModel):
    model_config = ConfigDict(extra="forbid")

    by: Literal["step", "guid"] = Field(
        description="`step` when the versions are of one document and every GlobalId in both has the same STEP id in "
        "both, so that the instances were compared too; `guid` when one is a re-export, or for two documents, and "
        "the comparison is by GlobalId alone, without STEP ids."
    )
    a: IfcDiffSide = Field(description="This version, `{version_index}`.")
    b: IfcDiffSide = Field(description="The version compared with, `{other_index}`.")
    added: list[IfcDiffElement] = Field(description="Rooted entities only `b` has.")
    removed: list[IfcDiffElement] = Field(description="Rooted entities only `a` has.")
    changed: list[IfcDiffChanged] = Field(
        description="Rooted entities in both whose attributes differ, or, with `by` `step`, under which an instance "
        "changed (then perhaps with no attributes)."
    )
    unit_scale: IfcDiffUnitScale | None = Field(
        None, description="The files' units of length, which the numbers of an `ObjectPlacement` are in."
    )
    replaced: list[IfcDiffReplaced] = Field(
        default_factory=list,
        description="Parts removed and added again under another GlobalId: the same class, place and shape. They are "
        "in `added` and `removed` all the same.",
    )
    replaced_count: int | None = Field(None, description="How many there were, when `replaced` was cut at 10,000.")
    replaced_unsure: list[IfcDiffReplacedUnsure] | None = Field(
        None,
        description="Parts removed and added again that probably are one part though its shape or its place changed "
        "too, which a person has to say. In `added` and `removed` all the same. Only there when there are any.",
    )
    replaced_unsure_count: int | None = Field(None, description="How many there were, when `replaced_unsure` was cut.")
    undrawn: int | None = Field(
        None,
        description="How many elements were not looked at for `replaced_unsure`, as they are too many or cannot be "
        "drawn. Only there when there are any.",
    )
    same: int = Field(description="How many rooted entities are in both and the same.")
    truncated: bool = Field(description="True when a list had more than the server keeps (10,000).")
    unplaced: list[IfcDiffLoose] = Field(
        default_factory=list,
        description="With `by` `step`: instances added, removed or changed that no object reaches.",
    )
    unplaced_count: int | None = Field(None, description="How many there were, when `unplaced` was cut at 10,000.")
    shared: list[IfcDiffLoose] = Field(
        default_factory=list,
        description="With `by` `step`: instances that more than 100 objects reach, such as a style or a unit, "
        "brought to none of them.",
    )
    shared_count: int | None = Field(None, description="How many there were, when `shared` was cut at 10,000.")
    dangling: list[IfcDiffDangling] = Field(
        default_factory=list,
        description="References of either file to instances it lacks (F287 a: a version from before the server "
        "refused them); what they lack is compared as nothing. At most 1000.",
    )
    dangling_count: int | None = Field(None, description="How many there were, when `dangling` was cut.")
    nameless: list[IfcDiffNameless] | None = Field(
        None,
        description="Objects without a GlobalId that can be read, which are not compared. Only there when there are any.",
    )
    nameless_count: int | None = Field(None, description="How many there were, when `nameless` was cut.")
    unread: list[IfcDiffUnread] | None = Field(
        None,
        description="What of the compared elements could not be read, so that a difference may be missed, or be the "
        "reading's. Only there when there is any.",
    )
    unread_count: int | None = Field(None, description="How many there were, when `unread` was cut.")


class IfcHistoryStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_index: int
    version_number: str
    commit: str | None = Field(None, description="The version's commit, where the server keeps a repository.")
    date: str = Field(description="When the version was made, ISO 8601 in UTC.")
    author: str
    change: Literal["added", "removed", "changed", "returned"] = Field(
        description="`added` in the first version that has the element, `returned` when an earlier version removed it."
    )
    type: str
    name: str | None = None
    storey: str | None = None
    attributes: list[IfcDiffAttribute] = Field(
        description="For `changed`: what differs from the version before, as `ifc-diff` says it; empty when only an "
        "instance under the element does. For `returned`: compare the version with the last that had the element."
    )
    moved: IfcDiffMoved | None = Field(None, description="For `changed`: how it went, when its place differs.")


class IfcHistory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str
    guid: str
    steps: list[IfcHistoryStep] = Field(description="The versions that touched the element, the oldest first.")
    waiting: list[int] = Field(description="The versions not compared yet: ask again when the server has done so.")
    untold: list[int] = Field(
        description="The versions that say nothing of the element: the server could not compare them, or you do not see "
        "the version before."
    )


async def _version(documents: Any, user_id: str, document_id: str, version_index: int) -> VersionRecord:
    if not is_uuid(document_id):
        raise HTTPException(404, "Document version not found")
    record = await documents.version(
        user_id=user_id, document_id=normalize_guid(document_id), version_index=version_index
    )
    if record is None:
        raise HTTPException(404, "Document version not found")
    if not IfcGraphService.wants(record.file_name):
        raise HTTPException(400, f"Version {version_index} of {record.title} is not an IFC file")
    return record


@router.get(
    "/documents/{document_id}/versions/{version_index}/ifc-diff/{other_index}",
    summary="Compare two IFC document versions element by element",
    response_model=IfcDiff,
    response_model_exclude_none=True,
)
async def ifc_diff(
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    version_index: VersionIndex,
    other_index: OtherIndex,
    documents: DocumentsDep,
    ifcgraph: IfcGraphDep,
    settings: SettingsDep,
    git: GitDep,
    other_document_id: OtherDocument = None,
) -> IfcDiff:
    """What `other_index` (of this document, or of `other_document_id`) has that this version lacks, what it lacks,
    and what differs, by GlobalId and path. Computed on request; a large model takes a while. 404 when the BIM
    functions are off or a version is not yours, 400 when a version is not an IFC file."""
    if ifcgraph is None:
        raise HTTPException(404, "The BIM functions are off on this server")
    a = await _version(documents, principal.user_id, document_id, version_index)
    b = await _version(documents, principal.user_id, other_document_id or document_id, other_index)
    if a.document_id == b.document_id and a.version_index == b.version_index:
        raise HTTPException(400, "A version is compared with another one")
    report = await histories.kept(ifcgraph, a, b)
    if report is None:
        for record in (a, b):  # an old version's file, read back out of git (F94 c)
            await restore_record(git, ifcgraph.storage, record)
        try:
            report = await ifcgraph.diff(
                a=(a.storage_key, a.file_name), b=(b.storage_key, b.file_name), by_guid=a.document_id != b.document_id
            )
        except (RuntimeError, Refused) as exc:
            raise HTTPException(400, f"The comparison could not be made: {exc}") from None
    return IfcDiff(
        a=IfcDiffSide(document_id=a.document_id, version_index=a.version_index, commit=a.commit),
        b=IfcDiffSide(document_id=b.document_id, version_index=b.version_index, commit=b.commit),
        **report,
    )


_making = anyio.CapacityLimiter(2)  # the patches made at once
_NO_PATCH = {
    "too_large": "The patch would be larger than the file, or than the server makes",
    "too_many_lines": "The versions differ in more instances than the server puts in a patch",
    "not_exact": "A patch cannot give this version byte for byte, such as when the file was written anew",
}


def _made(storage: LocalStorage, before: VersionRecord, after: VersionRecord) -> bytes:
    with storage.open_read(before.storage_key) as a, storage.open_read(after.storage_key) as b:
        patch = patch_out.make(a, b, document_id=before.document_id, version_index=before.version_index)
    if patch["result_sha256"] != after.sha256 or patch["base"]["sha256"] != before.sha256:
        raise patch_out.NoPatch("not_exact")
    return patch_out.written(patch, after.size_in_bytes)


@router.get(
    "/documents/{document_id}/versions/{version_index}/ifc-patch",
    summary="Get an IFC version as what differs from another version's bytes",
    response_model=IfcPatch,
    responses={
        304: {"description": "The client's `If-None-Match` names this version's bytes."},
        409: {
            "description": "`no_patch`, with `reason`: `too_large`, `too_many_lines` or `not_exact`. Fetch the file."
        },
    },
)
async def ifc_patch(
    request: Request,
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    version_index: VersionIndex,
    documents: DocumentsDep,
    storage: StorageDep,
    git: GitDep,
    base: Annotated[int, Query(alias="from", ge=1, le=1_000_000_000, description="The version the client has.")],
) -> Response:
    """The STEP patch (`GET /documents/1.0/ifc-patch/schema`) that makes this version of the version `from` of the same
    document, for a client that holds that one. Its `result_sha256` is this version's, and the `ETag`. 404 when
    either version is missing or not yours, 400 when one is not IFC in STEP."""
    before = await _version(documents, principal.user_id, document_id, base)
    after = await _version(documents, principal.user_id, document_id, version_index)
    if before.version_index == after.version_index:
        raise HTTPException(400, "A version is compared with another one")
    if not is_step(before.file_name) or not is_step(after.file_name):
        raise HTTPException(400, "Both versions must be IFC files in STEP")
    headers = {
        "ETag": f'"{after.sha256}"',
        "Cache-Control": "private, no-cache",
        "Vary": "Authorization, Accept-Encoding",
    }
    if matches(request.headers.get("if-none-match"), headers["ETag"]):
        return Response(status_code=304, headers=headers)
    for record in (before, after):  # an old version's file, read back out of git (F94 c)
        await restore_record(git, storage, record)
    try:
        content = await anyio.to_thread.run_sync(_made, storage, before, after, limiter=_making)
    except patch_out.NoPatch as none:
        raise ApiError(409, _NO_PATCH[none.reason], code=CODE_NO_PATCH, details={"reason": none.reason}) from None
    if "gzip" in request.headers.get("accept-encoding", "").lower():
        content = await anyio.to_thread.run_sync(gzip.compress, content, 5, limiter=_making)
        headers["Content-Encoding"] = "gzip"
    return Response(content, media_type="application/json", headers=headers)


async def _side(
    documents: Any,
    git: Git | None,
    storage: LocalStorage,
    user_id: str,
    latest: VersionRecord,
    value: str,
    folder: FilePath,
) -> tuple[IfcDiffSide, tuple[str, str] | FilePath]:
    """A side of the comparison: a version of the document, or a commit of its history read out of the repository
    into ``folder``; 404 for a commit that is not the project's or does not hold the document."""
    if len(value) < 40:
        record = await _version(documents, user_id, latest.document_id, int(value))
        await restore_record(git, storage, record)  # an old version's file, read back out of git (F94 c)
        side = IfcDiffSide(document_id=record.document_id, version_index=record.version_index, commit=record.commit)
        return side, (record.storage_key, record.file_name)
    found_git, repository, where, version_index = await held_commit(documents, git, user_id, latest, value)
    target = folder / f"{value}.ifc"
    await found_git.blob_to(repository, value, where, target)
    return IfcDiffSide(document_id=latest.document_id, version_index=version_index, commit=value), target


@router.get(
    "/documents/{document_id}/ifc-diff",
    summary="Compare two versions or commits of an IFC document element by element",
    response_model=IfcDiff,
    response_model_exclude_none=True,
)
async def ifc_diff_of_sides(
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    documents: DocumentsDep,
    ifcgraph: IfcGraphDep,
    git: GitDep,
    a: Side,
    b: Side,
) -> IfcDiff:
    """What `b` has that `a` lacks, what it lacks, and what differs, where each is a version's index or a commit of
    the document's history (`GET …/history`): an upload as it came, a trial's file, an upload that did not merge.
    404 when the BIM functions are off, the document is not yours, or a commit is not the document's; 400 when the
    document is not an IFC file or the two sides are one."""
    if ifcgraph is None:
        raise HTTPException(404, "The BIM functions are off on this server")
    if a == b:
        raise HTTPException(400, "A side is compared with another one")
    if not is_uuid(document_id):
        raise HTTPException(404, "Document not found")
    latest = await documents.latest(user_id=principal.user_id, document_id=normalize_guid(document_id))
    if latest is None:
        raise HTTPException(404, "Document not found")
    if not IfcGraphService.wants(latest.file_name):
        raise HTTPException(400, f"{latest.title} is not an IFC file")
    with tempfile.TemporaryDirectory(prefix="ifcdiff-sides-") as folder:
        storage = ifcgraph.storage
        side_a, input_a = await _side(documents, git, storage, principal.user_id, latest, a, FilePath(folder))
        side_b, input_b = await _side(documents, git, storage, principal.user_id, latest, b, FilePath(folder))
        if side_a.commit is not None and side_a.commit == side_b.commit:
            raise HTTPException(400, "A side is compared with another one")
        try:
            report = await ifcgraph.diff(a=input_a, b=input_b)
        except (RuntimeError, Refused) as exc:
            raise HTTPException(400, f"The comparison could not be made: {exc}") from None
    return IfcDiff(a=side_a, b=side_b, **report)


@router.get(
    "/documents/{document_id}/ifc-history/{guid}",
    summary="An element's history through the versions of an IFC document",
    response_model=IfcHistory,
    response_model_exclude_none=True,
)
async def ifc_history(
    principal: DocumentsPrincipal,
    document_id: DocumentId,
    guid: Annotated[str, Path(pattern=GUID)],
    documents: DocumentsDep,
    ifcgraph: IfcGraphDep,
) -> IfcHistory:
    """Each version that added, changed, removed or brought back the element with the GlobalId, among the latest 500.
    `steps` is empty for one that no version has. 404 when the document is not yours, or the server lacks the BIM
    functions or keeps its own data elsewhere than in PostgreSQL."""
    if ifcgraph is None or ifcgraph.postgres is None:
        raise HTTPException(404, "This server keeps no history of elements")
    latest = None
    if is_uuid(document_id):
        latest = await documents.latest(user_id=principal.user_id, document_id=normalize_guid(document_id))
    if latest is None:
        raise HTTPException(404, "Document not found")
    found = await histories.of_element(ifcgraph, user_id=principal.user_id, document_id=latest.document_id, guid=guid)
    return IfcHistory(document_id=latest.document_id, guid=guid, **found)
