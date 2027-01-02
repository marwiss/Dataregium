# This file was generated with the assistance of an AI coding tool.
"""Dataspatium's write tools on an IFC model and its topology of the walls, through ifc-model-ops (ADR 0036, ADR 0021).

The operations are applied by the core of ifc-model-ops (github.com/marwiss/IFC-Model-Ops, AGPL-3.0-or-later), a
locked dependency and never a copy: its ``_ChangeSet`` (``ChangeSet``), its topology (``_ifc_topology``, with the walls
it could not read and those with an open end) and its guard of the STEP ids (``_ifc_hold_ids``, ``_ifc_keep_guard``,
the owner's decision F70 d), so that one list of operations gives the same model in the app and on the server. The
operations, their fields and their limits are those of its catalogue (``ifc_model_ops.catalogue()``), which the core
checks itself. A change set that carries the operations as ``ops`` (``documents/changes.py``) is tried by the apply
worker (``apply.py``), which runs them with :func:`run` on the base version's file; the topology worker
(``topology.py``) finds the rooms of a file (the owner's decision F36 a). The server's own part is below: the
operations stamp the core's own owner history with this server as the application and the core's neutral user, so
that no person comes into the file (core 1.34.0 and later; the journal names the proposer), the owner histories of
IfcMCP's edits name the proposer and this server (:class:`ServerChangeSet`), and :func:`run` gives the answer the
workers report.
"""

from __future__ import annotations

import re
from typing import Any

from ifc_model_ops import (
    ModelOpsError as DataspatiumError,
)
from ifc_model_ops import (
    _ChangeSet,
    _cs_angle,
    _cs_crs_facts,
    _ifc_hold_ids,
    _ifc_ids,
    _ifc_is_guard,
    _ifc_keep_guard,
    _ifc_topology,
)

from dataregium import __version__

__all__ = [
    "SERVER",
    "DataspatiumError",
    "ServerChangeSet",
    "_ChangeSet",
    "_cs_angle",
    "_cs_crs_facts",
    "_ifc_hold_ids",
    "_ifc_ids",
    "_ifc_is_guard",
    "_ifc_keep_guard",
    "_ifc_topology",
    "run",
]


# ---- the server's own --------------------------------------------------------------------------------------------

SERVER = "Dataregium"  # the organisation and the application that the owner histories name beside the proposer
#: The application of the owner history the operations stamp (the core's ``history``): this server, never a person.
HISTORY = {"application": {"identifier": SERVER, "name": SERVER, "version": __version__, "developer": SERVER}}
MAX_NOTES = 100
MAX_MESSAGE = 300
# How apply_all() above words the operation that failed: its step counted from 1, its tool, and why.
FAILED_STEP = re.compile(r"^step ([0-9]+)(?: \(([a-z_]+)\))?: (.*)$", re.DOTALL)


