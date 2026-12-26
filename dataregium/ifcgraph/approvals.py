# This file was generated with the assistance of an AI coding tool.
"""The approvals a model holds, and whether an AI's edits made or changed one: a person approves, never an AI.

The words of a status are refused where the AI writes them (``dataregium.mcp.approval_words``); this looks at the
model before and after, so that no way to an IfcApproval is missed. An element that is deleted takes its place under
an approval with it, and the last one the approval too, which is no change of the approval."""

from __future__ import annotations

from typing import Any, NamedTuple

#: The classes of what ties an approval to things and to people, in IFC2X3, IFC4 and IFC4X3.
_TIES = (
    "IfcApprovalRelationship",
    "IfcResourceApprovalRelationship",
    "IfcRelAssociatesApproval",
    "IfcApprovalActorRelationship",
    "IfcApprovalPropertyRelationship",
)
_THINGS = ("RelatedObjects", "RelatedResourceObjects", "ApprovedProperties")
#: The provenance of what the MCP tools propose starts with this.
BY_AI = "mcp:"
SAID = "only a person approves: the change set makes or changes an approval (IfcApproval)"


class Standing(NamedTuple):
    """An approval, or what ties one: what it says, the approval it ties (None for an approval), and what it is about."""

    facts: str
    approval: int | None
    things: frozenset[int]


def approvals(model: Any) -> dict[int, Standing]:
    """Each approval and tie by its STEP id."""
    found: dict[int, Standing] = {}
    for name in ("IfcApproval", *_TIES):
        try:
            entities = model.by_type(name)
        except RuntimeError:  # not a class of the file's schema
            continue
        for entity in entities:
            facts = entity.get_info(recursive=False)
            things = frozenset(one.id() for key in _THINGS for one in facts.pop(key, None) or ())
            facts.pop("OwnerHistory", None)  # who changed a tie when what it is about was deleted
            of = facts.get("RelatingApproval") or facts.get("Approval")
            said = str(sorted((key, str(value)) for key, value in facts.items()))
            found[entity.id()] = Standing(said, None if name == "IfcApproval" else of.id() if of else 0, things)
    return found


def _there(model: Any, step_id: int) -> bool:
    try:
        model.by_id(step_id)
    except RuntimeError:
        return False
    return True


def written(before: dict[int, Standing], model: Any) -> bool:
    """Whether the model has an approval, or something under one, that ``before`` did not have as it is now, or has
    lost an approval though something it was about is left."""
    now = approvals(model)
    for step_id, standing in now.items():
        was = before.get(step_id)
        if was is None or was.facts != standing.facts or not standing.things <= was.things:
            return True
    for step_id, was in before.items():
        if was.approval is None and step_id not in now:
            about = {thing for tie in before.values() if tie.approval == step_id for thing in tie.things}
            if not about or any(_there(model, thing) for thing in about):
                return True
    return False
