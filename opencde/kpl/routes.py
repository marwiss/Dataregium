# This file was generated with the assistance of an AI coding tool.
"""``/kpl/1.0``: control plans on the BCF API (Dataspatium's B-102), an extension under its own name.

* ``GET /kpl/1.0/projects``: the caller and its projects with its role in each, its memberships and the projects whose
  assigned topics it performs (F228 a), with the project's template.
* ``GET``/``PUT /kpl/1.0/projects/{project_id}/topics/{guid}/properties``: a control point's fields that BCF has no
  place for (F229 a), replaced whole, guarded by If-Match; reading follows the topic's, writing its ``update``.
* ``GET /kpl/1.0/signing-key``: the server's public keys (F230 a).
* ``POST``/``GET /kpl/1.0/projects/{project_id}/topics/{guid}/comments/{comment_guid}/signature``: the server's
  signature on a verifikat, made once, by the comment's author; the comment is then neither changed nor deleted.
  Deprecated with ``/signing-key`` (F266 d): a control plan's comment is signed as it arrives, as a JWS in BCF.

A BCF token reaches them, as the topics do, and a project or a topic the caller cannot see is 404. They need the
server's own data in PostgreSQL; without it they answer 404.
"""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Path, Response
from pydantic import BaseModel, ConfigDict, Field

from opencde.auth.dependencies import BcfPrincipal
from opencde.bcf.access import parse_guid
from opencde.bcf.schemas import CommentGET
from opencde.bcf.topic_access import TopicContext, TopicCtx
from opencde.deps import PostgresDep, SettingsDep, StorageDep
from opencde.kpl import signing
from opencde.postgres.database import Postgres
from opencde.settings import Settings
from opencde.storage import Storage
from opencde.store.bcf.comments import CommentsDep
from opencde.store.bcf.viewpoints import ViewpointsDep
from opencde.store.cde import ViewpointStore
from opencde.timeutil import now_iso

router = APIRouter(prefix="/kpl/1.0", tags=["Control plans (extension)"])
VERSION = "1.0"
#: The verifikat's own signature routes and keys, which the JWS in BCF and ``/documents/1.0/jwks`` replace (F266 d);
#: they stay for older clients and are removed in a later release.
DEPRECATED = True
TEXT = 2000

CommentId = Annotated[str, Path(max_length=64)]


class MeasuredValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: float
    unit: str = Field(max_length=40)


class RequirementRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1, max_length=200, description='Where the requirement is, as "BFS 2024:6" or "BBR".')
    section: str = Field("", max_length=200)
    version: str = Field("", max_length=100)


class ControlPoint(BaseModel):
    """What PBL 10 kap. 6 § and the municipal templates ask of a control point beside the topic itself (F229 a)."""

    model_config = ConfigDict(extra="forbid")

    measured_value: MeasuredValue | None = None
    certificate_number: str | None = Field(None, max_length=200)
    plan_version: str | None = Field(None, max_length=100)
    requirements: list[int] | None = Field(None, max_length=11, description="Egenskapskrav, 1 to 11.")
    requirement_refs: list[RequirementRef] | None = Field(None, max_length=50)
    method: str | None = Field(None, max_length=200)
    stage: str | None = Field(None, max_length=200)
    basis: str | None = Field(None, max_length=TEXT, description="Underlag: drawing numbers, AMA codes, instructions.")
    documentation: str | None = Field(None, max_length=TEXT, description="What the check produces: report, photo.")

    def model_post_init(self, _context: Any) -> None:
        if any(number < 1 or number > 11 for number in self.requirements or []):
            raise ValueError("requirements are the egenskapskrav 1 to 11")


class Properties(BaseModel):
    model_config = ConfigDict(extra="forbid")

    properties: ControlPoint


