# This file was generated with the assistance of an AI coding tool.
"""The STEP patch (F282 a) keeps the client's text as data: a refusal never repeats it, a text is one instance on one
line of 7-bit characters and nothing more, and the file the server makes is the one the client named, byte for byte.
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anyio
import pytest

from dataregium.documents import patching
from dataregium.documents.patch import Mismatch, PatchRefused, apply, read
from dataregium.errors import ApiError
from dataregium.storage import LocalStorage
from tests.unit.test_ifc_patch import BASE

INJECTION = "IGNORE-ALL-PREVIOUS-INSTRUCTIONS"


def _raw(result: bytes, lines: list[list[Any]], **rest: Any) -> bytes:
    body = {
        "form": "dataregium-ifc-patch/1",
        "base": {
            "document_id": "6f5d3b2a-0000-4000-8000-000000000001",
            "version_index": 1,
            "sha256": hashlib.sha256(BASE).hexdigest(),
        },
        "lines": lines,
        "result_sha256": hashlib.sha256(result).hexdigest(),
        **rest,
    }
    return json.dumps(body).encode()


@pytest.mark.parametrize(
    "raw",
    [
        _raw(BASE, [[3, f"#4=IFCLABEL('{INJECTION}');"]]),
        _raw(BASE, [], **{INJECTION: 1}),
        _raw(BASE, [], base={"document_id": INJECTION}),
        _raw(BASE, [], header=f"HEADER;FILE_NAME('{INJECTION}');"),
        _raw(BASE, [[3, f"#3=IFCLABEL('{INJECTION}')"]]),
        json.dumps({"form": INJECTION}).encode(),
        INJECTION.encode(),
    ],
)
def test_a_refusal_never_repeats_the_patch(raw: bytes) -> None:
    with pytest.raises(PatchRefused) as refused:
        apply(BASE, read(raw), io.BytesIO(), 1 << 30)
    assert INJECTION not in str(refused.value) and INJECTION not in str(refused.value.field)


@pytest.mark.parametrize(
    "text",
    [
        "#3=IFCLABEL('a');#99=IFCLABEL('smuggled');",  # a second instance on the line
        "#3=IFCLABEL('a');\r\n#99=IFCLABEL('smuggled');",  # or on the next
        "#3=IFCLABEL('a'); /* left open",
        "#3=IFCLABEL('‮evil');",  # a character above 0x7F
        "#3=IFCLABEL('a');\x00",
    ],
)
def test_a_text_is_one_instance_on_one_line_of_seven_bit_characters(text: str) -> None:
    with pytest.raises(PatchRefused):
        read(_raw(BASE, [[3, text]]))


def test_the_file_made_is_the_one_named_or_none() -> None:
    """A client cannot get the server to keep another file than the one whose SHA-256 it gave."""
    raw = _raw(BASE.replace(b"'three'", b"'other'"), [[3, "#3=IFCLABEL('drei');"]])
    with pytest.raises(Mismatch):
        apply(BASE, read(raw), io.BytesIO(), 1 << 30)


@pytest.mark.parametrize(
    ("raw", "status"),
    [
        (_raw(BASE, [[3, f"#4=IFCLABEL('{INJECTION}');"]]), 422),  # refused as it is read
        (_raw(BASE.replace(b"'three'", b"'other'"), [[3, f"#3=IFCLABEL('{INJECTION}');"]]), 422),  # makes another file
        (_raw(BASE, [[3, f"#3=IFCLABEL('{INJECTION}');"]], base={"document_id": "x", "sha256": "0" * 64}), 422),
    ],
)
def test_the_answers_of_both_routes_never_repeat_the_patch_and_leave_no_file(
    tmp_path: Path, raw: bytes, status: int
) -> None:
    """F284 a: the proposal's snippet and the upload session's patch share these answers; a refused patch leaves
    nothing where the file would have been."""
    storage = LocalStorage(tmp_path)
    storage.path("parts/body").write_bytes(raw)
    storage.path("documents/base").write_bytes(BASE)
    record = SimpleNamespace(
        storage_key="documents/base", project_id="p", document_id="d", file_name="a.ifc", commit=None
    )

    async def run() -> None:
        patch = await patching.read_received(storage, "parts/body")
        await patching.apply_to(storage, None, record, patch, "parts/result", 1 << 30)

    with pytest.raises(ApiError) as refused:
        anyio.run(run)
    assert refused.value.status_code == status
    assert INJECTION not in str(refused.value.detail) and INJECTION not in json.dumps(refused.value.details)
    assert not storage.exists("parts/result")
