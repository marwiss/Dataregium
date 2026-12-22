# This file was generated with the assistance of an AI coding tool.
"""A worker's failure says the worker's own words, never an exception's text (step 16, Dataspatium's H3)."""

import json

from opencde.ifcgraph.worker_errors import Refused, error_class, from_stderr, kept, said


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


def test_the_log_gets_the_class_alone() -> None:
    assert error_class(["ValueError: #5=IFCWALL"]) == "ValueError"
    assert error_class([json.dumps({"error": "AttributeError: x"})]) == "AttributeError"
    assert error_class(["killed"]) == "killed"
    assert error_class([]) is None
