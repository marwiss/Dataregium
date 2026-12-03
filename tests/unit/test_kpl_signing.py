# This file was generated with the assistance of an AI coding tool.
"""The server's signature on a verifikat (F230 a): RFC 8785's canonical text, Ed25519, and a private key that is a
file of its own, made once with mode 0600."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from opencde.accounts import templates
from opencde.kpl import signing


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
    assert made["topic_label"][:11] == [f"Egenskapskrav {n}" for n in range(1, 12)]
    with pytest.raises(ValueError):
        templates.extensions("other", None)
