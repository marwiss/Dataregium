# This file was generated with the assistance of an AI coding tool.
"""Time-based one-time codes (RFC 6238 over RFC 4226's HOTP), the second step of a sign-in (F270 a).

A user who turns it on gets a secret of 160 bits, given once as base32 and as an ``otpauth://`` address that any
authenticator app reads; the server keeps it sealed with AES-GCM under a key derived from the server's secret key,
as a forge's token is, and opens it with ``DATAREGIUM_SECRET_KEY_PREVIOUS`` too after a rotation. A code is six digits
for a step of 30 seconds, HMAC-SHA1 as the apps compute it, accepted one step either side for a clock that drifts;
a step once used is not accepted again for that user. Ten recovery codes, each used once, are kept as SHA-256
hashes. No dependency: the standard library computes the codes.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
from time import time as wall_clock
from urllib.parse import quote, urlencode

PERIOD = 30
DIGITS = 6
WINDOW = 1  # steps either side
SECRET_BYTES = 20
RECOVERY_CODES = 10
_INFO = b"opencde-two-step-v1"
_NONCE = 12


class SealError(ValueError):
    """The secret was sealed with another secret key of the server."""


def new_secret() -> str:
    """A new secret, in base32 without padding as the apps take it."""
    return base64.b32encode(secrets.token_bytes(SECRET_BYTES)).decode("ascii").rstrip("=")


def _key_bytes(secret: str) -> bytes:
    padded = secret.upper() + "=" * (-len(secret) % 8)
    return base64.b32decode(padded)


def code_at(secret: str, step: int, digits: int = DIGITS) -> str:
    """The code of a step (RFC 4226 5.3, dynamic truncation)."""
    mac = hmac.new(_key_bytes(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    number = struct.unpack(">I", mac[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**digits).zfill(digits)


def step_now(now: float | None = None) -> int:
    return int((wall_clock() if now is None else now) // PERIOD)


def matching_step(secret: str, code: str, now: float | None = None) -> int | None:
    """The step whose code ``code`` is, within the window around now; None when none is."""
    given = "".join(code.split())
    if len(given) != DIGITS or not (given.isascii() and given.isdigit()):
        return None
    current = step_now(now)
    found = None
    for step in range(current - WINDOW, current + WINDOW + 1):  # every step compared, in constant time
        if hmac.compare_digest(code_at(secret, step), given):
            found = step
    return found


def address(secret: str, username: str, issuer: str) -> str:
    """The ``otpauth://`` address an authenticator app reads (as a QR code or pasted)."""
    label = quote(f"{issuer}:{username}", safe="")
    query = urlencode({"secret": secret, "issuer": issuer, "algorithm": "SHA1", "digits": DIGITS, "period": PERIOD})
    return f"otpauth://totp/{label}?{query}"


def grouped(secret: str) -> str:
    """The secret in groups of four, as it is typed."""
    return " ".join(secret[i : i + 4] for i in range(0, len(secret), 4))


def new_recovery_codes() -> list[str]:
    """Ten codes of 50 bits, as ``xxxxx-xxxxx``."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return [
        "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(2)) for _ in range(RECOVERY_CODES)
    ]


def recovery_hash(code: str) -> str:
    return hashlib.sha256("".join(code.lower().split()).encode("utf-8")).hexdigest()


def looks_like_recovery(code: str) -> bool:
    given = "".join(code.lower().split())
    return len(given) == 11 and given[5] == "-"


def _aead_key(server_secret: str) -> bytes:
    return hashlib.sha256(_INFO + server_secret.encode("utf-8")).digest()


def seal(server_secret: str, secret: str) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = secrets.token_bytes(_NONCE)
    sealed = AESGCM(_aead_key(server_secret)).encrypt(nonce, secret.encode("ascii"), _INFO)
    return base64.urlsafe_b64encode(nonce + sealed).decode("ascii")


def unseal(server_secret: str, sealed: str, previous: str = "") -> str:
    """The secret again, opened with the server's secret key or the one before a rotation."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    raw = base64.urlsafe_b64decode(sealed.encode("ascii"))
    for key in (server_secret, previous):
        if not key:
            continue
        try:
            return AESGCM(_aead_key(key)).decrypt(raw[:_NONCE], raw[_NONCE:], _INFO).decode("ascii")
        except InvalidTag:
            continue
    raise SealError("the two-step secret was sealed with another secret key of the server")
