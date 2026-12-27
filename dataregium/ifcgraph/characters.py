# This file was generated with the assistance of an AI coding tool.
"""Every character of an IFC file read, also one written straight into it.

ISO 10303-21 writes a letter such as ä as ``\\X2\\00E4\\X0\\``, but some programs write it straight into the file, in
UTF-8 or Windows-1252. IfcOpenShell (0.9.0) leaves such a letter out without a word, so that "Vägg" is read as "Vgg",
and is gone from every name of the file once the model is changed and written. The workers therefore give it the file's
text with those letters as the standard writes them. An emoji written as the two halves of UTF-16 in ``\\X2\\`` is left
out too, and is given as ``\\X4\\``. The uploaded file is never changed. After Dataspatium's
``_ifc_spf_ascii`` (7b5c2e11).
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import IO, Any

_WRITTEN_STRAIGHT = re.compile(rb"[\x80-\xff]+")
_BOM = b"\xef\xbb\xbf"
#: A run of ``\\X2\\`` with a first half of UTF-16 in it, for a character beyond the first plane.
#: Each run is read once, up to its first half and then to its end, however long it is.
_HALVES = re.compile(rb"\\X2\\((?:(?!D[89AB])[0-9A-F]{4})*+D[89AB][0-9A-F]{2}(?:[0-9A-F]{4})*+)\\X0\\")
#: How much of a file is searched for a letter at a time, so that a large file in ASCII is not held whole.
_CHUNK = 1 << 22
#: The workers that read the text themselves (the merge), open no file (the writer) or judge the file as it was
#: uploaded (the validation and the gherkin rules).
WITHOUT = frozenset({"ifc3way", "ifc_db.writer", "ifc_db.validation", "ifc_db.gherkin", "dataregium.ifcgraph.rules"})


def _coded(found: re.Match[bytes]) -> bytes:
    raw = found.group()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:  # Windows-1252, whose five undefined bytes are taken as ISO 8859-1 takes them
        text = "".join(bytes([byte]).decode("cp1252", "ignore") or chr(byte) for byte in raw)
    return _escaped(text)


def _joined(found: re.Match[bytes]) -> bytes:
    try:
        return _escaped(bytes.fromhex(found.group(1).decode("ascii")).decode("utf-16-be"))
    except UnicodeDecodeError:  # a half without its other half is no character
        return found.group()


def _escaped(text: str) -> bytes:
    if any(ord(letter) > 0xFFFF for letter in text):
        return b"\\X4\\" + text.encode("utf-32-be").hex().upper().encode("ascii") + b"\\X0\\"
    return b"\\X2\\" + text.encode("utf-16-be").hex().upper().encode("ascii") + b"\\X0\\"


def as_the_standard_writes(data: bytes) -> bytes:
    """A STEP file's bytes with every letter outside ASCII written so that IfcOpenShell reads it; any other file is as
    it was."""
    data = data if data.isascii() else _WRITTEN_STRAIGHT.sub(_coded, data.removeprefix(_BOM))
    return _HALVES.sub(_joined, data)


def _straight(path: Path) -> bool:
    """Whether a file is STEP text with a letter IfcOpenShell would leave out; an ifcZIP or ifcXML is not."""
    with path.open("rb") as file:
        if b"ISO-10303-21" not in file.read(1024):
            return False
        file.seek(0)
        return any(not piece.isascii() or _HALVES.search(piece) for piece in _pieces(file))


def _pieces(file: IO[bytes]) -> Generator[bytes]:
    """The file in pieces that end where a line does, so that no letter is cut in two."""
    while piece := file.read(_CHUNK) + file.readline():
        yield piece


@contextmanager
def as_standard(path: Path) -> Generator[Path]:
    """The file itself, or, where IfcOpenShell would leave a letter out, a copy in the temporary folder with the
    letters as the standard writes them, gone afterwards. IfcOpenShell refuses a broken file, but not a broken text."""
    if not _straight(path):
        yield path
        return
    with tempfile.TemporaryDirectory(prefix="ifccharacters-", ignore_cleanup_errors=True) as folder:
        copy = Path(folder) / "model.ifc"
        with path.open("rb") as source, copy.open("wb") as target:
            target.writelines(map(as_the_standard_writes, _pieces(source)))
        yield copy


def read_every_character() -> None:
    """Let ``ifcopenshell.open`` read such files whole for the rest of this process, once."""
    import ifcopenshell

    opened: Any = ifcopenshell.open
    if getattr(opened, "reads_every_character", False):
        return

    def open_whole(path: Any, *args: Any, **kwargs: Any) -> Any:
        if args or kwargs or not isinstance(path, str | Path) or not Path(path).is_file():
            return opened(path, *args, **kwargs)
        with as_standard(Path(path)) as standard:
            return opened(path if standard == Path(path) else str(standard))

    open_whole.reads_every_character = True  # ty: ignore[unresolved-attribute]
    ifcopenshell.open = open_whole  # ty: ignore[invalid-assignment]


def prepare(module: str) -> None:
    """:func:`read_every_character` for a worker's module that opens models. Where IfcOpenShell cannot be loaded, the
    module says so in its own words."""
    if module in WITHOUT:
        return
    try:
        read_every_character()
    except Exception:
        return
