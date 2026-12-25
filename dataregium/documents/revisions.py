# This file was generated with the assistance of an AI coding tool.
"""Information containers' revisions and journal in PostgreSQL (ADR 0035, B-105, F233 a, F238 a; step 10 b).

A container's latest revision is in one of three states. Work in progress (``wip``) takes new versions; ``shared``
and ``published`` never change, so that a version added to either opens a new revision in ``wip`` (K10, K13). A
revision is shared after its check and review (K11) and published after approval (K12); its code follows the
project's revision rule, ``P01`` when shared and ``C01`` when published. Every move is a row in the journal with who,
when, the outcome and the reason (K7), and a shared or published revision whose version has a commit gets an
annotated tag on it (F238 a), so that exactly what was approved can be had back.

The functions run inside the caller's transaction; the document's row is locked first, so that two moves of the same
container wait for each other.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from dataregium.documents import requirements
from dataregium.documents.containers import RevisionRule, Template
from dataregium.ids import new_id
from dataregium.logging import get_logger
from dataregium.repos.git import Git, GitError, Person
from dataregium.repos.writer import clean
from dataregium.timeutil import now_iso

if TYPE_CHECKING:
    from dataregium.postgres.database import Postgres, Tx

log = get_logger(__name__)

WIP, SHARED, PUBLISHED = "wip", "shared", "published"
STATES = (WIP, SHARED, PUBLISHED)
TAG_PREFIX = "containers/"

DOCUMENT_LOCK = "SELECT project_id FROM documents WHERE document_id = $1 FOR UPDATE"
LATEST = """
SELECT r.id, r.number, r.code, r.status, r.state FROM document_revisions r
WHERE r.document_id = $1 ORDER BY r.number DESC LIMIT 1
"""
COUNT_CODED = "SELECT count(*) AS n FROM document_revisions WHERE document_id = $1 AND code LIKE $2 || '%'"
REVISION_INSERT = """
INSERT INTO document_revisions (id, document_id, number, state, created_at, created_by, changed_at, changed_by)
SELECT $1, $2, coalesce(max(r.number), 0) + 1, $3, $4, $5, $4, $5 FROM document_revisions r WHERE r.document_id = $2
RETURNING id, number, code, status, state
"""
REVISION_MOVE = """
UPDATE document_revisions SET state = $2, code = $3, status = $4, changed_at = $5, changed_by = $6 WHERE id = $1
"""
#: The versions of a document from before the revisions (a graph's documents moved to PostgreSQL) go into one.
#: $2 is a version being made now, which is not one of them.
UNREVISED = """
SELECT count(*) AS n FROM document_versions WHERE document_id = $1 AND revision_id IS NULL AND id <> coalesce($2, '')
"""
ADOPT = """
UPDATE document_versions SET revision_id = $2 WHERE document_id = $1 AND revision_id IS NULL AND id <> coalesce($3, '')
"""
VERSION_REVISION = "UPDATE document_versions SET revision_id = $2 WHERE id = $1"
REVISION_VERSION = """
SELECT v.version_index, v.commit FROM document_versions v WHERE v.revision_id = $1 ORDER BY v.version_index DESC LIMIT 1
"""
VERSION_OF = """
SELECT v.revision_id, v.version_index, v.commit FROM document_versions v
WHERE v.document_id = $1 AND v.version_index = $2
"""
JOURNAL_ADD = """
INSERT INTO container_journal (id, document_id, seq, at, username, action, from_state, to_state, revision_number,
                               code, status, outcome, reason, version_index, commit, tag, requirement_id)
SELECT $1, $2, coalesce(max(j.seq), 0) + 1, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16
FROM container_journal j WHERE j.document_id = $2
"""
JOURNAL_UNTAG = "UPDATE container_journal SET tag = NULL WHERE document_id = $1 AND tag = $2"
TEMPLATE_BODY = "SELECT body FROM container_templates WHERE project_id = $1"


class TransitionError(ValueError):
    """A move the revision's state does not allow; the message says why."""


