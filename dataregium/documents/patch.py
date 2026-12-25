# This file was generated with the assistance of an AI coding tool.
"""The STEP patch: a proposed IFC file as what differs from its base version's bytes (F282 a, SA-265).

A patch travels as the ``bim_snippet`` of a BCF 3.0 topic whose ``snippet_type`` is ``DataregiumIfcPatch`` and whose
``reference_schema`` is ``GET /documents/1.0/ifc-patch/schema``: this module's model, as JSON Schema. It names its base
version with the SHA-256 of its bytes, the HEADER section to put in place of the base's (or null), the instances
replaced, removed and added, each as ``[id, text]`` or ``[id, null]``, and the SHA-256 of the whole file it makes.
The server applies it to the stored base exactly as given, never normalising a byte, and the result is then proposed
as a whole file (``DataregiumIfcFile``) is. A result whose SHA-256 differs is refused, and the client sends the whole
file instead.

Instances are read from the DATA section: one runs from ``#<id>=`` (with whitespace allowed before ``=``) to the
``;`` that ends it outside ``'…'`` strings and ``/* */`` comments; what stands between instances stays as it is.
"""

from __future__ import annotations

import hashlib
import re
from typing import Annotated, Any, BinaryIO, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from dataregium.documents.changes import SCHEMA_DIALECT

PATCH_SNIPPET_TYPE = "DataregiumIfcPatch"
PATCH_FORM = "dataregium-ifc-patch/1"
PATCH_SCHEMA_PATH = "/documents/1.0/ifc-patch/schema"
MAX_PATCH_LINES = 1_000_000
MAX_TEXT = 1024 * 1024  # characters, which are bytes: a text is 7-bit
MAX_ID = 2**53 - 1
MAX_PROVENANCE = 200

SHA256 = r"^[0-9a-f]{64}$"
UUID = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"

# The lexis of a STEP file (ISO 10303-21), enough to find where each statement ends: what stands between statements
# (whitespace and comments), and a statement up to its ";" outside strings and comments. Possessive, so that a string
# or a comment left open fails at once instead of backtracking.
_GAP = rb"(?:\s++|/\*.*?\*/)*+"
_BODY = rb"(?:[^';/]++|'[^']*+(?:''[^']*+)*+'|/\*.*?\*/|/(?!\*))*+;"
_STATEMENT = re.compile(rb"(?P<gap>" + _GAP + rb")(?P<body>" + _BODY + rb")", re.S)
_ONLY_GAP = re.compile(_GAP + rb"\Z", re.S)
_ONE_STATEMENT = re.compile(_BODY, re.S)
_KEYWORD = re.compile(rb"(END-ISO-10303-21|ISO-10303-21|HEADER|ENDSEC|DATA)\s*+(?:;|\()")
_INSTANCE = re.compile(rb"#([0-9]++)\s*+=")
_TEXT_START = re.compile(rb"#([0-9]++)[ \t]*+=")
_LINE_BYTES = re.compile(rb"[\t\x20-\x7e]*+\Z")
_HEADER_BYTES = re.compile(rb"[\t\n\r\x20-\x7e]*+\Z")
_BOM = b"\xef\xbb\xbf"


class PatchRefused(ValueError):
    """The patch is not one the server applies (422 ``invalid_patch``); the words never repeat its data."""

    def __init__(self, message: str, field: str | None = None) -> None:
        super().__init__(message)
        self.field = field


class BaseChanged(Exception):
    """The base version's bytes are not those the patch names (409 ``base_changed``)."""


class Mismatch(Exception):
    """The patched file is not the one the patch names (422 ``patch_mismatch``)."""


class TooLarge(Exception):
    """The patched file is larger than the server takes (413)."""


# -- the form ------------------------------------------------------------------------------------------------------


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class PatchBase(_Strict):
    """The version the patch applies to, and the SHA-256 of its bytes as the server gives them."""

    document_id: str = Field(pattern=UUID, description="The document, a document of the topic's project.")
    version_index: int = Field(ge=1, le=1_000_000_000, description="The version of the document.")
    sha256: str = Field(pattern=SHA256, description="The SHA-256 of the version's bytes, in lowercase hex.")


class PatchProvenance(_Strict):
    """Which AI model and tool call made the file, where an AI did."""

    ai_model: str | None = Field(None, max_length=MAX_PROVENANCE)
    tool_call: str | None = Field(None, max_length=MAX_PROVENANCE)


