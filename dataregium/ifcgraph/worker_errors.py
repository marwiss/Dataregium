# This file was generated with the assistance of an AI coding tool.
"""What a worker's failure may say in an answer (SA-282): the worker's own words, never an exception's text.

The workers write ``{"error": "<class>: <message>"}`` as the last line of stderr. A refusal of the server's or its
libraries' own, such as a change set the core cannot apply, says why in words written for the person; anything else,
such as an ``AttributeError`` from a file IfcOpenShell read halfway, says its class alone, since its message is
Python's and may quote the file. A line that is no such JSON is a traceback's, and says nothing but that it failed.
"""

from __future__ import annotations

import contextlib
import json
import re
from typing import Literal

from dataregium.visible import line

#: The refusals whose words are written for the person: the workers' own and their libraries' (ifc-model-ops,
#: IFC-DB, IfcOpenShell's validator is not one).
OWN = frozenset(
    {
        "CannotApply",
        "ModelOpsError",
        "DataspatiumError",
        "Refused",
        "TimedOut",
        "TooLarge",
        "GeometryError",
        "NotBsdd",
        "BsddUnavailable",
        "ConversionError",
        "ConversionFailed",
        "StepError",
        "InvalidIds",
        "CannotCheck",
        "CannotRun",
        "CannotValidate",
        "SpatialError",
        "NotExportable",
        "StillReferred",
        "PathError",
        "InvalidParameters",
        "MergeError",
        "PrepareConflict",
        "PrepareError",
        "MergeConflict",
        "MemoryLimitExceeded",
        "MemoryError",
        "DatabaseFull",  # the graph's own words (graph.py), never the database's
    }
)
_CLASS = re.compile(r"([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*)(?::\s|\s*$)")
MAX_SAID = 300


class Refused(ValueError):
    """A refusal of the server's own, raised in its process, whose words are written for the person."""


class TimedOut(RuntimeError):
    """A worker over its time, which is ended."""


class WorkerFailed(RuntimeError):
    """A worker's failure, in the words :func:`from_stderr` kept."""


def kept(text: str) -> str:
    """``text`` as an answer may give it: whole when it names one of :data:`OWN` or no class at all, else the class.
    What cannot be seen is written as its code, since the words may name what is in a file and others read them."""
    text = line(text[: 2 * MAX_SAID])
    found = _CLASS.match(text)
    if found is None:
        return text[:MAX_SAID]
    name = found.group(1).rsplit(".", 1)[-1]
    return text[:MAX_SAID] if name in OWN or found.end() == len(text) else name


def said(exc: BaseException) -> str:
    """An exception raised in the server's own process, as an answer or a stored check may give it; a worker's in the
    words that were kept of it."""
    if isinstance(exc, WorkerFailed):
        return str(exc)
    return kept(f"{type(exc).__name__}: {exc}")


Reason = Literal["too_large", "timeout", "unreadable", "unavailable", "other"]
_REASONS: dict[str, Reason] = {
    **dict.fromkeys(("TimedOut",), "timeout"),
    **dict.fromkeys(("TooLarge", "MemoryLimitExceeded", "MemoryError"), "too_large"),
    **dict.fromkeys(("BsddUnavailable", "DatabaseFull", "FileNotFoundError"), "unavailable"),
    **dict.fromkeys(
        ("Refused", "CannotCheck", "CannotValidate", "StepError", "SchemaError", "Error", "OSError", "BadZipFile"),
        "unreadable",
    ),
    **dict.fromkeys(("NotImplementedError", "UnicodeDecodeError"), "unreadable"),  # ifcXML; a text of no encoding
}


def reason(error: str) -> Reason:
    """The kind of a failure from the words that were kept of it, for a client that says it in its user's language. A
    worker that ends with a traceback, whose exit code is 1, did so while it read the file."""
    if "exceeds" in error and error.startswith("Refused"):
        return "too_large"
    if error.endswith("failed (exit code 1)"):
        return "unreadable"
    found = _CLASS.match(error)
    return _REASONS.get(found.group(1).rsplit(".", 1)[-1], "other") if found else "other"


def logged(exc: BaseException) -> str:
    """The same for the log, where a worker's words, which may name what is in a file, are left out."""
    return type(exc).__name__ if isinstance(exc, WorkerFailed) else said(exc)


def from_stderr(lines: list[str], what: str, code: int | None) -> str:
    """The failure of a worker from its last line of stderr: its own JSON ``error`` as :func:`kept` keeps it, or
    that ``what`` failed."""
    last = lines[-1] if lines else ""
    with contextlib.suppress(ValueError, AttributeError, TypeError):
        error = json.loads(last).get("error")
        if isinstance(error, str) and error.strip():
            return kept(error.strip())
    return f"{what} failed (exit code {code})"


def error_class(lines: list[str]) -> str | None:
    """The class a traceback's last line names, for the log; None when it names none."""
    last = lines[-1] if lines else ""
    with contextlib.suppress(ValueError, AttributeError, TypeError):
        error = json.loads(last).get("error")
        last = error if isinstance(error, str) else last
    found = _CLASS.match(last)
    return found.group(1).rsplit(".", 1)[-1][:80] if found else None
