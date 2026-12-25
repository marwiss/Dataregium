# This file was generated with the assistance of an AI coding tool.
"""The repositories' upkeep in the cleaner's round (ADR 0030, UL-48, fas 5.2).

The server keeps its repositories itself (``gc.auto=0``): each round it takes away what a deletion or an
interrupted making left (``.trash-*``, and ``.new-*`` and ``index-*`` older than an hour), and packs, one project at
a time, with a memory window and a time limit of its own (F293 a). What was written since the last round goes into a
pack at once (``--geometric``), which alone keeps the versions of a large model from lying whole beside each other. Once
a day, when nothing was written for an hour, the packs become one, where each version lies as its difference from the
next; what no ref reaches, such as the objects of a write whose transaction rolled back, goes then, being older than
that hour. Deltas are reused (no ``-f``): made anew, they take five times the room for whole files. Only a repository
that has had a file in parts (``repos.parts``) has them made anew, since each part would else lie whole again and again. A file larger than
``COMPARED`` lies whole, since the comparison holds four to five times the file in memory. A proposal's branch goes when its trial is no longer open (``open_among``): approved, or
replaced by a new trial, or gone with its topic; a conflict's branch when its ``Dataregium-Expires-At`` has passed.
What fails is logged and tried again in a later round.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from dataregium.logging import get_logger
from dataregium.repos.git import IN_PARTS, Git, GitError, conflict_ref, proposal_ref, remove_tree
from dataregium.repos.writer import trailers
from dataregium.timeutil import now_iso

if TYPE_CHECKING:
    from pathlib import Path

log = get_logger(__name__)

REPACK_SECONDS = 1800.0
WINDOW_MEMORY = "256m"  # what a repack may hold for its delta window, per thread (one thread)
COMPARED = "200m"  # the largest file whose versions are compared (core.bigFileThreshold)
FULL_SECONDS = 20 * 3600.0  # between two full packings of a repository: once a day
QUIET_SECONDS = 3600.0  # how long since the last write a full packing waits, so that no write is under way
PACKED = "dataregium-packed"  # the file in the repository whose time is that of its last full packing
LEFT_SECONDS = 3600.0  # how old a half-made repository is before it is taken away
_COUNT = re.compile(rb"^count: ([0-9]+)$", re.MULTILINE)


@dataclass
class Upkept:
    removed: int = 0  # folders a deletion or an interrupted making left
    repacked: int = 0  # what was new, into a pack
    packed_whole: int = 0  # the packs into one
    branches: int = 0  # the proposals' branches taken away
    conflicts: int = 0  # the conflicts' branches that expired


async def upkeep(git: Git, open_among: Callable[[list[str]], Awaitable[set[str]]] | None = None) -> Upkept:
    """One round of upkeep over every repository; ``open_among`` tells the proposals whose trials are open."""
    done = Upkept()
    for leftover in _leftovers(git.root):
        try:
            remove_tree(leftover)
            done.removed += 1
        except OSError:
            log.warning("project_repo_left", folder=leftover.name)
    for project_id in git.projects():
        repository = git.repository(project_id)
        try:
            if open_among is not None and (branches := await git.proposals(repository)):
                still = await open_among(sorted(branches))
                for proposal_id, commit in branches.items():
                    if proposal_id not in still:
                        await git.delete_ref(repository, proposal_ref(proposal_id), commit)
                        done.branches += 1
            now = now_iso()
            for conflict_id, commit in (await git.conflicts(repository)).items():
                expires_at = trailers(await git.message(repository, commit)).get("Expires-At")
                if expires_at is None or expires_at <= now:
                    await git.delete_ref(repository, conflict_ref(conflict_id), commit)
                    done.conflicts += 1
            counted = await git.run(repository, "count-objects", "-v")
            loose = _COUNT.search(counted)
            if loose is not None and int(loose.group(1)):
                await _repack(git, repository, "-d", "--geometric=2")
                done.repacked += 1
            elif _full_due(repository):
                anew = ("-f",) if (repository / IN_PARTS).exists() else ()
                await _repack(git, repository, "-A", "-d", "--unpack-unreachable=1.hour.ago", *anew)
                (repository / PACKED).touch()
                done.packed_whole += 1
        except GitError as exc:
            log.warning("project_repo_upkeep_failed", project_id=project_id, error=str(exc)[:200])
    return done


async def _repack(git: Git, repository: Path, *how: str) -> None:
    long = Git(git.root, git.executable, REPACK_SECONDS)
    limits = ("-c", f"pack.windowMemory={WINDOW_MEMORY}", "-c", f"core.bigFileThreshold={COMPARED}")
    await long.run(repository, *limits, "repack", "-q", *how)


def _full_due(repository: Path) -> bool:
    """Whether something was packed since the last full packing, a day ago or more, and nothing for an hour."""
    packs = [pack.stat().st_mtime for pack in (repository / "objects" / "pack").glob("*.pack")]
    if not packs:
        return False
    now = datetime.now(UTC).timestamp()
    marker = repository / PACKED
    last = marker.stat().st_mtime if marker.exists() else 0.0
    return max(packs) > last and now - last >= FULL_SECONDS and now - max(packs) >= QUIET_SECONDS


def _leftovers(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    now = datetime.now(UTC).timestamp()
    found = []
    for entry in root.iterdir():
        if not entry.is_dir():
            continue
        if entry.name.startswith(".trash-") or (
            entry.name.startswith((".new-", "index-")) and now - entry.stat().st_mtime > LEFT_SECONDS
        ):
            found.append(entry)
    return found
