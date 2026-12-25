# This file was generated with the assistance of an AI coding tool.
"""BCF API 3.2 Topic services."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Response

from dataregium.accounts.roles import Role
from dataregium.bcf.access import ProjectContext, ProjectCtx, parse_guid
from dataregium.bcf.odata_params import ODataDep
from dataregium.bcf.schemas import TopicAuthorization, TopicGET, TopicPOST, TopicPUT, dump
from dataregium.bcf.topic_access import TopicId, TopicsDep
from dataregium.deps import PostgresDep, ProjectsDep, StorageDep
from dataregium.logging import get_logger
from dataregium.store.bcf.topics import TOPIC_DEFAULT_ORDER, TOPIC_FIELDS, TOPIC_ORDERABLE, validate_against_extensions

log = get_logger(__name__)

router = APIRouter(prefix="/projects/{project_id}", tags=["BCF API"])

IncludeAuthorization = Annotated[bool, Query(alias="includeAuthorization")]


def with_authorization(topic: TopicGET, ctx: ProjectContext, statuses: list[str], include: bool) -> dict[str, Any]:
    if include:
        actions = ctx.topic_actions(topic.creation_author)
        topic.authorization = TopicAuthorization(
            topic_actions=actions, topic_status=statuses if "update" in actions else []
        )
    return dump(topic)


async def _statuses(ctx: ProjectContext, projects: ProjectsDep) -> list[str]:
    values = await projects.extensions(ctx.project_id)
    return list((values or {}).get("topic_status") or [])


def _status_alone(existing: TopicGET, body: TopicPUT) -> None:
    """A performer reports the result of its control point by the topic's status, and changes nothing else (F228 a):
    403 when any other field would change."""

    def same(value: Any) -> Any:  # an empty list and no list say the same
        return None if value in (None, [], "") else value

    given = body.model_dump(exclude={"topic_status"})
    held = existing.model_dump()
    changed = sorted(name for name, value in given.items() if same(value) != same(held.get(name)))
    if changed:
        raise HTTPException(403, f"Your role 'performer' sets the topic's status alone, not: {', '.join(changed)}")


@router.get("/topics", summary="3.2.1 GET Topics")
async def topics_get(
    ctx: ProjectCtx,
    topics: TopicsDep,
    projects: ProjectsDep,
    odata: ODataDep,
    include_authorization: IncludeAuthorization = False,
) -> list[dict[str, Any]]:
    """Topics of the project; ``$filter``, ``$orderby``, ``$top`` and ``$skip`` as in BCF 3.2.1."""
    compiled = odata.compile(TOPIC_FIELDS, TOPIC_ORDERABLE, TOPIC_DEFAULT_ORDER)
    found = await topics.search(user_id=ctx.user_id, project_id=ctx.project_id, compiled=compiled)
    await odata.say_if_cut(
        compiled, len(found), lambda: topics.count(user_id=ctx.user_id, project_id=ctx.project_id, compiled=compiled)
    )
    statuses = await _statuses(ctx, projects) if include_authorization else []
    return [with_authorization(topic, ctx, statuses, include_authorization) for topic in found]


@router.post("/topics", summary="3.2.2 POST Topic", status_code=201)
async def topic_post(ctx: ProjectCtx, body: TopicPOST, topics: TopicsDep, projects: ProjectsDep) -> dict[str, Any]:
    """Create a topic. Needs the ``createTopic`` project action. ``409`` when the guid exists."""
    ctx.require(ctx.can("createTopic", entity="project"), "createTopic")
    extensions = await projects.extensions(ctx.project_id) or {}
    validate_against_extensions(body, extensions)
    topic = await topics.create(project_id=ctx.project_id, author=ctx.username, body=body)
    return with_authorization(topic, ctx, extensions.get("topic_status", []), True)


@router.get("/topics/{topic_id}", summary="3.2.3 GET Topic")
async def topic_get(
    ctx: ProjectCtx,
    topic_id: TopicId,
    topics: TopicsDep,
    projects: ProjectsDep,
    include_authorization: IncludeAuthorization = False,
) -> dict[str, Any]:
    guid = parse_guid(topic_id, "Topic")
    topic = await topics.get(user_id=ctx.user_id, project_id=ctx.project_id, guid=guid)
    if topic is None:
        raise HTTPException(404, "Topic not found")
    statuses = await _statuses(ctx, projects) if include_authorization else []
    return with_authorization(topic, ctx, statuses, include_authorization)


@router.put("/topics/{topic_id}", summary="3.2.4 PUT Topic")
async def topic_put(
    ctx: ProjectCtx, topic_id: TopicId, body: TopicPUT, topics: TopicsDep, projects: ProjectsDep
) -> dict[str, Any]:
    """Replace the topic (Foundation API 1.3: PUT updates the whole object). Needs ``update``."""
    guid = parse_guid(topic_id, "Topic")
    existing = await topics.get(user_id=ctx.user_id, project_id=ctx.project_id, guid=guid)
    if existing is None:
        raise HTTPException(404, "Topic not found")
    ctx.require(ctx.can("update", existing.creation_author), "update")
    if ctx.role is Role.PERFORMER:
        _status_alone(existing, body)
    extensions = await projects.extensions(ctx.project_id) or {}
    validate_against_extensions(body, extensions)
    topic = await topics.update(project_id=ctx.project_id, guid=guid, author=ctx.username, body=body)
    if topic is None:
        raise HTTPException(404, "Topic not found")
    return with_authorization(topic, ctx, extensions.get("topic_status", []), True)


@router.delete("/topics/{topic_id}", summary="3.2.5 DELETE Topic", status_code=200, response_class=Response)
async def topic_delete(
    ctx: ProjectCtx, topic_id: TopicId, topics: TopicsDep, storage: StorageDep, postgres: PostgresDep
) -> Response:
    """Delete the topic with its comments, viewpoints and references. Needs ``delete``; a topic that holds a
    signed verifikat stays, so that the verifikat keeps its context (409, F230 a)."""
    guid = parse_guid(topic_id, "Topic")
    existing = await topics.get(user_id=ctx.user_id, project_id=ctx.project_id, guid=guid)
    if existing is None:
        raise HTTPException(404, "Topic not found")
    ctx.require(ctx.can("delete", existing.creation_author), "delete")
    from dataregium.kpl.routes import holds_signed

    if await holds_signed(postgres, ctx.project_id, guid):
        raise HTTPException(409, "The topic holds a signed verifikat; set its status instead of deleting it")
    for key in await topics.delete(project_id=ctx.project_id, guid=guid):
        try:
            storage.delete(key)
        except ValueError:
            log.warning("storage_key_invalid", key=key)
    return Response(status_code=200)
