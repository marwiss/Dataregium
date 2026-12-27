# This file was generated with the assistance of an AI coding tool.
"""Time-based one-time codes (F270 a) against RFC 6238's own test values, and how the secret is kept."""

from __future__ import annotations

import base64

import pytest

from dataregium.auth import totp

pytest.importorskip("cryptography", reason="the postgres extra is not installed")

RFC_SECRET = base64.b32encode(b"12345678901234567890").decode("ascii").rstrip("=")


@pytest.mark.parametrize(
    ("moment", "expected"),
    [(59, "94287082"), (1111111109, "07081804"), (1111111111, "14050471"), (1234567890, "89005924"),
     (2000000000, "69279037"), (20000000000, "65353130")],
)  # fmt: skip
def test_the_codes_are_rfc_6238s_for_sha1(moment: int, expected: str) -> None:
    assert totp.code_at(RFC_SECRET, totp.step_now(moment), digits=8) == expected


def test_a_code_matches_its_step_and_the_ones_beside_it_only() -> None:
    secret, now = totp.new_secret(), 1_800_000_000.0
    step = totp.step_now(now)
    assert totp.matching_step(secret, totp.code_at(secret, step), now) == step
    assert totp.matching_step(secret, totp.code_at(secret, step - 1), now) == step - 1, "a clock a step behind"
    assert totp.matching_step(secret, totp.code_at(secret, step + 1), now) == step + 1
    assert totp.matching_step(secret, totp.code_at(secret, step + 3), now) is None
    assert totp.matching_step(secret, "12345", now) is None and totp.matching_step(secret, "abcdef", now) is None
    assert totp.matching_step(secret, " ".join(totp.code_at(secret, step)), now) == step, "spaces are left out"


def test_the_secret_is_kept_sealed_and_opens_after_a_rotation() -> None:
    secret = totp.new_secret()
    assert len(base64.b32decode(secret + "=" * (-len(secret) % 8))) == totp.SECRET_BYTES
    sealed = totp.seal("a" * 48, secret)
    assert secret not in sealed and totp.unseal("a" * 48, sealed) == secret
    assert totp.unseal("b" * 48, sealed, previous="a" * 48) == secret
    with pytest.raises(totp.SealError):
        totp.unseal("b" * 48, sealed)


def test_the_address_and_the_recovery_codes() -> None:
    address = totp.address("JBSWY3DPEHPK3PXP", "anna lind", "cde.example.org")
    assert address.startswith("otpauth://totp/cde.example.org%3Aanna%20lind?secret=JBSWY3DPEHPK3PXP&issuer=")
    assert "digits=6" in address and "period=30" in address
    codes = totp.new_recovery_codes()
    assert len(set(codes)) == totp.RECOVERY_CODES and all(totp.looks_like_recovery(code) for code in codes)
    assert totp.recovery_hash(codes[0].upper()) == totp.recovery_hash(f" {codes[0]} ")
    assert not totp.looks_like_recovery("123456")


def test_a_code_in_other_digits_is_a_wrong_code_and_no_error() -> None:
    """The comparison takes ASCII alone, and an error here told that the password before it was right."""
    secret = totp.new_secret()
    for given in ("\u0661\u0662\u0663\u0664\u0665\u0666", "\u00b2" * 6):
        assert totp.matching_step(secret, given) is None
