# This file was generated with the assistance of an AI coding tool.
"""The QR code of the second step (dataregium/ui/qr.py). Every version was read back with OpenCV's reader when it was
written; the digests below hold the modules to what it read."""

import hashlib

import pytest

from dataregium.ui import qr

ADDRESS = "otpauth://totp/server.example:anna?secret=JBSWY3DPEHPK3PXP&issuer=server.example"

DIGESTS = [
    (78, 33, "593504708f050cb7"),
    (80, 37, "489ffa822be19c17"),
    (134, 41, "bcc5c8d4f1914a39"),
    (154, 45, "090b0d9af1774061"),
    (192, 49, "38c025c39f870eae"),
    (230, 53, "9dd41135ac2bbd38"),
]


def _digest(text: str) -> str:
    found = qr.matrix(text)
    assert found is not None
    return hashlib.sha256("".join("1" if dark else "0" for row in found for dark in row).encode()).hexdigest()[:16]


@pytest.mark.parametrize(("length", "side", "digest"), DIGESTS)
def test_the_modules_are_those_a_reader_read(length: int, side: int, digest: str) -> None:
    text = (ADDRESS * 4)[:length]
    assert len(qr.matrix(text) or []) == side
    assert _digest(text) == digest


def test_the_picture_has_its_light_border_and_a_long_text_has_none() -> None:
    drawn = qr.picture(ADDRESS)
    assert drawn is not None and drawn["side"] == 37 + 2 * qr.QUIET
    assert str(drawn["path"]).startswith(f"M{qr.QUIET} {qr.QUIET}h1v1h-1z")
    assert qr.picture("x" * 231) is None
