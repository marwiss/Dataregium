# This file was generated with the assistance of an AI coding tool.
"""A large text file in parts, as a project's repository keeps it (F802 a, P-2161).

git compares two whole versions of a file with four to five times the file in memory, and a forge takes no file over
100 MB. A file larger than ``Git.split_above`` is therefore a folder of its name in the tree: its bytes in parts, and
``order.txt`` with the parts in order, the file's size and its SHA-256. The parts are the file's own bytes, one after the other,
so that nothing is read into them, and the file comes back byte for byte.

A part ends after a line whose text gives a sum (CRC-32) with ``_CUT`` low bits of nought, once it has ``LEAST`` lines, and at
the latest at ``MOST`` bytes. The STEP ids are left out of the sum, so that the same text is cut in the same places in every
version, also in one written anew with other ids. A part is named by the sum of its first line, and a number where
several have the same, so that a changed part mostly keeps its name and git finds the one before.
"""

from __future__ import annotations

import hashlib
import re
import zlib
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import BinaryIO

FORM = "dataregium-parts/1"
ORDER = "order.txt"
LEAST = 200  # lines
MOST = 1 << 20  # bytes
_CUT = (1 << 9) - 1
_READ = 1 << 24
_ID = re.compile(rb"#[0-9]+")
_NAME = re.compile(r"parts/[0-9a-f]{2}/[0-9a-f]{8}(?:-[0-9]{1,9})?\.txt")

#: For the one who has cloned the repository: the file again, with nothing but Python.
JOIN = b'''"""Puts the file together again from its parts: python join.py OUT"""
import hashlib, pathlib, sys

here = pathlib.Path(__file__).parent
first, *names = (here / "order.txt").read_text("ascii").splitlines()
form, size, sha256 = first.split()
sums = hashlib.sha256()
with open(sys.argv[1], "xb") as out:
    for name in names:
        part = (here / name).read_bytes()
        sums.update(part)
        out.write(part)
sys.exit(0 if sums.hexdigest() == sha256 else "The parts do not give the file: its SHA-256 differs")
'''


class PartsError(ValueError):
    """A folder that does not give the file it says it holds; the message never holds the file's text."""


@dataclass
class Order:
    """What ``order.txt`` says: the file's size, its SHA-256, and its parts in order."""

    size: int = 0
    sha256: str = ""
    names: list[str] = field(default_factory=list)

    def written(self) -> bytes:
        return "\n".join([f"{FORM} {self.size} {self.sha256}", *self.names, ""]).encode("ascii")

    @classmethod
    def read(cls, content: bytes) -> Order:
        try:
            first, *names = content.decode("ascii").splitlines()
            form, size, sha256 = first.split(" ")
            order = cls(int(size), sha256, names)
        except ValueError:
            raise PartsError("the order of the parts cannot be read") from None
        if form != FORM or not all(_NAME.fullmatch(name) for name in names):
            raise PartsError("the order of the parts is of another form")
        return order


def _lines(stream: BinaryIO) -> Iterator[tuple[bytes, int]]:
    """Each line with the sum of its text without ids; a line longer than ``MOST`` in pieces of that size."""
    rest = b""
    while block := stream.read(_READ):
        block = rest + block
        end = block.rfind(b"\n") + 1
        if not end and len(block) < MOST:
            rest = block
            continue
        if not end:
            end = len(block) - len(block) % MOST
        block, rest = block[:end], block[end:]
        yield from _summed(block)
    if rest:
        yield from _summed(rest)


def _summed(block: bytes) -> Iterator[tuple[bytes, int]]:
    lines = block.split(b"\n")
    plain = _ID.sub(b"#", block).split(b"\n")
    last = len(lines) - 1
    for at, (line, text) in enumerate(zip(lines, plain, strict=True)):
        if at < last:
            line += b"\n"
        elif not line:
            return
        if len(line) <= MOST:
            yield line, zlib.crc32(text)
            continue
        for start in range(0, len(line), MOST):
            piece = line[start : start + MOST]
            yield piece, zlib.crc32(piece)


def split(stream: BinaryIO, order: Order) -> Iterator[tuple[str, bytes]]:
    """The parts of a file with their names, in order; ``order`` is filled in as they are taken."""
    sums, seen = hashlib.sha256(), Counter[int]()
    held: list[bytes] = []
    size = first = 0

    def part() -> tuple[str, bytes]:
        content = b"".join(held)
        sums.update(content)
        order.size += len(content)
        again = seen[first]
        seen[first] += 1
        name = f"{first:08x}"
        order.names.append(f"parts/{name[:2]}/{name}{f'-{again}' if again else ''}.txt")
        return order.names[-1], content

    for line, summed in _lines(stream):
        if held and size + len(line) > MOST:
            yield part()
            held, size = [], 0
        if not held:
            first = summed
        held.append(line)
        size += len(line)
        if len(held) >= LEAST and not summed & _CUT:
            yield part()
            held, size = [], 0
    if held:
        yield part()
    order.sha256 = sums.hexdigest()


def join(order: Order, parts: Iterable[bytes], out: BinaryIO | None) -> None:
    """The file again, written to ``out`` as the parts come (None only proves it); ``PartsError`` when its size or its
    SHA-256 is not the one the order gives."""
    sums, size = hashlib.sha256(), 0
    for part in parts:
        sums.update(part)
        size += len(part)
        if out is not None:
            out.write(part)
    if size != order.size or sums.hexdigest() != order.sha256:
        raise PartsError("the parts do not give the file: its SHA-256 differs")
