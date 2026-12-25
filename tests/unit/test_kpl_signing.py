# This file was generated with the assistance of an AI coding tool.
"""The server's signature on a verifikat (F230 a): RFC 8785's canonical text, Ed25519, and a private key that is a
file of its own, made once with mode 0600."""

from __future__ import annotations

import base64
import json
import os
import stat
from pathlib import Path

import pytest

from dataregium.accounts import templates
from dataregium.kpl import signing


def test_the_signed_text_is_canonical_and_holds_no_floats_or_booleans() -> None:
    text = signing.canonical({"b": [1, None, "å"], "a": {"d": "x", "c": 2}})
    assert text == '{"a":{"c":2,"d":"x"},"b":[1,null,"å"]}', "sorted keys, no whitespace, UTF-8 as it is"
    for wrong in ({"a": 1.5}, {"a": True}, {"ä": 1}, {"a": b"x"}):
        with pytest.raises(ValueError):
            signing.canonical(wrong)


def test_a_signature_verifies_with_the_public_key_and_fails_on_any_change(tmp_path: Path) -> None:
    key = signing._private_key(tmp_path)
    again = signing._private_key(tmp_path)
    key_id, public = signing._public(key)
    assert signing._public(again) == (key_id, public), "made once, then read back"
    assert len(key_id) == 16 and "=" not in public
    path = tmp_path / signing.KEY_FILE
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert [p.name for p in path.parent.iterdir()] == [path.name], "no file left of its making"

    text = signing.canonical({"v": 1, "comment_sha256": "ab"})
    signature = signing.sign(key, text)
    assert signing.verify(public, text, signature)
    assert not signing.verify(public, text.replace("ab", "ac"), signature)
    changed = ("B" if signature[0] == "A" else "A") + signature[1:]  # the first character carries six whole bits
    assert not signing.verify(public, text, changed)
    assert not signing.verify("bm90IGEga2V5", text, signature), "not a key at all"


def test_a_template_gives_its_lists_and_the_request_replaces_one() -> None:
    assert templates.extensions(None, {"topic_type": ["A"]}) == {"topic_type": ["A"]}
    made = templates.extensions(templates.KONTROLLPLAN_PBL, {"stage": ["Grund"]})
    assert made is not None and made["stage"] == ["Grund"] and "Kontrollpunkt" in made["topic_type"]
    assert made["topic_label"][:12] == ["Kontrollplan", *(f"Egenskapskrav {n}" for n in range(1, 12))], "F266 d first"
    with pytest.raises(ValueError):
        templates.extensions("other", None)


def test_ed25519_signs_rfc_8037s_example() -> None:
    """RFC 8037 A.4: the key of A.1 signs A.4's signing input to the signature given there."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    def unpadded(value: str) -> bytes:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

    key = Ed25519PrivateKey.from_private_bytes(unpadded("nWGxne_9WmC6hEr0kuwsxERJxWl7MmkZcDusAxyuf2A"))
    signed = signing.sign(key, "eyJhbGciOiJFZERTQSJ9.RXhhbXBsZSBvZiBFZDI1NTE5IHNpZ25pbmc")  # gitleaks:allow (RFC 8037)
    assert signed == "hgyY0il_MGCjP0JzlnLWG1PPOt7-09PGcvMg3AIbQR6dWbhijcNR4ki4iylGjg5BhVsPt9g7sVvpAr_MuM0KAg"
    assert signing._public(key)[1] == "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo", "A.2's public half"


def test_a_jws_carries_its_payload_and_verifies_against_the_key_set(tmp_path: Path) -> None:
    """F266 d, SA-254: compact, the payload attached, the header exactly the server's; any change fails."""
    key = signing._private_key(tmp_path)
    key_id, public = signing._public(key)
    key_set = signing.jwks([{"key_id": key_id, "public_key": public}, {"key_id": "old", "public_key": "AAAA"}])
    assert key_set["keys"][0] == {
        "kty": "OKP", "crv": "Ed25519", "x": public, "kid": key_id, "use": "sig", "alg": "EdDSA",
    }  # fmt: skip
    payload = {"v": 1, "kind": "control_plan_verification", "comment_sha256": "ab", "labels": ["Kontrollplan"]}
    token = signing.jws(key, key_id, payload)
    header, body, _ = token.split(".")
    assert json.loads(base64.urlsafe_b64decode(header + "==")) == {
        "alg": "EdDSA", "kid": key_id, "typ": "JOSE", "cty": "application/json",
    }  # fmt: skip
    assert base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode() == signing.canonical(payload)
    assert signing.jws_payload(token, key_set) == payload

    other = signing._private_key(tmp_path / "other")
    forged = signing.jws(other, key_id, payload)
    changed = f"{header}.{signing.b64url(signing.canonical({**payload, 'v': 2}).encode())}.{token.split('.')[2]}"
    extra = signing.b64url(signing.canonical({**signing._header(key_id), "crit": ["x"]}).encode())
    for wrong in (forged, changed, f"{extra}.{body}.{token.split('.')[2]}", token + ".", "x.y.z", ""):
        assert signing.jws_payload(wrong, key_set) is None
    assert signing.jws_payload(token, {"keys": key_set["keys"][1:]}) is None, "a key the set lacks"
