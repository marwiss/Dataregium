# This file was generated with the assistance of an AI coding tool.
"""A worker's failure says the worker's own words, never an exception's text (step 16, Dataspatium's H3)."""

import io
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from dataregium.ifcgraph.service import IfcGraphService
from dataregium.ifcgraph.worker_errors import (
    Refused,
    TimedOut,
    WorkerFailed,
    error_class,
    from_stderr,
    kept,
    logged,
    reason,
    said,
)


def test_python_s_own_message_is_reduced_to_its_class() -> None:
    assert kept("AttributeError: 'NoneType' object has no attribute 'is_a'") == "AttributeError"
    assert said(KeyError("#12=IFCWALL('secret')")) == "KeyError"


def test_a_refusal_of_our_own_keeps_its_words() -> None:
    assert kept("CannotApply: the wall #12 is gone") == "CannotApply: the wall #12 is gone"
    assert (
        kept("ifc_model_ops.errors.ModelOpsError: no such type") == "ifc_model_ops.errors.ModelOpsError: no such type"
    )
    assert kept("the comparison is too large") == "the comparison is too large"
    assert kept("DatabaseFull: The database is full and takes no changes").startswith("DatabaseFull: The database")
    assert (
        said(Refused("document version d/2 is not an IFC file")) == "Refused: document version d/2 is not an IFC file"
    )


def test_a_worker_s_json_error_is_kept_and_a_traceback_is_not() -> None:
    error = json.dumps({"error": "AttributeError: 'NoneType' object has no attribute 'is_a'"})
    assert from_stderr(["Traceback", error], "ifc-diff", 1) == "AttributeError"
    assert from_stderr([json.dumps({"error": "TooLarge: over 2 GB"})], "ifc-diff", 1) == "TooLarge: over 2 GB"
    assert (
        from_stderr(['  File "x.py", line 3', "ValueError: #5=IFCWALL"], "ifc-diff", 1)
        == "ifc-diff failed (exit code 1)"
    )
    assert from_stderr([], "ifc-diff", -9) == "ifc-diff failed (exit code -9)"


@pytest.mark.parametrize(
    ("kept_words", "code"),
    [
        ("TimedOut: checking the file exceeded 900 s", "timeout"),
        ("MemoryLimitExceeded: the worker used more than 4096 MB", "too_large"),
        ("Refused: the archived model exceeds 1073741824 bytes", "too_large"),
        ("Refused: the .ifczip is encrypted", "unreadable"),
        ("BadZipFile", "unreadable"),
        ("NotImplementedError", "unreadable"),
        ("checking the file failed (exit code 1)", "unreadable"),
        ("checking the file failed (exit code -9)", "other"),
        ("FileNotFoundError", "unavailable"),
        ("KeyError", "other"),
        ("", "other"),
    ],
)
def test_a_failure_has_a_kind_a_client_can_say_in_its_users_language(kept_words: str, code: str) -> None:
    assert reason(kept_words) == code


def test_the_log_gets_the_class_alone() -> None:
    assert error_class(["ValueError: #5=IFCWALL"]) == "ValueError"
    assert error_class([json.dumps({"error": "AttributeError: x"})]) == "AttributeError"
    assert error_class(["killed"]) == "killed"
    assert error_class([]) is None


def test_what_cannot_be_seen_is_written_out_in_words_others_read() -> None:
    assert kept("ModelOpsError: no storey named 'A\u202eB';\nthe storeys are\x07 x") == (
        "ModelOpsError: no storey named 'A\\u202eB'; the storeys are\\u0007 x"
    )
    assert kept("CannotApply: rummet Kök är borta") == "CannotApply: rummet Kök är borta"


def test_an_encrypted_ifczip_is_refused_without_its_members_name(tmp_path: Path) -> None:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        archive.writestr("secret name.ifc", b"ISO-10303-21;")
    data = bytearray(packed.getvalue())
    for signature, flags in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        data[data.index(signature) + flags] |= 1  # the bit that says the member is encrypted
    (tmp_path / "m.ifczip").write_bytes(data)
    service = cast(
        "IfcGraphService",
        SimpleNamespace(
            storage=SimpleNamespace(path=lambda key: tmp_path / key), settings=SimpleNamespace(max_upload_bytes=1000)
        ),
    )
    with pytest.raises(Refused, match=r"^the \.ifczip is encrypted$"):
        IfcGraphService._prepare_input(service, "m.ifczip", "m.ifczip", tmp_path)


def test_a_workers_kept_words_reach_the_stored_check_and_not_the_log() -> None:
    failed = WorkerFailed("CannotCheck: the model has no storey named Plan 9")
    assert said(failed) == "CannotCheck: the model has no storey named Plan 9"
    assert logged(failed) == "WorkerFailed"
    assert logged(TimedOut("the clash check exceeded 60 s")) == "TimedOut: the clash check exceeded 60 s"
