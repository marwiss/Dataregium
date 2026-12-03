# This file was generated with the assistance of an AI coding tool.
"""Information requirements on containers' revisions (ADR 0035, F241, F242 c, F244; step 10 d2; K15).

A requirement is there only where its owner is: the project's (PIR) or a team's as the appointed party (EIR); the
organisations' and assets' (OIR, AIR) follow with the organisations. Its check says the file types it is for: the
four of IFC first, the schema (``ifc_schema``), STEP (``step``), buildingSMART's rules (``gherkin``) and one of the
project's IDS containers (``ids``). A requirement reaches the containers in its scope (ISO 19650): a PIR the project's,
an EIR its team's, narrowed by container type and classification where it names them.

While a revision is in ``wip`` its set is the scope's requirements and those the team added, less those it took out
with a reason (rows of ``revision_requirements``); retired ones are gone. When the revision is shared the set is
frozen on it, each requirement as it was with its result then, and a new revision inherits the additions and the
removals. Results are judged from the latest check of the revision's latest version (``judge``).

The functions read the server's view; the routes hide what the caller may not see (an IDS container outside its team).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from opencde.timeutil import now_iso

if TYPE_CHECKING:
    from opencde.postgres.database import Postgres, Tx

Status = Literal["passed", "failed", "not_checked", "not_applicable"]
STATUSES: tuple[Status, ...] = ("passed", "failed", "not_checked", "not_applicable")
KINDS = ("ifc_schema", "step", "gherkin", "ids")
LEVELS = ("OIR", "AIR", "PIR", "EIR")
#: The file types each check is for, by the extension of the version's file (d4 adds the geodata's).
FILE_TYPES: dict[str, tuple[str, ...]] = {kind: ("ifc",) for kind in KINDS}
SUFFIXES = {".ifc": "ifc", ".ifczip": "ifc"}
DETAIL = 500

#: The requirements that reach a project, the retired among them: its own (PIR, EIR) and those of its organisation
#: (OIR) and its asset (AIR), with the names of their team, organisation and asset.
REQUIREMENTS = """
SELECT q.id AS requirement_id, q.level, q.team_id, t.name AS team_name, q.code, q.title, q.description, q.check_kind,
       q.ids_document_id, q.container_types, q.classifications, q.retired_at, q.created_at, q.created_by,
       q.updated_at, q.updated_by, q.organisation_id, o.name AS organisation_name, q.asset_id, a.name AS asset_name
FROM projects p
JOIN information_requirements q
  ON q.project_id = p.project_id
  OR (q.project_id IS NULL AND q.organisation_id = p.organisation_id AND (q.level = 'OIR' OR q.asset_id = p.asset_id))
LEFT JOIN teams t ON t.id = q.team_id
LEFT JOIN organisations o ON o.id = q.organisation_id
LEFT JOIN assets a ON a.id = q.asset_id
WHERE p.project_id = $1
ORDER BY q.code COLLATE "C", q.id COLLATE "C"
"""
CHOICES = """
SELECT c.revision_id, c.requirement_id, c.source, c.applies, c.reason, c.level, c.code, c.title, c.check_kind,
       c.ids_document_id, c.status, c.detail, c.checked_at, c.version_index, q.organisation_id,
       o.name AS organisation_name, q.asset_id, a.name AS asset_name
FROM revision_requirements c
JOIN information_requirements q ON q.id = c.requirement_id
LEFT JOIN organisations o ON o.id = q.organisation_id
LEFT JOIN assets a ON a.id = q.asset_id
WHERE c.revision_id = ANY($1::text[])
"""
#: Each revision's latest version and that version's latest check.
FACTS = """
SELECT r.id AS revision_id, r.requirements_frozen_at AS frozen_at, v.version_index, v.file_name,
       c.state AS check_state, c.checked_at, c.checks
FROM document_revisions r
LEFT JOIN LATERAL (
    SELECT x.id, x.version_index, x.file_name FROM document_versions x
    WHERE x.revision_id = r.id ORDER BY x.version_index DESC LIMIT 1
) v ON true
LEFT JOIN LATERAL (
    SELECT y.state, y.checked_at, y.checks FROM version_validations y
    WHERE y.version_id = v.id ORDER BY y.created_at DESC LIMIT 1
) c ON true
WHERE r.id = ANY($1::text[])
"""
#: Which of the named containers the member sees (step c), for the IDS containers the requirements name.
SEEN = """
SELECT d.document_id FROM documents d
JOIN memberships m ON m.project_id = d.project_id AND m.user_id = $1
WHERE d.project_id = $2 AND d.document_id = ANY($3::text[])
  AND container_visible(d.document_id, d.team_id, m.role, m.user_id)