InstanceId = Annotated[int, Field(ge=1, le=MAX_ID)]
Text = Annotated[str, Field(max_length=MAX_TEXT)]


class IfcPatch(_Strict):
    """A proposed IFC file in STEP as what differs from its base version's bytes."""

    form: Literal["dataregium-ifc-patch/1"] = Field(description="The form of the patch.")
    base: PatchBase
    header: Text | None = Field(
        None,
        description="The whole HEADER section, from `HEADER;` to its `ENDSEC;`, in place of the base's; null keeps "
        "the base's.",
    )
    lines: list[tuple[InstanceId, Text | None]] = Field(
        max_length=MAX_PATCH_LINES,
        description="`[id, text]` replaces the instance `#id` of the base, or adds it before the DATA section's "
        "`ENDSEC;`, in this order, each followed by the base's line ending; `[id, null]` removes it, with its line "
        "ending where it stands alone on its line. A text is the whole instance, `#id=…;`, one line of 7-bit "
        "characters (tab and 0x20 to 0x7E). Each id once.",
    )
    result_sha256: str = Field(pattern=SHA256, description="The SHA-256 of the whole file the patch makes.")
    provenance: PatchProvenance | None = None


def patch_schema(public_url: str) -> dict[str, Any]:
    """The patch as JSON Schema 2020-12, with its `$id` on this server."""
    schema = IfcPatch.model_json_schema(mode="validation")
    return {"$schema": SCHEMA_DIALECT, "$id": f"{public_url}{PATCH_SCHEMA_PATH}", **schema, "title": PATCH_SNIPPET_TYPE}


_NAMES = frozenset({*IfcPatch.model_fields, *PatchBase.model_fields, *PatchProvenance.model_fields})


def read(raw: bytes) -> IfcPatch:
    """The patch in a request's body, its form and its texts checked; raises :class:`PatchRefused`."""
    try:
        patch = IfcPatch.model_validate_json(raw)
    except ValidationError as exc:
        error = exc.errors(include_input=False, include_url=False)[0]
        place = _place(error["loc"])
        if error["type"] == "extra_forbidden":
            raise PatchRefused(f"{place or 'the patch'} holds a field it does not take", place or None) from None
        if error["type"] in ("json_invalid", "json_type"):
            raise PatchRefused("the body is not JSON") from None
        raise PatchRefused(f"{place or 'the patch'} is not in the patch's form", place or None) from None
    seen: set[int] = set()
    for index, (instance, text) in enumerate(patch.lines):
        if instance in seen:
            raise PatchRefused("an id stands twice", f"lines[{index}]")
        seen.add(instance)
        if text is not None:
            _check_line(instance, text, f"lines[{index}]")
    if patch.header is not None:
        _check_header(patch.header)
    return patch


def _place(loc: tuple[Any, ...]) -> str:
    """Where in the patch, by the form's own names and the lines' indexes, never by a name the client gave."""
    place = ""
    for part in loc:
        if isinstance(part, int):
            place += f"[{part}]"
            if place.startswith("lines["):
                break  # an entry is named as a whole
        elif part in _NAMES:
            place += f".{part}" if place else str(part)
        else:
            break
    return place


def _check_line(instance: int, text: str, field: str) -> None:
    data = text.encode("utf-8")
    if not _LINE_BYTES.match(data):
        raise PatchRefused("a text holds a line break or a character outside tab and 0x20-0x7E", field)
    start = _TEXT_START.match(data)
    if start is None or int(start.group(1)) != instance:
        raise PatchRefused("a text does not start with #<its id>=", field)
    if not _ONE_STATEMENT.fullmatch(data):
        raise PatchRefused("a text is not one instance ending with ;", field)


def _check_header(header: str) -> None:
    data = header.encode("utf-8")
    if not _HEADER_BYTES.match(data):
        raise PatchRefused("the header holds a character outside tab, line breaks and 0x20-0x7E", "header")
    try:
        statements = list(_statements(data, 0))
    except PatchRefused:
        statements = []
    if (
        not statements
        or statements[0][0] != 0
        or _keyword(data, statements[0][0]) != b"HEADER"
        or _keyword(data, statements[-1][0]) != b"ENDSEC"
        or statements[-1][1] != len(data)
        or any(_keyword(data, start) is not None for start, _ in statements[1:-1])
    ):
        raise PatchRefused("the header is not one HEADER section from HEADER; to its ENDSEC;", "header")