@dataclass(frozen=True)
class Tagging:
    """An annotated tag the caller sets once the transaction is committed (``tag``)."""

    project_id: str
    document_id: str
    name: str
    commit: str
    message: str


def code(rule: RevisionRule, state: str, count: int) -> str:
    """The revision code of the ``count``-th revision of the container to reach ``state`` (K4)."""
    prefix = rule.contractual if state == PUBLISHED else rule.preliminary
    return f"{prefix}{count:0{rule.digits}d}"


def tag_name(document_id: str, revision_code: str, state: str) -> str:
    if not re.fullmatch(r"[A-Z]{1,3}[0-9]{1,6}", revision_code) or state not in (SHARED, PUBLISHED):
        raise ValueError("a tag is named by a revision code and a state")
    return f"{TAG_PREFIX}{document_id}/{revision_code}-{state}"


async def rule(tx: Tx, project_id: str) -> RevisionRule:
    row = await tx.one(TEMPLATE_BODY, project_id)
    return Template.model_validate(row["body"]).revision_rule if row else RevisionRule()


async def journal(tx: Tx, document_id: str, username: str, action: str, **fields: Any) -> None:
    await tx.execute(
        JOURNAL_ADD,
        new_id(),
        document_id,
        now_iso(),
        username,
        action,
        fields.get("from_state"),
        fields.get("to_state"),
        fields.get("revision_number"),
        fields.get("code"),
        fields.get("status"),
        fields.get("outcome"),
        fields.get("reason"),
        fields.get("version_index"),
        fields.get("commit"),
        fields.get("tag"),
        fields.get("requirement_id"),
    )


async def _inserted(tx: Tx, document_id: str, state: str, username: str) -> dict[str, Any]:
    made = await tx.one(REVISION_INSERT, new_id(), document_id, state, now_iso(), username)
    if made is None:  # the insert returns its row
        raise RuntimeError("the revision was not made")
    return made


async def latest(tx: Tx, document_id: str, besides: str | None = None) -> dict[str, Any] | None:
    """The container's latest revision, after its versions from before the revisions (but ``besides``, a version
    being made) are put in one (F234 a)."""
    if int((await tx.one(UNREVISED, document_id, besides) or {"n": 0})["n"]):
        current = await tx.one(LATEST, document_id)
        if current is None:
            current = await _inserted(tx, document_id, SHARED, "migration")
            await journal(tx, document_id, "migration", "migrated", to_state=SHARED, revision_number=current["number"])
        await tx.execute(ADOPT, document_id, current["id"], besides)
    return await tx.one(LATEST, document_id)


async def opened(tx: Tx, document_id: str, username: str, *, created: bool = False) -> dict[str, Any]:
    """A new revision in ``wip``, journalled as the container's first or as the one after the latest."""
    previous = None if created else await latest(tx, document_id)
    made = await _inserted(tx, document_id, WIP, username)
    if previous is not None:
        await requirements.inherit(tx, previous["id"], made["id"])
    await journal(
        tx,
        document_id,
        username,
        "created" if created else "opened",
        from_state=previous["state"] if previous else None,
        to_state=WIP,
        revision_number=made["number"],
    )
    return made


async def attach(tx: Tx, document_id: str, version_id: str, username: str) -> None:
    """A new version goes into the latest revision while it is in ``wip``, else into a new one (K10)."""
    await tx.one(DOCUMENT_LOCK, document_id)
    current = await latest(tx, document_id, version_id)
    if current is None or current["state"] != WIP:
        current = await opened(tx, document_id, username, created=current is None)
    await tx.execute(VERSION_REVISION, version_id, current["id"])


