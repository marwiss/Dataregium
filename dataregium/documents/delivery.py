# This file was generated with the assistance of an AI coding tool.
"""A version is tried against the project's IDS documents when it is delivered (F301 a): when it is published, by
itself, with its container or with an information model, and when a container that an IDS requirement reaches is
shared, whose requirements' results are kept from then on. Its other checks are made with every version.

A version not tried against the documents as they are now is checked by the server at that moment: the delivery is
answered 409 with ``reason`` ``checking``, ``checks`` that names ``ids`` and ``Retry-After``, and is made again when the
check is done.
"""

from __future__ import annotations

from typing import Any

from dataregium.documents import requirements
from dataregium.documents.validation import SCHEMA_KINDS, Validation
from dataregium.errors import CODE_CONFLICT, ApiError
from dataregium.repos.reading import restore_record

RETRY_SECONDS = 10
#: The check an issue comes from, by its kind; the kinds of the IFC schema's own rules are ``schema``'s.
CHECK_OF = {"reachability": "graph", "geometry": "graph"} | dict.fromkeys(SCHEMA_KINDS, "schema")


def checking(*, for_ids: bool = False) -> ApiError:
    """409 for a version whose check is not done; ``checks`` says that it was started for the IDS documents."""
    message = "The version is still being checked"
    if for_ids:
        message = "The version is being checked against the project's IDS documents"
    return ApiError(
        409,
        f"{message}; try again when the check is done",
        code=CODE_CONFLICT,
        details={"reason": "checking", **({"checks": ["ids"]} if for_ids else {})},
        headers={"Retry-After": str(RETRY_SECONDS)},
    )


def failing(validation: Validation) -> list[str]:
    """The checks that found the version's errors, so that a client can tell the IFC schema's from the project's
    requirements; ``validation`` is one read ``with_issues``."""
    kinds = {str(issue["kind"]) for issue in validation.issues if issue.get("severity") == "error"}
    return sorted({CHECK_OF.get(kind, kind) for kind in kinds})


async def ordered(service: Any, git: Any, storage: Any, record: Any, validation: Validation | None) -> bool:
    """Whether the version was not tried against the IDS documents as they are now, and its check is ordered."""
    if service is None or validation is None or validation.state != "done":
        return False
    if await service.tried_against_ids(record.project_id, validation.checks):
        return False
    await restore_record(git, storage, record)  # an old version's file, read back out of git (F94 c)
    return await service.check_again(record) is not None


async def ready(
    service: Any,
    git: Any,
    storage: Any,
    documents: Any,
    *,
    user_id: str,
    containers: list[dict[str, Any]],
) -> None:
    """Raise ``checking`` unless the latest version of each container is tried, once every check is ordered."""
    waiting = for_ids = False
    for container in containers:
        latest = container["latest_version"]
        if service is None or latest is None or not service.wants(str(latest["files"][0]["file_name"])):
            continue
        index = int(latest["version_index"])
        named = {"user_id": user_id, "document_id": container["document_id"], "version_index": index}
        record, validation = await documents.version(**named), await documents.validation(**named)
        if record is None or validation is None:
            continue
        waiting = waiting or validation.status == "pending"
        for_ids = await ordered(service, git, storage, record, validation) or for_ids
    if waiting or for_ids:
        raise checking(for_ids=for_ids)


async def waits_to_be_shared(database: Any, project_id: str, container: dict[str, Any]) -> bool:
    """Whether an IDS requirement reaches the container's revision in wip and is not tried yet."""
    revision = container["revision"]
    if revision is None or revision["state"] != "wip":
        return False
    return await requirements.waits_for_ids(database, project_id, str(revision["revision_id"]))
