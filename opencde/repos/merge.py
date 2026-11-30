# This file was generated with the assistance of an AI coding tool.
"""What the server reads around a merge (ADR 0030, F227 b): a file's schema and GlobalIds (``shape``), a merged file
with a complex instance left empty (``emptied``), and the actors both sides made alike, which stand once after a merge
(``collapse_identities``). The merge itself is IFC Three-Way Merge's (``repos.threeway``).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from opencde.documents.step import MAX_LINE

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
IDENTITIES = (b"IFCAPPLICATION(", b"IFCORGANIZATION(", b"IFCPERSON(", b"IFCPERSONANDORGANIZATION(")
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


def _identity(body: bytes) -> bytes:
    """What makes two actors one: the whole body, but for an application its identifier, which the schema keeps
    unique (IfcApplication UR1), whatever its version."""
    if body.upper().startswith(b"IFCAPPLICATION("):
        attributes = split_attributes(body)
        return b"IFCAPPLICATION:" + (attributes[3] if len(attributes) > 3 else body)
    return body


def collapse_identities(merged: Path, theirs: Path) -> dict[int, int]:
    """The actors the other side added that main has already, each put in the place of main's in the merged file:
    two change sets on one base each make the server's application, and the schema allows it once. Returns the ids
    that went and the ids that stand for them. Blocking: run it in a thread."""
    mains = _identities(theirs)
    known = {_identity(body): step for step, body in mains.items()}
    added = {step: body for step, body in _identities(merged).items() if step not in mains}
    mapping: dict[int, int] = {}
    while more := {
        step: known[key]
        for step, body in added.items()
        if step not in mapping and (key := _identity(_referring(body, mapping))) in known
    }:
        mapping.update(more)
    if not mapping:
        return mapping
    written = merged.with_name(merged.name + ".tmp")
    with merged.open("rb") as stream, written.open("wb") as out:
        while line := stream.readline(MAX_LINE):
            head, equals, rest = line.partition(b"=")
            if line.startswith(b"#") and head[1:].isdigit() and equals:
                if int(head[1:]) in mapping:
                    continue
                line = head + equals + _referring(rest, mapping)
            out.write(line)
    os.replace(written, merged)
    return mapping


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