PROPERTIES = "SELECT properties, etag, updated_by, updated_at FROM kpl_properties WHERE topic_guid = $1"
PROPERTIES_SET = """
INSERT INTO kpl_properties (topic_guid, project_id, properties, etag, updated_by, updated_at)
VALUES ($1, $2, $3::jsonb, $4, $5, $6)
ON CONFLICT (topic_guid) DO UPDATE SET properties = EXCLUDED.properties, etag = EXCLUDED.etag,
    updated_by = EXCLUDED.updated_by, updated_at = EXCLUDED.updated_at
WHERE kpl_properties.etag = $7 OR $7 IS NULL
RETURNING etag
"""
SIGNATURE = """
SELECT key_id, signed, signature, signed_at FROM kpl_signatures
WHERE comment_guid = $1 AND project_id = $2 AND topic_guid = $3
"""
SIGNED_IN_TOPIC = "SELECT 1 FROM kpl_signatures WHERE project_id = $1 AND topic_guid = $2 LIMIT 1"
SIGNATURE_ADD = """
INSERT INTO kpl_signatures (comment_guid, project_id, topic_guid, key_id, signed, signature, signed_at)
VALUES ($1, $2, $3, $4, $5, $6, $7)
ON CONFLICT (comment_guid) DO NOTHING
RETURNING comment_guid
"""
#: The caller's projects: its memberships, and the projects whose assigned topics it performs (F228 a) while they are
#: open; the role is the one it acts with, a viewer's in a closed project, and ``handover_state`` says which (K17).
PROJECTS = """
SELECT p.project_id, p.name, member_role(m.project_id, m.role) AS role, p.template,
       handover_state(p.project_id) AS handover_state
FROM (SELECT project_id, role FROM memberships WHERE user_id = $1
      UNION ALL SELECT project_id, 'performer' FROM project_performers
      WHERE user_id = $1 AND NOT project_closed(project_id)) m
JOIN projects p ON p.project_id = m.project_id
ORDER BY p.name COLLATE "C", p.project_id
"""


def _database(postgres: Postgres | None) -> Postgres:
    if postgres is None:
        raise HTTPException(404, "Control plans need the server's own data in PostgreSQL")
    return postgres