"""
IDS_LATEST = "SELECT document_id, latest_index FROM documents WHERE document_id = ANY($1::text[])"
CONTAINER_OF_REVISION = """
SELECT r.id AS revision_id, r.state AS revision_state, r.requirements_frozen_at, d.team_id, d.container_type,
       d.classification
FROM document_revisions r JOIN documents d ON d.document_id = r.document_id WHERE r.id = $1
"""
FROZEN_CLEAR = "DELETE FROM revision_requirements WHERE revision_id = $1"
FROZEN_MARK = "UPDATE document_revisions SET requirements_frozen_at = $2 WHERE id = $1"
FROZEN_ADD = """
INSERT INTO revision_requirements (revision_id, requirement_id, source, applies, reason, level, code, title,
                                   check_kind, ids_document_id, status, detail, checked_at, version_index)
SELECT $1, x.requirement_id, x.source, x.applies, x.reason, x.level, x.code, x.title, x.check_kind,
       x.ids_document_id, x.status, x.detail, x.checked_at, x.version_index
FROM jsonb_to_recordset($2::jsonb) AS x(requirement_id text, source text, applies boolean, reason text, level text,
                                         code text, title text, check_kind text, ids_document_id text, status text,
                                         detail text, checked_at text, version_index integer)
JOIN information_requirements q ON q.id = x.requirement_id
"""
#: A new revision keeps the previous one's additions and removals (F244).
INHERIT = """
INSERT INTO revision_requirements (revision_id, requirement_id, source, applies, reason)
SELECT $2, p.requirement_id, p.source, p.applies, p.reason FROM revision_requirements p
WHERE p.revision_id = $1 AND (p.source = 'added' OR NOT p.applies)
ON CONFLICT DO NOTHING
"""


@dataclass(frozen=True)
class Judged:
    status: Status
    detail: str | None = None
    checked_at: str | None = None


def file_type(file_name: str | None) -> str | None:
    if not file_name:
        return None
    lowered = file_name.lower()
    return next((kind for suffix, kind in SUFFIXES.items() if lowered.endswith(suffix)), "other")


def _checks(facts: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw = facts.get("checks")
    try:
        found = json.loads(raw) if isinstance(raw, str) else raw or []
    except ValueError:
        found = []
    return {str(check.get("name")): check for check in found if isinstance(check, dict)}


def judge(kind: str, ids_document_id: str | None, facts: dict[str, Any] | None, ids_latest: dict[str, int]) -> Judged:
    """A requirement's result on a revision's latest version (``facts``): see the module and the guide."""
    if facts is None or facts.get("version_index") is None:
        return Judged("not_checked", "the revision has no version yet")
    if file_type(facts.get("file_name")) not in FILE_TYPES[kind]:
        return Judged("not_applicable")
    state, at = facts.get("check_state"), facts.get("checked_at")
    if state == "failed":
        return Judged("not_checked", "the file could not be checked", at)
    if state != "done":
        return Judged("not_checked")
    checks = _checks(facts)
    schema = checks.get("schema") or {}
    if kind in ("step", "ifc_schema"):
        if schema.get("state") != "done":
            return Judged("not_checked", None, at)
        issues = int(schema.get("issue_count") or 0)
        if kind == "step" or not issues:
            return Judged("passed", None, at)
        return Judged("failed", f"{issues} issue(s) against the schema", at)
    if kind == "gherkin":
        rules = checks.get("gherkin")
        if rules is None:
            return Judged("not_checked", "the server runs no gherkin rules", at)
        if rules.get("state") != "done":
            return Judged("not_checked", "the rules could not be run", at)
        errors = int(rules.get("error_count", rules.get("issue_count")) or 0)
        if errors:
            return Judged("failed", f"{errors} error(s) against the rules", at)
        if rules.get("rules_not_run"):
            return Judged("not_checked", f"{len(rules['rules_not_run'])} rule(s) could not run", at)
        return Judged("passed", None, at)
    check = checks.get("ids")
    if ids_document_id is None:
        return Judged("not_checked", "the requirement has no IDS container")
    if check is None or check.get("state") != "done":
        return Judged("not_checked", None, at)
    document = next((d for d in check.get("documents", []) if d.get("document_id") == ids_document_id), None)
    if document is None:
        return Judged("not_checked", "the file was not checked against this IDS", at)
    if int(document.get("version_index") or 0) < ids_latest.get(ids_document_id, 0):
        return Judged("not_checked", "the file was checked against an older version of the IDS", at)
    failed = [
        str(spec.get("name"))
        for spec in check.get("specifications", [])
        if spec.get("document_id") == ids_document_id and spec.get("status") == "failed"
    ]
    if failed:
        return Judged("failed", "; ".join(failed)[:DETAIL], at)
    return Judged("passed", None, at)


def in_scope(requirement: dict[str, Any], container: dict[str, Any]) -> bool:
    """Whether a requirement reaches a container (F244): a PIR every container of the project, an EIR its team's;
    either narrowed to the container types and classifications it names."""
    if requirement["retired_at"] is not None:
        return False
    if requirement["level"] == "EIR" and requirement["team_id"] != container["team_id"]:
        return False
    kinds, classes = list(requirement["container_types"] or []), list(requirement["classifications"] or [])
    if kinds and container["container_type"] not in kinds:
        return False
    return not classes or container["classification"] in classes


def check_of(kind: str, ids_document_id: str | None) -> dict[str, Any]:
    return {"kind": kind, **({"ids_document_id": ids_document_id} if kind == "ids" else {})}


def owners(row: dict[str, Any]) -> dict[str, Any]:
    """The organisation and the asset an OIR or an AIR is of; None for a project's own."""
    return {
        "organisation": {"organisation_id": row["organisation_id"], "name": row["organisation_name"]}
        if row.get("organisation_id")
        else None,
        "asset": {"asset_id": row["asset_id"], "name": row["asset_name"]} if row.get("asset_id") else None,
    }


