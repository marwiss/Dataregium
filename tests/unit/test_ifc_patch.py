# This file was generated with the assistance of an AI coding tool.
"""The STEP patch (F282 a, SA-265): applied to the base's bytes exactly as given, or refused in words that never
repeat the patch."""

from __future__ import annotations

import hashlib
import io
import json
from typing import Any

import pytest

from dataregium.documents.patch import (
    MAX_PATCH_LINES,
    BaseChanged,
    Mismatch,
    PatchRefused,
    TooLarge,
    apply,
    line_ending,
    patch_schema,
    read,
)

BASE = (
    b"ISO-10303-21;\n"
    b"HEADER;\n"
    b"FILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');\n"
    b"FILE_NAME('a.ifc','2026-12-20T00:00:00',(''),(''),'x','y','');\n"
    b"FILE_SCHEMA(('IFC4'));\n"
    b"ENDSEC;\n"
    b"DATA;\n"
    b"#1=IFCPERSON($,'Semi;colon',$,$,$,$,$,$);\n"
    b"/* a comment; with a semicolon */\n"
    b"#2 = IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'It''s; a wall' /* inside; too */,$,$,$,$,$,$);\n"
    b"#3=IFCLABEL('three');\n"
    b"  #4=IFCLABEL('indented');\n"
    b"ENDSEC;\n"
    b"END-ISO-10303-21;\n"
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _patch(base: bytes, result: bytes, lines: list[list[Any]], header: str | None = None, **rest: Any) -> bytes:
    body = {
        "form": "dataregium-ifc-patch/1",
        "base": {"document_id": "6f5d3b2a-0000-4000-8000-000000000001", "version_index": 1, "sha256": _sha(base)},
        "header": header,
        "lines": lines,
        "result_sha256": _sha(result),
        **rest,
    }
    return json.dumps(body).encode()


def _applied(base: bytes, raw: bytes, max_bytes: int = 1 << 30) -> bytes:
    out = io.BytesIO()
    size = apply(base, read(raw), out, max_bytes)
    assert size == len(out.getvalue())
    return out.getvalue()


def test_replaced_removed_and_added_instances_make_the_file_byte_for_byte() -> None:
    result = (
        BASE.replace(b"#3=IFCLABEL('three');\n", b"#3=IFCLABEL('drei');\n")
        .replace(b"#1=IFCPERSON($,'Semi;colon',$,$,$,$,$,$);\n", b"")
        .replace(b"ENDSEC;\nEND-ISO", b"#9=IFCLABEL('new');\n#8=IFCLABEL('eight');\nENDSEC;\nEND-ISO")
    )
    lines = [[3, "#3=IFCLABEL('drei');"], [1, None], [9, "#9=IFCLABEL('new');"], [8, "#8=IFCLABEL('eight');"]]
    assert _applied(BASE, _patch(BASE, result, lines)) == result


def test_a_semicolon_in_a_string_or_a_comment_does_not_end_an_instance_and_whitespace_may_come_before_the_equals() -> (
    None
):
    """Dataspatium's two asks on draft 1: `#2 = …` is an instance, and its span runs past the `;` in its string and
    its comment."""
    text = "#2 = IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'Renamed',$,$,$,$,$,$);"
    result = BASE.replace(
        b"#2 = IFCWALL('2O2Fr$t4X7Zf8NOew3FLOH',$,'It''s; a wall' /* inside; too */,$,$,$,$,$,$);", text.encode()
    )
    assert _applied(BASE, _patch(BASE, result, [[2, text]])) == result
    assert b"/* a comment; with a semicolon */" in result, "a comment between instances stays"


def test_an_instance_not_alone_on_its_line_keeps_its_line_ending_and_its_indent() -> None:
    result = BASE.replace(b"  #4=IFCLABEL('indented');\n", b"  \n")
    assert _applied(BASE, _patch(BASE, result, [[4, None]])) == result


def test_the_header_is_replaced_whole() -> None:
    header = "HEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('b.ifc','',(''),(''),'','','');\nFILE_SCHEMA(('IFC4'));\nENDSEC;"
    start, end = BASE.index(b"HEADER;"), BASE.index(b"ENDSEC;") + len(b"ENDSEC;")
    result = BASE[:start] + header.encode() + BASE[end:]
    assert _applied(BASE, _patch(BASE, result, [], header=header)) == result


def test_a_crlf_base_keeps_crlf() -> None:
    base = BASE.replace(b"\n", b"\r\n")
    assert line_ending(base) == b"\r\n" and line_ending(BASE) == b"\n"
    result = base.replace(b"#3=IFCLABEL('three');\r\n", b"").replace(
        b"ENDSEC;\r\nEND-ISO", b"#5=IFCLABEL('five');\r\nENDSEC;\r\nEND-ISO"
    )
    assert _applied(base, _patch(base, result, [[3, None], [5, "#5=IFCLABEL('five');"]])) == result


def test_a_base_that_is_not_the_named_one_a_wrong_result_and_a_large_one_are_refused() -> None:
    result = BASE.replace(b"'three'", b"'drei'")
    raw = _patch(BASE, result, [[3, "#3=IFCLABEL('drei');"]])
    with pytest.raises(BaseChanged):
        _applied(BASE + b"\n", raw)
    with pytest.raises(Mismatch):
        _applied(BASE, _patch(BASE, BASE, [[3, "#3=IFCLABEL('drei');"]]))
    with pytest.raises(TooLarge):
        _applied(BASE, raw, max_bytes=len(result) - 1)


@pytest.mark.parametrize(
    ("lines", "field"),
    [
        ([[3, "#3=IFCLABEL('a');"], [3, None]], "lines[1]"),  # an id twice
        ([[3, "#4=IFCLABEL('a');"]], "lines[0]"),  # a text for another id
        ([[3, "#3=IFCLABEL('a');\n"]], "lines[0]"),  # a line break
        ([[3, "#3=IFCLABEL('å');"]], "lines[0]"),  # above 0x7F
        ([[3, "#3=IFCLABEL('a')"]], "lines[0]"),  # no ;
        ([[3, "#3=IFCLABEL('a');#5=IFCLABEL('b');"]], "lines[0]"),  # two instances
        ([[3, "#3=IFCLABEL('a;"]], "lines[0]"),  # a string left open
        ([[0, None]], "lines[0]"),  # not an id
        ([["3", None]], "lines[0]"),  # not a number
        ([[3]], "lines[0]"),  # not a pair
        ([[77, None]], "lines[0]"),  # an id the base lacks, removed
    ],
)
def test_a_patch_that_is_not_in_its_form_is_refused_naming_the_entry(lines: list[Any], field: str) -> None:
    with pytest.raises(PatchRefused) as refused:
        _applied(BASE, _patch(BASE, BASE, lines))
    assert refused.value.field == field


@pytest.mark.parametrize(
    "base",
    [
        BASE.replace(b"END-ISO-10303-21;\n", b"DATA;\nENDSEC;\nEND-ISO-10303-21;\n"),  # two DATA sections
        BASE.replace(b"#3=IFCLABEL('three');", b"IFCLABEL('three');"),  # a statement that is no instance
        BASE.replace(b"#2 = IFCWALL", b"#3=IFCWALL"),  # the base holds #3 twice
        BASE.replace(b"END-ISO-10303-21;\n", b""),  # no end
        BASE.replace(b"'three'", b"'three"),  # a string left open
    ],
)
def test_a_base_the_patch_cannot_read_is_refused(base: bytes) -> None:
    with pytest.raises(PatchRefused):
        _applied(base, _patch(base, base, [[3, "#3=IFCLABEL('drei');"]]))


def test_the_schema_names_the_form_and_the_limits() -> None:
    schema = patch_schema("https://cde.example")
    assert schema["$id"] == "https://cde.example/documents/1.0/ifc-patch/schema"
    assert schema["title"] == "DataregiumIfcPatch" and schema["additionalProperties"] is False
    assert schema["properties"]["lines"]["maxItems"] == MAX_PATCH_LINES
    assert set(schema["required"]) == {"form", "base", "lines", "result_sha256"}
