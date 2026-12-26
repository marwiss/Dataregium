# This file was generated with the assistance of an AI coding tool.
"""The approvals a model holds, and whether an AI's edits made or changed one: a person approves, never an AI.

The words of a status are refused where the AI writes them (``dataregium.mcp.approval_words``); this looks at the
model before and after, so that no way to an IfcApproval is missed. An element that is deleted takes its place under
an approval with it, which is no change of the approval."""

from __future__ import annotations

from typing import Any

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


def approvals(model: Any) -> dict[int, tuple[str, frozenset[int]]]:
    """Each approval and tie by its STEP id: what it says, and the things it is about."""
    found: dict[int, tuple[str, frozenset[int]]] = {}
    for name in ("IfcApproval", *_TIES):
        try:
            entities = model.by_type(name)
        except RuntimeError:  # not a class of the file's schema
            continue
        for entity in entities:
            facts = entity.get_info(recursive=False)
            things = frozenset(one.id() for key in _THINGS for one in facts.pop(key, None) or ())
            facts.pop("OwnerHistory", None)  # who changed a tie when what it is about was deleted
            found[entity.id()] = (str(sorted((key, str(value)) for key, value in facts.items())), things)
    return found


def written(before: dict[int, tuple[str, frozenset[int]]], model: Any) -> bool:
    """Whether the model has an approval, or something under one, that ``before`` did not have as it is now, or has
    lost an approval."""
    now = approvals(model)
    for step_id, (facts, things) in now.items():
        was = before.get(step_id)
        if was is None or was[0] != facts or not things <= was[1]:
            return True
    return any("'IfcApproval')" in facts for step_id, (facts, _) in before.items() if step_id not in now)
