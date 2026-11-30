# This file was generated with the assistance of an AI coding tool.
"""A file merged with the versions since its base by ifcmerge (ADR 0030, UL-48): an upload on an older base (fas 5.3)
and a change set approved on one (fas 5.4) go the same way.

``merged`` gives the merged file, or 412 ``version_conflict`` with ifcmerge's conflicts in the approval's form and the
placements both sides moved (F201 b), or with ``["*"]`` when the files cannot be merged as text; the body has
``conflicts``, ``conflict_details`` and ``merge`` at its top level. A complex instance both sides changed, and a
merged file with an instance left empty, are ``["*"]`` too, since ifcmerge has been seen to empty a complex instance
without a word. ifcmerge moves the other side's new instances up
past main's highest id (``--prioritise-local``), the actors both sides made alike stand once
(``collapse_identities``), and ``renumbering`` says where each one went, with what the safety net moved after it, so
that a client can follow its new elements (SA-99).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import anyio
from fastapi import HTTPException

from opencde.documents.schemas import DocumentMetadataEntry
from opencde.documents.step import ALL, MAX_LISTED, IdSet, Protection, scan
from opencde.errors import CODE_VERSION_CONFLICT, ApiError
from opencde.logging import get_logger
from opencde.repos import threeway
from opencde.repos.conflicts import details as conflict_details
from opencde.repos.merge import (
    MergeError,
    Shape,
    Unmergeable,
    changed_twice,
    collapse_identities,
    emptied,
    inputs,
    merge,
    shape,
    why_not,
)
from opencde.repos.reading import restore_record

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from opencde.ifcgraph.service import IfcGraphService
    from opencde.storage import LocalStorage
    from opencde.store.documents.versions import VersionRecord

log = get_logger(__name__)

EVERYTHING = "*"  # the files cannot be merged as text: anything may collide


@dataclass(frozen=True)
class ThreeWay:
    """The merged file, in the merge's folder, and how the other side's ids moved: those above ``above``, the base's
    highest, went up by ``offset``, main's highest less the base's (ifcmerge), or each as ``moved`` says (IFC
    Three-Way Merge), and an actor main had already went into main's (``collapsed``). ``encodings`` are what IFC
    Three-Way Merge read each file with (F223 c), and ``reencoded`` the strings it wrote in another form."""

    path: Path
    above: int
    offset: int
    collapsed: dict[int, int] = field(default_factory=dict)
    moved: dict[int, int] | None = None
    #: An upload written anew and aligned to base first (B-102): each of its ids as the alignment moved it,
    #: which ``moved`` then takes on, and the alignment's counts.
    aligned_ids: dict[int, int] = field(default_factory=dict)
    aligned: dict[str, Any] | None = None
    encodings: dict[str, dict[str, Any]] = field(default_factory=dict)
    reencoded: int = 0


async def merged(
    *,
    ifcgraph: IfcGraphService,
    storage: LocalStorage,
    what: str,
    project_id: str,
    based: VersionRecord,
    latest: VersionRecord,
    ours: tuple[str, str],
    folder: Path,
) -> ThreeWay:
    """Merge ``ours`` (a stored file's key and name: the upload, or the trial's file) built on ``based`` with
    ``latest``, in ``folder``; ``what`` names it in the answers ("The upload")."""
    for version in (based, latest):  # an old base's file, read back out of git (F94 c)
        await restore_record(ifcgraph.git, storage, version)
    paths = (storage.path(based.storage_key), storage.path(latest.storage_key), storage.path(ours[0]))
    shapes = [await anyio.to_thread.run_sync(shape, path) for path in paths]
    where = {"base_version_index": based.version_index, "latest_version_index": latest.version_index}

    def not_as_text(reason: str) -> ApiError:
        return ApiError(
            412,
            f"{what} builds on version {based.version_index}, and the document's latest version is "
            f"{latest.version_index}: {reason}, so it cannot be merged",
            code=CODE_VERSION_CONFLICT,
            details={"conflicts": [EVERYTHING], "conflict_details": [], "merge": where},
        )

    settings = ifcgraph.settings
    if settings.merge_engine == "ifc3way":
        return await _by_ifc3way(
            ifcgraph, storage, what, project_id, (based, latest, ours), folder, paths, shapes, not_as_text
        )
    if (reason := why_not(*shapes)) is not None:
        raise not_as_text(reason)
    given = await anyio.to_thread.run_sync(inputs, folder, *paths)
    try:
        moved = await anyio.to_thread.run_sync(changed_twice, *given.paths)
    except Unmergeable as exc:
        raise not_as_text(str(exc)) from None
    try:
        done = await merge(
            perl=settings.perl_path,
            ifcmerge=str(settings.ifcmerge_path),
            base=given.paths[0],
            theirs=given.paths[1],
            ours=given.paths[2],
            folder=folder,
            seconds=settings.ifcmerge_timeout_seconds,
            memory_mb=settings.ifcmerge_memory_mb,
        )
    except MergeError as exc:
        log.warning("ifcmerge_failed", project_id=project_id, error=str(exc)[:200])
        raise HTTPException(500, f"{what} could not be merged") from None
    conflicts = done.conflicts + moved
    if conflicts or done.path is None:
        guids = {step_id: guid for guid, step_id in shapes[1].global_ids.items()}
        keys, listed = await conflict_details(
            ifcgraph,
            conflicts,
            schema=str(shapes[1].schema),
            files=((based.storage_key, based.file_name), (latest.storage_key, latest.file_name), ours),
            guids=guids,
            latest_index=latest.version_index,
        )
        raise ApiError(
            412,
            f"{what} builds on version {based.version_index}, and what it changes collides with what version "
            f"{latest.version_index} changed",
            code=CODE_VERSION_CONFLICT,
            details={"conflicts": keys or [EVERYTHING], "conflict_details": listed, "merge": where},
        )
    if await anyio.to_thread.run_sync(emptied, done.path):  # ifcmerge's exit 0 is not taken on trust
        log.warning("ifcmerge_emptied_an_instance", project_id=project_id)
        raise not_as_text("the merge left a complex instance empty")
    collapsed = await anyio.to_thread.run_sync(collapse_identities, done.path, given.paths[1])
    base, main, _ = given.highest
    return ThreeWay(path=done.path, above=base, offset=max(main - base, 0), collapsed=collapsed)


async def _by_ifc3way(
    ifcgraph: IfcGraphService,
    storage: LocalStorage,
    what: str,
    project_id: str,
    sides: tuple[VersionRecord, VersionRecord, tuple[str, str]],
    folder: Path,
    paths: tuple[Path, Path, Path],
    shapes: list[Shape],
    not_as_text: Callable[[str], ApiError],
) -> ThreeWay:
    """The merge by IFC Three-Way Merge (``repos.threeway``, ``OPENCDE_MERGE_ENGINE=ifc3way``): its conflicts in the
    approval's form, a file it cannot merge as it is as ``["*"]``, and its renumbering as it reports it."""
    based, latest, ours = sides
    settings = ifcgraph.settings
    try:
        done = await threeway.merge(
            base=paths[0],
            ours=paths[2],
            theirs=paths[1],
            folder=folder,
            storage=storage.root,
            seconds=settings.ifcmerge_timeout_seconds,
            memory_mb=settings.ifcmerge_memory_mb,
        )
    except threeway.ThreeWayError as exc:
        log.warning("ifc3way_failed", project_id=project_id, error=str(exc)[:200])
        raise HTTPException(500, f"{what} could not be merged") from None
    if done.whole is not None:
        raise not_as_text(done.whole)
    replaced = {side: int(found.get("replaced") or 0) for side, found in done.encodings.items()}
    if any(replaced.values()):  # F223 c: kept as U+FFFD, and said
        log.warning("ifc3way_replaced_bytes", project_id=project_id, **replaced)
    if done.conflicts or done.path is None:
        guids = {step_id: guid for guid, step_id in shapes[1].global_ids.items()}
        keys, listed = await conflict_details(
            ifcgraph,
            done.conflicts,
            schema=str(shapes[1].schema),
            files=((based.storage_key, based.file_name), (latest.storage_key, latest.file_name), ours),
            guids=guids,
            latest_index=latest.version_index,
            upload_ids=done.aligned is None,
        )
        raise ApiError(
            412,
            f"{what} builds on version {based.version_index}, and what it changes collides with what version "
            f"{latest.version_index} changed",
            code=CODE_VERSION_CONFLICT,
            details={
                "conflicts": keys or [EVERYTHING],
                "conflict_details": listed,
                "merge": {"base_version_index": based.version_index, "latest_version_index": latest.version_index},
            },
        )
    if await anyio.to_thread.run_sync(emptied, done.path):  # an exit 0 is not taken on trust
        log.warning("ifc3way_emptied_an_instance", project_id=project_id)
        raise not_as_text("the merge left a complex instance empty")
    collapsed = await anyio.to_thread.run_sync(collapse_identities, done.path, paths[1])
    return ThreeWay(
        path=done.path,
        above=0,
        offset=0,
        collapsed=collapsed,
        moved=dict(done.renumbered),
        aligned_ids=done.align_map,
        aligned=done.aligned,
        encodings=done.encodings,
        reencoded=done.reencoded,
    )


