# This file was generated with the assistance of an AI coding tool.
"""The references of an IFC file to instances it does not have, read as text (F287 a, SA-281).

A file whose instance refers to ``#n`` that the file lacks is refused (422 ``dangling_reference``): IfcOpenShell
reads such a reference as nothing, so that a placement, a shape or a property set is lost without a word. One pass
reads which ids the file has and which it refers to; only a file that refers to one it lacks is read again, to find
the instances that do and the attribute each reference is in. Strings and comments are no references. Nothing of the
file is executed or kept.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import IO, Any

from dataregium.documents.step import _SCHEMA, MAX_ID, MAX_LINE, IdSet, _number
from dataregium.errors import CODE_DANGLING_REFERENCE, ApiError

#: The most dangling references an answer names one by one; ``dangling_count`` tells how many there were.
MAX_DANGLING = 1000
_REF = re.compile(rb"#([0-9]+)")
_STRINGS = re.compile(rb"'[^']*'")
_GUID_STRING = re.compile(rb"'[0-9A-Za-z_$]{22}'\Z")
_BLANK = re.compile(rb"\s+")
_HEAD = re.compile(rb"#([0-9]+)=([A-Za-z0-9_]+)\(")
_GUID = re.compile(rb"#[0-9]+=[A-Za-z0-9_]+\('([0-9A-Za-z_$]{22})'")
_MARK = re.compile(rb"'|/\*|\*/|;")
_TOKEN = re.compile(rb"[(),]|#([0-9]+)")
_PLAIN, _QUOTED, _COMMENT = 0, 1, 2


def _string(text: bytes) -> bytes:
    """A string as the statement keeps it: a GlobalId as it is, anything else empty, as no reference is in it."""
    return text if _GUID_STRING.match(text) else b"''"


class _Reader:
    """The statements of a file, each whole and in one piece, outside strings without blanks or comments, and with
    every string empty but a GlobalId. A line that is one statement without comments, as most tools write them, is
    taken at once; anything else is read mark by mark, as a string or a comment may run over lines."""

    def __init__(self) -> None:
        self.state = _PLAIN
        self.statement: list[bytes] = []
        self.string: list[bytes] = []

    def feed(self, line: bytes) -> list[bytes]:
        if self.state == _PLAIN and not self.statement and b"/*" not in line and line.count(b"'") % 2 == 0:
            plain = _STRINGS.sub(lambda found: _string(found.group(0)), line) if b"'" in line else line
            if plain.count(b";") == 1 and plain.rstrip().endswith(b";"):
                return [_BLANK.sub(b"", plain)]
        done: list[bytes] = []
        at = 0
        for found in _MARK.finditer(line):
            mark = found.group(0)
            if self.state == _COMMENT:
                self.state = _PLAIN if mark == b"*/" else _COMMENT
            elif self.state == _QUOTED:
                self.string.append(line[at : found.start()])
                if mark == b"'":
                    self.state = _PLAIN
                    self.statement.append(_string(b"'" + b"".join(self.string) + b"'"))
                    self.string = []
                else:
                    self.string.append(mark)
            else:
                self.statement.append(_BLANK.sub(b"", line[at : found.start()]))
                if mark == b"/*":
                    self.state = _COMMENT
                elif mark == b"'":
                    self.state = _QUOTED
                elif mark == b";":
                    done.append(b"".join(self.statement) + b";")
                    self.statement = []
            at = found.end()
        if self.state == _QUOTED:
            self.string.append(line[at:])
        elif self.state == _PLAIN:
            self.statement.append(_BLANK.sub(b"", line[at:]))
        return done


def _statements(stream: IO[bytes]) -> Any:
    reader = _Reader()
    while line := stream.readline(MAX_LINE):
        yield from reader.feed(line)


def _has(ids: IdSet, value: int) -> bool:
    index = value >> 3
    return value <= MAX_ID and index < len(ids.bits) and bool(ids.bits[index] >> (value & 7) & 1)


def ids_of(stream: IO[bytes]) -> IdSet:
    """The ids of the instances a file has, for ``in_base`` and ``in_latest``."""
    found = IdSet()
    for statement in _statements(stream):
        if head := _HEAD.match(statement):
            found.add(_number(head.group(1)))
    return found


def _names(schema: str | None) -> Callable[[bytes, int | None], tuple[str, str | None]]:
    """The class of an instance as the schema writes it and the name of its ``index``-th attribute, where IfcOpenShell
    knows the schema; else the class as the file writes it, and no name."""
    declarations: Any = None
    try:
        import ifcopenshell.ifcopenshell_wrapper as wrapper

        declarations = wrapper.schema_by_name(schema or "")
    except Exception:  # no IfcOpenShell, or a schema it does not know: the file's own words
        declarations = None

    def named(entity: bytes, index: int | None) -> tuple[str, str | None]:
        text = entity.decode("ascii", "replace")
        if declarations is None:
            return text, None
        try:
            declaration: Any = declarations.declaration_by_name(text.upper())  # an entity, which has attributes
            attributes = declaration.all_attributes()
            name = attributes[index].name() if index is not None and 0 <= index < len(attributes) else None
            return declaration.name(), name
        except Exception:  # a class the schema lacks
            return text, None

    return named


def _attribute_of(statement: bytes, start: int) -> dict[int, int]:
    """The attribute each reference of a statement is in, by its place in the statement: the top-level argument."""
    places: dict[int, int] = {}
    depth = index = 0
    for found in _TOKEN.finditer(statement, start):
        token = found.group(0)
        if token == b"(":
            depth += 1
        elif token == b")":
            depth -= 1
        elif token == b",":
            index += depth == 1
        else:
            places[found.start()] = index
    return places


def find(path: Path, *, limit: int = MAX_DANGLING) -> tuple[list[dict[str, Any]], int]:
    """The dangling references of the file at ``path``, each ``{step_id, entity, guid, attribute, missing}``, in
    the file's order, at most ``limit``, and how many there are. A file with an id above ``MAX_ID`` has none found."""
    defined, referred = IdSet(), IdSet()
    schema: str | None = None
    with path.open("rb") as stream:
        head = stream.read(1 << 16)
        if named := _SCHEMA.search(head):
            schema = named.group(1).decode("ascii").upper()
        stream.seek(0)
        for statement in _statements(stream):
            own = _HEAD.match(statement)
            if own is None:
                continue
            defined.add(_number(own.group(1)))
            for found in _REF.finditer(statement, own.end()):
                referred.add(_number(found.group(1)))
    if defined.over or referred.over:
        return [], 0
    missing_bits = referred.number() & ~defined.number()
    if not missing_bits:
        return [], 0
    missing = IdSet()
    missing.bits = bytearray(missing_bits.to_bytes((missing_bits.bit_length() + 7) // 8, "little"))
    named = _names(schema)
    items: list[dict[str, Any]] = []
    count = 0
    with path.open("rb") as stream:
        for statement in _statements(stream):
            own = _HEAD.match(statement)
            if own is None:
                continue
            refs = [found for found in _REF.finditer(statement, own.end()) if _has(missing, _number(found.group(1)))]
            if not refs:
                continue
            places = _attribute_of(statement, own.end() - 1)
            guid = _GUID.match(statement)
            for found in refs:
                count += 1
                if len(items) < limit:
                    entity, attribute = named(own.group(2), places.get(found.start()))
                    items.append(
                        {
                            "step_id": _number(own.group(1)),
                            "entity": entity,
                            "guid": guid.group(1).decode("ascii") if guid else None,
                            "attribute": attribute,
                            "missing": _number(found.group(1)),
                        }
                    )
    return items, count


def where(items: list[dict[str, Any]], base: IdSet | None, latest: IdSet | None) -> list[dict[str, Any]]:
    """Each dangling reference with whether the base version and the latest have the instance it misses."""
    for item in items:
        item["in_base"] = base is not None and _has(base, int(item["missing"]))
        item["in_latest"] = latest is not None and _has(latest, int(item["missing"]))
    return items


def checked(path: Path, base: Path | None = None, latest: Path | None = None) -> tuple[list[dict[str, Any]], int]:
    """The dangling references of the file at ``path``, with whether the files of the base version and the latest
    have what each misses. Blocking: run it in a thread."""
    items, count = find(path)
    if count:
        sets: list[IdSet | None] = []
        for other in (base, latest):
            if other is None:
                sets.append(None)
                continue
            try:
                with other.open("rb") as stream:
                    sets.append(ids_of(stream))
            except OSError:  # a version's file the server no longer holds: not known to have it
                sets.append(None)
        where(items, sets[0], sets[1])
    return items, count


def refused(items: list[dict[str, Any]], count: int, origin: str, **details: Any) -> ApiError:
    """The 422 of a file with dangling references (SA-281): ``origin`` ``upload`` for the file the client sent, which
    it corrects and sends again, or ``merge`` for the server's merge of it, which the client then merges itself."""
    what = "The file" if origin == "upload" else "The merge of the file with the latest version"
    return ApiError(
        422,
        f"{what} refers to {count} instance{'s' if count != 1 else ''} it does not have",
        code=CODE_DANGLING_REFERENCE,
        details={
            "dangling": items,
            **({"dangling_count": count} if count > len(items) else {}),
            "origin": origin,
            **details,
        },
    )
