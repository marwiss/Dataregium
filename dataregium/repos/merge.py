# This file was generated with the assistance of an AI coding tool.
"""What the server reads around a merge (ADR 0030, F227 b): a file's schema and GlobalIds (``shape``), a merged file
with a complex instance left empty (``emptied``), and the actors both sides made alike, which stand once after a merge
(``collapse_identities``), and what the header says of the file (``file_name``). The merge itself is IFC Three-Way
Merge's (``repos.threeway``).
"""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from dataregium.documents.step import MAX_LINE

_DATA = re.compile(rb"^\s*DATA\s*;\s*$")
_ENDSEC = re.compile(rb"^\s*ENDSEC\s*;\s*$")
_WHOLE = re.compile(rb"^#[0-9]+[ \t]*=.*;\s*$")
_SCHEMA = re.compile(rb"FILE_SCHEMA\s*\(\s*\(\s*'([A-Za-z0-9_]+)'")
_ROOTED = re.compile(rb"^#([0-9]+)[ \t]*=[ \t]*IFC[A-Z0-9_]*\([ \t]*'([0-9A-Za-z_$]{22})'")


@dataclass(frozen=True)
class Shape:
    """A file read line by line: whether every line of its data is one whole instance, its schema, its GlobalIds."""

    whole: bool
    schema: str | None
    global_ids: dict[str, int]


def shape(path: Path) -> Shape:
    """Read a file once, line by line, for its schema and its GlobalIds."""
    whole = True
    schema: str | None = None
    ids: dict[str, int] = {}
    in_data = False
    with path.open("rb") as stream:
        while line := stream.readline(MAX_LINE):
            if not line.endswith(b"\n") and len(line) == MAX_LINE:
                whole = False  # a line longer than the reader takes
                while (rest := stream.readline(MAX_LINE)) and not rest.endswith(b"\n"):
                    pass
                continue
            if not in_data:
                if schema is None and (named := _SCHEMA.search(line)):
                    schema = named.group(1).decode("ascii").upper()
                in_data = bool(_DATA.match(line))
                continue
            if _ENDSEC.match(line):
                in_data = False
                continue
            if not line.strip():
                continue
            if not _WHOLE.match(line):
                whole = False
                continue
            if rooted := _ROOTED.match(line):
                ids[rooted.group(2).decode("ascii")] = int(rooted.group(1))
    return Shape(whole=whole, schema=schema, global_ids=ids)


# -- the actors both sides made, one after the merge ---------------------------------------------------------------

#: The classes of who made a change: the server's application and organisation, and the person and user of an owner
#: history, which both sides of a merge make alike when their base had none (``ServerChangeSet.owning`` in ``ops.py``).
#: A property enumeration is here too, whose name the schema allows once (IfcPropertyEnumeration UR1): alike, it is one.
IDENTITIES = (
    b"IFCAPPLICATION(",
    b"IFCORGANIZATION(",
    b"IFCPERSON(",
    b"IFCPERSONANDORGANIZATION(",
    b"IFCPROPERTYENUMERATION(",
)
_ANY_REFERENCE = re.compile(rb"#([0-9]+)")


def _identities(path: Path) -> dict[int, bytes]:
    """The bodies of a file's instances of ``IDENTITIES``, by their ids."""
    found: dict[int, bytes] = {}
    with path.open("rb") as stream:
        while line := stream.readline(MAX_LINE):
            if not line.startswith(b"#"):
                continue
            head, _, rest = line.partition(b"=")
            body = rest.strip().removesuffix(b";")
            if head[1:].isdigit() and body.upper().startswith(IDENTITIES):
                found[int(head[1:])] = body
    return found


def _referring(body: bytes, mapping: dict[int, int]) -> bytes:
    """A body with each reference outside its strings put through ``mapping``."""
    parts = body.split(b"'")  # an escaped quote ('') toggles twice, so the even parts are outside the strings
    for index in range(0, len(parts), 2):
        parts[index] = _ANY_REFERENCE.sub(
            lambda found: b"#%d" % mapping.get(int(found.group(1)), int(found.group(1))), parts[index]
        )
    return b"'".join(parts)


