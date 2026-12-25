# This file was generated with the assistance of an AI coding tool.
"""Signed, expiring form tokens.

The sign-in and consent page carries the OAuth2 request inside a token signed
with the server's secret key. When the form comes back, the signature proves
the parameters were issued by this server (not forged by an attacker's page)
and the timestamp bounds how long a form stays valid. The same mechanism
protects the admin UI's forms against cross-site request forgery.

A token's time is the start of a step of a quarter of its life (F273 b), so that a page asked for twice in a while
carries the same token, and a scanner that compares two answers sees the same page. The age is read in the same
steps, so that a token is good for ``max_age`` at least and a quarter more at most.
"""

from __future__ import annotations

from typing import Any

from itsdangerous import BadData, TimestampSigner, URLSafeTimedSerializer


class FormTokenError(ValueError):
    pass


def _steady(step: int) -> type[TimestampSigner]:
    """A signer whose time stands still for ``step`` seconds at a time."""

    class Steady(TimestampSigner):
        def get_timestamp(self) -> int:
            return super().get_timestamp() // step * step

    return Steady


class FormTokens:
    def __init__(self, secret_key: str, max_age_seconds: int, previous: str = "") -> None:
        """Signed with ``secret_key``; a token signed with ``previous``, the key before a rotation, still holds."""
        keys: str | list[str] = [previous, secret_key] if previous else secret_key  # the last one signs
        self._serializer = URLSafeTimedSerializer(
            keys, salt="dataregium.form", signer=_steady(max(1, max_age_seconds // 4))
        )
        self.max_age = max_age_seconds

    def sign(self, purpose: str, payload: dict[str, Any]) -> str:
        return self._serializer.dumps({"purpose": purpose, **payload})

    def load(self, token: str | None, purpose: str) -> dict[str, Any]:
        """The payload if the token is genuine, unexpired and for ``purpose``; raises otherwise."""
        if not token:
            raise FormTokenError("missing form token")
        try:
            data = self._serializer.loads(token, max_age=self.max_age)
        except BadData as exc:
            raise FormTokenError("invalid or expired form token") from exc
        if not isinstance(data, dict) or data.get("purpose") != purpose:
            raise FormTokenError("form token used for the wrong purpose")
        data.pop("purpose", None)
        return data