def renumbering(ours: Path, merge: ThreeWay, after: Protection) -> tuple[list[tuple[int, int]], int]:
    """The ids of the file at ``ours`` that are not where they were in the version: moved by ifcmerge, and then by the
    safety net (``after``), as ``(id in ours, id in the version)``, the first ``MAX_LISTED`` in order, and how many
    there are. Should the safety net have moved more than it lists, the count alone is given, as the rest is not known.
    Blocking: run it in a thread."""
    found = IdSet()
    with ours.open("rb") as stream:
        scan(stream, ALL, into=found)
    netted = dict(after.renumbered)
    if after.renumbered_count > len(after.renumbered):
        netted = {}
    pairs: list[tuple[int, int]] = []
    count = 0
    start = (merge.above + 1) >> 3
    for index in range(start, len(found.bits)):
        byte = found.bits[index]
        if not byte:
            continue
        for bit in range(8):
            old = index * 8 + bit
            if not byte >> bit & 1 or old <= merge.above:
                continue
            step = merge.aligned_ids.get(old, old)  # where the alignment put it, if the upload was aligned
            moved = merge.moved.get(step, step) if merge.moved is not None else old + merge.offset
            moved = merge.collapsed.get(moved, moved)
            new = netted.get(moved, moved)
            if new != old:
                count += 1
                if len(pairs) < MAX_LISTED:
                    pairs.append((old, new))
    if after.renumbered_count > len(after.renumbered):
        return [], max(count, after.renumbered_count)
    return pairs, count


