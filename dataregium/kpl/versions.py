# This file was generated with the assistance of an AI coding tool.
"""An IFC version's signature (F266 d, F268 a, SA-254): when a version of a container holds a control plan, the server
signs the version as a JWS (``kind`` ``container_version``) and adds it as a BCF document ``<document_id>-v<n>.jws``
with a document reference from the plan's own topic.

The plan's topic is the project's topic whose guid is the IfcWorkPlan's GlobalId expanded to a UUID and which has the
label ``Kontrollplan``; without one, nothing is signed. The JWS names the version's SHA-256, its revision's state and
``previous``, the SHA-256 of the document's last signed version's JWS, so that the chain can be followed. The
signature is kept in ``version_signatures``, once per version and plan topic.
"""

from __future__ import annotations

import hashlib
import uuid
from typing import Any

from dataregium.bcf.schemas import DocumentReferencePOST
from dataregium.ids import new_id
from dataregium.kpl import signing
from dataregium.kpl.arrival import DESCRIPTION, LABEL
from dataregium.postgres.database import Postgres
from dataregium.settings import Settings
from dataregium.storage import Storage, make_key
from dataregium.store.cde import BcfDocumentStore, TopicLinkStore
from dataregium.timeutil import now_iso

KIND = "container_version"
IFC_BASE64 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"

VERSION = """
SELECT v.id, v.document_id, v.version_index, v.sha256, v.file_name, v.storage_key, d.project_id,
       r.state, u.username
FROM document_versions v
JOIN documents d ON d.document_id = v.document_id
LEFT JOIN document_revisions r ON r.id = v.revision_id
LEFT JOIN users u ON u.id = v.uploaded_by
WHERE v.id = $1
"""
#: Whether the project has a topic with the label at all, before a version's file is read.
LABELLED = "SELECT 1 AS n FROM topics t WHERE t.project_id = $1 AND $2 = ANY(t.labels) LIMIT 1"
#: The plan's topic: the project's, with the label.
PLAN_TOPIC = "SELECT t.guid FROM topics t WHERE t.project_id = $1 AND t.guid = $2 AND $3 = ANY(t.labels)"
PREVIOUS = """
SELECT jws_sha256 FROM version_signatures
WHERE document_id = $1 AND topic_guid = $2 AND version_index < $3
ORDER BY version_index DESC LIMIT 1
"""
SIGNED_ADD = """
INSERT INTO version_signatures (version_id, topic_guid, project_id, document_id, version_index, key_id, jws_sha256,
                                bcf_document_guid, signed_at)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
ON CONFLICT (version_id, topic_guid) DO NOTHING
RETURNING version_id
"""
SIGNED_DROP = "DELETE FROM version_signatures WHERE version_id = $1 AND topic_guid = $2"


def expand(global_id: str) -> str:
    """An IFC GlobalId (22 characters of IFC's base64) as the UUID it encodes; ValueError for one that is none."""
    if len(global_id) != 22 or global_id[0] not in "0123":
        raise ValueError("no IFC GlobalId")
    number = 0
    for character in global_id:
        position = IFC_BASE64.find(character)
        if position < 0:
            raise ValueError("no IFC GlobalId")
        number = number * 64 + position
    return str(uuid.UUID(int=number))


async def sign_version(
    database: Postgres,
    storage: Storage,
    settings: Settings,
    documents: BcfDocumentStore,
    links: TopicLinkStore,
    version_id: str,
    plans: list[str],
) -> int:
    """Sign the version once for each of its plans' topics; returns how many were signed now."""
    version = await database.one(VERSION, version_id)
    if version is None or not version["username"]:
        return 0
    signed = 0
    for global_id in plans:
        try:
            guid = expand(global_id)
        except ValueError:
            continue
        if await database.one(PLAN_TOPIC, version["project_id"], guid, LABEL) is None:
            continue
        if await _sign(database, storage, settings, documents, links, version, guid):
            signed += 1
    return signed


async def _sign(
    database: Postgres,
    storage: Storage,
    settings: Settings,
    documents: BcfDocumentStore,
    links: TopicLinkStore,
    version: dict[str, Any],
    topic_guid: str,
) -> bool:
    previous = await database.one(PREVIOUS, version["document_id"], topic_guid, version["version_index"])
    key, key_id = await signing.signer(database, settings.data_dir)
    signed_at = now_iso()
    payload = {
        "v": 1,
        "kind": KIND,
        "server": settings.public_url.rstrip("/"),
        "project_id": version["project_id"],
        "signed_at": signed_at,
        "topic_guid": topic_guid,
        "document_id": version["document_id"],
        "version_index": int(version["version_index"]),
        "file_sha256": version["sha256"],
        "state": version["state"],
        "previous": previous["jws_sha256"] if previous else None,
    }
    data = signing.jws(key, key_id, payload).encode("ascii")
    document_guid = new_id()
    # The row first, so that two rounds never add two documents for one version.
    added = await database.one(
        SIGNED_ADD,
        version["id"],
        topic_guid,
        version["project_id"],
        version["document_id"],
        int(version["version_index"]),
        key_id,
        hashlib.sha256(data).hexdigest(),
        document_guid,
        signed_at,
    )
    if added is None:
        return False
    storage_key = make_key("bcf-documents", new_id())
    try:
        storage.write_bytes(storage_key, data)
        await documents.create(
            project_id=version["project_id"],
            guid=document_guid,
            filename=f"{version['document_id']}-v{version['version_index']}.jws",
            author=version["username"],
            storage_key=storage_key,
            size=len(data),
        )
    except BaseException:
        storage.delete(storage_key)
        await database.execute(SIGNED_DROP, version["id"], topic_guid)
        raise
    await links.add_reference(
        project_id=version["project_id"],
        topic_guid=topic_guid,
        author=version["username"],
        body=DocumentReferencePOST(document_guid=document_guid, description=DESCRIPTION),
    )
    return True
