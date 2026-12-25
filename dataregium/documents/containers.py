# This file was generated with the assistance of an AI coding tool.
"""Information containers' templates (ADR 0035, B-107; PLAN step 10 a): what a project agrees on for its containers.

A template holds the information identifier's fields in order with the delimiter between them, each field's code
list (or, for a running number, its digits), the status codes, the revision rule, the classification system and the
container types. The server ships a neutral template and a Swedish example to choose from; a project's manager adapts
them. Nothing here is a national rule: every list is the project's (B-107), and the shipped ones are starting points.

``identifier`` builds a container's information identifier from its fields and refuses a value outside the field's
code list, naming the field (K1, K2). A template is data a manager gives, so it is held to fixed limits and patterns of
the server's own; no pattern of the user's is ever compiled.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_FIELDS = 12
MAX_CODES = 2000
MAX_TYPES = 50
CODE = r"^[A-Za-z0-9]{1,20}$"
NAME = r"^[a-z][a-z0-9_]{0,39}$"
TITLE = 200
PATH = 1000
_NAME = re.compile(NAME)
_SEGMENT = re.compile(r"^[^/\x00-\x1f\x7f]{1,200}$")


class Code(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(pattern=CODE, description="The value as it stands in the identifier.")
    title: str = Field("", max_length=TITLE, description="What the value means.")


class ElementStatus(BaseModel):
    """A status an element of the building has on site (F278 a), as the element-status journal records it."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$", description="The status as the journal records it.")
    title: str = Field("", max_length=TITLE)


_ELEMENT_STATUS = (
    ("not_started", "Not started"),
    ("in_progress", "In progress"),
    ("installed", "Installed"),
    ("inspected", "Inspected"),
    ("deviation", "Deviation"),
)
_ELEMENT_STATUS_SV = (
    ("not_started", "Ej påbörjad"),
    ("in_progress", "Pågår"),
    ("installed", "Monterad"),
    ("inspected", "Kontrollerad"),
    ("deviation", "Avvikelse"),
)


def _element_statuses() -> list[ElementStatus]:
    return [ElementStatus(code=code, title=title) for code, title in _ELEMENT_STATUS]


class IdentifierField(BaseModel):
    """One field of the identifier: a code list, or a running number of a fixed number of digits."""

    model_config = ConfigDict(extra="forbid", strict=True)

    name: str = Field(pattern=NAME, description="The field's key in a container's `fields`.")
    title: str = Field("", max_length=TITLE)
    codes: list[Code] | None = Field(None, max_length=MAX_CODES, description="The values the field takes.")
    digits: int | None = Field(None, ge=1, le=10, description="A running number of exactly this many digits.")

    @model_validator(mode="after")
    def _one_kind(self) -> IdentifierField:
        if (self.codes is None) == (self.digits is None):
            raise ValueError(f"the field {self.name} has either codes or digits")
        if self.codes is not None and len({code.code for code in self.codes}) != len(self.codes):
            raise ValueError(f"the field {self.name} has a code twice")
        return self


