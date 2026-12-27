# This file was generated with the assistance of an AI coding tool.
"""Files written so that a search in them never ends: what the server's own process reads of an upload takes a time that
grows with the file and no faster. Python's ``re`` lets no other thread run meanwhile, so one such file stopped it all."""

from __future__ import annotations

import io
import random
import re
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from dataregium.documents.open_files import people
from dataregium.ifcgraph.characters import _HALVES, as_the_standard_writes
from dataregium.repos.merge import file_name

MB = 1 << 20
HEADERS = {
    "comments": b"/* " * (MB // 3),
    "one comment": b"/*" + b"*" * MB,
    "a text": b"'a''" * (MB // 4),
    "names": b"FILE_NAME(" * (MB // 10),
    "spaces": b"FILE_NAME" + b" " * MB,
    "authors": b"FILE_NAME('a','b',(" + b"'a'" * 40 + b" ;",
    "many authors": b"FILE_NAME('a','b',(" + b"'a'," * (MB // 4),
}


def _soon(work: Callable[[], object]) -> object:
    start = time.perf_counter()
    done = work()
    assert time.perf_counter() - start < 2, "a hundredth of a second here; two for a slow machine"
    return done


@pytest.mark.parametrize("name", HEADERS)
def test_a_header_without_an_end_is_read_once(tmp_path: Path, name: str) -> None:
    file = tmp_path / "model.ifc"
    file.write_bytes(HEADERS[name])
    assert _soon(lambda: file_name(file)) is None
    assert _soon(lambda: people(io.BytesIO(HEADERS[name]))) == []


def test_a_header_with_comments_and_quotes_is_still_read(tmp_path: Path) -> None:
    file = tmp_path / "model.ifc"
    file.write_bytes(
        b"ISO-10303-21;\nHEADER;\n/* FILE_NAME( ** ; */\nFILE_DESCRIPTION(('it''s; /* no comment'),'2;1');\n"
        b"FILE_NAME ('a.ifc','2026-12-27',('Anna O''Brien'),('Office'),'p','o','');\nENDSEC;\n"
    )
    given = file_name(file)
    assert given is not None and given[0] == b"'a.ifc'" and given[2] == b"('Anna O''Brien')"
    assert people(io.BytesIO(file.read_bytes())) == ["Anna O'Brien"]


def test_a_run_of_halves_without_an_end_is_read_once() -> None:
    data = b"ISO-10303-21;\n#1=IFCLABEL('\\X2\\" + b"D8AB" * (MB // 4)
    assert _soon(lambda: as_the_standard_writes(data)) == data


def test_the_halves_found_are_those_that_were() -> None:
    before = re.compile(rb"\\X2\\((?:[0-9A-F]{4})*?D[89AB][0-9A-F]{2}(?:[0-9A-F]{4})*)\\X0\\")
    of = random.Random(1)  # noqa: S311
    words = [b"D83D", b"DE00", b"00E5", b"D7FF", b"DC00", b"D8", b"\\X2\\", b"\\X0\\", b"g"]
    for _ in range(5000):
        text = b"\\X2\\" + b"".join(of.choice(words) for _ in range(of.randrange(8))) + b"\\X0\\"
        assert [m.group(1) for m in _HALVES.finditer(text)] == [m.group(1) for m in before.finditer(text)], text