def _entry(requirement: dict[str, Any], source: str, applies: bool, reason: str | None) -> dict[str, Any]:
    return {
        "requirement_id": requirement["requirement_id"],
        "level": requirement["level"],
        "code": requirement["code"],
        "title": requirement["title"],
        "check": check_of(requirement["check_kind"], requirement["ids_document_id"]),
        "file_types": list(FILE_TYPES[requirement["check_kind"]]),
        **owners(requirement),
        "source": source,
        "applies": applies,
        "reason": reason,
    }


def _frozen(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "requirement_id": row["requirement_id"],
        "level": row["level"],
        "code": row["code"],
        "title": row["title"],
        "check": check_of(row["check_kind"], row["ids_document_id"]),
        "file_types": list(FILE_TYPES.get(row["check_kind"], ())),
        **owners(row),
        "source": row["source"],
        "applies": row["applies"],
        "reason": row["reason"],
        "status": row["status"],
        "detail": row["detail"],
        "checked_at": row["checked_at"],
        "version_index": row["version_index"],
    }


@dataclass(frozen=True)
class Assessed:
    """A revision's requirements: ``frozen_at`` once it was shared with them."""

    entries: list[dict[str, Any]]
    frozen_at: str | None


def _sorted(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {level: n for n, level in enumerate(("OIR", "AIR", "PIR", "EIR"))}
    return sorted(entries, key=lambda e: (order.get(e["level"], 9), e["code"], e["requirement_id"]))


async def assess(database: Postgres | Tx, project_id: str, revisions: list[dict[str, Any]]) -> dict[str, Assessed]:
    """The requirements of each revision (``revision_id``, ``revision_state`` and its container's ``team_id``,
    ``container_type`` and ``classification``), by revision id, as the server sees them."""
    ids = [r["revision_id"] for r in revisions if r.get("revision_id")]
    if not ids:
        return {}
    requirements = await database.run(REQUIREMENTS, project_id)
    by_id = {r["requirement_id"]: r for r in requirements}
    choices: dict[str, list[dict[str, Any]]] = {}
    for row in await database.run(CHOICES, ids):
        choices.setdefault(row["revision_id"], []).append(row)
    facts = {row["revision_id"]: row for row in await database.run(FACTS, ids)}
    named = sorted({r["ids_document_id"] for r in requirements if r["ids_document_id"]})
    ids_latest = {row["document_id"]: int(row["latest_index"]) for row in await database.run(IDS_LATEST, named)}
    found: dict[str, Assessed] = {}
    for revision in revisions:
        rid = revision.get("revision_id")
        if not rid:
            continue
        rows = choices.get(rid, [])
        fact = facts.get(rid)
        if fact is not None and fact["frozen_at"] is not None:
            found[rid] = Assessed(_sorted([_frozen(row) for row in rows]), fact["frozen_at"])
            continue
        chosen = {row["requirement_id"]: row for row in rows}
        entries = []
        for requirement in requirements:
            row = chosen.get(requirement["requirement_id"])
            if requirement["retired_at"] is not None:
                continue
            if in_scope(requirement, revision):
                applies = row is None or bool(row["applies"])
                entries.append(_entry(requirement, "scope", applies, row["reason"] if row else None))
            elif row is not None and row["source"] == "added":
                entries.append(_entry(requirement, "added", bool(row["applies"]), row["reason"]))
        for entry in entries:
            judged = judge(entry["check"]["kind"], by_id[entry["requirement_id"]]["ids_document_id"], fact, ids_latest)
            entry.update(
                status=judged.status,
                detail=judged.detail,
                checked_at=judged.checked_at,
                version_index=(fact or {}).get("version_index"),
            )
        found[rid] = Assessed(_sorted(entries), None)
    return found


def hidden(assessed: Assessed, seen: set[str]) -> list[dict[str, Any]]:
    """The entries as a caller sees them: an IDS container it may not see is not named, and its result is not
    told (``not_checked``)."""
    shown = []
    for entry in assessed.entries:
        named = entry["check"].get("ids_document_id")
        if named is not None and named not in seen:
            entry = {**entry, "check": {"kind": entry["check"]["kind"]}, "status": "not_checked", "detail": None}
            entry["checked_at"] = None
        shown.append(entry)
    return shown


async def freeze(tx: Tx, project_id: str, revision_id: str) -> None:
    """Freeze the revision's set with each requirement as it is and its result now, as it is shared (or published,
    when it was shared before the requirements); a frozen one stays as it is."""
    container = await tx.one(CONTAINER_OF_REVISION, revision_id)
    if container is None or container["requirements_frozen_at"] is not None:
        return
    assessed = (await assess(tx, project_id, [container])).get(revision_id)
    await tx.execute(FROZEN_CLEAR, revision_id)
    at = now_iso()
    await tx.execute(FROZEN_MARK, revision_id, at)
    if assessed is None or not assessed.entries:
        return
    rows = [
        {
            "requirement_id": e["requirement_id"],
            "source": e["source"],
            "applies": e["applies"],
            "reason": e["reason"],
            "level": e["level"],
            "code": e["code"],
            "title": e["title"],
            "check_kind": e["check"]["kind"],
            "ids_document_id": e["check"].get("ids_document_id"),
            "status": e["status"],
            "detail": e["detail"],
            "checked_at": e["checked_at"],
            "version_index": e["version_index"],
        }
        for e in assessed.entries
    ]
    await tx.execute(FROZEN_ADD, revision_id, rows)


async def inherit(tx: Tx, previous_id: str, revision_id: str) -> None:
    await tx.execute(INHERIT, previous_id, revision_id)


async def seen(database: Postgres | Tx, user_id: str, project_id: str, named: list[str]) -> set[str]:
    if not named:
        return set()
    return {row["document_id"] for row in await database.run(SEEN, user_id, project_id, sorted(set(named)))}


async def for_caller(
    database: Postgres | Tx, user_id: str, project_id: str, revisions: list[dict[str, Any]]
) -> dict[str, tuple[Assessed, list[dict[str, Any]]]]:
    """``assess`` with each revision's entries as the caller sees them (``hidden``)."""
    assessed = await assess(database, project_id, revisions)
    named = [
        e["check"]["ids_document_id"] for a in assessed.values() for e in a.entries if "ids_document_id" in e["check"]
    ]
    visible = await seen(database, user_id, project_id, [n for n in named if n])
    return {rid: (found, hidden(found, visible)) for rid, found in assessed.items()}


def counted(entries: list[dict[str, Any]]) -> dict[str, int]:
    """How many of the entries that apply have each status, and how many were taken out."""
    counts = dict.fromkeys(STATUSES, 0) | {"removed": 0}
    for entry in entries:
        counts[entry["status"] if entry["applies"] else "removed"] += 1
    return counts
