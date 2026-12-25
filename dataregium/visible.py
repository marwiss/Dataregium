# This file was generated with the assistance of an AI coding tool.
"""Text from a file or a client shown to someone else: what cannot be seen is written out."""

from __future__ import annotations

import unicodedata

_UNSEEN = frozenset({"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"})
_BLANK = frozenset("\u115f\u1160\u2800\u3164\uffa0")  # letters and symbols that are drawn as nothing


def seen(text: str) -> str:
    """The text with every character that is not seen, breaks a line or turns the direction written as its code."""
    if text.isascii() and text.isprintable():
        return text
    return "".join(
        f"\\u{ord(char):04x}" if unicodedata.category(char) in _UNSEEN or char in _BLANK else char for char in text
    )


def line(text: str) -> str:
    """The text as :func:`seen` on one line."""
    return seen(" ".join(text.split()))