# -- applying -------------------------------------------------------------------------------------------------------


def _statements(data: bytes, pos: int) -> Any:
    """Each statement's start and end, from ``pos``; raises :class:`PatchRefused` where what follows is not one."""
    while True:
        found = _STATEMENT.match(data, pos)
        if found is None:
            if _ONLY_GAP.match(data, pos):
                return
            raise PatchRefused("the base is not a STEP file the patch applies to", "base")
        yield found.start("body"), found.end("body")
        pos = found.end("body")


def _keyword(data: bytes, start: int) -> bytes | None:
    found = _KEYWORD.match(data, start)
    return found.group(1) if found else None


def line_ending(data: bytes) -> bytes:
    """The base's line ending: its first, CRLF where the first LF follows a CR; LF in a file without one."""
    first = data.find(b"\n")
    return b"\r\n" if first > 0 and data[first - 1 : first] == b"\r" else b"\n"


def apply(base: bytes, patch: IfcPatch, out: BinaryIO, max_bytes: int) -> int:
    """Write the patched file to ``out`` and return its size. Raises :class:`BaseChanged` when the base is not the
    patch's, :class:`PatchRefused` when the patch does not fit it, :class:`TooLarge` above ``max_bytes`` and
    :class:`Mismatch` when the result is not the one the patch names."""
    if hashlib.sha256(base).hexdigest() != patch.base.sha256:
        raise BaseChanged
    wanted = {instance: index for index, (instance, _) in enumerate(patch.lines)}
    spans: dict[int, tuple[int, int]] = {}
    header = (-1, -1)
    endsec = -1
    state = "start"  # start, header, between, data, after, end
    for start, end in _statements(base, 3 if base.startswith(_BOM) else 0):
        keyword = _keyword(base, start)
        if state == "data" and keyword is None:
            instance = _INSTANCE.match(base, start)
            if instance is None:
                raise PatchRefused("the base's DATA section holds a statement that is not an instance", "base")
            number = int(instance.group(1))
            if number in wanted:
                if number in spans:
                    raise PatchRefused("the base holds an id twice", f"lines[{wanted[number]}]")
                spans[number] = (start, end)
            continue
        step = (state, keyword)
        if step == ("start", b"ISO-10303-21"):
            state = "header0"
        elif step == ("header0", b"HEADER"):
            state, header = "header", (start, -1)
        elif state == "header" and keyword is None:
            continue
        elif step == ("header", b"ENDSEC"):
            state, header = "between", (header[0], end)
        elif step == ("between", b"DATA"):
            state = "data"
        elif step == ("data", b"ENDSEC"):
            state, endsec = "after", start
        elif step == ("after", b"END-ISO-10303-21"):
            state = "end"
        else:
            raise PatchRefused("the base is not one HEADER section and one DATA section", "base")
    if state != "end":
        raise PatchRefused("the base is not one HEADER section and one DATA section", "base")

    newline = line_ending(base)
    edits: list[tuple[int, int, bytes]] = []
    if patch.header is not None:
        edits.append((header[0], header[1], patch.header.encode("ascii")))
    added: list[bytes] = []
    for index, (instance, text) in enumerate(patch.lines):
        span = spans.get(instance)
        if span is None:
            if text is None:
                raise PatchRefused("an id the base does not hold is removed", f"lines[{index}]")
            added += [text.encode("ascii"), newline]
            continue
        start, end = span
        if text is not None:
            edits.append((start, end, text.encode("ascii")))
            continue
        alone = (start == 0 or base[start - 1 : start] == b"\n") and base[end : end + len(newline)] == newline
        edits.append((start, end + len(newline) if alone else end, b""))
    if added:
        edits.append((endsec, endsec, b"".join(added)))
    edits.sort(key=lambda edit: (edit[0], edit[1]))

    digest, size, view = hashlib.sha256(), 0, memoryview(base)
    for piece in _pieces(view, edits):
        size += len(piece)
        if size > max_bytes:
            raise TooLarge
        digest.update(piece)
        out.write(piece)
    if digest.hexdigest() != patch.result_sha256:
        raise Mismatch
    return size


def _pieces(view: memoryview, edits: list[tuple[int, int, bytes]]) -> Any:
    at = 0
    for start, end, text in edits:
        yield view[at:start]
        yield text
        at = end
    yield view[at:]