class Identifier(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delimiter: Literal["-", "_", "."] = "-"
    fields: list[IdentifierField] = Field(min_length=1, max_length=MAX_FIELDS)

    @model_validator(mode="after")
    def _unique(self) -> Identifier:
        if len({field.name for field in self.fields}) != len(self.fields):
            raise ValueError("a field's name is used twice")
        return self


class RevisionRule(BaseModel):
    """A revision code is a prefix and a number of fixed digits: P01 while preliminary, C01 once contractual."""

    model_config = ConfigDict(extra="forbid", strict=True)

    preliminary: str = Field("P", pattern=r"^[A-Z]{1,3}$")
    contractual: str = Field("C", pattern=r"^[A-Z]{1,3}$")
    digits: int = Field(2, ge=1, le=4)


class Classification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system: str | None = Field(None, max_length=100, description="The system per ISO 12006-2, such as CoClass.")
    codes: list[Code] = Field(default_factory=list, max_length=MAX_CODES, description="Empty: any code of the system.")


class Template(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=100, description="Where the template came from, or the project's own name for it.")
    identifier: Identifier
    status_codes: list[Code] = Field(min_length=1, max_length=100)
    revision_rule: RevisionRule = Field(default_factory=RevisionRule)
    classification: Classification = Field(default_factory=Classification)
    container_types: list[str] = Field(min_length=1, max_length=MAX_TYPES)
    element_status_codes: list[ElementStatus] = Field(
        default_factory=_element_statuses,
        max_length=100,
        description="The statuses the element-status journal of the project's information models takes (F278 a).",
    )

    @model_validator(mode="after")
    def _types(self) -> Template:
        if any(not _NAME.match(kind) for kind in self.container_types):
            raise ValueError("a container type is a lower-case name of letters, digits and _")
        if len(set(self.container_types)) != len(self.container_types):
            raise ValueError("a container type is listed twice")
        if len({code.code for code in self.status_codes}) != len(self.status_codes):
            raise ValueError("a status code is listed twice")
        if len({code.code for code in self.element_status_codes}) != len(self.element_status_codes):
            raise ValueError("an element status is listed twice")
        return self


def _codes(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    return [{"code": code, "title": title} for code, title in pairs]


_TYPES = ["model", "drawing", "document", "schedule", "dataset"]
_STATUS = (("S0", "Work in progress"), ("S1", "For coordination"), ("S2", "For information"))
_STATUS_SV = (("S0", "Pågående"), ("S1", "För samordning"), ("S2", "För information"))

#: The templates the server ships. ``neutral`` names no national practice; its project and originator lists are
#: empty until the project fills them, so that no container is named before the project has agreed on them. The
#: codes are ASCII, since they stand in identifiers and file names; the titles are the language's own.
PRESETS: dict[str, dict[str, Any]] = {
    "neutral": {
        "name": "neutral",
        "identifier": {
            "delimiter": "-",
            "fields": [
                {"name": "project", "title": "Project", "codes": []},
                {"name": "originator", "title": "Originator", "codes": []},
                {
                    "name": "type",
                    "title": "Type of information",
                    "codes": _codes(("M", "Model"), ("D", "Drawing"), ("T", "Text document"), ("S", "Schedule")),
                },
                {"name": "number", "title": "Number", "digits": 4},
            ],
        },
        "status_codes": _codes(*_STATUS, ("S3", "For review and comment"), ("A", "Authorized")),
        "revision_rule": {"preliminary": "P", "contractual": "C", "digits": 2},
        "classification": {"system": None, "codes": []},
        "container_types": _TYPES,
        "element_status_codes": _codes(*_ELEMENT_STATUS),
    },
    "sv-exempel": {
        "name": "sv-exempel",
        "identifier": {
            "delimiter": "-",
            "fields": [
                {"name": "projekt", "title": "Projekt", "codes": []},
                {
                    "name": "upphov",
                    "title": "Upphov",
                    "codes": _codes(
                        ("A", "Arkitekt"), ("K", "Konstruktör"), ("V", "VVS"), ("E", "El"), ("B", "Beställare")
                    ),
                },
                {
                    "name": "typ",
                    "title": "Typ",
                    "codes": _codes(("M", "Modell"), ("R", "Ritning"), ("B", "Beskrivning"), ("F", "Förteckning")),
                },
                {"name": "nummer", "title": "Nummer", "digits": 4},
            ],
        },
        "status_codes": _codes(
            *_STATUS_SV,
            ("S3", "För granskning"),
            ("A", "Godkänd"),
            # the documents a Swedish project hands over at its stages (F276 a), signed as any status (ADR 0039)
            ("FU", "Förfrågningsunderlag"),
            ("BL", "Bygglovshandling"),
            ("BH", "Bygghandling"),
            ("RH", "Relationshandling"),
        ),
        "revision_rule": {"preliminary": "P", "contractual": "C", "digits": 2},
        "classification": {"system": "CoClass", "codes": []},
        "container_types": _TYPES,
        "element_status_codes": _codes(*_ELEMENT_STATUS_SV),
    },
}
DEFAULT = "neutral"


class TemplateError(ValueError):
    """A container's fields that the template does not take; the message names what is wrong, and ``field`` the
    request's field it stands in (F290 a), never a name of an identifier's field, which the client may make up."""

    def __init__(self, message: str, field: str) -> None:
        super().__init__(message)
        self.field = field


def preset(name: str) -> Template:
    if name not in PRESETS:
        raise TemplateError(f"no such template: {name}", "preset")
    return Template.model_validate(PRESETS[name])


def identifier(template: Template, fields: dict[str, str]) -> str:
    """The information identifier of ``fields`` under ``template`` (K1), every value held to its field (K2)."""
    names = [field.name for field in template.identifier.fields]
    unknown = sorted(set(fields) - set(names))
    if unknown:
        raise TemplateError(f"the template has no field {unknown[0]}", "fields")
    parts = []
    for field in template.identifier.fields:
        value = fields.get(field.name)
        if not isinstance(value, str) or not value:
            raise TemplateError(f"the field {field.name} is missing", "fields")
        if field.digits is not None:
            if len(value) != field.digits or not value.isascii() or not value.isdigit():
                raise TemplateError(f"the field {field.name} is a number of {field.digits} digits", "fields")
        elif value not in {code.code for code in field.codes or []}:
            raise TemplateError(f"the field {field.name} takes no value {value!r}", "fields")
        parts.append(value)
    return template.identifier.delimiter.join(parts)


def classified(template: Template, code: str | None) -> str | None:
    """A container's classification under the template (K5): any code when the template lists none."""
    if code is None:
        return None
    if template.classification.system is None:
        raise TemplateError("the project's template names no classification system", "classification")
    listed = {entry.code for entry in template.classification.codes}
    if listed and code not in listed:
        raise TemplateError(f"the classification takes no value {code!r}", "classification")
    if not re.match(CODE, code.replace(".", "")):
        raise TemplateError("a classification code is letters, digits and dots", "classification")
    return code


def normal_path(path: str | None) -> str:
    """A container's path as the server keeps it (B-108): ``/`` and segments, no empty one, no ``.`` or ``..``,
    without a slash at the end; a metadata field only, never a place in the storage."""
    if path is None or path.strip() in ("", "/"):
        return "/"
    if len(path) > PATH:
        raise TemplateError(f"a path has at most {PATH} characters", "path")
    segments = path.strip().strip("/").split("/")
    if any(not _SEGMENT.match(segment) or segment in (".", "..") for segment in segments):
        raise TemplateError("a path is segments of 1 to 200 characters between slashes, without . or ..", "path")
    return "/" + "/".join(segments)