def _joined(first: bytes, second: bytes) -> bytes:
    """Two STEP strings as one, with a space between; the first as it is when either is no string."""
    if not (first.endswith(b"'") and second.startswith(b"'") and len(second) > 1):
        return first
    return first[:-1] + b" " + second[1:]


def _applications(bodies: list[tuple[int, bytes]]) -> tuple[dict[int, int], dict[int, bytes]]:
    """The applications held to IfcApplication's two rules, as ifc-model-ops holds them: one of the same identifier and
    version, or of the same name and version (UR2), is the first of them, and one of an identifier taken by another
    version (UR1) is told apart by its version, "Dataspatium 0.8.15". Returns the ids that went with the ids that
    stand for them, and the bodies written anew."""
    mapping: dict[int, int] = {}
    renamed: dict[int, bytes] = {}
    by_identifier: dict[tuple[bytes, bytes], int] = {}
    by_name: dict[tuple[bytes, bytes], int] = {}
    taken: set[bytes] = set()
    for step, body in bodies:
        attributes = split_attributes(body)
        if len(attributes) != 4:
            continue
        developer, version, name, identifier = attributes
        first = by_identifier.get((identifier, version)) or by_name.get((name, version))
        if first is not None:
            mapping[step] = first
            continue
        by_name[name, version] = step
        by_identifier[identifier, version] = step
        if identifier in taken:
            identifier = _joined(identifier, version)
            if (first := by_identifier.get((identifier, version))) is not None:  # named so in an earlier merge
                mapping[step] = first
                continue
            by_identifier[identifier, version] = step
            renamed[step] = b"IFCAPPLICATION(" + b",".join((developer, version, name, identifier)) + b")"
        taken.add(identifier)
    return mapping, renamed


def collapse_identities(merged: Path, theirs: Path) -> dict[int, int]:
    """The actors and property enumerations the other side added that main has already, each put in the place of main's
    in the merged file: two change sets on one base each make the server's application, and the schema allows it once.
    The applications are held to their rules besides, also where main broke them (``_applications``). Returns the ids
    that went and the ids that stand for them. Blocking: run it in a thread."""
    mains = _identities(theirs)
    known = {body: step for step, body in mains.items()}
    everyone = _identities(merged)
    added = {step: body for step, body in everyone.items() if step not in mains and not _is_application(body)}
    mapping: dict[int, int] = {}
    while more := {
        step: known[body]
        for step, written in added.items()
        if step not in mapping and (body := _referring(written, mapping)) in known
    }:
        mapping.update(more)
    # main's own come first, so that what the document has stays as it is
    applications = sorted(
        ((step, body) for step, body in everyone.items() if _is_application(body)),
        key=lambda one: (one[0] not in mains, one[0]),
    )
    gone, renamed = _applications(applications)
    mapping |= gone
    if not mapping and not renamed:
        return mapping
    written_to = merged.with_name(merged.name + ".tmp")
    with merged.open("rb") as stream, written_to.open("wb") as out:
        while line := stream.readline(MAX_LINE):
            head, equals, rest = line.partition(b"=")
            if line.startswith(b"#") and head[1:].isdigit() and equals:
                step = int(head[1:])
                if step in mapping:
                    continue
                if step in renamed:
                    rest = renamed[step] + b";" + rest[len(rest.rstrip()) :]
                line = head + equals + _referring(rest, mapping)
            out.write(line)
    os.replace(written_to, merged)
    return mapping


def _is_application(body: bytes) -> bool:
    return body.upper().startswith(b"IFCAPPLICATION(")


# -- the header: the file's name and who wrote it -----------------------------------------------------------------

