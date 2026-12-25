# This file was generated with the assistance of an AI coding tool.
"""An open change set (a draft) made a proposal: what the MCP endpoint's ``propose_changes`` and ``/model-ops/1.0``
share (ADR 0028, ADR 0036).

The draft's steps become a change set (its operations as ``ops`` with the draft's handle as ``changeset_id``, so that
the GlobalIds they make are derived from it, and the steps ``change_attribute`` made as ``changes``), checked as any
change set is, and put on a BCF topic as its snippet through :class:`~dataregium.documents.proposing.Proposing`: a new
topic the first time, the same topic later, while it is there and still carries a change set. Its trial is queued on
the draft's base. The caller checks the role of the one who proposes, records the audit event and keeps the topic on
the draft.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException

from dataregium.bcf.schemas import TEXT_MAX
from dataregium.documents.changes import OPS_FORM, SCHEMA_PATH, SNIPPET_TYPE
from dataregium.documents.changes import problems as change_set_problems
from dataregium.documents.proposing import Proposing
from dataregium.graph.graph import Graph
from dataregium.ifcgraph.service import IfcGraphService
from dataregium.mcp import write_tools
from dataregium.postgres.database import Postgres
from dataregium.settings import Settings
from dataregium.storage import LocalStorage
from dataregium.store.accounts.postgres import project_store
from dataregium.store.bcf.postgres import PostgresTopicLinkRepository, PostgresTopicRepository
from dataregium.store.bcf.topic_links import TopicLinkRepository
from dataregium.store.bcf.topics import TopicRepository
from dataregium.store.cde import TopicStore
from dataregium.store.jobs.drafts import ChangeSetDraft
from dataregium.timeutil import now_iso

REFERENCE = "changes.json"  # the snippet's file name, as Dataspatium names it
EMPTY = "The change set is empty: add a step first"
NO_SNIPPET = (
    "This project's topics do not take a change set (DataregiumIfcChangeSet) as their snippet; a manager of the "
    "project can allow it"
)


class ProposalRefused(ValueError):
    """A draft that cannot be proposed, in fixed words that never repeat its data."""


@dataclass(frozen=True)
class Proposed:
    topic_guid: str
    ops: int
    changes: int


def topics_of(graph: Graph, postgres: Postgres | None, settings: Settings) -> TopicStore:
    """The topics where the server keeps them: PostgreSQL when it is named (ADR 0029), the graph otherwise."""
    prefix = settings.server_assigned_id_prefix
    if postgres is not None:
        return PostgresTopicRepository(postgres, id_prefix=prefix)
    return TopicRepository(graph, id_prefix=prefix)


async def propose_draft(
    draft: ChangeSetDraft,
    *,
    user_id: str,
    author: str,
    title: str,
    description: str | None,
    ai_model: str | None,
    tool_call: str,
    graph: Graph,
    postgres: Postgres | None,
    settings: Settings,
    storage: LocalStorage,
    ifcgraph: IfcGraphService,
) -> Proposed:
    """The draft as a proposal on its topic, with its trial queued; :class:`ProposalRefused` when it is empty, is no
    change set, or the project's topics do not take one."""
    ops, changes = write_tools.to_wheel(draft.steps), write_tools.changes(draft.steps)
    if not ops and not changes:
        raise ProposalRefused(EMPTY)
    public_url = settings.public_url
    change_set: dict[str, Any] = {
        "schema": f"{public_url}{SCHEMA_PATH}",
        "base": draft.base,
        "provenance": {
            "user": author,
            "ai_model": ai_model or None,
            "tool_call": tool_call[:200],
            "created_at": now_iso(),
        },
        "changes": changes,
    }
    if ops:  # its GlobalIds derived from the draft's handle, as the app's are from its change set's id
        change_set |= {"ops_form": OPS_FORM, "ops": ops, "changeset_id": draft.changeset_id}
    found = change_set_problems(change_set)
    if found:
        raise ProposalRefused("The change set is not one: " + "; ".join(found))
    topics = topics_of(graph, postgres, settings)
    links = PostgresTopicLinkRepository(postgres) if postgres is not None else TopicLinkRepository(graph, topics)
    proposing = Proposing(
        topics=topics,
        links=links,
        projects=project_store(graph, postgres),
        storage=storage,
        ifcgraph=ifcgraph,
        public_url=public_url,
    )
    topic_guid = await _topic_of(topics, user_id, draft)
    try:
        if topic_guid is not None:
            await proposing.snippet(
                project_id=draft.project_id,
                topic_guid=topic_guid,
                author=author,
                change_set=change_set,
                reference=REFERENCE,
            )
        else:
            topic = await proposing.topic(
                project_id=draft.project_id,
                author=author,
                title=title,
                description=description or "\n".join(write_tools.described(draft.steps, TEXT_MAX)),
                change_set=change_set,
                reference=REFERENCE,
            )
            topic_guid = topic.guid
    except HTTPException as refused:
        if refused.status_code != 400:
            raise
        raise ProposalRefused(NO_SNIPPET) from None
    return Proposed(topic_guid=topic_guid, ops=len(ops), changes=len(changes))


async def _topic_of(topics: TopicStore, user_id: str, draft: ChangeSetDraft) -> str | None:
    """The topic the draft was proposed on, while it is there and still carries a change set."""
    if not draft.topic_guid:
        return None
    topic = await topics.get(user_id=user_id, project_id=draft.project_id, guid=draft.topic_guid)
    if topic is None or topic.bim_snippet is None or topic.bim_snippet.snippet_type != SNIPPET_TYPE:
        return None
    return topic.guid
