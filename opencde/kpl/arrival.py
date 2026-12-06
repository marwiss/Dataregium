# This file was generated with the assistance of an AI coding tool.
"""A verifikat signed as it arrives (F266 d, SA-254): every comment on a topic with the label ``Kontrollplan``.

The server keeps its signature in F230 a's table, which keeps the comment from being changed or deleted, and adds it
as a JWS (``kind`` ``control_plan_verification``) in a BCF document of the project named ``<comment_guid>.jws``, with a
document reference from the topic, so that whoever reaches the topic, its performer too, reaches the signature. The
JWS binds the documents the topic references as the comment arrives, by their SHA-256, sorted by guid.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends

from opencde.bcf.schemas import CommentGET, DocumentReferencePOST
from opencde.bcf.topic_access import TopicContext
from opencde.deps import PostgresDep, SettingsDep, StorageDep
from opencde.ids import new_id
from opencde.kpl import signing
from opencde.postgres.database import Postgres
from opencde.settings import Settings
from opencde.storage import Storage, make_key
from opencde.store.bcf.documents import BcfDocumentsDep
from opencde.store.bcf.topic_links import LinksDep
from opencde.store.bcf.viewpoints import ViewpointsDep
from opencde.store.cde import BcfDocumentStore, TopicLinkStore, ViewpointStore
from opencde.timeutil import now_iso

LABEL = "Kontrollplan"
KIND = "control_plan_verification"
DESCRIPTION = "Serverns signatur (JWS)"
_log = logging.getLogger(__name__)


def _sha256(storage: Storage, key: str) -> str:
    digest = hashlib.sha256()
    with storage.open_read(key) as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class Arrival:
    postgres: Postgres | None
    storage: Storage
    settings: Settings
    documents: BcfDocumentStore
    links: TopicLinkStore
    viewpoints: ViewpointStore

    async def comment(self, topic: TopicContext, comment: CommentGET) -> None:
        """Sign the comment when its topic is a control plan's; a failure is logged by its type and leaves the comment
        unsigned, which its author may still have signed through ``/kpl/1.0``."""
        if self.postgres is None or LABEL not in (topic.topic.labels or []):
            return
        try:
            await self._sign(self.postgres, topic, comment)
        except Exception as exc:  # the comment stands; nothing of it goes to the log
            _log.warning("a verifikat was not signed on arrival: %s", type(exc).__name__)

    async def _sign(self, database: Postgres, topic: TopicContext, comment: CommentGET) -> None:
        from opencde.kpl.routes import sign_comment  # it imports the BCF routes that import this module

        if await sign_comment(topic, comment, self.viewpoints, database, self.storage, self.settings) is None:
            return  # signed already
        referenced = await self.links.references(
            user_id=topic.user_id, project_id=topic.project_id, topic_guid=topic.guid
        )
        documents: list[dict[str, Any]] = []
        for reference in referenced:
            if not reference.document_guid:
                continue
            found = await self.documents.get(
                user_id=topic.user_id, project_id=topic.project_id, guid=reference.document_guid
            )
            if found is not None:
                documents.append({"guid": found["guid"], "sha256": _sha256(self.storage, found["storage_key"])})
        key, key_id = await signing.signer(database, self.settings.data_dir)
        payload = {
            "v": 1,
            "kind": KIND,
            "server": self.settings.public_url.rstrip("/"),
            "project_id": topic.project_id,
            "signed_at": now_iso(),
            "topic_guid": topic.guid,
            "comment_guid": comment.guid,
            "author": comment.author,
            "author_id": topic.user_id,
            "date": comment.date,
            "comment_sha256": hashlib.sha256(comment.comment.encode("utf-8")).hexdigest(),
            "viewpoint_guid": comment.viewpoint_guid,
            "documents": sorted({d["guid"]: d for d in documents}.values(), key=lambda d: d["guid"]),
            "topic_status": topic.topic.topic_status,
            "labels": list(topic.topic.labels or []),
        }
        data = signing.jws(key, key_id, payload).encode("ascii")
        storage_key = make_key("bcf-documents", new_id())
        self.storage.write_bytes(storage_key, data)
        guid = new_id()
        try:
            await self.documents.create(
                project_id=topic.project_id,
                guid=guid,
                filename=f"{comment.guid}.jws",
                author=topic.username,
                storage_key=storage_key,
                size=len(data),
            )
        except BaseException:
            self.storage.delete(storage_key)
            raise
        await self.links.add_reference(
            project_id=topic.project_id,
            topic_guid=topic.guid,
            author=topic.username,
            body=DocumentReferencePOST(document_guid=guid, description=DESCRIPTION),
        )


def arrival(
    postgres: PostgresDep,
    storage: StorageDep,
    settings: SettingsDep,
    documents: BcfDocumentsDep,
    links: LinksDep,
    viewpoints: ViewpointsDep,
) -> Arrival:
    return Arrival(postgres, storage, settings, documents, links, viewpoints)


ArrivalDep = Annotated[Arrival, Depends(arrival)]