_HEADER_MAX = 1 << 20
#: The places of ``FILE_NAME(name, time_stamp, author, organization, preprocessor_version, …)`` the server names.
TIME_STAMP, AUTHOR, PREPROCESSOR = 1, 2, 4
#: Each kind of token is read once whatever it holds, and one without an end goes on to where the text ends: a file
#: may be written to make a search start over at every character of it, which stops the whole process.
_IN_HEADER = re.compile(rb"'(?:[^']|'')*+'?|/\*(?:[^*]|\*(?!/))*+(?:\*/)?|;|FILE_NAME\s*+\(|ENDSEC")


def _file_name(path: Path) -> tuple[bytes, int, int] | None:
    """The start of a file with where its header's ``FILE_NAME(…)`` begins and ends; None when it has none whole."""
    with path.open("rb") as stream:
        return _file_name_in(stream.read(_HEADER_MAX))


def _file_name_in(head: bytes) -> tuple[bytes, int, int] | None:
    start = -1
    for found in _IN_HEADER.finditer(head):
        token = found[0]
        if token.startswith(b"FILE_NAME"):
            start = found.start()
        elif token == b"ENDSEC":
            return None
        elif token == b";" and start >= 0:
            end = found.start()
            return (head, start, end) if len(split_attributes(head[start:end].rstrip())) == 7 else None
    return None


def file_name(path: Path) -> list[bytes] | None:
    """The seven attributes of the header's ``FILE_NAME``, as written; None when it has none whole."""
    with path.open("rb") as stream:
        return file_name_in(stream.read(_HEADER_MAX))


def file_name_in(head: bytes) -> list[bytes] | None:
    """As :func:`file_name`, of a file's start."""
    found = _file_name_in(head)
    return split_attributes(head[found[1] : found[2]].rstrip()) if found else None


def write_file_name(source: Path, target: Path, values: dict[int, bytes]) -> bool:
    """Write ``source`` to ``target``, which may be the same file, with other ``FILE_NAME`` attributes, by their
    places and as STEP writes them; nothing else changes. False, and nothing written, when the header has no whole ``FILE_NAME``."""
    found = _file_name(source)
    if found is None:
        return False
    head, start, end = found
    attributes = split_attributes(head[start:end].rstrip())
    for place, value in values.items():
        attributes[place] = value
    written_to = target.with_name(target.name + ".tmp")
    with source.open("rb") as stream, written_to.open("wb") as out:
        out.write(head[:start] + b"FILE_NAME(" + b",".join(attributes) + b")")
        stream.seek(end)
        shutil.copyfileobj(stream, out, 1 << 20)
    os.replace(written_to, target)
    return True


def split_attributes(body: bytes) -> list[bytes]:
    """The top-level attributes of an instance's body ``CLASS(a,b,(c,d),'e,f')``, as written."""
    start = body.find(b"(")
    if start < 0 or not body.endswith(b")"):
        return []
    inner = body[start + 1 : -1]
    parts: list[bytes] = []
    depth = 0
    quoted = False
    at = 0
    for index, byte in enumerate(inner):
        if byte == 0x27:  # '
            quoted = not quoted
        elif quoted:
            continue
        elif byte == 0x28:  # (
            depth += 1
        elif byte == 0x29:  # )
            depth -= 1
        elif byte == 0x2C and depth == 0:  # ,
            parts.append(inner[at:index].strip())
            at = index + 1
    parts.append(inner[at:].strip())
    return parts


#: An instance with no partial records at all, ``#80=();``, which no valid file has.
_EMPTIED = re.compile(rb"^\s*#[0-9]+\s*=\s*\(\s*\)\s*;")


def emptied(path: Path) -> bool:
    """Whether a merged file has an instance with no partial records left (``_EMPTIED``), which the server refuses
    rather than keep as a version. Blocking: run it in a thread."""
    with path.open("rb") as stream:
        return any(_EMPTIED.match(line) for line in iter(lambda: stream.readline(MAX_LINE), b""))
