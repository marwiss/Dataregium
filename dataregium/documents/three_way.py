# This file was generated with the assistance of an AI coding tool.
"""A file merged with the versions since its base by IFC Three-Way Merge (ADR 0030, UL-48, F227 b): an upload on an
older base (fas 5.3) and a change set approved on one (fas 5.4) go the same way.

``merged`` gives the merged file, or 412 ``version_conflict`` with the merge's conflicts in the approval's form, or
with ``["*"]`` when the files cannot be merged as they are; the body has ``conflicts``, ``conflict_details`` and
``merge`` at its top level; or 422 ``dangling_reference`` with ``origin: "merge"`` when the merged file refers to
instances it does not have (F287 a, SA-281), or 412 with ``origin: "merge"`` and ``op: "tie"`` rows when it gives an
object twice what it may have once though neither side did (F288 a, SA-284, ``dataregium.ifcgraph.ties``). An upload written anew with new ids is aligned to base first (B-102). The upload's new
instances are renumbered past main's highest id, the actors both sides made alike stand once
(``collapse_identities``), and ``renumbering`` says where each id went, with what the safety net moved after it, so
that a client can follow its elements (SA-99).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import anyio
from fastapi import HTTPException

from dataregium.documents import dangling
from dataregium.documents.schemas import DocumentMetadataEntry
from dataregium.documents.step import ALL, MAX_LISTED, IdSet, Protection, scan
from dataregium.errors import CODE_VERSION_CONFLICT, ApiError
from dataregium.logging import get_logger
from dataregium.repos import threeway
from dataregium.repos.conflicts import details as conflict_details
from dataregium.repos.merge import PREPROCESSOR, collapse_identities, emptied, shape, write_file_name
from dataregium.repos.reading import restore_record

if TYPE_CHECKING:
    from pathlib import Path

    from dataregium.ifcgraph.service import IfcGraphService
    from dataregium.storage import LocalStorage
    from dataregium.store.documents.versions import VersionRecord

log = get_logger(__name__)

EVERYTHING = "*"  # the files cannot be merged as they are: anything may collide


@dataclass(frozen=True)
class ThreeWay:
    """The merged file, in the merge's folder, and how the upload's ids moved: as the alignment put them
    (``aligned_ids``, B-102), then as the merge renumbered them (``moved``), and an actor main had already went into
    main's (``collapsed``). ``encodings`` are what the merge read each file with (F223 c), ``reencoded`` the strings it
    wrote in another form, and ``aligned`` the alignment's counts."""

    path: Path
    moved: dict[int, int] = field(default_factory=dict)
    collapsed: dict[int, int] = field(default_factory=dict)
    aligned_ids: dict[int, int] = field(default_factory=dict)
    aligned: dict[str, Any] | None = None
    encodings: dict[str, dict[str, Any]] = field(default_factory=dict)
    reencoded: int = 0
    resolved: int = 0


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
    try:
        done = await threeway.merge(
            base=paths[0],
            ours=paths[2],
            theirs=paths[1],
            folder=folder,
            storage=storage.root,
            seconds=settings.ifcmerge_timeout_seconds,
            memory_mb=settings.ifcmerge_memory_mb,
            id_floor=int(latest.max_step_id or 0),  # the document's history, not only the three files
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
        main = await anyio.to_thread.run_sync(shape, paths[1])
        keys, listed = await conflict_details(
            ifcgraph,
            done.conflicts,
            schema=str(main.schema),
            files=((based.storage_key, based.file_name), (latest.storage_key, latest.file_name), ours),
            guids={step_id: guid for guid, step_id in main.global_ids.items()},
            latest_index=latest.version_index,
            upload_ids=done.aligned is None,
        )
        raise ApiError(
            412,
            f"{what} builds on version {based.version_index}, and what it changes collides with what version "
            f"{latest.version_index} changed",
            code=CODE_VERSION_CONFLICT,
            details={"conflicts": keys or [EVERYTHING], "conflict_details": listed, "merge": where},
        )
    if await anyio.to_thread.run_sync(emptied, done.path):  # an exit 0 is not taken on trust
        log.warning("ifc3way_emptied_an_instance", project_id=project_id)
        raise not_as_text("the merge left a complex instance empty")
    collapsed = await anyio.to_thread.run_sync(collapse_identities, done.path, paths[1])
    await anyio.to_thread.run_sync(write_file_name, done.path, done.path, {PREPROCESSOR: threeway.WRITTEN_BY})
    items, count = await anyio.to_thread.run_sync(dangling.checked, done.path, paths[0], paths[1])
    if count:  # F287 a: the merge refers to what it lacks; the client merges with the latest itself
        log.warning("ifc3way_dangling", project_id=project_id, count=count)
        raise dangling.refused(items, count, "merge", merge=where)
    try:
        tied = await ifcgraph.ties(done.path, paths[1], paths[2])
    except RuntimeError as exc:  # the merge stands unchecked, as a check that cannot run refuses nothing
        log.warning("ifc3way_ties_failed", project_id=project_id, error=str(exc)[:200])
        tied = []
    if tied:  # F288 a: each side kept a rule the merged file breaks, such as one property set given twice
        listed = [{**row, "path": None, "version_index": latest.version_index} for row in tied]
        raise ApiError(
            412,
            f"{what} builds on version {based.version_index}, and with what version {latest.version_index} "
            "changed it would give an object twice what it may have once",
            code=CODE_VERSION_CONFLICT,
            details={
                "conflicts": list(dict.fromkeys(row["key"] for row in listed)),
                "conflict_details": listed,
                "merge": where,
                "origin": "merge",
            },
        )
    return ThreeWay(
        path=done.path,
        moved=dict(done.renumbered),
        collapsed=collapsed,
        aligned_ids=done.align_map,
        aligned=done.aligned,
        encodings=done.encodings,
        reencoded=done.reencoded,
        resolved=done.resolved,
    )


def renumbering(ours: Path, merge: ThreeWay, after: Protection) -> tuple[list[tuple[int, int]], int]:
    """The ids of the file at ``ours`` that are not where they were in the version: moved by the alignment and the merge, and
    then by the safety net (``after``), as ``(id in ours, id in the version)``, the first ``MAX_LISTED`` in order, and how many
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
    for index in range(len(found.bits)):
        byte = found.bits[index]
        if not byte:
            continue
        for bit in range(8):
            old = index * 8 + bit
            if not byte >> bit & 1:
                continue
            step = merge.aligned_ids.get(old, old)  # where the alignment put it, if the upload was aligned
            moved = merge.moved.get(step, step)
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
    if merge.resolved:  # the owner histories the merge settled for main by itself
        entries.append(
            DocumentMetadataEntry(name="ifc_merge_resolved", value=[str(merge.resolved)], data_type="integer32")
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