class ServerChangeSet(_ChangeSet):
    """``_ChangeSet`` as the server runs it: the owner histories that IfcOpenShell's API makes name the proposer and
    this server, as an IfcPersonAndOrganization and an IfcApplication found in the file from an earlier proposal or
    made in it once, instead of the file's own owner. That holds where the file records owners: always in IFC2X3, where
    every IfcRoot needs one and the original lends the file's, and in a later schema when the file has a user and an
    application, which IfcOpenShell's defaults would name; a file without owners gets none, as in the app. What the
    copy itself makes still gets the file's first owner history (``self.owner``), as in the app."""

    def __init__(
        self,
        model: Any,
        proposer: str,
        changeset_id: str | None = None,
        libraries: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(model, changeset_id=changeset_id, libraries=libraries)
        self.proposer = str(proposer or "unknown")[:255]
        self._owning: tuple[Any, Any] | None = None

    def owner_settings(self) -> Any:
        import ifcopenshell.api.owner.settings as settings

        if self.m.schema == "IFC2X3":
            if self.owner is None:
                return None
        elif not (self.m.by_type("IfcPersonAndOrganization") and self.m.by_type("IfcApplication")):
            return None
        previous = (settings.get_user, settings.get_application)
        settings.get_user = lambda _file: self.owning()[0]  # ty: ignore[invalid-assignment]
        settings.get_application = lambda _file: self.owning()[1]  # ty: ignore[invalid-assignment]
        return previous

    def _identification(self, actor: Any) -> Any:
        return actor.Id if self.m.schema == "IFC2X3" else actor.Identification

    def owning(self) -> tuple[Any, Any]:
        """The proposer as the user and this server as the application of an owner history."""
        if self._owning is not None:
            return self._owning
        import ifcopenshell.api.owner

        application = next(
            (
                found
                for found in self.m.by_type("IfcApplication")
                if found.ApplicationFullName == SERVER and found.Version == __version__
            ),
            None,
        )
        if application is None:
            taken = any(found.ApplicationIdentifier == SERVER for found in self.m.by_type("IfcApplication"))
            organisation = ifcopenshell.api.owner.add_organisation(self.m, identification=SERVER, name=SERVER)
            application = ifcopenshell.api.owner.add_application(
                self.m,
                application_developer=organisation,
                version=__version__,
                application_full_name=SERVER,
                application_identifier=f"{SERVER} {__version__}" if taken else SERVER,  # once in a file (UR1)
            )
        organisation = application.ApplicationDeveloper
        user = next(
            (
                found
                for found in self.m.by_type("IfcPersonAndOrganization")
                if found.TheOrganization.id() == organisation.id()
                and self._identification(found.ThePerson) == self.proposer
            ),
            None,
        )
        if user is None:
            named = "Id" if self.m.schema == "IFC2X3" else "Identification"
            person = self.m.create_entity("IfcPerson", **{named: self.proposer, "FamilyName": self.proposer})
            user = ifcopenshell.api.owner.add_person_and_organisation(self.m, person=person, organisation=organisation)
        self._owning = (user, application)
        return self._owning


#: The operations that give objects other GlobalIds (catalogue 1.48.0).
_RENAMING = frozenset({"adopt_guids", "renew_guids"})


def _renames(ops: list[dict[str, Any]]) -> bool:
    return any(op.get("tool") in _RENAMING for op in ops)


#: The operations that change a shape, which a type may own and its other objects then share.
_SHAPING = frozenset({"rebuild_as_extrusion", "repair_geometry", "remove_representation", "clip_elements"})


#: The operations that say who answers for an object, what it costs or when it is made, which its team is asked about.
_ASSIGNING = frozenset({"assign_actor", "assign_cost", "create_cost_item", "edit_cost_item", "remove_cost_item",
                        "create_task", "assign_work_calendar", "delete_elements"})  # fmt: skip

#: The units that the values of the model are in, shapes and properties alike; a currency is not one of them.
_MEASURING = frozenset({"length", "area", "volume", "angle", "pressure"})


def _given(op: dict[str, Any]) -> set[str]:
    return {key for key, value in op.items() if value is not None}


def _reached(model: Any, ops: list[dict[str, Any]], named: set[str]) -> set[str]:
    """The objects that the operations change without the core naming them, whose teams are asked as well: all of them
    where the origin moves or a unit changes, every object of a type whose shape was changed through one of its
    objects, and every object that shares the solid of one that was edited in place."""
    import ifcopenshell.util.element  # here, since a server without the ifc-db extra imports this module too

    tools = {op.get("tool") for op in ops}
    units = set().union(*(_given(op) for op in ops if op.get("tool") == "set_units"))
    reached: set[str] = set()
    if units & _MEASURING:
        reached |= _objects(model)
    elif "currency" in units:
        reached |= {str(one.GlobalId) for one in model.by_type("IfcCostItem")}
    if "rebase_coordinates" in tools:
        reached |= {str(one.GlobalId) for one in model.by_type("IfcProduct")}
    if "edit_element" in tools:
        reached |= _sharing(model, named)
    if tools & (_MOVES | _JOINS_RUNS) or any(map(_moves, ops)):  # what stands in a pipe goes with it
        reached |= _carried(model, named)
    if tools & _ON_LINES:
        reached |= _along(model, named)
    if "edit_structural_item" in tools:  # a load that is changed, for the member or the node it is on
        for relation in model.by_type("IfcRelConnectsStructuralActivity"):
            if relation.RelatedStructuralActivity.GlobalId in named:
                reached.add(str(relation.RelatingElement.GlobalId))
            elif relation.RelatingElement.GlobalId in named:  # a load has the shape of the member it lies on
                reached.add(str(relation.RelatedStructuralActivity.GlobalId))
    if "edit_grid" in tools:  # an axis that is renamed takes the name of its lines on the drawings with it
        for relation in model.by_type("IfcRelAssignsToProduct"):
            if relation.RelatingProduct.is_a("IfcGrid") and relation.RelatingProduct.GlobalId in named:
                reached |= {str(one.GlobalId) for one in relation.RelatedObjects}
    if tools & (_JOINS_RUNS | _SIZES_PORTS) or "edit_element" in tools:  # a segment's ports go with its ends
        reached |= _ports(model, named)
    if tools & _SIZES_PORTS:  # of a type too, whose objects' ports say its section
        for kind in model.by_type("IfcTypeObject"):
            if kind.GlobalId in named:
                objects = {str(one.GlobalId) for one in ifcopenshell.util.element.get_types(kind)}
                reached |= objects | _ports(model, objects)
    if tools & _ON_TYPES:
        for kind in model.by_type("IfcTypeObject"):
            if kind.GlobalId in named:
                reached |= {str(one.GlobalId) for one in ifcopenshell.util.element.get_types(kind)}
    if not tools & _SHAPING:
        return reached
    for root in _roots(model):
        if root.GlobalId not in named:
            continue
        kind = root if root.is_a("IfcTypeObject") else ifcopenshell.util.element.get_type(root)
        if kind is not None:
            reached |= {str(one.GlobalId) for one in ifcopenshell.util.element.get_types(kind) if one.GlobalId}
    return reached


#: The operations that say what a type is of, which then holds for every object of it.
_ON_TYPES = frozenset(
    {
        "assign",
        "set_constituents",
        "set_shape_aspect",
        "set_surface_texture",
        "set_face_style",
        "set_service_life",
    }
)
_MOVES = frozenset(
    {
        "transform_elements",
        "rotate_elements",
        "mirror_elements",
        "align_walls",
        "place_along",
        "update_alike_assemblies",  # a wall in one of them, with its doors and windows
    }
)
#: The operations that change an alignment, which what is placed or swept along it follows.
_ON_LINES = frozenset({"create_alignment", "edit_alignment", "set_stationing", "set_line_events"})
#: The operations that cut a pipe, duct or cable segment or move its ends, and its ports with them.
_JOINS_RUNS = frozenset({"split_segment", "create_fitting", "insert_in_segment", "resize_run", "set_run_fall"})
#: The operations that write the sizes on the ports of a segment or a fitting, itself or through its type (catalogue
#: 1.89.0).
_SIZES_PORTS = frozenset({"set_port_sizes", "edit_type", "update_type", "change_type"})
#: The fields of edit_element that move an element, and with it what stands in its openings.
_MOVING = frozenset({"start", "end", "through", "straight", "base", "slant", "slope", "top"})
#: The fields of edit_element that shape a roof anew, and with it its dormers and the windows in them.
_ROOFING = frozenset({"pitch", "pitches", "lower_pitch", "break", "overhang", "outline"})


def _moves(op: dict[str, Any]) -> bool:
    """Whether an operation moves what it names, and with it what stands in it."""
    return (
        (op.get("tool") == "edit_element" and bool((_MOVING | _ROOFING) & _given(op)))
        or (op.get("tool") == "edit_storey" and op.get("contents") == "move")
        or (op.get("tool") == "move_spatial" and op.get("keep_place") is False)
    )


def _carried(model: Any, named: set[str]) -> set[str]:
    """What moves with the named elements: their openings with the doors and windows in them, and everything placed in
    relation to them, such as the parts of an assembly, the bars in a beam, the ports of a pipe and what a storey
    holds."""
    reached: set[str] = set()
    waiting = [one.ObjectPlacement for one in model.by_type("IfcProduct") if one.GlobalId in named]
    seen: set[int] = set()
    while waiting:
        placement = waiting.pop()
        if placement is None or placement.id() in seen:
            continue
        seen.add(placement.id())
        for user in model.get_inverse(placement):
            if user.is_a("IfcProduct"):
                reached.add(str(user.GlobalId))
            elif user.is_a("IfcObjectPlacement"):
                waiting.append(user)
    for voids in model.by_type("IfcRelVoidsElement"):
        if voids.RelatingBuildingElement.GlobalId in named:
            opening = voids.RelatedOpeningElement
            reached.add(str(opening.GlobalId))
            for filling in getattr(opening, "HasFillings", None) or ():
                reached.add(str(filling.RelatedBuildingElement.GlobalId))
    return reached


def _along(model: Any, named: set[str]) -> set[str]:
    """What follows the named alignments: their layouts, segments and stations, and what is placed or swept along
    them."""
    reached: set[str] = set()
    lines = [one for one in model.by_type("IfcProduct") if one.GlobalId in named and one.is_a("IfcAlignment")]
    for line in lines:
        if line.Representation is not None:
            reached |= _shown_by(model, [part for part in model.traverse(line.Representation) if part.is_a("IfcCurve")])
    seen: set[int] = set()
    while lines:
        whole = lines.pop()
        if whole.id() in seen:
            continue
        seen.add(whole.id())
        reached.add(str(whole.GlobalId))
        for relation in getattr(whole, "IsNestedBy", None) or ():
            lines += relation.RelatedObjects
    return reached


def _objects(model: Any) -> set[str]:
    return {str(one.GlobalId) for kind in ("IfcObject", "IfcTypeObject") for one in model.by_type(kind)}


def _ports(model: Any, named: set[str]) -> set[str]:
    """The ports of the named elements."""
    import ifcopenshell.util.system

    elements = [one for one in model.by_type("IfcElement") if one.GlobalId in named]
    return {str(port.GlobalId) for one in elements for port in ifcopenshell.util.system.get_ports(one)}


def _sharing(model: Any, named: set[str]) -> set[str]:
    """The products and types whose shapes hold a solid that a named product's shape holds too."""
    reached: set[str] = set()
    for product in model.by_type("IfcProduct"):
        if product.GlobalId not in named or product.Representation is None:
            continue
        solids = [part for part in model.traverse(product.Representation) if part.is_a("IfcSolidModel")]
        reached |= _shown_by(model, solids)
    return reached


def _shown_by(model: Any, parts: list[Any]) -> set[str]:
    """The products and types whose shapes hold any of the parts of shapes."""
    reached: set[str] = set()
    waiting = list(parts)
    seen = {part.id() for part in waiting}
    while waiting:
        for user in model.get_inverse(waiting.pop()):
            if user.id() in seen:
                continue
            seen.add(user.id())
            if user.is_a("IfcProduct") or user.is_a("IfcTypeProduct"):
                reached.add(str(user.GlobalId))
            elif any(user.is_a(kind) for kind in _HOLDS_SHAPES):
                waiting.append(user)
    return reached


def _measured(model: Any, ops: list[dict[str, Any]]) -> set[str]:
    """What the objectives that the operations change hold for, by the names, ids or refs they give; read before and
    after them, since an objective may get another name."""
    given = {str(op.get("objective")).strip().casefold() for op in ops if op.get("tool") == "edit_objective"}
    if not given:
        return set()
    return {
        str(one.GlobalId)
        for relation in model.by_type("IfcRelAssociatesConstraint")
        if {str(relation.RelatingConstraint.id()), str(relation.RelatingConstraint.Name).strip().casefold()} & given
        or any(name.startswith("new-") for name in given)  # a ref of the change set's own, which may hold for any
        for one in relation.RelatedObjects
    }


def _on_layers(model: Any, ops: list[dict[str, Any]]) -> set[str]:
    """What lies on the presentation layers that the operations rename, merge or remove, which name no element."""
    names = {str(op.get("layer")).strip().casefold() for op in ops if op.get("tool") in ("edit_layer", "remove_layer")}
    if not names:
        return set()
    layers = model.by_type("IfcPresentationLayerAssignment")
    return _shown_by(
        model,
        [part for one in layers if str(one.Name).strip().casefold() in names for part in one.AssignedItems or ()],
    )


#: What stands between a solid or a curve and the product or type it is the shape of or places.
_HOLDS_SHAPES = ("IfcRepresentationItem", "IfcRepresentation", "IfcRepresentationMap", "IfcProductRepresentation",
                 "IfcObjectPlacement")  # fmt: skip


def _assigned(model: Any) -> dict[int, set[int]]:
    """What each object is assigned to (an organisation, a cost item, a task), by STEP ids."""
    held: dict[int, set[int]] = {}
    for relation in model.by_type("IfcRelAssigns"):
        to = next((getattr(relation, name) for name in _ASSIGNS_TO if getattr(relation, name, None) is not None), None)
        if to is None:
            continue
        for one in relation.RelatedObjects or ():
            held.setdefault(one.id(), set()).add(to.id())
    return held


_ASSIGNS_TO = ("RelatingActor", "RelatingControl", "RelatingProcess", "RelatingProduct", "RelatingResource")


def _roots(model: Any) -> list[Any]:
    return list(model.by_type("IfcRoot"))


def run(
    model: Any,
    ops: list[dict[str, Any]],
    *,
    proposer: str,
    changeset_id: str | None = None,
    libraries: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """The operations applied to ``model`` in their order, as the app applies them.

    The answer says how many operations there are and how many applied, the GlobalId of each created element by its
    ref (``created``), the GlobalIds of what they created or changed and is still there (``objects``) and of what they
    deleted (``removed``), the notes on what an operation could not do in the file's schema, and in ``failed`` the
    operation that failed: its index from 0, its tool and why, in the words of the copy, which may quote its
    arguments and the names in the file. The operations after it are not applied, as in the app.

    With ``changeset_id`` the GlobalIds the operations make are derived from it as the core's formula says, so that the
    app's preview, a replay and the server give an element the same GlobalId; one the model holds already fails the
    give an element the same GlobalId; one the model holds already fails the
    change set, and ``failed`` then names it as ``global_id``. ``libraries`` are the type libraries the server opened
    for ``append_type``, ``update_type``, ``lift_type``, ``append_element`` and ``append_flat`` (ADR 0038), by the id the
    operations name them by.

    What the operations make and change gets the core's own owner history, with this server as the application and
    the core's neutral user (:data:`HISTORY`), where the file records owners; ``proposer`` is in the journal, not in
    the file, since the core keeps every person out of it (core 1.34.0).
    """
    del proposer  # the journal's, not the file's
    history = HISTORY if model.by_type("IfcOwnerHistory") else None  # a file without owners gets none, as in the app
    changeset = _ChangeSet(model, changeset_id=changeset_id, history=history, libraries=libraries)
    failed: dict[str, Any] | None = None
    # An object keeps its STEP id when it is given another GlobalId, so what had which is told by it afterwards.
    before = {root.id(): root.GlobalId for root in _roots(model)} if _renames(ops) else {}
    stood = _objects(model)
    layered = _on_layers(model, ops) | _measured(model, ops)
    assigned = _assigned(model) if _ASSIGNING & {op.get("tool") for op in ops} else {}
    try:
        changeset.apply(ops)
    except DataspatiumError as exc:
        failed = _failed(str(exc))
        held = getattr(exc, "global_id", None)
        if held:
            failed["global_id"] = str(held)
    removed = {str(record["guid"]) for record in changeset.deleted if record.get("guid")}
    now = {root.id(): root.GlobalId for root in _roots(model)} if before else {}
    renamed = [
        {"step_id": step_id, "old": old, "new": now[step_id]}
        for step_id, old in before.items()
        if now.get(step_id, old) != old
    ]
    removed |= {
        str(old) for step_id, old in before.items() if step_id not in now and old
    }  # under the GlobalId the base has
    made = [*changeset.created, *changeset.changed.values()]
    named = {str(record["guid"]) for record in made if record.get("guid")}
    reassigned: set[str] = set()
    if _ASSIGNING & {op.get("tool") for op in ops}:  # the core names the cost item or the organisation, not these
        after = _assigned(model)
        moved = {step_id for step_id in {*assigned, *after} if assigned.get(step_id) != after.get(step_id)}
        reassigned = {str(root.GlobalId) for root in _roots(model) if root.id() in moved}
    gone = stood - _objects(model)  # with an element its openings go, and with an alignment its segments, unnamed
    return {
        "count": len(ops),
        "applied": len(ops) if failed is None else int(failed["op"] or 0),
        "created": {
            str(record["ref"]): str(record["guid"])
            for record in changeset.created
            if record.get("ref") and record.get("guid")
        },
        "objects": sorted({guid for guid in named if guid not in removed or guid in now.values()}),
        "reached": sorted(
            (_reached(model, ops, named) | reassigned | layered | gone | _measured(model, ops)) - named - removed
        ),
        "removed": sorted(removed),
        "renamed": renamed,
        "notes": [str(note)[:MAX_MESSAGE] for note in changeset.notes[:MAX_NOTES]],
        "failed": failed,
    }


def _failed(message: str) -> dict[str, Any]:
    """The failed operation from the words of ``apply_all``; without an index and a tool when the file cannot take the
    operations at all, as an IFC2X3 file without an owner history."""
    match = FAILED_STEP.match(message)
    if match is None:
        return {"op": None, "tool": None, "error": message[:MAX_MESSAGE]}
    return {"op": int(match.group(1)) - 1, "tool": match.group(2), "error": match.group(3)[:MAX_MESSAGE]}