async def move(
    tx: Tx,
    *,
    project_id: str,
    document_id: str,
    to: str,
    username: str,
    outcome: str = "approved",
    reason: str | None = None,
    status: str | None = None,
    git_on: bool = False,
) -> Tagging | None:
    """Move the container's latest revision to ``to`` (see the module); returns the tag to set, if any."""
    await tx.one(DOCUMENT_LOCK, document_id)
    current = await latest(tx, document_id)
    state = current["state"] if current else None
    if to == WIP:
        if state not in (SHARED, PUBLISHED):
            raise TransitionError("only a shared or published revision is followed by a new one in wip")
        await opened(tx, document_id, username)
        return None
    expected = WIP if to == SHARED else SHARED
    if current is None or state != expected:
        raise TransitionError(f"a revision is {to} only from {expected}; the latest is {state or 'missing'}")
    version = await tx.one(REVISION_VERSION, current["id"])
    if version is None:
        raise TransitionError("a revision without a version is not shared")
    kept = status if status is not None else current["status"]
    common = {
        "from_state": state,
        "to_state": to,
        "revision_number": current["number"],
        "status": kept,
        "outcome": outcome,
        "reason": reason,
        "version_index": version["version_index"],
        "commit": version["commit"],
    }
    if outcome == "rejected":
        await journal(tx, document_id, username, "rejected", **common, code=current["code"])
        return None
    revision_rule = await rule(tx, project_id)
    prefix = revision_rule.contractual if to == PUBLISHED else revision_rule.preliminary
    counted = int((await tx.one(COUNT_CODED, document_id, prefix) or {"n": 0})["n"])
    new_code = code(revision_rule, to, counted + 1)
    await tx.execute(REVISION_MOVE, current["id"], to, new_code, kept, now_iso(), username)
    await requirements.freeze(tx, project_id, current["id"])
    tagging = None
    if git_on and version["commit"]:
        name = tag_name(document_id, new_code, to)
        message = f"{new_code} {to} by {username}" + (f"\n\n{reason}" if reason else "")
        tagging = Tagging(project_id, document_id, name, version["commit"], message)
    await journal(tx, document_id, username, "transition", **common, code=new_code, tag=tagging and tagging.name)
    return tagging


async def published(
    tx: Tx, *, project_id: str, document_id: str, version_index: int, username: str, git_on: bool
) -> list[Tagging]:
    """The publication of a version (F9 a) moves its revision to ``published``, through ``shared`` when it was in
    ``wip``, when the version is in the container's latest revision; an older revision's version keeps its state."""
    await tx.one(DOCUMENT_LOCK, document_id)
    current = await latest(tx, document_id)
    version = await tx.one(VERSION_OF, document_id, version_index)
    if current is None or version is None or version["revision_id"] != current["id"]:
        return []
    taggings: list[Tagging] = []
    reason = "publication"
    if current["state"] == WIP:
        shared = await move(
            tx,
            project_id=project_id,
            document_id=document_id,
            to=SHARED,
            username=username,
            reason=reason,
            git_on=git_on,
        )
        taggings += [shared] if shared else []
        current = await tx.one(LATEST, document_id)
    if current is not None and current["state"] == SHARED:
        done = await move(
            tx,
            project_id=project_id,
            document_id=document_id,
            to=PUBLISHED,
            username=username,
            reason=reason,
            git_on=git_on,
        )
        taggings += [done] if done else []
    return taggings


async def tag(git: Git | None, postgres: Postgres, taggings: list[Tagging], username: str, user_id: str) -> None:
    """Set the annotated tags of committed moves; a tag that cannot be set is taken out of the journal again, so that
    the journal never names one that is not there."""
    for item in taggings:
        try:
            if git is None:
                raise GitError("the server keeps no repositories")
            repository = await git.ensure(item.project_id)
            tagger = Person(clean(username, 200) or "unknown", f"{user_id}@users.invalid", now_iso())
            await git.tag(repository, item.name, item.commit, item.message, tagger)
        except (GitError, ValueError, OSError):
            log.warning("container_tag_failed", document_id=item.document_id, tag=item.name)
            await postgres.execute(JOURNAL_UNTAG, item.document_id, item.name)
