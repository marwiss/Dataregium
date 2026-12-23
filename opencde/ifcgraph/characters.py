# This file was generated with the assistance of an AI coding tool.
"""Every character of an IFC file read, also one written straight into it.

ISO 10303-21 writes a letter such as ä as ``\\X2\\00E4\\X0\\``, but some programs write it straight into the file, in
UTF-8 or Windows-1252. IfcOpenShell (0.9.0) leaves such a letter out without a word, so that "Vägg" is read as "Vgg",
and is gone from every name of the file once the model is changed and written. The workers therefore give it the file's
text with those letters as the standard writes them. The uploaded file is never changed. After Dataspatium's
``_ifc_spf_ascii`` (7b5c2e11).
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

_WRITTEN_STRAIGHT = re.compile(rb"[\x80-\xff]+")
_BOM = b"\xef\xbb\xbf"
_HIGH = bytes(range(0x80, 0x100))
#: How much of a file is searched for a letter at a time, so that a large file in ASCII is not held whole.
_CHUNK = 1 << 22
#: The workers that read the text themselves (the merge), open no file (the writer) or judge the file as it was
#: uploaded (the validation and the gherkin rules).
WITHOUT = frozenset({"ifc3way", "ifc_db.writer", "ifc_db.validation", "ifc_db.gherkin"})


def _coded(found: re.Match[bytes]) -> bytes:
    raw = found.group()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:  # Windows-1252, whose five undefined bytes are taken as ISO 8859-1 takes them
        text = "".join(bytes([byte]).decode("cp1252", "ignore") or chr(byte) for byte in raw)
    if any(ord(letter) > 0xFFFF for letter in text):
        return b"\\X4\\" + text.encode("utf-32-be").hex().upper().encode("ascii") + b"\\X0\\"
    return b"\\X2\\" + text.encode("utf-16-be").hex().upper().encode("ascii") + b"\\X0\\"


def as_the_standard_writes(data: bytes) -> bytes:
    """A STEP file's bytes with every letter outside ASCII as ISO 10303-21 writes it; a file in ASCII is as it was."""
    return data if data.isascii() else _WRITTEN_STRAIGHT.sub(_coded, data.removeprefix(_BOM))


def _straight(path: Path) -> bool:
    """Whether a file is STEP text with a letter written straight into it; an ifcZIP or ifcXML is not."""
    with path.open("rb") as file:
        chunk = file.read(_CHUNK)
        if b"ISO-10303-21" not in chunk[:1024]:
            return False
        while chunk:
            if not chunk.isascii():
                return True
            chunk = file.read(_CHUNK)
    return False


@contextmanager
def as_standard(path: Path) -> Generator[Path]:
    """The file itself, or, where a letter is written straight into it, a copy in the temporary folder with the
    letters as the standard writes them, gone afterwards. IfcOpenShell refuses a broken file, but not a broken text."""
    if not _straight(path):
        yield path
        return
    with tempfile.TemporaryDirectory(prefix="ifccharacters-", ignore_cleanup_errors=True) as folder:
        copy = Path(folder) / "model.ifc"
        with path.open("rb") as source, copy.open("wb") as target:
            carry = source.read(len(_BOM)).removeprefix(_BOM)
            while chunk := source.read(_CHUNK):
                piece = carry + chunk
                end = len(piece.rstrip(_HIGH))  # letters at the end of a chunk may go on in the next
                target.write(as_the_standard_writes(piece[:end]))
                carry = piece[end:]
            target.write(as_the_standard_writes(carry))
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
