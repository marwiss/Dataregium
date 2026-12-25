# This file was generated with the assistance of an AI coding tool.
"""The STEP patch the server makes between two versions (F802 a, P-2165): the patch it takes itself gives the later
file byte for byte, and there is none where the form cannot. The route is proved in
``tests/integration/test_version_patch.py``."""

from __future__ import annotations

import io
import random

import pytest

from dataregium.documents import patch as step_patch
from dataregium.documents.patch_out import MAX_LINES, NoPatch, make, written

DOCUMENT = "33333333-3333-4333-8333-333333333333"
HEAD = (
    b"ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('a','2026-12-25T00:00:00',(''),(''),'','','');\n"
    b"FILE_SCHEMA(('IFC4'));\nENDSEC;\nDATA;\n"
)
TAIL = b"ENDSEC;\nEND-ISO-10303-21;\n"
ROWS = [b"#%d=IFCWALL('a;b /* %d',#%d);\n" % (n, n, n + 1) for n in range(1, 60)]
BASE = HEAD + b"".join(ROWS) + TAIL


def patched(before: bytes, after: bytes) -> step_patch.IfcPatch:
    """The patch, and that the server's own applying of it gives the later file."""
    made = written(make(io.BytesIO(before), io.BytesIO(after), document_id=DOCUMENT, version_index=3), 10**9)
    patch = step_patch.read(made)
    out = io.BytesIO()
    step_patch.apply(before, patch, out, 10**9)
    assert out.getvalue() == after
    return patch


def refused(before: bytes, after: bytes) -> str:
    with pytest.raises(NoPatch) as none:
        make(io.BytesIO(before), io.BytesIO(after), document_id=DOCUMENT, version_index=1)
    return none.value.reason


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"], ids=["lf", "crlf"])
def test_changed_removed_and_added_rows_and_a_new_header(newline: bytes) -> None:
    made = random.Random(5)  # noqa: S311  the same edits each time
    for _ in range(60):
        rows = [b"#%d=IFCDOOR($);\n" % (k + 1) if made.random() < 0.1 else row for k, row in enumerate(ROWS)]
        rows = [row for row in rows if made.random() > 0.1]
        rows += [b"#%d=IFCSLAB('new');\n" % (100 + n) for n in range(made.randrange(4))]
        head = HEAD.replace(b"T00:", b"T0%d:" % made.randrange(3))
        after = (head + b"".join(rows) + TAIL).replace(b"\n", newline)
        patch = patched(BASE.replace(b"\n", newline), after)
        assert (patch.header is None) == (head == HEAD)
    same = patched(BASE, BASE)
    assert same.header is None and same.lines == [] and same.base.version_index == 3


@pytest.mark.parametrize(
    "after",
    [
        HEAD + b"".join(reversed(ROWS)) + TAIL,
        HEAD + b"#90=IFCNEW();\n" + b"".join(ROWS) + TAIL,
        BASE.replace(b"#7=IFCWALL(", b"#7=IFCWALL(\n"),
        BASE.replace(b"'a;b /* 7'", "'å'".encode()),
        BASE + b"\n",
        BASE.replace(b"DATA;", b"/* */ DATA;"),
        BASE.replace(TAIL, b""),
        BASE.replace(b"#7=IFCWALL", b"#7=IFCWALL();#99=IFCWALL"),
        b"not a STEP file\n",
        b"",
    ],
    ids=["order", "first", "two-lines", "8-bit", "tail", "between", "no-end", "two-on-one", "text", "empty"],
)
def test_what_the_form_cannot_say_exactly_has_no_patch(after: bytes) -> None:
    assert refused(BASE, after) == "not_exact"


def test_a_patch_is_never_larger_than_the_file_nor_of_too_many_lines(monkeypatch: pytest.MonkeyPatch) -> None:
    every = BASE.replace(b"IFCWALL", b"IFCDOOR")
    assert refused(BASE, every) == "too_large"
    monkeypatch.setattr("dataregium.documents.patch_out.MAX_LINES", 5)
    assert refused(BASE, every) == "too_many_lines"
    assert MAX_LINES <= step_patch.MAX_PATCH_LINES
    with pytest.raises(NoPatch):
        written({"form": "x" * 100}, 50)
