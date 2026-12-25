# This file was generated with the assistance of an AI coding tool.
"""The server's signature on a verifikat (F230 a): Ed25519 over the signed text in RFC 8785's canonical JSON.

The private key is a file of its own under the data folder, made on the first signature with mode 0600 and never
written to the database, a log or an answer; the database keeps the public half by its key id, also after the key is
replaced, so that every signature made with it can still be verified. The signed text holds strings, integers, arrays,
objects and null alone, which RFC 8785 writes with sorted keys, no whitespace and UTF-8; keys are ASCII, so their
order by UTF-16 code units is Python's.

The same key signs in the open standards (F266 d, SA-254): a JWS in the compact serialization with the payload
attached (RFC 7515, EdDSA after RFC 8037), its protected header exactly ``alg``, ``kid``, ``typ`` and ``cty``, its
payload the canonical text; the public keys are a JWK Set (RFC 7517), the retired ones kept so that older signatures
still verify.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from pathlib import Path
from typing import Any

from dataregium.postgres.database import Postgres
from dataregium.timeutil import now_iso

ALGORITHM = "Ed25519"
KEY_FILE = Path("kpl") / "signing-key.pem"

KEY_INSERT = """
INSERT INTO kpl_signing_keys (key_id, algorithm, public_key, created_at) VALUES ($1, $2, $3, $4)
ON CONFLICT (key_id) DO NOTHING
"""
#: A key made anew, when the old one's file is gone, retires the others: they verify, but no longer sign.
KEYS_RETIRE = "UPDATE kpl_signing_keys SET retired_at = $2 WHERE key_id <> $1 AND retired_at IS NULL"
KEYS = "SELECT key_id, algorithm, public_key, created_at, retired_at FROM kpl_signing_keys ORDER BY created_at, key_id"


def canonical(value: Any) -> str:
    """RFC 8785 for what a verifikat holds: strings, integers, arrays, objects and null."""

    def check(item: Any) -> None:
        if isinstance(item, bool) or isinstance(item, float):
            raise ValueError("a signed text holds no booleans and no floating-point numbers")
        if isinstance(item, dict):
            for key, inner in item.items():
                if not isinstance(key, str) or not key.isascii():
                    raise ValueError("a signed text's keys are ASCII strings")
                check(inner)
        elif isinstance(item, list):
            for inner in item:
                check(inner)
        elif not (item is None or isinstance(item, (str, int))):
            raise ValueError(f"a signed text holds no {type(item).__name__}")

    check(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _private_key(data_dir: Path) -> Any:
    """The server's signing key, made the first time with mode 0600."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    path = data_dir / KEY_FILE
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        key = Ed25519PrivateKey.generate()
        pem = key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
        made = path.with_name(f"{path.name}.{os.getpid()}.{secrets.token_hex(8)}")
        descriptor = os.open(made, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "wb") as out:
                out.write(pem)
            os.link(made, path)  # whole, and only if no other request made one meanwhile
        except FileExistsError:
            pass
        finally:
            made.unlink(missing_ok=True)
    return serialization.load_pem_private_key(path.read_bytes(), password=None)


def _public(key: Any) -> tuple[str, str]:
    """The key's id, the first 16 hexadecimal digits of the SHA-256 of its raw public half, and that half."""
    from cryptography.hazmat.primitives import serialization

    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()[:16], b64url(raw)


async def signer(postgres: Postgres, data_dir: Path) -> tuple[Any, str]:
    """The private key and its id, with its public half kept in the database."""
    key = _private_key(data_dir)
    key_id, public = _public(key)
    now = now_iso()
    await postgres.execute(KEY_INSERT, key_id, ALGORITHM, public, now)
    await postgres.execute(KEYS_RETIRE, key_id, now)
    return key, key_id


async def keys(postgres: Postgres) -> list[dict[str, Any]]:
    """Every key the server has signed with, the active one without a ``retired_at``."""
    return [
        {
            "key_id": row["key_id"],
            "algorithm": row["algorithm"],
            "public_key": row["public_key"],
            "active": row["retired_at"] is None,
            "created_at": row["created_at"],
        }
        for row in await postgres.run(KEYS)
    ]


def jwks(found: list[dict[str, Any]]) -> dict[str, Any]:
    """The keys of :func:`keys` as a JWK Set (RFC 7517, OKP after RFC 8037)."""
    return {
        "keys": [
            {"kty": "OKP", "crv": "Ed25519", "x": key["public_key"], "kid": key["key_id"], "use": "sig", "alg": "EdDSA"}
            for key in found
        ]
    }


def _header(key_id: str) -> dict[str, str]:
    return {"alg": "EdDSA", "kid": key_id, "typ": "JOSE", "cty": "application/json"}


def jws(key: Any, key_id: str, payload: dict[str, Any]) -> str:
    """The payload signed as a compact JWS with the payload attached; the payload is RFC 8785's canonical text."""
    signing_input = f"{b64url(canonical(_header(key_id)).encode())}.{b64url(canonical(payload).encode())}"
    return f"{signing_input}.{sign(key, signing_input)}"


def jws_payload(token: str, key_set: dict[str, Any]) -> dict[str, Any] | None:
    """The payload of a compact JWS when its header is exactly the server's and a key of the set signed it; else None.
    What a client or a third party does with the published key set."""

    def unpadded(value: str) -> bytes:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

    try:
        header_part, payload_part, signature = token.split(".")
        header = json.loads(unpadded(header_part))
        payload = json.loads(unpadded(payload_part))
    except (ValueError, TypeError):
        return None
    if not isinstance(header, dict) or not isinstance(payload, dict) or header != _header(str(header.get("kid"))):
        return None
    found = [k for k in key_set.get("keys", []) if k.get("kid") == header["kid"] and k.get("crv") == "Ed25519"]
    if len(found) != 1 or not verify(found[0]["x"], f"{header_part}.{payload_part}", signature):
        return None
    return payload


def sign(key: Any, text: str) -> str:
    return b64url(key.sign(text.encode("utf-8")))


def verify(public_key: str, text: str, signature: str) -> bool:
    """Whether ``signature`` is the key's over ``text``: what a client or a third party does with the published key."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    def unpadded(value: str) -> bytes:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

    try:
        Ed25519PublicKey.from_public_bytes(unpadded(public_key)).verify(unpadded(signature), text.encode("utf-8"))
    except (InvalidSignature, ValueError):
        return False
    return True