def encodings_metadata(merge: ThreeWay) -> list[DocumentMetadataEntry]:
    """What IFC Three-Way Merge read each file with (F223 c, SA-195): ``ifc_merge_encodings``, one JSON object per
    input, ``{side, encoding, certain, mixed, replaced}``, where ``certain`` false is a guessed encoding and
    ``replaced`` the bytes kept as U+FFFD; ``ifc_merge_reencoded``, the strings written in another form; and
    ``ifc_merge_aligned``, the counts of an upload written anew and aligned to base (B-102, SA-196):
    ``{pairs: {globalId, references, loose}, unpaired: {base, side}, blocked: {base, side}}``."""
    import json

    if not merge.encodings:
        return []
    values = [
        json.dumps({"side": side, **{k: found.get(k) for k in ("encoding", "certain", "mixed", "replaced")}})
        for side in ("base", "ours", "theirs")
        if isinstance(found := merge.encodings.get(side), dict)
    ]
    entries = [DocumentMetadataEntry(name="ifc_merge_encodings", value=values, data_type="string")]
    if merge.reencoded:
        entries.append(
            DocumentMetadataEntry(name="ifc_merge_reencoded", value=[str(merge.reencoded)], data_type="integer32")
        )
    if merge.aligned is not None:  # SA-196: present only when the upload was aligned
        entries.append(
            DocumentMetadataEntry(name="ifc_merge_aligned", value=[json.dumps(merge.aligned)], data_type="string")
        )
    return entries


def renumbered_metadata(pairs: list[tuple[int, int]], count: int) -> list[DocumentMetadataEntry]:
    """The ids that moved, as ``old>new``, the first ``MAX_LISTED``, and their number beyond: the client fetches the
    version again (SA-103)."""
    entries = []
    if pairs:
        entries.append(
            DocumentMetadataEntry(
                name="ifc_renumbered", value=[f"{old}>{new}" for old, new in pairs], data_type="string"
            )
        )
    if count > len(pairs):
        entries.append(DocumentMetadataEntry(name="ifc_renumbered_count", value=[str(count)], data_type="integer32"))
    return entries
