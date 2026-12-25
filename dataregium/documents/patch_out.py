# This file was generated with the assistance of an AI coding tool.
"""The difference between two versions of an IFC file as a STEP patch, for a client that has the one and wants the other
(F802 a, P-2165, SA-352): the form a client sends (``documents.patch``), made by the server.

The two files are walked side by side, line by line, so that a large model takes no memory. A row that differs is an
instance with the same id, written anew, or one the later file lacks; what the later file has at the end is added. This
is all the form can say: where it does not give the later file byte for byte, such as for one written in another order,
there is no patch (:class:`NoPatch`), and the client fetches the file.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, BinaryIO, Literal

from dataregium.documents import patch as step_patch

Reason = Literal["too_large", "too_many_lines", "not_exact"]
MAX_MADE = 64 * 1024 * 1024  # bytes: the largest patch the server makes, which it holds in memory
MAX_LINES = 200_000
_HEAD = 1024 * 1024  # bytes: the header is looked for within them
_ROW = re.compile(rb"#([0-9]++)[ \t]*+=")
_DATA = re.compile(rb"DATA\s*;\s*\Z")
_END = re.compile(rb"ENDSEC\s*;\s*\Z")


class NoPatch(Exception):
    """There is no patch that is worth sending, and why."""

    def __init__(self, reason: Reason) -> None:
        super().__init__(reason)
        self.reason: Reason = reason


class _Read:
    """A file read line by line, its SHA-256 and its size kept as it goes."""

    def __init__(self, stream: BinaryIO) -> None:
        self.stream, self.sums, self.size = stream, hashlib.sha256(), 0
        self.line = b""

    def next(self) -> bytes:
        self.line = self.stream.readline(step_patch.MAX_TEXT + _HEAD)
        self.sums.update(self.line)
        self.size += len(self.line)
        return self.line

    def head(self) -> bytes:
        """Everything before the first line of the DATA section."""
        lines: list[bytes] = []
        while not _DATA.match(self.next()):
            lines.append(self.line)
            if not self.line or self.size > _HEAD:
                raise NoPatch("not_exact")
        return b"".join([*lines, self.line])


def _header(head: bytes) -> tuple[bytes, bytes, bytes]:
    """What stands before the HEADER section, the section, and what stands after it up to the instances."""
    begin = -1
    try:
        for start, end in step_patch._statements(head, 3 if head.startswith(b"\xef\xbb\xbf") else 0):
            keyword = step_patch._keyword(head, start)
            if keyword == b"HEADER":
                begin = start
            elif keyword == b"ENDSEC" and begin >= 0:
                return head[:begin], head[begin:end], head[end:]
    except step_patch.PatchRefused:
        pass
    raise NoPatch("not_exact")


def _instance(line: bytes) -> int:
    found = _ROW.match(line)
    if found is None:
        raise NoPatch("not_exact")
    return int(found.group(1))


def _ending(line: bytes) -> bytes:
    return b"\r\n" if line.endswith(b"\r\n") else b"\n" if line.endswith(b"\n") else b""


def _text(instance: int, line: bytes, ending: bytes) -> str:
    """The instance on a line of its own as the form takes it."""
    if not ending or _ending(line) != ending:
        raise NoPatch("not_exact")
    try:
        text = line[: -len(ending)].decode("ascii")
        step_patch._check_line(instance, text, "")
    except (UnicodeDecodeError, step_patch.PatchRefused):
        raise NoPatch("not_exact") from None
    if len(text) > step_patch.MAX_TEXT:
        raise NoPatch("too_large")
    return text


def make(before: BinaryIO, after: BinaryIO, *, document_id: str, version_index: int) -> dict[str, Any]:
    """The patch that makes ``after`` of ``before``, the version ``version_index`` of the document, as JSON takes it."""
    a, b = _Read(before), _Read(after)
    head_a, head_b = a.head(), b.head()
    header: str | None = None
    if head_a != head_b:
        (first, _, rest), (other, section, other_rest) = _header(head_a), _header(head_b)
        if (first, rest) != (other, other_rest):
            raise NoPatch("not_exact")
        try:
            header = section.decode("ascii")
            step_patch._check_header(header)
        except (UnicodeDecodeError, step_patch.PatchRefused):
            raise NoPatch("not_exact") from None
    ending = step_patch.line_ending(head_a)
    lines: list[tuple[int, str | None]] = []
    seen: set[int] = set()
    size = len(header or "")

    def add(instance: int, text: str | None) -> None:
        nonlocal size
        if instance in seen or instance > step_patch.MAX_ID or not instance:
            raise NoPatch("not_exact")
        seen.add(instance)
        lines.append((instance, text))
        size += len(text or "") + 16
        if len(lines) > MAX_LINES:
            raise NoPatch("too_many_lines")
        if size > MAX_MADE:
            raise NoPatch("too_large")

    a.next(), b.next()
    while not _END.match(a.line):
        if a.line == b.line:
            if not a.line:
                raise NoPatch("not_exact")
            a.next(), b.next()
            continue
        instance = _instance(a.line)
        _text(instance, a.line, _ending(a.line))  # one whole instance on its line, as the form's rules read it
        if (found := _ROW.match(b.line)) and int(found.group(1)) == instance:
            add(instance, _text(instance, b.line, _ending(a.line)))
            b.next()
        elif _ending(a.line) == ending:
            add(instance, None)
        else:
            raise NoPatch("not_exact")
        a.next()
    while not _END.match(b.line):
        instance = _instance(b.line)
        add(instance, _text(instance, b.line, ending))
        b.next()
    while a.line == b.line and a.line:
        a.next(), b.next()
    if a.line != b.line:
        raise NoPatch("not_exact")
    if size > b.size:
        raise NoPatch("too_large")
    return {
        "form": step_patch.PATCH_FORM,
        "base": {"document_id": document_id, "version_index": version_index, "sha256": a.sums.hexdigest()},
        "header": header,
        "lines": lines,
        "result_sha256": b.sums.hexdigest(),
        "provenance": None,
    }


def written(patch: dict[str, Any], most: int) -> bytes:
    """The patch as JSON, never larger than ``most``, the file it makes."""
    content = json.dumps(patch, separators=(",", ":")).encode("ascii")
    if len(content) > min(most, MAX_MADE):
        raise NoPatch("too_large")
    return content
