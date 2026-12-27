# This file was generated with the assistance of an AI coding tool.
"""The change set: the form of a proposed change to an IFC model, and its published schema (ADR 0021).

A change travels as the ``bim_snippet`` of a BCF 3.0 topic whose ``snippet_type`` is ``DataregiumIfcChangeSet`` and
whose ``reference_schema`` is ``GET /documents/1.0/ifc-changes/schema``: this module's model, as JSON Schema. The
snippet names its base version, who proposed it (and which AI model and tool call, where an AI did) and the changes,
each on one attribute of one instance: the instance by a GlobalId and a path from the rooted entity, or by its
STEP id only where no GlobalId reaches it (the owner's rule of 2026-11-10); the path is in IFC's attribute names
with indexes, such as ``IsDefinedBy[0].RelatingPropertyDefinition.HasProperties[2]``.
A change to an instance that several share changes it for all of them, unless ``copy`` asks for a copy. The server
checks the form here; what the changes do to the model is checked when a proposal is tried (the next step).

A change set may also carry Dataspatium's write tools as ``ops`` in the form ``dataspatium-tools/1`` (``ops_form``):
each operation names its tool and holds the tool's arguments beside it, and the trial applies them with the app's own
code (``ifcgraph/ops.py``) before the changes, which then may be none, since they describe what the operations do to
existing instances. Each operation is checked as the write tools check a call (``mcp/write_tools.py``), in order on
an empty change set: the tool must make it, within its limits, and every field it carries must be one the tool gives
that value, or null. ``keep_theirs`` lists the keys of conflicts the proposer gave up, as the server named them.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Iterable
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

from dataregium.mcp import write_tools

SNIPPET_TYPE = "DataregiumIfcChangeSet"
#: A whole IFC file proposed on a base version (F204 a, F124 a, ADR 0031), tried and approved as a change set is.
FILE_SNIPPET_TYPE = "DataregiumIfcFile"
SCHEMA_PATH = "/documents/1.0/ifc-changes/schema"
SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"
#: Why a change set is rejected (``POST …/ifc-proposal/reject``), and how much its rejection may say.
REJECT_REASONS = ("wrong_solution", "incomplete", "conflicts", "out_of_scope", "other")
MAX_REJECT_COMMENT = 2_000

MAX_CHANGES = 10_000
MAX_CHANGE_SET_BYTES = 16 * 1024 * 1024
OPS_FORM = "dataspatium-tools/1"
MAX_OPS = MAX_CHANGES

GUID = r"^[0-9A-Za-z_$]{22}$"
# A path from the rooted entity: attribute names, each with an index where the attribute is an aggregate.
PATH = r"^[A-Z][A-Za-z0-9]*(\[[0-9]+\])?(\.[A-Z][A-Za-z0-9]*(\[[0-9]+\])?)*$"
ATTRIBUTE = r"^[A-Z][A-Za-z0-9]*$"
IFC_TYPE = r"^Ifc[A-Za-z0-9]+$"
ENUMERATION = r"^[A-Z_][A-Z0-9_]*$"
# An attribute as the server's conflicts name it: `#170.NominalValue`, or `<guid>/<path>.Name` with an empty path for
# the rooted entity itself.
KEY = rf"^(#[0-9]+|[0-9A-Za-z_$]{{22}}(/({PATH[1:-1]})?)?)\.[A-Z][A-Za-z0-9]*$"

# The write tools whose operations a change set carries: the operations of ifc-model-ops's catalogue, in its order
# (ADR 0036); ``manage_changeset`` is the app's.
OPS_TOOLS: tuple[str, ...] = tuple(str(op["name"]) for op in write_tools.CATALOGUE["operations"])
Tool = Literal[OPS_TOOLS]  # ty: ignore[invalid-type-form]


Text = Annotated[str, StringConstraints(max_length=10_000)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Reference(_Strict):
    """Another instance of the model, as a value: by a GlobalId and a path from it, or by its STEP id where no
    GlobalId reaches it."""

    step_id: int | None = Field(
        None, ge=1, description="The instance's number in the STEP file (`#123`); only where no GlobalId reaches it."
    )
    guid: str | None = Field(None, pattern=GUID, description="The GlobalId of a rooted entity.")
    path: str | None = Field(
        None, max_length=1000, pattern=PATH, description="From the rooted entity to the instance, where it is not it."
    )

    @model_validator(mode="after")
    def _one_of_step_id_and_guid(self) -> Reference:
        if (self.step_id is None) == (self.guid is None):
            raise ValueError("name the instance by step_id or by guid, not both and not neither")
        if self.path is not None and self.guid is None:
            raise ValueError("a path starts from a guid")
        return self


class Typed(_Strict):
    """A value of a defined type, such as `IfcLabel('Wall 1')` or `IfcLengthMeasure(3.2)`."""

    type: str = Field(pattern=IFC_TYPE, max_length=100)
    value: Text | float | bool


class Enumeration(_Strict):
    """An enumeration value, such as `.NOTDEFINED.`, written without its dots."""

    enum: str = Field(pattern=ENUMERATION, max_length=100)


# A value: a scalar, an instance, a typed or enumerated value, or an aggregate of them, which may itself hold
# aggregates (a list of coordinates); deeper nesting does not occur in IFC's attributes.
Item = Text | int | float | bool | None | Reference | Typed | Enumeration
Value = Item | list[Item | list[Item]]


class Change(_Strict):
    """One attribute of one instance: set to a value, or an aggregate's member added or removed; or an instance that
    only its STEP id names, deleted (IFC-DB F13 a: what no GlobalId reaches)."""

    step_id: int | None = Field(
        None,
        ge=1,
        description="The instance changed, by its number in the STEP file; only where no GlobalId and path reach it.",
    )
    guid: str | None = Field(None, pattern=GUID, description="The rooted entity the path starts from.")
    path: str | None = Field(
        None,
        max_length=1000,
        pattern=PATH,
        description="From the rooted entity to the instance changed, in IFC's attribute names with indexes; absent "
        "when the rooted entity itself is changed.",
    )
    attribute: str | None = Field(
        None,
        pattern=ATTRIBUTE,
        max_length=100,
        description="The attribute changed, by its IFC name; none for `delete`.",
    )
    op: Literal["set", "add", "remove", "delete"] = Field(
        description="`set` gives the attribute a value; `add` and `remove` change one member of an aggregate; "
        "`delete` removes an instance named by its STEP id that nothing refers to."
    )
    index: int | None = Field(None, ge=0, description="The member added before, or removed; `add` appends without.")
    old: Value = Field(None, description="The value before, as the proposer saw it; checked when the change is tried.")
    new: Value = Field(None, description="The value after; `null` unsets.")
    copy_: bool = Field(
        False,
        alias="copy",
        description="Change a copy of the instance, for the rooted entity alone, instead of the instance that several "
        "may share.",
    )

    @model_validator(mode="after")
    def _consistent(self) -> Change:
        if (self.step_id is None) == (self.guid is None):
            raise ValueError("name the instance by step_id or by guid, not both and not neither")
        if self.path is not None and self.guid is None:
            raise ValueError("a path starts from a guid")
        if self.op == "delete":
            if self.step_id is None:
                raise ValueError("delete names an instance by its step_id: one that no GlobalId reaches")
            if self.attribute is not None or self.index is not None or self.new is not None or self.copy_:
                raise ValueError("delete takes no attribute, index, new value or copy")
            return self
        if self.attribute is None:
            raise ValueError("set, add and remove name the attribute they change")
        if self.op == "remove" and self.index is None and self.old is None:
            raise ValueError("remove names the member by index or by its old value")
        return self


class Base(_Strict):
    """The document version the changes were made against."""

    document_id: str = Field(pattern=r"^[0-9a-fA-F-]{36}$")
    version_index: int = Field(ge=1, le=1_000_000_000)


class Provenance(_Strict):
    """Who proposed the change, and with what."""

    user: str = Field(min_length=1, max_length=200, description="The user name of the proposer.")
    ai_model: str | None = Field(None, max_length=200, description="The AI model that proposed it, where one did.")
    tool_call: str | None = Field(None, max_length=200, description="The tool call the AI made, where one did.")
    created_at: str | None = Field(None, max_length=40, description="When it was proposed, ISO 8601 in UTC.")


class Op(BaseModel):
    """One operation of Dataspatium's write tools: the tool by its name, and its arguments beside it as the tool's
    JSON schema in the app has them, lengths in metres. The server gives what the operations create the refs `new-1`,
    `new-2` … itself, in the order of the operations that create a wall, a slab, a roof, an opening, a type or a
    building element, and of the rooms that `create_spaces` lists, so an operation carries no ref. It names an element
    or a type by its GlobalId, by its STEP id only where no GlobalId reaches it, or a created one by its ref (F34 a),
    and a storey by its name."""

    model_config = ConfigDict(extra="allow")

    tool: Tool = Field(description="The write tool, as Dataspatium names it.")


Key = Annotated[str, StringConstraints(max_length=1_200, pattern=KEY)]

#: Who made a step, as the client says it: a person's hand, code a person ran, or an AI.
Maker = Literal["hand", "code", "ai"]


class IfcChangeSet(_Strict):
    """A proposed change to an IFC model: its base, its provenance and its changes (ADR 0021), and where an app's
    write tools made it, their operations."""

    model_config = ConfigDict(
        json_schema_extra={  # what the model's validator checks, for a client that reads only the schema
            "if": {"properties": {"ops": {"type": "array"}}, "required": ["ops"]},
            "then": {"required": ["ops_form"]},
            "else": {"properties": {"changes": {"minItems": 1}}},
        }
    )

    schema_: str = Field(
        alias="schema", max_length=1000, description="The address of this schema, as the topic's `reference_schema`."
    )
    base: Base
    provenance: Provenance
    changes: list[Change] = Field(
        max_length=MAX_CHANGES,
        description="At least one, unless `ops` carries the change: then they describe what the operations do to "
        "existing instances, for the merge, and may be none.",
    )
    ops_form: Literal["dataspatium-tools/1"] | None = Field(
        None, description=f"The form of `ops`: `{OPS_FORM}`, Dataspatium's write tools; required with `ops`."
    )
    ops: list[Op] | None = Field(
        None,
        min_length=1,
        max_length=MAX_OPS,
        description="The write tools' operations, applied in order to the base with Dataspatium's own code before "
        "the changes.",
    )
    made_by: list[Maker] | None = Field(
        None,
        min_length=1,
        max_length=MAX_OPS,
        description="Who made each of `ops`, in their order and as many: a person's `hand`, `code` a person ran, or an "
        "`ai`. The proposal's answer gives it to the one who reviews. It is the client's word, which the server "
        "cannot check: it neither reaches the operations nor bears on the trial or the approval.",
    )
    changeset_id: str | None = Field(
        None,
        min_length=1,
        max_length=200,
        pattern=r"\S",
        description="The change set's id, where its client gave it one: the GlobalIds `ops` make are then derived "
        "from it (ifc-model-ops's `derived_global_id`: SHA-256 of `<changeset_id>:<step>:<n>`), so that the app's "
        "preview and the server's trial give an element the same GlobalId; a derived GlobalId the base holds already "
        "fails the trial. Without it they are random.",
    )
    keep_theirs: list[Key] | None = Field(
        None,
        max_length=MAX_CHANGES,
        description="The keys of the conflicts given up, as `conflicts` named them (`#170.NominalValue`, "
        "`<guid>/<path>.Name`): the change set is tried on the document's latest version, and each of these "
        "attributes keeps the latest version's value.",
    )

    @model_validator(mode="after")
    def _ops_or_changes(self) -> IfcChangeSet:
        if self.ops is None and not self.changes:
            raise _at("changes", "a change set holds at least one change, unless ops carries operations")
        if self.ops is not None and self.ops_form != OPS_FORM:
            raise _at("ops_form", f"ops needs ops_form {OPS_FORM}")
        if self.ops is not None:
            problem = ops_problem([op.model_dump() for op in self.ops])
            if problem:
                raise _at("ops", problem)
        if self.made_by is not None and len(self.made_by) != len(self.ops or []):
            raise _at("made_by", "made_by names one maker for each of ops, in their order")
        return self


#: What a malformed operation may raise in the write tools' checks, which were written for a model's calls.
_REFUSED = (write_tools.WriteToolError, TypeError, ValueError, KeyError, IndexError, AttributeError, ArithmeticError)


class OpRefused(ValueError):
    """An operation the write tools would not make: its index from 0 and why, in words that never repeat its data."""

    def __init__(self, index: int, reason: str) -> None:
        super().__init__(reason)
        self.index = index


def _named(name: str, fields: Iterable[str]) -> str:
    """The first of ``fields`` the tool has, for a refusal to name: the tool's own name of it, never the caller's word."""
    known = write_tools.fields_of(name) - {"tool"}
    return next((f": `{field}`" for field in fields if field in known), "")


def take_ops(cs: dict[str, Any], ops: list[Any]) -> None:
    """The operations appended to the change set ``cs`` (``{"ops": [...], "refs": n}``, the write tools' form) in
    their order, each built again from its own fields with the refs counted on from those ``cs`` has given, as
    ``write_tools.call`` counts them, so that the limits of the tools (ids, rooms, lengths, corners, texts) hold for
    operations from any client; :class:`OpRefused` for the first that is not one the tools make, with ``cs`` then
    holding those before it."""
    for index, given in enumerate(ops):
        step = len(cs["ops"]) + 1
        name = given.get("tool") if isinstance(given, dict) else None
        if not isinstance(name, str) or name not in OPS_TOOLS:
            raise OpRefused(index, f"step {step} names no write tool")
        arguments = {key: value for key, value in given.items() if key != "tool"}
        if name == "set_properties" and isinstance(arguments.get("properties"), dict):
            # The wheel's form is an object; the call's a list of {name, value}.
            arguments["properties"] = [{"name": k, "value": v} for k, v in arguments["properties"].items()]
        try:
            built = write_tools.build(cs, name, copy.deepcopy(arguments))
        except _REFUSED as exc:
            said = _named(name, re.findall(r"\w+", str(exc)) if isinstance(exc, write_tools.WriteToolError) else ())
            raise OpRefused(
                index, f"step {step} ({name}) is not one the write tool makes: a value outside its limits or form{said}"
            ) from None
        # One the operation does not have is refused also when it is null, as the core does (ifc-model-ops 1.57.0).
        if set(given) - write_tools.fields_of(name):
            raise OpRefused(index, f"step {step} ({name}) holds a field or a value the write tool would not give it")
        # A field left null is one not given: the wheel reads it as the tool's default.
        other = [k for k, v in given.items() if v is not None and (k not in built or _bare(built[k]) != _bare(v))]
        if other:
            said = _named(name, other)
            raise OpRefused(
                index, f"step {step} ({name}) holds a field or a value the write tool would not give it{said}"
            )
        write_tools.give_refs(cs, built)
        cs["ops"].append(built)


def _bare(value: Any) -> Any:
    """A value without the nulls in its objects, at any depth: a field left null is one not given there too."""
    if isinstance(value, dict):
        return {key: _bare(item) for key, item in value.items() if item is not None}
    return [_bare(item) for item in value] if isinstance(value, list) else value


def ops_problem(ops: list[dict[str, Any]]) -> str | None:
    """Why the operations are not ones the write tools make, or None (SA-218): each is built again from its own
    fields, in order on an empty change set (:func:`take_ops`). The words never repeat the operation's data."""
    try:
        take_ops({"ops": [], "refs": 0}, ops)
    except OpRefused as refused:
        return f"ops: {refused}"
    return None


def change_set_schema(public_url: str) -> dict[str, Any]:
    """The change set as JSON Schema 2020-12, with its `$id` on this server."""
    schema = IfcChangeSet.model_json_schema(mode="validation")
    return {"$schema": SCHEMA_DIALECT, "$id": f"{public_url}{SCHEMA_PATH}", **schema, "title": SNIPPET_TYPE}


def _at(field: str, problem: str) -> PydanticCustomError:
    """A check of the whole change set that one field fails: the words of a ValueError's, with the field beside them
    for :func:`problems_at` (F290 a)."""
    return PydanticCustomError("value_error", "Value error, {problem}", {"problem": problem, "field": field})


def problems(data: Any) -> list[str]:
    """What keeps `data` from being a change set, in words that never repeat the data; empty when it is one."""
    return [problem for _field, problem in problems_at(data)]


def problems_at(data: Any) -> list[tuple[str | None, str]]:
    """:func:`problems`, each with the field of the change set it is about where one is known (F290 a): the first
    name of its location, such as ``ops`` for an unknown step, or the field a check of the whole change set names."""
    from pydantic import ValidationError

    try:
        IfcChangeSet.model_validate(data)
    except ValidationError as exc:
        found: list[tuple[str | None, str]] = []
        for error in exc.errors(include_input=False, include_url=False):
            # The location up to the field: the names of the union's members that follow say nothing to a client.
            pieces: list[str] = []
            for piece in error.get("loc", ()):
                if isinstance(piece, str) and not piece.replace("_", "").isalpha():
                    break
                pieces.append(str(piece))
            field = pieces[0] if pieces else (error.get("ctx") or {}).get("field")
            if error.get("type") == "extra_forbidden":
                field = None  # a key the client made up is never answered as a field
            problem = f"{'.'.join(pieces) or 'change set'}: {error.get('msg', 'invalid')}"
            if problem not in [text for _field, text in found]:
                found.append((field, problem))
        return found[:5]
    return []