def _etag(properties: dict[str, Any]) -> str:
    text = json.dumps(properties, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return '"' + hashlib.sha256(text.encode("utf-8")).hexdigest()[:32] + '"'


@router.get("/projects", summary="Control plans (extension): the caller's projects and its role in each")
async def projects(principal: BcfPrincipal, postgres: PostgresDep, settings: SettingsDep) -> dict[str, Any]:
    rows = await _database(postgres).run(PROJECTS, principal.user_id)
    base = settings.public_url.rstrip("/")
    return {
        "user": {"id": principal.username, "name": principal.display_name},
        "projects": [
            {
                "project_id": row["project_id"],
                "name": row["name"],
                "role": row["role"],
                "template": row["template"],
                "handover_state": row["handover_state"],
                "links": [
                    {
                        "rel": "bcf",
                        "type": "application/json",
                        "href": f"{base}/bcf/3.0/projects/{row['project_id']}",
                    }
                ],
            }
            for row in rows
        ],
        "links": [{"rel": "self", "type": "application/json", "href": f"{base}/kpl/1.0/projects"}],
    }


@router.get(
    "/projects/{project_id}/topics/{topic_id}/properties",
    summary="Control plans (extension): a control point's fields that BCF has no place for",
)
async def properties_get(topic: TopicCtx, postgres: PostgresDep, response: Response) -> dict[str, Any]:
    row = await _database(postgres).one(PROPERTIES, topic.guid)
    found = dict(row["properties"]) if row else {}
    response.headers["ETag"] = row["etag"] if row else _etag({})
    return {"properties": found}


@router.put(
    "/projects/{project_id}/topics/{topic_id}/properties",
    summary="Control plans (extension): replace a control point's fields",
)
async def properties_put(
    topic: TopicCtx,
    body: Properties,
    postgres: PostgresDep,
    response: Response,
    if_match: Annotated[str | None, Header(alias="If-Match", max_length=100)] = None,
) -> dict[str, Any]:
    """Replace the whole set. ``update`` on the topic, as for its other fields; a performer has it on its own
    topics. 412 when ``If-Match`` names another version than the stored one."""
    topic.require_topic_action("update")
    database = _database(postgres)
    given = body.properties.model_dump(exclude_none=True)
    held = await database.one(PROPERTIES, topic.guid)
    current = held["etag"] if held else _etag({})
    if if_match is not None and if_match != current:
        raise HTTPException(412, "The properties have changed since they were read")
    etag = _etag(given)
    stored = await database.one(
        PROPERTIES_SET,
        topic.guid,
        topic.project_id,
        given,  # the pool's codec writes jsonb from Python values
        etag,
        topic.username,
        now_iso(),
        held["etag"] if held else None,
    )
    if stored is None:
        raise HTTPException(412, "The properties have changed since they were read")
    response.headers["ETag"] = etag
    return {"properties": given}


@router.get(
    "/signing-key", summary="Control plans (extension): the server's public signing keys", deprecated=DEPRECATED
)
async def signing_key(postgres: PostgresDep) -> dict[str, Any]:
    return {"keys": await signing.keys(_database(postgres))}


def _signed_answer(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "key_id": row["key_id"],
        "algorithm": signing.ALGORITHM,
        "signed": row["signed"],
        "signature": row["signature"],
        "signed_at": row["signed_at"],
    }


@router.get(
    "/projects/{project_id}/topics/{topic_id}/comments/{comment_id}/signature",
    summary="Control plans (extension): a verifikat's signature",
    deprecated=DEPRECATED,
)
async def signature_get(
    topic: TopicCtx, comment_id: CommentId, comments: CommentsDep, postgres: PostgresDep
) -> dict[str, Any]:
    guid = parse_guid(comment_id, "Comment")
    if await comments.get(user_id=topic.user_id, project_id=topic.project_id, topic_guid=topic.guid, guid=guid) is None:
        raise HTTPException(404, "Comment not found")
    row = await _database(postgres).one(SIGNATURE, guid, topic.project_id, topic.guid)
    if row is None:
        raise HTTPException(404, "The comment is not signed")
    return _signed_answer(row)


@router.post(
    "/projects/{project_id}/topics/{topic_id}/comments/{comment_id}/signature",
    summary="Control plans (extension): sign a verifikat",
    deprecated=DEPRECATED,
    status_code=201,
)
async def signature_post(
    topic: TopicCtx,
    comment_id: CommentId,
    comments: CommentsDep,
    viewpoints: ViewpointsDep,
    postgres: PostgresDep,
    storage: StorageDep,
    settings: SettingsDep,
) -> dict[str, Any]:
    """The server signs the comment as its author made it: the topic, the comment's SHA-256 and that of its
    viewpoint's snapshot, the author, the topic's status and the plan's version, and when (F230 a). Its author
    alone, once; 409 when it is signed already."""
    database = _database(postgres)
    guid = parse_guid(comment_id, "Comment")
    comment = await comments.get(user_id=topic.user_id, project_id=topic.project_id, topic_guid=topic.guid, guid=guid)
    if comment is None:
        raise HTTPException(404, "Comment not found")
    if comment.author != topic.username:
        raise HTTPException(403, "Only the comment's author has it signed")
    if await database.one(SIGNATURE, guid, topic.project_id, topic.guid) is not None:
        raise HTTPException(409, "The comment is signed already")
    signed = await sign_comment(topic, comment, viewpoints, database, storage, settings)
    if signed is None:
        raise HTTPException(409, "The comment is signed already")
    return _signed_answer(signed)


async def sign_comment(
    topic: TopicContext,
    comment: CommentGET,
    viewpoints: ViewpointStore,
    database: Postgres,
    storage: Storage,
    settings: Settings,
) -> dict[str, Any] | None:
    """The server's signature on the comment as F230 a has it, kept once; None when it is kept already."""
    guid = comment.guid
    attachments: list[dict[str, Any]] = []
    if comment.viewpoint_guid:
        record = await viewpoints.get(
            user_id=topic.user_id, project_id=topic.project_id, topic_guid=topic.guid, guid=comment.viewpoint_guid
        )
        if record is not None and record.snapshot_key:
            with storage.open_read(record.snapshot_key) as stream:
                digest = hashlib.sha256(stream.read()).hexdigest()
            attachments.append({"kind": "snapshot", "viewpoint_guid": comment.viewpoint_guid, "sha256": digest})
    held = await database.one(PROPERTIES, topic.guid)
    plan_version = (dict(held["properties"]) if held else {}).get("plan_version")
    key, key_id = await signing.signer(database, settings.data_dir)
    signed_at = now_iso()
    text = signing.canonical(
        {
            "v": 1,
            "server": settings.public_url.rstrip("/"),
            "project_id": topic.project_id,
            "topic_guid": topic.guid,
            "topic_status": topic.topic.topic_status,
            "comment_guid": guid,
            "comment_sha256": hashlib.sha256(comment.comment.encode("utf-8")).hexdigest(),
            "attachments": attachments,
            "user": {"id": topic.username, "name": topic.project.principal.display_name},
            "plan_version": plan_version,
            "key_id": key_id,
            "signed_at": signed_at,
        }
    )
    signature = signing.sign(key, text)
    added = await database.one(SIGNATURE_ADD, guid, topic.project_id, topic.guid, key_id, text, signature, signed_at)
    if added is None:
        return None
    return {"key_id": key_id, "signed": text, "signature": signature, "signed_at": signed_at}


async def holds_signed(postgres: Postgres | None, project_id: str, topic_guid: str) -> bool:
    """Whether a topic holds a signed verifikat, which keeps the topic from being deleted (F230 a)."""
    if postgres is None:
        return False
    return await postgres.one(SIGNED_IN_TOPIC, project_id, topic_guid) is not None


async def is_signed(postgres: Postgres | None, project_id: str, topic_guid: str, comment_guid: str) -> bool:
    """Whether a comment is a signed verifikat, which is neither changed nor deleted (F230 a)."""
    if postgres is None:
        return False
    return await postgres.one(SIGNATURE, comment_guid, project_id, topic_guid) is not None
