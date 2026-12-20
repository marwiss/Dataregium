# This file was generated with the assistance of an AI coding tool.
"""Dataspatium's write tools on an IFC model and its topology of the walls, through ifc-model-ops (ADR 0036, ADR 0021).

The operations are applied by the core of ifc-model-ops (github.com/marwiss/ifc-model-ops, AGPL-3.0-or-later), a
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

from opencde import __version__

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
                if found.ApplicationIdentifier == SERVER and found.Version == __version__
            ),
            None,
        )
        if application is None:
            organisation = ifcopenshell.api.owner.add_organisation(self.m, identification=SERVER, name=SERVER)
            application = ifcopenshell.api.owner.add_application(
                self.m,
                application_developer=organisation,
                version=__version__,
                application_full_name=SERVER,
                application_identifier=SERVER,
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
    for ``append_type``, ``update_type`` and ``lift_type`` (ADR 0038), by the id the operations name them by.

    What the operations make and change gets the core's own owner history, with this server as the application and
    the core's neutral user (:data:`HISTORY`), where the file records owners; ``proposer`` is in the journal, not in
    the file, since the core keeps every person out of it (core 1.34.0).
    """
    del proposer  # the journal's, not the file's
    history = HISTORY if model.by_type("IfcOwnerHistory") else None  # a file without owners gets none, as in the app
    changeset = _ChangeSet(model, changeset_id=changeset_id, history=history, libraries=libraries)
    failed: dict[str, Any] | None = None
    try:
        changeset.apply(ops)
    except DataspatiumError as exc:
        failed = _failed(str(exc))
        held = getattr(exc, "global_id", None)
        if held:
            failed["global_id"] = str(held)
    removed = {str(record["guid"]) for record in changeset.deleted if record.get("guid")}
    made = [*changeset.created, *changeset.changed.values()]
    return {
        "count": len(ops),
        "applied": len(ops) if failed is None else int(failed["op"] or 0),
        "created": {
            str(record["ref"]): str(record["guid"])
            for record in changeset.created
            if record.get("ref") and record.get("guid")
        },
        "objects": sorted({str(record["guid"]) for record in made if record.get("guid")} - removed),
        "removed": sorted(removed),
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
